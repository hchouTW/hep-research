---
name: hep-statistics
description: "Use when the deliverable is statistical inference or its diagnostics in physics: likelihoods, binned and unbinned fits, template fits, trigger turn-on fits, fits of model parameters to published data points with their covariance, intervals and limits (Feldman-Cousins, CLs, profile likelihood), Bayesian posteriors (priors, samplers, convergence), significance and look-elsewhere effects, low or zero counts, nuisance parameters, covariance assembly and validation, unfolding with regularization and coverage, fits that use a folded prediction, toys and Asimov datasets, goodness of fit, model comparison, combinations across datasets or experiments, PDF reweighting/profiling and PDF fits, simulator parameter calibration, RooFit/RooStats, pyhf. Load it first even for a quick limit or fit, and for inference outside v1 (global propagation fits), saying what it cannot cover. Not for: producing missing physics inputs or selections (hep-measurement, hep-detector), predictions (hep-theory); code (hep-computing)."
---

# hep-statistics: inference

**Owns:** likelihoods, frequentist and Bayesian inference, intervals and limits, covariance assembly, model comparison, unfolding algorithms and regularization, fits that use a response, toys, coverage, combinations, simulator parameter calibration; stewardship of `core/stats`.
**Typical artifacts:** `statistical-result`, `comparison-spec`, diagnostics.
**Never:** invent a correlation, a prior or a physics assumption; turn a theory envelope into a Gaussian without the hep-theory prescription; report a fit that did not converge as a result.

## Invariants

- Declare the paradigm: frequentist results state the test statistic, construction and coverage checks; Bayesian results state priors, sampler and convergence diagnostics; neither is labeled as the other.
- Approximations are named and validated: Gaussian, Wilks, asymptotic, exact Poisson, toys. Low or zero counts, parameters on a boundary, and non-Gaussian tails get exact or toy-based treatment.
- Missing covariance stays missing; never assume a diagonal matrix silently. Correlations across bins, species, periods or experiments need evidence or a scoped, stated assumption.
- Overlapping datasets or shared auxiliary measurements are never combined by multiplying likelihoods as if independent.
- Before any mixed inference, the comparison gate must report the inputs comparable (units, binning, level, normalization, conventions) or list the declared transformations.
- Injection tests and closure on Asimov and toy data precede any claim about observed data from a new model; a validated core tool's own tests count as closure only for the model they test. Asimov, synthetic and observed results keep their labels.
- Failed or not-run fits propagate as `failed` / `not-run`; downstream artifacts keep it.

## Step 0: quick question, and task to tool

A handed-over artifact, even for one number: first `contracts/validate.py <file>`; stop on a contract error. One number: when a shell is available, run its row's tool, state the construction and approximation, and label a value worked by hand as such. Read down: the question type (bold), then the construction (exact, toys, asymptotic, Bayesian), then the tool. `cs/` = `<plugin root>/core/stats/`, `sc/` = `<plugin root>/skills/hep-statistics/scripts/`; read `--help` first; caps and more rows in the guide.

| Request | Default | Fallback |
|---|---|---|
| **Estimate, interval**: count, known b (exact) | `cs/poisson_diagnostics.py fc-interval`; one-sided by plan: `cls-limit` | classical: `upper-limit` |
| Count, uncertain b (toys) | `cs/likelihood_limits.py profile-cls --expected-toys N` | `profile-limit`; Berger-Boos `neyman-limit` |
| Bins with nuisances (asymptotic or toys); two POIs | `cs/likelihood_limits.py shape-limit`; `contour` | beyond the caps: pyhf adapter |
| Unbinned fit | `<plugin root>/adapters/unbinned-fit/` | sWeights: [likelihood fitting](references/likelihood-fitting.md) |
| Fit to published points, covariance | `sc/covariance_fit.py fit` (plug-in: `--allow-plugin`, e.g. a theory profile's positron model) | break position: `break-scan` |
| PDF set and new data | replicas: `sc/pdf_reweighting.py` | Hessian: `sc/hessian_profiling.py` |
| Flux ratio across a charge-sign reversal | `sc/modulation_series_fit.py c90-fit` | other series: [time series](references/time-series-inference.md) |
| Ratio with covariance | `cs/statistical_toys.py ratio-cov` (counts <= 1e5) | counts >= 1e4: `ratio-cov-analytic` |
| Background tail from a control region | `sc/tail_extrapolation.py --input` (validated; envelope kept apart) | then `cls-limit`, `profile-cls` |
| MCMC posterior (Bayesian) | `sc/bayes_diagnostics.py posterior` (evidence, bayes-factor), or a user's sampler then `diagnose`, then `result_artifact.py --paradigm bayesian` | SBC: `sc/bayes_calibration.py sbc` |
| Simulator parameters (simcal) | [simcal](references/simcal.md): `sc/simcal_chain.py check`, `p4` | detector types and their parameters: load hep-detector |
| **Test, significance**: discovery | `cs/likelihood_limits.py profile-significance`; bins: `shape-significance`; ON/OFF: `sc/li_ma_significance.py` | a scan: next row |
| Scan look-elsewhere | `sc/look_elsewhere.py brute`, `gross-vitells`; 2D: `sc/look_elsewhere_2d.py euler` | `sc/global_significance.py run` |
| **Consistency, GoF**: counts vs fitted templates (toys) | `sc/sensitivity_and_gof.py gof` | with nuisances: `cs/likelihood_limits.py shape-gof` |
| Do split samples agree (eras, halves) | `sc/split_consistency.py --input` (shared blocks subtracted) | toy p-values: `--toys N --seed S` |
| **Model comparison** | `sc/model_comparison.py lrt` (Wilks, boundary mixture or chi-bar-square; routes to toys) ([recipes](references/inference-recipes.md#model-comparison)) | non-nested: `non-nested` (toys per model); AIC/BIC, cross-validation; break: `sc/covariance_fit.py break-scan` |
| **Combination** | `sc/combine_measurements.py` | asymmetric errors: `sc/combine_asymmetric.py` |
| **Inverse problem**: D'Agostini iterations | `cs/statistical_toys.py unfold-scan`, then `cs/unfolding_diagnostics.py closure` | unfold data with covariance: `dagostini-unfold` |
| **Prediction, design**: reach at k times the exposure | `sc/project_uncertainty.py budget.json --k 2,4` (label `projection`) | Asimov Z: `sc/sensitivity_and_gof.py asimov-z` |
| **Selection, cutflow**: efficiency, k of n pass; data/MC, sync or published cutflow comparison | `sc/efficiency.py interval`; `cutflow_compare.py` | experimental: `sc/pcl_efficiency_ratio.py efficiency`; tag-and-probe: hep-detector |
| Cutflow design, yields, step efficiencies | no tool here yet: hep-measurement (`weights-normalization.md` Cutflows, `make_yield_table.py`) | counts from files: hep-computing |
| **Any type**: write the result (also unfolded) | `sc/result_artifact.py` | then `contracts/validate.py --gate publication` |

## Resources

| Request | Read or run |
|---|---|
| Which core/stats tool, conventions, caps, exit codes | [core/stats guide](references/core-stats-guide.md); per module: [command reference](references/core-stats-commands.md) |
| Hypotheses, p-values, intervals, what a result means | [inference recipes](references/inference-recipes.md), [inference reasoning](references/statistical-inference-for-physics.md) |
| Likelihood construction, template and weighted fits; trigger turn-on | [likelihood fitting](references/likelihood-fitting.md); `covariance_fit.py`, `sweighted_fit.py`, `efficiency.py turn-on` |
| Systematics in the likelihood: constraints, interpolation | [nuisance modeling](references/nuisance-modeling.md) |
| pyhf, HistFactory, Combine | [statistical tools](references/statistical-tools.md); `<plugin root>/adapters/pyhf-combine/` |
| Unfolding, regularization, coverage | [unfolding](references/unfolding.md); `<plugin root>/adapters/unfolding/` |
| Combining measurements or experiments | [combinations](references/combinations.md); `combine_measurements.py`, `combine_asymmetric.py` |
| PDF/nPDF/FF fits: chi2 forms, t0, reweighting, profiling | [PDF fits](references/pdf-fit-statistics.md); `pdf_reweighting.py`, `hessian_profiling.py` |
| Covariance from declared correlation models (length, AR(1), time), with a scan | `build_covariance.py` (labeled [Proposal]) |
| ON/OFF counting, trials, exposure | [astroparticle statistics](references/astroparticle-statistics.md); `li_ma_significance.py`, `look_elsewhere.py` |
| Time series: periodicity, change points, lags | [time-series inference](references/time-series-inference.md); `periodicity_scan.py`, `time_structure.py` |
| ML-assisted inference, SBC | [ML-assisted inference](references/ml-assisted-inference.md); `bayes_calibration.py` |
| MCMC convergence, prior reweighting | `bayes_diagnostics.py` |
| Simulator parameter calibration (simcal) | [simcal](references/simcal.md) |
| RooFit/RooStats: status, weights, pulls, calculators | [RooFit and RooStats](references/roofit-and-roostats-methods.md); `roofit_fit_check.py` |
| New model: workflow, handoffs | [workflow](references/inference-recipes.md#workflow-for-a-new-model) |
| Write the statistical-result artifact | `result_artifact.py` |
| Outside v1 (global propagation fits, EFT global fits) | say so; general discipline; full list: `<plugin root>/docs/routing-contract.md`, Scope of v1 |

Folder guide: [README.md](README.md).

<!-- BEGIN context-resolution: generated from contracts/stanzas/context-resolution.md by tools/build_stanzas.py; do not edit -->
## Context resolution

`<plugin root>` is the folder two levels above this `SKILL.md`.

1. Before any answer, even a quick one: use the profiles the user names, else those bound in `hep-research.project.json` at the project root; if present, run `python3 "<plugin root>/contracts/project.py" <project-dir> --preflight` and read the indexes it prints. Never infer an experiment or a model from vague wording; if a needed profile cannot be determined, ask which one.
2. Only when a profile is needed, read `<plugin root>/profiles/registry.json`, then that profile's `index.md`, then only the modules or dataset records the task needs. Never load an unrelated experiment or theory profile.
3. Local profiles live in the project (`local_profile_paths`), never in the plugin; `--preflight` checks them. A bound profile in neither place, or at a local path known to be a companion's, is used only via the installed `<plugin>:profile` skill that names it, after its preflight, from its folder; never scan for companions. If none is installed, the preflight fails, or a non-public profile lacks `agent_policy` approval for this host (none has it yet), say it is unavailable, do other work; never answer its topics from memory.
4. No profile needed: use general methods. Domain without a validated profile (for example lattice QCD, EFT global fits, global cosmic-ray propagation fits): say so, then apply this skill's general discipline.
5. Durable results and handoffs are files in the project's `artifacts_dir` (default ./hep-research-artifacts/), never the plugin, and pass `python3 "<plugin root>/contracts/validate.py" <artifacts_dir>`; no scratch. Keep every status label (`synthetic`, `asimov`, `observed`, `preliminary`, `failed`, `unvalidated`, `user-supplied`) on everything derived from it, except a Geant4 study record that passes the 3.1.0 upgrade rule.
6. Answer in the user's language; keep artifact fields, identifiers and file names in English. Name what you add or change for what it holds, in the project's terms, per `<plugin root>/skills/hep-computing/references/semantic-naming.md`; never rename an external (C4) name.
<!-- END context-resolution -->

