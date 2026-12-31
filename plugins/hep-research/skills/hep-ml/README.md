# hep-ml

Machine-learning models and studies for physics, delivered as a validated `ml-artifact` (labels, features, grouped splits, training domain, preprocessing, weights, model hash, calibration, downstream validation) with the training, calibration and domain checks behind it.

## Core capabilities

- Owns: classification and regression, generation (fast simulation training), surrogates, ML-assisted inference (training side), calibration of model outputs, domain shift, and PyTorch engineering; BDT and classical MVA guidance for analyses.
- Classifiers and regressors for events, particles, jets or detector signals: PyTorch networks, and cross-trained BDTs in analyses (XGBoost primary, scikit-learn fallback; classifier or regression, mass sculpting) with export.
- Event weights including negative ones, handled explicitly in losses and metrics; working points and mass decorrelation; systematic-aware training; weak supervision and anomaly detection.
- Grouped train/validation/test or k-fold splits (by run, period, seed or parameter point, or a composite key), stratified splits, and leakage checks.
- Domain shift between simulation and data: per-feature distances, a classifier two-sample test on held-out groups, per-period breakdown.
- Surrogates: Gaussian-process emulator of a vector-valued simulator output, a declared training domain and out-of-domain flags at inference.
- Generative models and fast simulation, ML-assisted or simulation-based inference (training side), with reports on a generated sample and on posterior draws or ratio estimates.
- Around a training: checks of the input table, hyperparameter search with an unbiased confirmation, simulated inputs corrected to data, scoring of other samples by the fold rule, templates of systematic variations.
- Calibration of model outputs (temperature, Platt, weighted isotonic, vector scaling for more classes, reliability, ECE, log-odds bias) and uncertainty estimation.
- Particle and jet architectures (sets, hits, point clouds, graphs; Deep Sets/PFN, ParT-lite); space and astroparticle detectors.
- PyTorch engineering: training loops, data loading, mixed precision, distributed training, debugging NaNs and shapes, checkpoints, export; compute, memory and serving budgets.

## Triggering conditions

Use when:

- the deliverable is a machine-learning model or study for physics (classifier, regressor, generative model, surrogate, ML-assisted inference on the training side);
- the question concerns event weights, working points, decorrelation, grouped splits, leakage, calibration of model outputs, domain shift or uncertainty estimation;
- the question is PyTorch engineering (load it first even for a quick classifier, metric or training question).

Not for:

| Need | Hand to |
|---|---|
| Physics assumptions or validity domain of a surrogate; the physics a surrogate encodes | hep-theory |
| Inference using the model (coverage, systematics); any limit, fit or significance with the model | hep-statistics |
| Selection design, normalization, systematics plan around a score | hep-measurement |
| Scale factors, tag-and-probe, fast-simulation validation against full simulation | hep-detector |
| Pipeline, I/O, batch training jobs; non-ML code | hep-computing |
| Writing up results and figures | hep-authoring |

## Workspace directory architecture

```text
hep-ml/
├── SKILL.md          entry point loaded by the host
├── README.md         this folder guide
├── references/       physics-ML and PyTorch references, entries: ml-analysis.md, deep-learning-guide.md
├── scripts/          command-line helpers
└── assets/           code starting points, training pipeline, example records
```

| Path | Content |
|---|---|
| `SKILL.md` | entry point: invariants, workflow, context resolution, resources (task-to-reference table), pipeline, handoffs; its front matter carries the routing description and it stays under 12 KiB |
| `references/` | forty-six references: ML in analyses (weights, metrics, decorrelation, systematics, sim-to-data, weak supervision, hyperparameter search), multivariate analysis, particle and jet architectures, detector signals (`detector-signal-ml.md`: waveforms, clusters, particle identification), space and astroparticle detectors, fast-simulation validation, SBI training, learned density ratios for reweighting (cross-fitting, calibration), OmniFold training (`omnifold-training.md`), scientific ML, the PyTorch engineering guide, data strategy, evaluation, uncertainty and calibration, robustness and distribution shift, reproducibility, training, scaling, debugging, deployment |
| `scripts/` | twenty-nine helpers: grouped split builder, split integrity, cross-trained BDT (`train_bdt.py`, optional extra `bdt`; classifier or regression, mass sculpting) and its export (`export_bdt.py`), domain-shift report, ml-artifact writer, surrogate domain, Gaussian-process emulator (`train_emulator.py`), dataset contract, run comparison, NaN batches, checkpoints, PyTorch environment, compute and memory budgets, dataloader profiling, serving capacity, benchmarking, the naming extractor for models and features; ten for the steps around a training: input checks (`check_training_inputs.py`), hyperparameter search (`search_hyperparameters.py`), corrected inputs (`correct_inputs.py`), scoring of other samples (`apply_bdt.py`), score templates (`score_systematics.py`), generated samples (`generative_report.py`), simulation-based inference (`sbi_diagnostics.py`), quantized models (`compare_quantized_scores.py`), selections trained on data (`weak_supervision_tests.py`) and the training side of unbinned unfolding (`omnifold_train.py`) |
| `assets/` | code starting points: HEP metrics with signed weights (`hep_metrics.py`, NumPy) and losses (`hep_losses.py`: signed-weight BCE, DisCo, NaN-safe masking), output calibration (`calibration.py`: temperature, Platt, weighted isotonic, vector scaling, reliability, ECE, log-odds bias for rare signals; records the model it was made for, `model_hash`), set classifiers (`set_classifier.py`: Deep Sets/PFN, ParT-lite), the training pipeline (`train_classifier.py`: classifiers and regressions, MLP and set models, DisCo penalty, parameterized inputs, resume; grouped split manifest and its `split_manifest_sha256`, signed weights, run summary; its parts for a caller's own model or loss: `training_data.py`, `training_models.py`, `training_loop.py`), the parts of `train_bdt.py` (`bdt_inputs.py`, whose docstring says how they work together, `bdt_folds.py`, `bdt_weights.py`, `bdt_backends.py`, `bdt_evaluation.py`, `bdt_records.py`), one table reader for CSV, `.npz`, Parquet and ROOT (`table_reader.py`), the fold rules (`fold_rules.py`), what the tools hand on about labels and calibration maps (`hand_over.py`) and `inference.py` (out-of-domain flags; refuses a calibration made for another model and reports a changed split manifest), dataset template, `waveform_regressor.py` (regression of pulse parameters with a predicted uncertainty, on synthetic pulses, against the optimal filter and a template fit), models, other training loops (DDP skeleton, LoRA fine-tune, vision transfer, transformer classifier), metrics, config, example split and run records, and a pre-training freeze example (`pretraining-decision.example.json` with its exposure record and split manifest) |

References:

- Start with `references/ml-analysis.md` for physics work (its Task routes index covers other tasks) and `references/deep-learning-guide.md` for PyTorch engineering; `SKILL.md` has the task-to-reference table.
- Files marked "Generic ML engineering" at the top (serving, monitoring, fine-tuning, large-model scaling) are not physics-specific.

## Input and output specifications

Inputs:

- Request: a model or study to design, train, calibrate, evaluate, debug or record.
- Profiles and context: the profiles the user names, else those bound in `hep-research.project.json` (checked with `contracts/project.py --preflight`); space or ground-based astroparticle work uses the bound profile.
- Files and artifacts read: event or feature tables, split manifests, training run summaries, calibration and domain-shift results, checkpoints and exported models, training sets and query points for surrogates, dataset contracts.

Outputs:

- Artifacts written: `ml-artifact`, with `scripts/write_ml_artifact.py --out <artifacts_dir>/<name>.json`, then `python3 "<plugin root>/contracts/validate.py" <artifacts_dir>`.
- Work files: configs, run folders (`--out-dir`) and raw tool outputs go in a work folder such as `./ml-work/`, not `artifacts_dir`.
- Naming inventories: a working file under `<project>/naming/`, refused inside `artifacts_dir`.

Pipeline (read `--help` first):

```text
make_grouped_splits.py
  -> check_split_integrity.py
  -> assets/train_classifier.py --split-manifest   (refuses a leaky split; signed weights)
  -> assets/calibration.py                         (fit on validation, evaluate on test)
  -> assets/inference.py                           (flags out-of-domain inputs)
  -> write_ml_artifact.py                          (validated ml-artifact)
```

Script CLI contract: JSON output with a `status` key; `--status` label on most tools; exit codes 0-3 only, with each script's meaning in its `--help`:

```text
exit 0              ok, written or passed
exit 1              negative verdict (shift found, query outside the domain, artifact not written, does not fit)
exit 2              bad input
exit 3              missing optional package, numerical failure or incomplete
```

Script notes:

- `make_grouped_splits.py`: train/val/test or k-fold assignment by run, period, seed or parameter point, or a composite key such as run and luminosity block; random-groups or temporal; `--stratify-column` splits each class or period on its own and lists strata with too few groups; `--mode hash --salt` gives splits that do not move when groups are added; `--extend` adds groups to an old manifest.
- `check_split_integrity.py`: group leakage between splits; null groups and case or whitespace variants are reported; the coverage of each stratum when the manifest carries one; verifies the splits of a hash manifest against its record.
- `check_surrogate_domain.py`: whitened Mahalanobis, k-NN and subspace-residual distances with thresholds calibrated on held-out training points, split by group when given; categorical features; reports the false-positive rate with an interval; its `DomainModel` is the one domain method `train_classifier.py` stores and `inference.py` applies.
- `domain_shift_report.py`: weighted KS, Wasserstein-1 and binned chi2 per feature (p-values from resampled groups on grouped data), a classifier two-sample test on held-out groups with products of feature pairs, a per-period breakdown, the features and pairs that drive the shift, and for features with few distinct values which change could be found; `shift_detected` is null (exit 3) when it cannot decide; its `--domain-shift-out` file is the `domain_shift` input of the writer.
- `write_ml_artifact.py`: builds and validates an `ml-artifact` from a training run summary, calibration and domain-shift results, and the task's validation block such as a surrogate's `extrapolation_policy`.
- `train_bdt.py`: cross-trained BDT; negative weights rejected, |w|, dropped or resampled; folds by event or from a split manifest; working points with uncertainties, also per bin; domain models for a later scoring; time and memory suited to millions of events.
- `train_emulator.py`: Gaussian-process emulator of a vector-valued simulator output on a box of inputs: principal components, one Matern-5/2 GP each with a nugget floor that keeps every kernel matrix's condition number under `--max-condition` (default 1e10, so the model reproduces on other libm/BLAS builds), an error estimate per prediction, the `DomainModel` stored in the model file, a run summary for the writer with task surrogate.
- `check_pytorch_env.py`: exit 1 when torch cannot be imported, 2 when the smoke test fails, 3 when the build cannot use the GPU.
- Other helpers: `check_dataset_contract.py`, `compare_model_runs.py`, `find_nan_batches.py`, `inspect_checkpoint.py`, `estimate_compute_budget.py`, `estimate_training_memory.py`, `profile_dataloader.py`, `serving_capacity.py`, `benchmark_model.py`, `extract_names.py`.
- `check_training_inputs.py`: sentinel values, leakage, duplicated events, groups in several splits and permuted labels in a training table, before any training; changes nothing.
- `search_hyperparameters.py`: hyperparameter search (grid, random, halving) with grouped or nested folds, a record of every trial, batch chunks, and a confirmation of the winner against a reference on unused events.
- `correct_inputs.py`: chained quantile regression of simulated inputs to a control sample in data; closure on held-out rows and on a validation sample with three verdicts, replicas for the uncertainty, flags for extrapolation; the correction can be stored and applied later.
- `apply_bdt.py`: scores of data and other samples with a trained BDT, by the fold rule of the training run; data need a declared region.
- `score_systematics.py`: templates of systematic variations scored by one frozen model, with bin migration and the MC error of each shift (events matched by id, or declared independent); writes a pyhf workspace, a `syst_templates.py` input and a summary.
- `generative_report.py`: generated sample against full simulation in bins of the conditions, with one error rate for the whole report and the power for declared distortions; exit 1 when a difference is found, 3 when inconclusive.
- `sbi_diagnostics.py`: calibration of posterior draws or ratio estimates of any framework, with the power of the report; exit 1 when miscalibrated, 3 when inconclusive.
- `compare_quantized_scores.py`: a floating-point model against its quantized version, event by event, from two score files of any tool chain; judged against declared tolerances.
- `weak_supervision_tests.py`: null and injection tests of a selection trained on data-like samples: false bump, sculpting, smallest useful signal fraction; local significance only; about 90 runs for a pass, and the scores need the column `fold`.
- `omnifold_train.py`: per-event weights of an unbinned unfolding (OmniFold), all iterations, cross-fitted, with replicas and alternative priors; exit 3 when inconclusive. `ok` speaks of means and yield after the last iteration only, and a simulation smaller than the data needs replicas. Good results are often `inconclusive`: 59% in a blind search, where at most 35% was the condition.
- Scripts that need PyTorch say so and skip cleanly without it.

## Setup requirements

- Python 3.13 or newer.
- Standard library first (`write_ml_artifact.py` and the naming extractor are standard library only).
- NumPy and SciPy (plugin core stack, `requirements-core.txt`): `check_surrogate_domain.py`, `domain_shift_report.py`, `train_emulator.py`, `assets/hep_metrics.py`.
- PyTorch (optional extra `torch`; CPU wheels are enough for the tests): the PyTorch scripts and assets.
- XGBoost and scikit-learn (optional extra `bdt`): `train_bdt.py`, `apply_bdt.py`, `correct_inputs.py`, `omnifold_train.py` with its default backend, and `search_hyperparameters.py` and `weak_supervision_tests.py` when they train a BDT; `domain_shift_report.py --classifier bdt` needs XGBoost.
- pyarrow for Parquet, uproot and awkward for ROOT tables (optional extra `columnar`); CSV and `.npz` need neither.
- `export_bdt.py`: `--to onnx` needs onnxmltools and onnx, which the plugin does not install; `--to tmva` needs PyROOT with TMVA and xgboost in the same interpreter; a missing optional package gives status `missing-dependency` (exit 3) and nothing is written.
- Environment variables: `HEP_TORCH_GPU_TEST=1` enables the GPU test module (tests only).

## Operational constraints

- Never lets a metric such as AUC stand in for physics validity; never extrapolates a surrogate outside its declared domain without saying so.
- A limit, fit or significance with the model is hep-statistics': that skill is loaded before computing one, even when this skill was loaded first.
- Splits are grouped by the unit that carries correlation (run, event, detector period, simulation seed, parameter point); overlap between splits is checked and reported.
- The training domain is declared; inputs outside it are flagged at inference time.
- Simulation-trained models are checked on data or control samples for domain shift before their outputs feed a measurement.
- Classifier outputs used as probabilities are calibrated and the calibration is validated.
- Training weights and evaluation weights are recorded separately.
- A model feeding a measurement or an inference is validated downstream (effect on the physics result, not only on the ML metric).
- Profiles are read only through the context-resolution steps; no experiment facts are embedded; durable results are JSON artifacts in `artifacts_dir`, never inside the plugin.
- A successful script run is a software check, not scientific validity.
- [SKILL.md](SKILL.md) is the authoritative statement of what the skill owns, never does, and its invariants.

## Validation

- `tests/skills/hep_ml/`: the test modules, including the pre-training freeze check (`test_pretraining_freeze.py`), analytic checks of the HEP metrics, calibration and the domain check and, with PyTorch, of the losses, the set classifiers and the training pipeline; the GPU module runs only with `HEP_TORCH_GPU_TEST=1` on hardware the maintainer may use.
- CI: the required jobs `torch-backend` and `bdt-backend`, where a test skipped for a missing backend fails the job, and the job `optional (torch-cpu)` with the newest PyTorch. No CI job has a GPU.
- Worked example `examples/ml-classifier-to-inference/` at the plugin root (journey J9, SYNTHETIC): grouped split and leakage check, signed-weight training, calibration on a separate sample, domain-shift check, a validated `ml-artifact`, then a template fit of the signal strength written as a `statistical-result`.
- What is and is not validated: `docs/capability-matrix.md`; the evidence: `VALIDATION.md`.

## Example requests

- "Build grouped train/validation/test splits by run and check them for leakage."
- "Train a cross-trained BDT with negative generator weights and choose a working point."
- "Is this improvement real?" (ablations, seed variance, model comparison)
- "Check this simulation-trained classifier for domain shift against data before it feeds the measurement."
