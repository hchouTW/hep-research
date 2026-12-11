# Skill scripts of hep-statistics

The scripts in `sc/` = `<plugin root>/skills/hep-statistics/scripts/`, each with its NumPy and SciPy markers; moved out of the [core/stats guide](core-stats-guide.md) (its Skill scripts section points here) so that the quick load stays within budget. A new script gets its line here, before the last bullet.

## Skill scripts

Helpers in `sc/` call the `core/stats` modules of the [core/stats guide](core-stats-guide.md), never replace them.

Marked scripts exit 2 with a JSON message without NumPy (and SciPy); all print `--help` without them.

- `li_ma_significance.py`: ON/OFF significance, with toy or exact conditional p-values at low counts.
- `look_elsewhere.py` (needs NumPy): global significance of a 1-D scan (brute-force toys or upcrossings).
- `global_significance.py` (needs NumPy): toy-calibrated global significance for a recorded scan.
- `sensitivity_and_gof.py` (needs NumPy): Asimov discovery sensitivity (standard library); toy-calibrated goodness of fit.
- `bayes_diagnostics.py` (needs NumPy): R-hat, ESS and MCSE of supplied chains, prior reweighting; `posterior`, `evidence`, `bayes-factor` (core sampler, nested and bridge sampling) and `import` of saved emcee, PyMC/ArviZ, dynesty and UltraNest outputs; `bayes_calibration.py` (needs NumPy and SciPy): quantile and SBC calibration checks.
- `combine_measurements.py` (needs NumPy): GLS combination of inputs the combination plan accepts (`assets/combine.example.json`); `combine_asymmetric.py`: Barlow's asymmetric errors; `split_consistency.py`: split-sample agreement, shared blocks subtracted (said when undeclared); `build_covariance.py`: a `[Proposal]` covariance from declared correlation models and a length scan. Both: NumPy (and SciPy) at run time.
- `covariance_fit.py` (needs NumPy and SciPy): fits to published points with covariance (Peelle diagnostics; built-in, plug-in, `tabulated-grid` models; per-dataset scale nuisance), `break-scan` (toy-calibrated break); `ratio_estimation.py` (needs NumPy): likelihood ratio by classification; with NumPy and SciPy: `degeneracy.py`, `propagation_fit.py`, `modulation_series_fit.py`, `discrete_profile.py`, `eft_scan.py`, `pcl_efficiency_ratio.py`, `sweighted_fit.py`: Fisher screen and profile scans, provider fits, modulation series (`c90-fit`), discrete profiling, EFT scans, power-constrained limits and exact ratio and efficiency intervals, sWeighted fits.
- `result_artifact.py`: a `statistical-result` artifact from a tool's output, with its status label; `extract_names.py`: N10 naming inventory.
- `pdf_reweighting.py`: Bayesian reweighting of a PDF replica set (NNPDF and Giele-Keller weights, N_eff); `hessian_profiling.py`: linear Hessian profiling with new data; [PDF fits](pdf-fit-statistics.md). NumPy at run time.
- `roofit_fit_check.py` (needs PyROOT): fit status (status 0, covQual 3, EDM below `--edm-max`), `weighted`, `toys` (pulls), `crosscheck` (against core/stats); [RooFit and RooStats](roofit-and-roostats-methods.md).
- `project_uncertainty.py`: uncertainty budget, Asimov significance and reach at k times the exposure (M5 scaling classes); outputs labeled `projection` fail the publication gate.
- `tail_extrapolation.py`: a control-region tail fitted by several model families, extrapolated into the signal region, validated on a cut of the control region; envelope kept apart; NumPy and SciPy at run time.
- `periodicity_scan.py`: generalized Lomb-Scargle, surrogate global p (white, AR(1), OU); `time_structure.py`: change points (toy-calibrated false alarms), lags with surrogates. NumPy at run time.
- `simcal_chain.py`, `simcal_contract.py`, `simcal_data.py`, `simcal_deps.py`, `simcal_emulator.py`, `simcal_kernel_check.py`, `simcal_reweight.py`, `simcal_use.py`, `simcal_contrib.py`; with NumPy: `simcal_closure.py`, `simcal_design.py`, `simcal_fit.py`, `simcal_identify.py`, `simcal_interval.py`, `simcal_likelihood.py`, `simcal_propagate.py`, `simcal_shift.py`, `simcal_validate.py`: [simcal](simcal.md) (simulator parameter calibration); the detector types are hep-detector's ([simcal detector types](../../hep-detector/references/simulation-calibration/index.md)).
- `multiple_testing.py`: FWER and FDR.
- `efficiency.py` (needs NumPy and SciPy).
- `expected_bands.py`: expected-limit bands (Asimov, toys, their comparison and the n = 0 collapse), expected-significance bands, power curves and the sensitivity definitions ([expected sensitivity](inference-recipes.md#expected-sensitivity)).
- `model_comparison.py`: `lrt` (Wilks, boundary half mixture or Fisher chi-bar-square; routes to toys), `lrt-toys` (also scans of a parameter not identified under the null), `non-nested` (toys under each model), `information-criteria`, `cross-validation`, `bayes-factor` (through `bayes_diagnostics.py`) on model-spec models; NumPy and SciPy, imported when used (without them: exit 3, incomplete); [model comparison](inference-recipes.md#model-comparison).
- `partial_pooling.py`: hierarchical (normal-normal) models and partial pooling of group estimates or per-group model-spec fits: `reml` (REML tau with the KKT boundary, modified Hartung-Knapp interval of mu, Q-profile interval of tau, shrinkage) and `bayes` (full Bayesian, R8 priors and sampler); NumPy and SciPy, imported when used (without them: exit 3, incomplete); [partial pooling](inference-recipes.md#hierarchical-models-and-partial-pooling).
- `robust_fit.py`: `fit` (Student-t or Huber loss, intervals calibrated with toys from a declared contamination model; the chi2 loss as baseline), `eiv` (errors in x and y, true x profiled per point), `outliers` (standardized and leave-one-out residuals, Bonferroni); NumPy and SciPy, imported when used (without them: exit 3, incomplete); [robust fits](likelihood-fitting.md#robust-likelihoods-and-errors-in-variables).
- `two_sample.py`: unbinned k-sample tests (energy, MMD, kNN, AD, KS; permutation or centered bootstrap) and 1D goodness of fit; `split_consistency.py --mode unbinned` uses it; [two-sample tests](two-sample.md).
- `uncertainty_breakdown.py`: impacts by refit (pre- and post-fit, linear values labeled beside), ranking, pull-plot data and grouped breakdowns (freeze-one and sequential in both orders, declared statistical component, closure reported) on model-spec models ([post-fit nuisance diagnostics](nuisance-modeling.md#post-fit-nuisance-diagnostics)).
- `combine_likelihoods.py`: likelihood-level `combine` with shared nuisances profiled once and `rho-scan`; NumPy and SciPy, imported when used (without them: exit 3, incomplete); [likelihood-level combination](combinations.md#likelihood-level-combination).
- `unfolding_coverage_gate.py`: `plan` (toy count), `gate` (per-bin and joint coverage of a regularized unfolding over a declared family of truths, every test >= nominal - delta), `choose` (strength chosen by coverage, verified on independent toys); [unfolding](unfolding.md#coverage-gate-over-a-family-of-truths).
- Inference scripts elsewhere (hep-measurement, pyhf/Combine, unbinned fit): [command
  reference](core-stats-commands.md#inference-scripts-outside-hep-statistics).
