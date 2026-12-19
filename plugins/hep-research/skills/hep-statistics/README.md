# hep-statistics

Statistical inference and its diagnostics for physics: likelihoods, fits, intervals and limits, significance, covariance, unfolding, toys, model comparison and combinations, with the construction and approximation stated and checked.

## Core capabilities

- Likelihoods: binned and unbinned fits, template fits, sWeights and weighted unbinned fits, fits that use a folded prediction or a response.
- Fits of model parameters to published data points with their covariance, including the `tabulated-grid` model (parameters tabulated on a grid of predictions) and joint fits of several datasets with a scale nuisance on a dataset's abscissa.
- Frequentist intervals and limits: Neyman, Feldman-Cousins, CLs, profile likelihood, asymptotics; low or zero counts with exact or toy-based treatment.
- Bayesian posteriors: priors, samplers, convergence diagnostics (R-hat, ESS, MCSE), prior reweighting, simulation-based calibration.
- Significance and look-elsewhere effects (brute-force toys, Gross-Vitells upcrossings), ON/OFF significance (Li-Ma, exact conditional p-values), Asimov sensitivity, toy-calibrated goodness of fit.
- Nuisance parameters, constraints and interpolation; degeneracy diagnostics (a Fisher screen, then profile-likelihood scans).
- Covariance assembly and validation, including a `[Proposal]` covariance from declared correlation models (none, full, log-length, antisymmetric, AR(1), exponential in time, a user matrix).
- Unfolding with regularization and coverage (closure, stress tests, toy coverage).
- Toys and Asimov datasets, injection tests, bias, pulls, coverage.
- Model comparison and combinations across datasets or experiments (generalized least squares, BLUE, asymmetric errors, likelihood-level).
- PDF, nPDF and FF fit statistics: chi2 forms, t0, tolerances, reweighting and Hessian profiling of published PDF sets.
- Time series: periodicity scans, change points, lags, split-sample consistency, time-bin covariance.
- Uncertainty and reach projections to k times the exposure (labelled `projection`), control-region tail extrapolation.
- RooFit/RooStats fit checks; pyhf, HistFactory and Combine starting points.
- Stewardship of `core/stats`.

## Triggering conditions

Use when:

- the deliverable is a statistical inference or its diagnostics in physics;
- a quick interval, limit or fit is asked for;
- a fit, limit, significance, posterior, covariance, unfolding, combination or PDF reweighting/profiling question arises, including RooFit/RooStats and pyhf;
- the inference is outside v1 (for example global propagation fits): the skill says what it cannot cover.

Not for:

| Need | Hand to |
|---|---|
| Missing systematic or correlation evidence | hep-measurement or hep-detector |
| Theory-uncertainty prescription, predictions | hep-theory |
| Large toy campaigns, batch partitioning, code | hep-computing |
| Reporting the result | hep-authoring |
| SBI, neural likelihoods | hep-ml |

## Workspace directory architecture

```text
hep-statistics/
├── SKILL.md
├── README.md
├── assets/
│   └── combine.example.json
├── references/
│   ├── core-stats-guide.md
│   ├── core-stats-commands.md
│   ├── skill-scripts.md
│   ├── statistical-inference-for-physics.md
│   ├── inference-recipes.md
│   ├── likelihood-fitting.md
│   ├── unfolding.md
│   └── ...
└── scripts/
    ├── covariance_fit.py
    ├── combine_measurements.py
    ├── result_artifact.py
    └── ...
```

| Path | Content |
|---|---|
| `SKILL.md` | entry point: invariants, Step 0 for a quick question and the task-to-tool table (default tool, fallback, or "no shipped tool"), workflow, context resolution |
| `references/` | twenty-nine references: PDF, nPDF and FF fit statistics (chi2 forms, t0, tolerances, reweighting, profiling), the `core/stats` decision guide and its command reference, combinations (BLUE, Peelle, likelihood-level), nuisance modeling, likelihood fitting (including sWeights and weighted unbinned fits), unfolding, inference recipes, statistical tools (pyhf, Combine), astroparticle statistics, binned time series (documented; its time-bin covariance recipe demonstrated on synthetic data by `test_time_series_covariance.py`), ML-assisted inference, RooFit and RooStats methods, inference reasoning, the simcal entry page, applicability declarations and the assumption ledger, multiple testing (FWER, FDR, look-elsewhere), resampling (bootstrap, block bootstrap, jackknife, permutation), the list of skill scripts with their NumPy and SciPy markers, extension points and closure requirements, two-sample and unbinned goodness-of-fit tests, the Python API and format readers, nonparametric smooth backgrounds and the spurious-signal test, cutflow statistics (step efficiencies and their covariance), state-space models of a binned series (Kalman filter and smoother, zero-variance tests), flavour and angular analyses (amplitude normalization integrals, moments, tagging, decay-time fits), attribution in correlations (housekeeping regression, surrogate and Granger-type tests, confounders, causal wording), the matrix element method, resonance searches (BumpHunter, mass x width scans, signal plus interference) |
| `assets/` | `combine.example.json`: SYNTHETIC input for `combine_measurements.py` (two experiments, shared luminosity); `rare_event_limits_cmax.json`: the registered C_max-bar calibration of `rare_event_limits.py optimum-interval` (seed, toy count, table with its order-statistic error) |
| `scripts/` | seventy-six helpers (listed below); the executable checks themselves (limits, template fits, unfolding diagnostics, Poisson diagnostics, toys, covariance and response validation) live in `core/stats/` |

Scripts:

- `li_ma_significance.py`: ON/OFF significance, exact conditional p-values at low counts.
- `look_elsewhere.py`: global significance of a 1D scan; `global_significance.py`: toy-calibrated global significance for a recorded scan.
- `look_elsewhere_2d.py`: global significance of a 2D scan, the Vitells-Gross Euler-characteristic expansion from background-only toy fields with brute-force toys as its check and fallback; [2D look-elsewhere](references/inference-recipes.md#look-elsewhere-in-two-dimensions).
- `sensitivity_and_gof.py`: Asimov discovery sensitivity, toy-calibrated goodness of fit.
- `expected_bands.py`: expected-limit bands (Asimov, toys, their comparison), expected-significance bands, power curves and the sensitivity definitions (median expected limit, Feldman-Cousins average upper limit, discovery potential, Punzi figure).
- `multiple_testing.py`: Bonferroni, Holm, Sidak (FWER) and Benjamini-Hochberg, Benjamini-Yekutieli (FDR) over a family of p-values, with the declared dependence; [multiple testing](references/multiple-testing.md).
- `two_sample.py`: two-sample and k-sample tests of unbinned, weighted, multivariate events (energy, MMD, kNN, Anderson-Darling, Kolmogorov-Smirnov) with permutation or centered-bootstrap p-values, and 1D goodness of fit with fitted parameters by the parametric bootstrap; `split_consistency.py --mode unbinned` applies it to split samples; [two-sample tests](references/two-sample.md).
- `bayes_diagnostics.py` (R-hat, ESS, MCSE, prior reweighting; posterior, evidence, Bayes factor, import of saved sampler outputs), `bayes_calibration.py` (SBC).
- `model_comparison.py`: model comparison on model-spec models: nested likelihood ratio with the Wilks, boundary-mixture or chi-bar-square reference and its routes to toys (boundary nuisances, a parameter not identified under the null), non-nested toy calibration, AIC/BIC, cross-validation, Bayes factors through `bayes_diagnostics.py`; [model comparison](references/inference-recipes.md#model-comparison).
- `partial_pooling.py`: hierarchical models and partial pooling across groups (periods, subdetectors, channels): REML / empirical Bayes with the declared mHK correction and the Q-profile interval of tau, or full Bayesian through the INF-3 engine; [partial pooling](references/inference-recipes.md#hierarchical-models-and-partial-pooling).
- `robust_fit.py`: curve fits with outliers or x errors: Student-t and Huber losses with toy-calibrated intervals, errors-in-variables fits with the true x profiled, outlier diagnostics (standardized and leave-one-out residuals); [robust fits](references/likelihood-fitting.md#robust-likelihoods-and-errors-in-variables).
- `sky_anisotropy.py`: full-sky anisotropy on a HEALPix exposure map (`sky-exposure-map/1`): the joint multipole fit with the exposure up to a declared lmax and the dipole with its lmax sensitivity, the isotropy p-value from toys on the map (analytic only on a uniform full sky with at least 100 events), the angular correlation function; no amplitude upper limit; [command reference](references/core-stats-commands.md#full-sky-anisotropy-sky_anisotropypy).
- `resonance_search.py`: resonance searches on a binned spectrum: BumpHunter, template scans in mass and width with the global p from toys and the look-elsewhere expansion beside it, signal plus interference with both signs of the coupling (local test, Feldman-Cousins or CLs branches in g); [resonance searches](references/resonance-searches.md).
- `point_source.py`: point sources in event data: the unbinned point-source likelihood (PSF and energy PDF) at a fixed position, stacking with declared weights, TS maps and sky scans with scrambled trials (and the Euler-characteristic expansion beside them), and Bayesian blocks; the asymptotic 1/2 chi2_0 + 1/2 chi2_1 p only with position and index fixed and enough background, scrambles otherwise; [command reference](references/core-stats-commands.md#point-sources-and-variability-point_sourcepy).
- `syst_templates.py`: systematic templates: positivity of expected yields (safe box to declare as a bound), smoothing, symmetrization, pruning by impact, decorrelation across eras from `era_correlation`, vertical, horizontal, moment and EFT morphing with closure; each with a with-versus-without POI comparison; [nuisance modeling](references/nuisance-modeling.md#smoothing-symmetrization-and-pruning).
- `nonparametric_background.py`: smooth backgrounds without a parametric family (Gaussian process, P-spline, kernel density estimate), a signal yield with the hyperparameter uncertainty propagated, and the spurious-signal test with a declared threshold whose result is carried as a systematic; [nonparametric backgrounds](references/nonparametric-background.md).
- `background_functions.py`: choice of a parametric background function (exponential-polynomial, power-law, dijet, UA2-type, Bernstein, exponential-sum and Landau families): order selection by the F-test or Wilks with routes to toys, the spurious-signal test with a declared threshold whose result is carried as a systematic, a signal yield with that systematic, and discrete profiling with coverage toys; [choice of background function](references/nuisance-modeling.md#choice-of-background-function).
- `combine_measurements.py` (generalized least squares once a combination plan accepts the inputs), `combine_asymmetric.py` (Barlow's asymmetric errors).
- `tail_extrapolation.py`: a control-region tail extrapolated into the signal region, validated on a cut of the control region, the envelope between models kept apart.
- `project_uncertainty.py`: an uncertainty budget and Asimov significance projected to k times the exposure with the M5 scaling classes, and the reach; every output labelled `projection`.
- `fisher_forecast.py`: Fisher forecasts for experiment design (Fisher matrix, marginal and conditional errors, degenerate directions, information gain, exposure projections; nonlinear models compared with toys), every output labelled `projection`; its expected relative uncertainty feeds hep-detector's expected-precision figure of merit.
- `split_consistency.py`: agreement of split samples such as eras (chi2 of the difference with the declared shared covariance subtracted, a generalized chi2 for K splits, Sidak or toy correction of the pairwise tests).
- `covariance_fit.py`: fits to published points with covariance (line, exponential, broken power law, plug-in with `--allow-plugin`; `break-scan`); its `tabulated-grid` model fits parameters tabulated on a grid of predictions, one gated `prediction` per node, reports degenerate directions, and with a `degeneracy_scan` block runs profile-likelihood scans through `degeneracy.py`; demonstrated on synthetic data, end to end in `examples/bc-propagation-fit/`.
- `degeneracy.py`: two-level degeneracy diagnostics (a Fisher screen, then profile-likelihood scans that record the range where a degeneracy holds).
- `propagation_fit.py`: multi-dataset propagation fits through a registered provider.
- `build_covariance.py`: a `[Proposal]` covariance from declared correlation models, each block checked for positive semi-definiteness, with a scan of the length.
- `modulation_series_fit.py`: per-period modulation parameters on one shared LIS over many periods and species (outer LIS loop, per-period profiling, tau alternatives, time-independent nuisances, full covariance); provider mode only with an open Gate F declaration.
- `periodicity_scan.py`: weighted generalized Lomb-Scargle on unevenly sampled series; band-maximum global p-value from white, AR(1) or Ornstein-Uhlenbeck surrogates, the red-noise null refitted on every surrogate by default; caps on points, frequencies and surrogates.
- `time_structure.py`: `changepoint` (binary segmentation or PELT, threshold or penalty calibrated by toys to a declared false-alarm rate) and `lag` (cross-correlation with phase-randomized surrogates and a look-elsewhere correction over lags, hysteresis between rising and falling branches).
- `pdf_reweighting.py`, `hessian_profiling.py`: updating published PDF sets.
- `roofit_fit_check.py`: RooFit status, pulls, cross-checks with core.
- `extract_names.py`: the naming extractor for nuisances, channels and processes.
- `discrete_profile.py`, `eft_scan.py`, `pcl_efficiency_ratio.py`, `ratio_estimation.py`, `sweighted_fit.py`.
- `simcal_chain.py`, `simcal_contract.py`, `simcal_deps.py`, `simcal_data.py`, `simcal_use.py`, `simcal_design.py`, `simcal_kernel_check.py`, `simcal_reweight.py`, `simcal_emulator.py`, `simcal_likelihood.py`, `simcal_fit.py`, `simcal_identify.py`, `simcal_shift.py`, `simcal_interval.py`, `simcal_closure.py`, `simcal_validate.py`, `simcal_propagate.py`, `simcal_contrib.py`: simcal (simulator parameter calibration; entry page [simcal](references/simcal.md)), the workflow of `docs/dev/simulator-calibration/` (development record; source repository only). It differs from detector calibration (hep-detector) and from the calibration of ML model outputs (hep-ml). Phases 0 to 2: stage graph, candidate methods (with the g4sim binding of section 11.4, phase 3) and P4; the contract checker (with the g4sim model identity of section 5.1, `simcal_contract.py identity`, phase 3) and A0 (`simcal_contract.py preflight`); dependencies, roles and version ids; raw-unit lineage, reads and failure records; evidence grades (Appendix C) and the "outcome already determined" lookup; Sobol design points, P2, P5 with the final method and the applicability of the gates; P0; event weights; the surrogate model with its training set, ask/tell state file, P6 and V_emu (phase 3); the joint likelihood, the fit with the section 7.3 iteration and multi-start, G1 to G9 (G4-L in phase 5), intervals, validation with power and the decision records, G8 and propagation (phase 2). Thin CLIs over `core/simcal/`, which runs the toy detector of Part B section 15.1. Phase 3 with g4sim: `simcal_design.py g4sim-support`, `intervals`, `digi-jobs` (sections 6.1, 6.6) and `pde-split` (the PDE split of section 6.7); the evaluator is `adapters/geant4/assets/g4sim_simcal_eval.py`. `simcal_kernel_check.py p0` adds and requires the section 5.4 spot checks (k_B extremes with the scintillation formula downstream, r outside 0.15..1, light-yield extremes); `simcal_closure.py decide` records G8 as `gap` for a truth MC with negative weights and no separate positive-weight sample (D6, A12). Efficiency-map phi (section 6.7, D28, D84): `simcal_design.py theta-noise`, `map-g6-size`, `map-plan`, `map-primaries`, `map-job-route`, `map-schema`; `simcal_propagate.py map-basis`, `joint-pattern`, `map-cross`; `simcal_likelihood.py map-term`. Phase 5: `simcal_likelihood.py vmodel-infer` (section 5.4 inferred V_model: f, ell by the marginal likelihood over nu, a separate version, holdout only). Phase 4 (section 10.4): `simcal_propagate.py g4sim` exports a result as a g4sim `condition-snapshot/1` or `alignment-overlay/1` with its hash, grade and flags in `source_of_facts`; `simcal_use.py export` checks such a record (hash, use matrix); `simcal_deps.py packages` lists each forced joint fit. Phase 4: `simcal_contrib.py decompose` (section 10.5: per-effect terms with `effects_off`, every evaluated subset at G4's ESS threshold or no output, bootstrap covariances, object variance or resolution). Phase 5: `simcal_fit.py pool` (partial pooling, section 3.7: REML tau_pool and the joint fit over the contract's `pooling` segments). Phase 5: `simcal_reweight.py g4l` (G4-L, the held-out closure of a learned density ratio for one post-hoc correction node, section 6.2; SBI is refused).
- `cutflow_compare.py`: cutflow comparison and synchronization on `cutflow/1` (stepwise data/MC conditional efficiencies with a familywise correction, paired McNemar, framework sync by discordant events against a pre-registered tolerance, comparison with a published cutflow); [command reference](references/core-stats-commands.md#cutflow-comparison-and-synchronization-cutflow_comparepy).
- `efficiency.py`: efficiency and ratio intervals in one tool (Wilson and Jeffreys with the boundary modification, Clopper-Pearson, weighted events, turn-on fits, efficiency-corrected yields, Fieller and Poisson ratios), each operation with its applicability declaration.
- `cutflow_optimize.py`: figures of merit of candidate cuts of a `cutflow/1` cutflow (s/sqrt(b) routed outside its validity, Asimov significance, Punzi, expected limit), the choice with plateau and smoothing, held-out and K-fold evaluation, an approximate (under-correcting) bootstrap calibration of the optimization bias, and the advisory blinding check of the samples read; [command reference](references/core-stats-commands.md#cut-optimization-cutflow_optimizepy).
- `uncertainty_breakdown.py`: impacts by refit, ranking and pull-plot data, and grouped breakdowns (freeze-one and sequential in both orders, statistical and systematic components, closure reported, never adjusted) on model-spec models; [post-fit nuisance diagnostics](references/nuisance-modeling.md#post-fit-nuisance-diagnostics).
- `combine_likelihoods.py`: likelihood-level combination of correlated, non-Gaussian measurements of one parameter (shared nuisances profiled once, a declared correlation model, the curve-sum refusal) and the scan of the result against a correlation coefficient; [likelihood-level combination](references/combinations.md#likelihood-level-combination).
- `unfolding_coverage_gate.py`: the coverage gate of a regularized unfolding over a declared family of truths (per-bin and joint tests against nominal - delta, the toy count, undersmoothing and bias-corrected intervals, the strength chosen by coverage); [unfolding](references/unfolding.md#coverage-gate-over-a-family-of-truths).
- `cutflow_factorization.py`: correlations between cuts from a cutflow/1 event table: N-1 efficiencies, factorization of pairs of cuts (correction factor with its uncertainty, odds ratio, exact test with a multiple-testing correction), bootstrap, and the covariance of overlapping-region yields; each operation with its applicability declaration.
- `cutflow_stats.py`: conditional and cumulative efficiencies of a `cutflow/1` cutflow with their intervals and full covariance (delta method, conditional toys at small counts, Poisson bootstrap of the event table); [cutflow statistics](references/cutflow-statistics.md).
- `data_driven_background.py`: data-driven backgrounds as likelihoods: the joint ABCD fit with signal contamination and the non-independence factor kappa (and its estimate), sideband and transfer-factor propagation, ON/OFF, the matrix method and fake factors (traditional and likelihood forms) ([command reference](references/core-stats-commands.md#data-driven-backgrounds-data_driven_backgroundpy)).
- `multi_era_fit.py`: multi-era joint fit of one spectrum or normalization over eras from the `mix_period_responses.py stack` output (per-era acceptance and collection time applied once), with era normalization nuisances from the spec's `era_correlation` (correlated, uncorrelated, partial; free nuisances warned, all free refused), split consistency run first and written to the ledger (never a merge), and profile-likelihood intervals ([command reference](references/core-stats-commands.md#multi-era-joint-fit-multi_era_fitpy)).
- `oscillation_stats.py`: neutrino-oscillation statistics on hep-theory's probabilities: Feldman-Cousins intervals with a periodic delta_CP (arcs on the circle) and the theta23 octant, the mass-ordering test with its Gaussian limit and toys, raster against global scans, and the equivalence of the pull and covariance forms ([command reference](references/core-stats-commands.md#neutrino-oscillation-statistics-oscillation_statspy)).
- `combine_pvalues.py`: combination of p-values into one test of the global null (Fisher, Brown under Gaussian dependence, weighted Stouffer, Tippett, Bonferroni, the Landau-corrected harmonic mean p-value, toy calibration), with the declared dependence and sidedness; [combining p-values](references/multiple-testing.md#combining-p-values).
- `state_space.py`: linear Gaussian state-space models of a binned series with known errors (level, local linear trend, AR(1) or OU, irregular): ML hyperparameters with zero variances found on their bound, Kalman filter and smoother with intervals, Ljung-Box whiteness of the innovations, and a toy-calibrated test of a zero state-noise variance ([state-space models](references/state-space-models.md)).
- `rare_event_limits.py`: low-background and rare-event searches: Yellin's maximum gap and optimum interval (registered C_max calibration; no background subtraction, upper limits only), the Rolke interval with an uncertain background and efficiency, the counting discovery limit and the neutrino fog ([command reference](references/core-stats-commands.md#low-background-and-rare-event-searches-rare_event_limitspy))
- `amplitude_and_angular.py`: flavour and angular analyses: amplitude fits with the Monte Carlo normalization integral and its error in the total uncertainty, angular moments with folding, flavour-tagging dilution and tagging power, and tagged decay-time fits with resolution, acceptance and the mistag calibration propagated; [flavour and angular analysis](references/flavour-and-angular-analysis.md).
- `matrix_element_likelihood.py`: the matrix element method: per-event likelihood from squared matrix elements and a transfer function, the acceptance normalization, the transfer-function uncertainty as nuisances, per-event integration precision with an independent-seed repetition, and closure on toys at known parameters; [matrix element method](references/matrix-element-method.md).
- `result_artifact.py`: writes a `statistical-result` from a tool's output; `--paradigm bayesian` from `bayes_diagnostics.py diagnose` output with priors and sampler.
- `hep_statistics/` (a package, not a script): the Python API, one entry point per Step 0 default tool with output identical to the CLI, and one front end to the format readers (adds the TGraphAsymmErrors and TMatrixDSym readers); [Python API](references/python-api.md).

Outside this folder: `core/stats/` (executable checks), `adapters/pyhf-combine/assets/` (pyhf and Combine starting points), `adapters/unbinned-fit/assets/` (unbinned fits), `adapters/unfolding/assets/unfold.py` (iterative unfolding through pyunfold or RooUnfold, validated by closure, stress tests and toy coverage).

## Input and output specifications

Inputs:

- Request: the inference wanted, with its paradigm, construction and confidence level where known.
- Profiles and context: only through the context-resolution steps in `SKILL.md`; no experiment facts are embedded.
- Files read: handed-over artifacts (measurement spec, response, prediction, dataset records), each first checked with `contracts/validate.py <file>`; a response also with `response_adapter.py --validate`. Inputs from different producers pass `contracts/comparison/gate.py` (exit 1 lists each mismatch) before any mixed inference.

Outputs:

- `statistical-result` artifacts (written with `scripts/result_artifact.py`), the inference part of `comparison-spec`, and diagnostics, as JSON in the project's `artifacts_dir`, never inside the plugin.
- Status labels (`synthetic`, `asimov`, `observed`, `failed`, `not-run`, `projection`) stay on everything derived from them.

Script CLI contract:

```text
python3 <plugin root>/skills/hep-statistics/scripts/<script>.py --help
python3 <plugin root>/core/stats/<module>.py <subcommand> --help
```

- Every script prints `--help`; outputs are JSON.
- Exit codes: 0 ok; 1 a negative verdict (a refused fit or input, a fit that did not converge: `failed`); 2 an input the tool cannot use (JSON message on stdout), also a missing NumPy or SciPy; 3 `incomplete` (for example a missing data covariance or uncertainty correlation in `covariance_fit.py` or `propagation_fit.py`, only toy fits failed in `likelihood_limits.py`, an undeclared weight treatment in `roofit_fit_check.py`). Per-module codes: [core/stats guide](references/core-stats-guide.md).
- Every toy-based subcommand requires `--seed` and echoes it with the toy count and configuration.

## Setup requirements

- Python 3.13 or newer.
- Standard library first: unmarked scripts use the standard library only.
- NumPy (and SciPy for some scripts) for the marked scripts, which refuse to run without them with exit 2 and a JSON message.
- PyROOT (a Python that can `import ROOT`) for `roofit_fit_check.py`.
- pyhf, ArviZ and Combine for the corresponding backends and adapters; pyunfold or RooUnfold for `adapters/unfolding/assets/unfold.py`.
- No environment variables.

## Operational constraints

- Never invents a correlation, a prior or a physics assumption.
- Never turns a theory envelope into a Gaussian without the hep-theory prescription.
- Never reports a fit that did not converge as a result; failed or not-run fits propagate as `failed` / `not-run`.
- Declares the paradigm; frequentist and Bayesian results are never labelled as each other.
- Approximations (Gaussian, Wilks, asymptotic, exact Poisson, toys) are named and validated.
- Missing covariance stays missing; never assumes a diagonal matrix silently.
- Never combines overlapping datasets or shared auxiliary measurements by multiplying likelihoods as if independent.
- Injection tests and closure on Asimov and toy data precede any claim about observed data from a new model.
- Runs the matching check when a shell is available; a value worked by hand is labelled as such.
- A successful script run is a software check, not scientific validity.
- The authoritative statement of these rules is [SKILL.md](SKILL.md).

## Validation

- `tests/skills/hep_statistics/`: thirty-six test modules, including `test_grid_fit.py` for the `tabulated-grid` model and `test_time_series_covariance.py`.
- `core/stats` tests under `tests/core/`.
- Statistics benchmarks under `examples/stats-benchmarks/`, the `unfolding-coverage` example, the `bc-propagation-fit` example (`tests/examples/test_bc_propagation_fit.py`).
- GitHub `stats-backends` and `statistics-validation` jobs (pyhf, ArviZ, Combine), recorded in `VALIDATION.md`.
- What is and is not validated: `docs/capability-matrix.md`; the evidence: `VALIDATION.md`.

## Example requests

Request kinds from the Step 0 table in [SKILL.md](SKILL.md):

- A counting limit with known or uncertain background.
- A discovery significance, or ON/OFF significance.
- The look-elsewhere effect of a scan.
- Whether split samples (eras, halves) agree.
- An uncertainty or reach at k times the exposure.
- A combination of measurements, including asymmetric errors.
- An MCMC posterior with convergence diagnostics.
- A fit to published points with their covariance.
- Writing the result (also unfolded) as a `statistical-result`.
