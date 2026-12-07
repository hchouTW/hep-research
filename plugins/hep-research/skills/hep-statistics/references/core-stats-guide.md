# Guide to the `core/stats` diagnostics

The owner's decision guide to the seven scripts in `<plugin root>/core/stats/`: conventions, tool choice, skill scripts. Where an experiment profile's copy of these rules differs, this guide applies.

The scripts are **diagnostics, not frameworks**: small counting, template and unfolding problems with stated simplifications. A many-nuisance shape model, a workspace combination or a production sampler goes through the pyhf/Combine adapter ([statistical tools](statistical-tools.md)).

**Reference index**: the [command reference](core-stats-commands.md) (subcommands, caps, helpers, validation tools, publication-gate rules, what is not implemented); other pages: the SKILL.md Resources table.

## Common conventions

- **Dependencies.** Standard library only (the covariance and response validators use NumPy eigenvalues when installed, recording the solver in `eigen_solver`); output is JSON labeled `[General method]`. Nothing in it is any experiment's performance.
- **Run, do not hand-compute.** When a shell is available, run the matching subcommand for an exact limit or interval and quote its JSON output; a value worked by hand (no shell, or a quick check) is labeled so, never presented as the script's result.
- **Seeds.** Every toy-based subcommand requires `--seed` and echoes it with toy count and configuration. Record the seed, toy count, confidence level and script version next to any toy-based number.
- **Exit codes** (per module, from each module's docstring):

| Script | 0 | 1 | 2 |
|---|---|---|---|
| `poisson_diagnostics.py` | ok | `failed`: a limit or interval end not bracketed below the mean limit (1e5) | rejected input |
| `likelihood_limits.py` | ok | `failed`: a fit on the observed or Asimov data did not converge (`fit_diagnostics` gives the reasons; the numbers are not results); exit 3 `incomplete`: only toy fits failed | rejected input |
| `statistical_toys.py`, `unfolding_diagnostics.py` | ok | — | rejected input |
| `template_fit.py` | ok | fit `failed` (infeasible model or no convergence) | rejected input |
| `resample.py` | ok | refused/failed | bad input |
| `validate_covariance.py` | pass (or warnings without `--strict`) | errors (or warnings with `--strict`) | unreadable or not JSON |
| `validate_response.py` | pass (or warnings without `--strict`) | errors | unreadable or not JSON |

- **Caps.** Each module refuses inputs beyond its own range (exit 2), and the ranges differ by subcommand; there is no single limit. A limit that cannot be bracketed below the Poisson mean cap is reported `failed`, never clipped. This table is checked against the code by `test_core_stats_guide.py` (`CapsTable`):
  [Caps table](core-stats-commands.md#caps). Caps marked (o) lift with `--allow-outside-validated-range` (`_caps.py`): the output lists each cap exceeded and is labeled `outside-validated-range`, which the publication gate refuses without a validation record.
- **Fit verdicts** (`fit_diagnostics.py`, helper, no CLI). `shape-limit`, `shape-gof` and `contour` fits are `converged` only with a finite NLL, a positive-definite Hessian and EDM <= 1e-5, else `failed` with reasons ([details](core-stats-commands.md#conventions-in-detail)); `failed` (exit 1) when a fit on the data failed, `incomplete` (exit 3) when only toy fits failed; failed toys are counted, never dropped.
- **Toy tails** (`tail_estimation.py`, helper, no CLI). A toy p-value is k exceedances of N toys, with its Clopper-Pearson interval, and at k = 0 a one-sided 95% upper bound `1 - 0.05^(1/N)`, never p = 0 ([details](core-stats-commands.md#conventions-in-detail)).
- **Other helpers, no CLI** (`toy_ensemble.py`, `broken_power_law.py`, `change_point.py`, `distributions.py`, `batch_means.py`, `decisions.py`; `_linalg.py`: one strict Cholesky, nothing repaired silently): [conventions in detail](core-stats-commands.md#conventions-in-detail).
- A `failed` fit never feeds an inference or a `statistical-result` except one whose `fit_status` is `failed`.

## Choosing a tool

| Question | First tool | Then, or instead |
|---|---|---|
| Limit or interval for a count with a **known** background | `poisson_diagnostics.py upper-limit`, `fc-interval`, `cls-limit` | `interval` for a mean with no background; `coverage` to check a construction |
| Same with an **uncertain** background | `likelihood_limits.py profile-limit`, `profile-cls`, `profile-fc` | compare with the marginalized `--sigma-b` result; `neyman-limit` when coverage over the nuisance matters |
| Discovery significance of a count | `likelihood_limits.py profile-significance` (uncertain b), `statistical_toys.py boundary` (known b), `shape-significance` (several bins, nuisances) | ON/OFF counting: `li_ma_significance.py` |
| N hypotheses, no scan data | Bonferroni or Šidák bound (conservative), worked by hand and labeled | with scan data: `look_elsewhere.py` |
| Several bins sharing one signal strength | `likelihood_limits.py multibin-limit` | `shape-limit` when shapes and several nuisances matter; the pyhf adapter beyond that |
| Finite Monte Carlo statistics in templates | `statistical_toys.py template-stat`, then `template-bb` | `template_fit.py bb-fit`/`bb-toys` for several templates, `wbb-fit`/`wbb-toys` for weighted MC and nuisances |
| Unfolding: D'Agostini iterations | `statistical_toys.py unfold-scan`, then `unfolding_diagnostics.py closure --method dagostini` | then `dagostini-unfold` (the data, with covariance) |
| Unfolding: Tikhonov or truncated SVD | `unfolding_diagnostics.py regularized-scan` (`tikhonov`, `tsvd`; it refuses `dagostini`), `closure` | `choose-regularization`, `response-stat`, `response-covariance`, `fold-compare`, `nonparam-fold` |
| Ratio or fraction with correlated systematics | `statistical_toys.py ratio-measured` (measured covariance) | `ratio-cov` (declared structures), `ratio-cov-analytic` (the same at counts >= 1e4, full covariance), `ratio-toys` (counts with systematic nuisances) |
| Is this covariance or response matrix well formed? | `validate_covariance.py`, `validate_response.py` | — |

## Skill scripts

Helpers in `sc/` call the modules above, never replace them.

Marked scripts exit 2 with a JSON message without NumPy (and SciPy); all print `--help` without them.

- `li_ma_significance.py`: ON/OFF significance, with toy or exact conditional p-values at low counts.
- `look_elsewhere.py` (needs NumPy): global significance of a 1-D scan (brute-force toys or upcrossings).
- `global_significance.py` (needs NumPy): toy-calibrated global significance for a recorded scan.
- `sensitivity_and_gof.py` (needs NumPy): Asimov discovery sensitivity (standard library); toy-calibrated goodness of fit.
- `bayes_diagnostics.py` (needs NumPy): R-hat, ESS and MCSE of supplied chains, prior reweighting; `bayes_calibration.py` (needs NumPy and SciPy): quantile and SBC calibration checks.
- `combine_measurements.py` (needs NumPy): GLS combination of inputs the combination plan accepts (`assets/combine.example.json`); `combine_asymmetric.py`: Barlow's asymmetric errors; `split_consistency.py`: split-sample agreement, shared blocks subtracted (said when undeclared); `build_covariance.py`: a `[Proposal]` covariance from declared correlation models and a length scan. Both: NumPy (and SciPy) at run time.
- `covariance_fit.py` (needs NumPy and SciPy): fits to published points with covariance (Peelle diagnostics; built-in, plug-in, `tabulated-grid` models; per-dataset scale nuisance), `break-scan` (toy-calibrated break); `ratio_estimation.py` (needs NumPy): likelihood ratio by classification; with NumPy and SciPy: `degeneracy.py`, `propagation_fit.py`, `modulation_series_fit.py`, `discrete_profile.py`, `eft_scan.py`, `pcl_efficiency_ratio.py`, `sweighted_fit.py`: Fisher screen and profile scans, provider fits, modulation series (`c90-fit`), discrete profiling, EFT scans, power-constrained limits and exact ratio and efficiency intervals, sWeighted fits.
- `result_artifact.py`: a `statistical-result` artifact from a tool's output, with its status label; `extract_names.py`: N10 naming inventory.
- `pdf_reweighting.py`: Bayesian reweighting of a PDF replica set (NNPDF and Giele-Keller weights, N_eff); `hessian_profiling.py`: linear Hessian profiling with new data; [PDF fits](pdf-fit-statistics.md). NumPy at run time.
- `roofit_fit_check.py` (needs PyROOT): fit status (status 0, covQual 3, EDM below `--edm-max`), `weighted`, `toys` (pulls), `crosscheck` (against core/stats); [RooFit and RooStats](roofit-and-roostats-methods.md).
- `project_uncertainty.py`: uncertainty budget, Asimov significance and reach at k times the exposure (M5 scaling classes); outputs labeled `projection` fail the publication gate.
- `tail_extrapolation.py`: a control-region tail fitted by several model families, extrapolated into the signal region, validated on a cut of the control region; envelope kept apart; NumPy and SciPy at run time.
- `periodicity_scan.py`: generalized Lomb-Scargle, surrogate global p (white, AR(1), OU); `time_structure.py`: change points (toy-calibrated false alarms), lags with surrogates. NumPy at run time.
- `simcal_chain.py`, `simcal_contract.py`, `simcal_data.py`, `simcal_deps.py`, `simcal_emulator.py`, `simcal_kernel_check.py`, `simcal_reweight.py`, `simcal_use.py`, `simcal_contrib.py`; with NumPy: `simcal_closure.py`, `simcal_design.py`, `simcal_fit.py`, `simcal_identify.py`, `simcal_interval.py`, `simcal_likelihood.py`, `simcal_propagate.py`, `simcal_shift.py`, `simcal_validate.py`: [simcal](simcal.md) (simulator parameter calibration); the detector types are hep-detector's ([simcal detector types](../../hep-detector/references/simulation-calibration/index.md)).
- Inference scripts elsewhere (hep-measurement, pyhf/Combine, unbinned fit): [command
  reference](core-stats-commands.md#inference-scripts-outside-hep-statistics).

## Failure modes

The failure modes of quoting these results: [command reference](core-stats-commands.md#failure-modes); what is not implemented: [not implemented](core-stats-commands.md#not-implemented).
