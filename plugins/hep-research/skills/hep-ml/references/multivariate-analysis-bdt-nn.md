# Multivariate Classifiers and Regression: BDTs and Neural Networks in Analysis

Extends [ml-analysis.md](ml-analysis.md) (splits, weights, validation; read it first) with the choice between model
families and their training. Sections are written for a signal/background score; regression differs in
[Regression targets](#regression-targets).

## Choosing a classifier family

- **Boosted decision trees** (XGBoost, LightGBM, TMVA BDT) are the default for engineered tabular inputs of analysis
  size (tens of features, thousands to millions of weighted events): little tuning, fast iteration, and feature
  importances and single trees that can be checked against physics. They need no input scaling.
- **Neural networks** pay off for non-tabular inputs (detector images, point clouds of objects, sequences), when an
  architecture encodes a symmetry the analysis wants (permutation invariance over jets), or to combine heterogeneous
  inputs. On the features a BDT would use, a plain MLP rarely beats a tuned BDT by enough to justify its validation
  burden; it needs per-feature standardization fitted on the training split (a missing one is a common reason an NN
  loses to a BDT).
- **Simple cuts** remain preferable when one or two variables with a clear physical origin carry the separation, or
  when reinterpretation needs a transparent selection.

## Feature engineering and selection

Prefer physically motivated features (masses, angular separations, known discriminants) over every available
low-level variable. Exclude features that encode the region definitions or the target itself (target leakage: a
variable built from the selection that defines signal and control regions leaks across them and shows up as a failed
closure test or an implausible feature-importance ranking). Check each feature's correlation with the fitted
observable (typically a mass): a correlated
feature sculpts the background after a cut on the score ([ml-analysis-decorrelation-and-systematics.md](ml-analysis-decorrelation-and-systematics.md), "Mass sculpting and
decorrelation").

## Training practicalities: BDTs

- Tree depth and minimum events per leaf control overtraining; check the effective weighted statistics per leaf, not
  the raw count, in samples with large weight variance
  ([weights-normalization.md](../../hep-measurement/references/weights-normalization.md)).
- With limited simulation use k-fold cross-training: every event is scored by a model that never saw it, and every
  event contributes to training.
- Choose the number of trees by early stopping on the validation fold, rechecked when the input samples change.
- Tree libraries assume non-negative weights (a negative weight gives a negative Hessian). Since 1.3.0, XGBoost
  raises a fatal error on negative instance weights, so signed samples need a deliberate treatment before training
  (options and costs: [ml-analysis-weights.md](ml-analysis-weights.md), "Negative weights"). Evaluate with the signed physics weights
  and never drop the sign silently.
- A hyperparameter search optimizes the analysis metric (expected sensitivity, such as the Asimov significance), not
  raw AUC or accuracy, with grouped folds
  ([ml-analysis-training-and-data.md](ml-analysis-training-and-data.md), "Hyperparameter search").

## Training practicalities: neural networks

- Balance the class totals in the training weights (rescale each class to equal summed weight) and by default keep the
  relative physics weights within a class; flattening in a steeply falling variable or oversampling inside a class is
  a deliberate, documented training-only choice, with evaluation on the physics weights
  ([ml-analysis-weights.md](ml-analysis-weights.md), "Event weights" and "Class balancing and the prior").
- A batch with a few very high-weight events can dominate a step: monitor the effective sample size per batch, or cap
  extreme weights in the training weights only (this changes the relative weights within a class) and document the
  cap. PyTorch practice: [deep-learning-guide.md](deep-learning-guide.md).
- Start shallow and confirm the network at least matches a tuned BDT; a complex network that loses to it usually has
  a data or procedure problem.

## Regression targets

Energy, momentum or mass regressions, MET estimators, direction or resolution estimators. The guidance above applies,
with these changes:

- **The loss picks the summary learned** (Cheong et al., JINST 15 (2020) P01030, arXiv:1910.03773: abstract for the
  principle, Secs. 3.1, 3.2, 3.5 and the Sec. 3 introduction for the mapping, read 2026-10-22): MSE learns the
  conditional mean E[y_true | x]; mean absolute error the median, robust to tails; Huber, which interpolates between
  MSE and MAE, a location between the mean and the median set by its threshold; quantile regression a chosen
  quantile, and so the spread. A mean-and-variance head gives a parametric predictive distribution (`unverified`: not
  in that paper). Match it to the downstream use.
- **The training truth spectrum is part of the answer.** By Bayes' theorem p(y_true | x) is proportional to
  p(x | y_true) p(y_true), so the conditional mean, and the correction, depend on the truth spectrum of the training
  sample. A correction trained on one spectrum and applied to another (a steeper background, a resonance, data) is
  biased. Check the response in bins of the true and of the reconstructed variable, and close on a sample with a
  different truth spectrum. Prior-independent alternatives: learn the mode of the response (Cheong et al.), or
  calibrate the response reco/true in bins of the true value and invert it numerically (`unverified`: no opened
  source cited for numerical inversion here).
- **Systematics of a regressed correction.** It is an object correction like JES/JER: propagate its uncertainty
  (training statistics, residual non-closure per validation bin) through the usual systematic machinery
  ([systematics.md](../../hep-measurement/references/systematics.md)), and add the in-situ data/simulation difference of
  scale and resolution measured in a control sample (Z or J/psi resonances, balance methods). That difference is often
  the dominant term (`unverified`: practice, no opened source cited); hand its evaluation to hep-detector.
- Weight the regression loss with the physics weights; validate linearity and closure in bins of pT, eta and every
  variable the correction depends on, as for a jet energy scale
  ([physics-objects-jets-btagging-met.md](../../hep-detector/references/physics-objects-jets-btagging-met.md));
  if a fit uses a per-event uncertainty, validate its coverage.

## Calibration, combination, deployment

A raw score is not a probability: calibrate it (Platt, isotonic, prior correction:
[uncertainty-and-calibration.md](uncertainty-and-calibration.md)) or use it only through its rank and a threshold, and
state which, since statistical combinations may assume one
([ml-assisted-inference.md](../../hep-statistics/references/ml-assisted-inference.md)); the limit or fit itself is
hep-statistics': load that skill. Apply the model in the production event
loop with the training preprocessing (feature order, units, scaling constants), for example
`TMVA::Experimental::RBDT`/`RReader` or an ONNX model inside `RDataFrame::Define()`; version weights, preprocessing and
library together, and keep comparing training and deployment scores on a held-out sample.

## Validation beyond ml-analysis.md

- Compare features and the score between the nominal simulation and at least one systematic variation: a classifier
  that keys on a poorly modelled variable inflates that systematic.
- For a BDT, a feature-importance ranking that contradicts known physics (a detector-region flag above the expected
  kinematic discriminant) points to a labelling or leakage bug.

## Worked walkthrough: training a BDT without leakage (verified 2026-09-24)

```python
# Two-fold split by event number; each event is scored only by the model that never saw it.
# Needs numpy, scipy, scikit-learn. Synthetic data: 4 features, 2 of them discriminating.
import numpy as np
from scipy.stats import ks_2samp
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

rng = np.random.default_rng(0)
n = 20_000
event_id = np.arange(n)                      # stand-in for (run, lumi, event)
y = rng.random(n) < 0.3
X = rng.normal(size=(n, 4)) + y[:, None] * np.array([0.8, 0.5, 0.0, 0.0])
fold = event_id % 2                          # fixed before any training or tuning

scores, models = np.empty(n), {}
for k in (0, 1):
    train = fold != k
    models[k] = HistGradientBoostingClassifier(max_iter=60, learning_rate=0.05, max_depth=2,
                                               min_samples_leaf=300, random_state=0).fit(X[train], y[train])
    scores[fold == k] = models[k].predict_proba(X[fold == k])[:, 1]

train_auc = roc_auc_score(y[fold == 1], models[0].predict_proba(X[fold == 1])[:, 1])
test_auc = roc_auc_score(y[fold == 0], scores[fold == 0])
for label in (True, False):                  # overtraining check per class
    tr = models[0].predict_proba(X[(fold == 1) & (y == label)])[:, 1]
    te = scores[(fold == 0) & (y == label)]
    print(f"class={label}: KS p-value train vs test = {ks_2samp(tr, te).pvalue:.3f}")
print(f"AUC train fold {train_auc:.3f}, held-out fold {test_auc:.3f}")
```

Observed: with the default-sized model (`max_iter=200`, no depth limit) the checks flag overtraining (AUC 0.93 on the
training fold against 0.71 held out, KS p < 1e-3); with the shallow configuration above, AUC 0.751 against 0.739, KS p
= 0.26 and 0.53, close to this toy's Bayes-optimal AUC of Phi(0.943/sqrt(2)) = 0.748. The split is by event identifier
and fixed in advance; the analysis uses only held-out scores; hyperparameters are tuned inside the training fold
(choosing them by the held-out AUC, as this illustration does, would itself leak); the cut on the score is fixed before
unblinding.

## XGBoost in an analysis

`<plugin root>/skills/hep-ml/scripts/train_bdt.py` is the executable path (backends xgboost, or scikit-learn
HistGradientBoosting as a fallback; optional extra `bdt`; exit 3 with the pip command when missing). Read `--help`.
- **Cross-training.** Folds come from the event number (mod K) or a hash of a composite key such as (run, event), or from a
  manifest (see "Resampled training weights and user-supplied folds"), so
  the fold manifest passes `check_split_integrity.py` and every event is scored by a model whose fit never used it.
  Integer keys are exact at any size, and a key gives the same fold whether the file stores it as 1, 1.0 or "1"; store
  numbers above 2^53 as integers, because a float column has already merged neighbours. Text in exponent notation
  such as `1e3` stays text. The summary records the form
  of each key column.
  Early stopping uses a validation part inside the training folds, never the test fold; the hyperparameter point is
  chosen on the validation objective averaged over all fold models, so the other folds' validation parts, which
  include test-fold events, inform it (not nested cross-validation).
- **Negative weights.** XGBoost refuses negative weights ("Weights must be positive values"; checked with xgboost
  3.4.1). `--negative-weights` has no default: `reject`, `abs-train-signed-eval` (train on |w|, which learns the
  positive plus negative density), `drop` (from training only, which learns the positive-weight density) or `resample`. `abs-train-signed-eval` and `drop`
  distort the learned density where negative weights matter, so either is acceptable only when you show the effect
  against a signed-weight or resampled training ([ml-analysis-weights.md](ml-analysis-weights.md), "Negative weights",
  options 3 and 4); with negative weights present the run output warns. Yields, metrics and working points
  always use the signed physical weights, those of a regression too (RMSE, mean bias, response, resolution, outliers; up to release 0.101.0 they used |w|, which
  describes another mixture of events). A number that signed weights do not define is null, with a warning: an RMSE whose mean square is negative, or a quantile in
  a bin with too few effective events. Only the overtraining distance and the mass sculpting use |w|. A warning names the mean bias with |w| when it differs beyond the statistical
  precision; with about 10 or fewer events of negative weight it can miss any difference, because their number itself fluctuates. The run records the negative fraction and sum and keeps training and physical weights
  apart. `resample` keeps positive weights without |w| (see "Resampled training weights and user-supplied folds").
  **The choice of a regression point by the signed RMSE is noisy with many negative weights,** because n_eff = (Σw)² / Σw² of the validation events gets small. In 1,000 toys with
  three models of residual spread 1, 1.05 and 1.20 (weights ±1, the same residuals for all events) the best one was chosen in:

  | Validation events | 20% negative | 35% | 45% |
  |---|---|---|---|
  | 500 | 98% (n_eff 180) | 83% (45) | 49% (5) |
  | 5,000 | 100% (1,800) | 100% (450) | 85% (50) |

  The output warns below n_eff = 100, added over the folds. |w| chooses more steadily, but for another mixture of events. Use more events, or fix the point
  beforehand, for example on a sample without negative weights.
- **Scale of the training weights.** Both backends compare weight sums with absolute limits (XGBoost `min_child_weight`,
  default 1; scikit-learn a fixed summed hessian of 10^-3), so small physical weights would stop every split. The
  training weights of each fold are therefore divided by their mean |w| (`training_weight_scale: mean-one`, the
  default; `none` keeps them as they are), and the factor is recorded. `min_child_weight` and `reg_lambda` of XGBoost
  and `reg_lambda` of scikit-learn refer to these normalized weights; with the scikit-learn backend `min_child_weight` is
  `min_samples_leaf`, a number of rows. Results of runs whose mean |w| was not 1 differ from those before this
  normalization, and an integer weight no longer equals that many copies of the event (it does with `none`). A run
  whose selected model has no split in some fold ends as `failed`. A warning names the folds where the lighter class
  keeps too little weight; the remedy is class balancing. The warning does not see a class held back by a large
  `reg_lambda`.
- **Class balancing.** `class_balancing: equal-sum` gives both classes the same sum of training weights in each fold, for
  a signal whose physical weights are tiny beside the background's. Metrics, yields and working points keep the
  physical weights. It changes the prior by a factor that differs slightly between folds (recorded), so a probability
  needs `assets/calibration.py` on out-of-fold scores.
- **Selection.** The Asimov significance Z_A = sqrt(2((s+b) ln(1+s/b) - s)) at the best cut (`asimov`), or weighted
  AUC (`auc`) only as a proxy when the yields are not set, on the validation parts; test-fold metrics are reported
  once. Cuts are evaluated only between distinct scores: no cut separates events with equal scores, which a shallow
  model has many of. The run gives the best cut with s, b and the background's effective entries n_eff above it, and
  warns when n_eff < 10, where Z_A follows the fluctuation of the simulated background;
  `asimov_min_background_neff` excludes such cuts. The points are ranked on validation parts, each with about
  `validation_fraction` (K−1)/K of the yields (16% for 0.2 and 5 folds) and the same `asimov_scale`: `mean_objective` is Z_A at that smaller luminosity,
  and only `asimov_z_best_cut` has the yields of the whole sample.
- **Overtraining.** Compare training and test score distributions with a distance and the effective entries
  n_eff = (sum w)^2 / sum w^2. A weighted Kolmogorov-Smirnov p-value is not a valid test with weighted or signed
  events and correlated folds; do not quote one.
- **Importance.** Gain and cover from the boosters, TreeSHAP from `pred_contribs` on the test folds.
- **Persistence.** `save_model` as JSON or UBJSON only; never pickle (it runs code on load). scikit-learn has no
  pickle-free format, so its models are hashed, not saved.
- **Working points** come from the out-of-fold scores with physical weights on simulation, with uncertainties, and per
  bin on request: see "Working points per bin"; their efficiencies in data are measured separately (tag-and-probe or control samples).
- **Regression.** `"task": "regression"` (objective `rmse`) fits an energy or momentum calibration with the same
  folds; the test folds give the RMSE, the bias and the ml-artifact regression checks (response and resolution in bins
  of the true and of the predicted value, the outlier fraction; closure on another truth spectrum needs a second
  sample and is recorded as not run).
- **Mass sculpting.** With `mass_column` the run reports the Jensen-Shannon distance between the background mass
  shapes passing and failing each working-point cut. Without sculpting it is finite-sample noise,
  JS^2 ~ (bins - 1) / (8 ln 2) (1/N_pass + 1/N_fail); a value well above that is sculpting (then decorrelate:
  [ml-analysis-decorrelation-and-systematics.md](ml-analysis-decorrelation-and-systematics.md)).
- **Deployment.** `export_bdt.py` converts a fold model between JSON and UBJSON, or to ONNX (`onnxmltools`) or a ROOT
  file for TMVA's RBDT (`ROOT.TMVA.Experimental.SaveXGBoost`); both are optional packages the plugin does not
  install, so without them it exits 3 with the install command. The written file's sha256 is the model_hash to carry.
  After early stopping it writes only the rounds up to the best one, which the scores, cuts and working points of the run use, and `rounds` gives the
  number; the fold models of the run hold the later rounds too. When you read such a file directly, limit the prediction yourself
  (`iteration_range=(0, rounds_per_fold[k])` of `run_summary.json`): `Booster.predict` takes all rounds. Compare the scores of the
  deployed file with `scores.csv` on a few hundred events of its fold.
- **Scores from another tool** (TMVA, LightGBM): `assets/inference.py --external-scores` applies the same checks to a
  score file: a leakage check, run only with `--split-manifest`, that refuses scores on events of the manifest's
  training part (or, for k-fold, scored by another fold's model) and keeps scored events absent from the manifest
  with a warning (the check cannot exclude that the model was trained on them; for simulated events of the training
  sample the manifest is incomplete); the training-domain flags; and a calibration that names the model's sha256;
  `--run-summary-out` feeds `write_ml_artifact.py`.

TMVA options for the same choices (`MethodBDT`, checked against ROOT master `tmva/tmva/src/MethodBDT.cxx`, read
2026-10-17; classification defaults):

| Option | Default | Meaning and analysis choice |
|---|---|---|
| `NTrees` | 800 | number of trees; with `BoostType=Grad` pair with a small `Shrinkage` |
| `MaxDepth` | 3 | depth of each tree (50 for regression) |
| `BoostType` | AdaBoost | AdaBoost, RealAdaBoost, Bagging, AdaBoostR2, Grad (gradient boosting, closest to XGBoost) |
| `Shrinkage` | 1.0 | learning rate of `BoostType=Grad`; typically 0.05-0.3 |
| `UseBaggedBoost`, `BaggedSampleFraction` | false, 0.6 | random subsample per iteration (stochastic boosting) |
| `MinNodeSize` | 5% | minimum fraction of training events in a leaf (0.2% for regression) |
| `nCuts` | 20 | grid points per variable for the split search (-1: all values) |
| `NegWeightTreatment` | InverseBoostNegWeights | also IgnoreNegWeightsInTraining, PairNegWeightsGlobal; for `BoostType=Grad` the inverse boost does not exist and TMVA switches to `Pray` (keeps the signed weights) |

## Deliverables

The family chosen against a simpler baseline; features with their motivation and the correlation with the fitted
observable; the k-fold scheme with effective weighted statistics per fold; the score convention (calibrated or rank
only); the systematic-variation stability check; seeds and library versions; the versioned deployment artifact with a
training-versus-deployment score comparison; for a regression, the loss and its match to the use, the closure in bins
of true and reconstructed value and on a sample with a different truth spectrum (or recorded as not run), and how
the correction's uncertainty is propagated.

## Working points per bin

`train_bdt.py` gives, for each target in `working_point_efficiencies`, a cut on the raw score (`score >= score_cut`, not on `calibrated_score`), the efficiencies of both
classes there and their uncertainties; with `working_point_bins` also for each bin of a column, with a cut of its own:

```
"working_point_efficiencies": [0.7, 0.9], "working_point_bins": {"column": "energy", "edges": [1, 3, 10, 30, 100]}
```

- **The bin column** can be pT, energy, rigidity, a period number; it need not be a feature. A bin holds `low <= value < high`, the last
  one also its upper edge; a column stored in single precision, unless it holds integers only, is compared with the edges in single precision. Rows outside all bins, or without a finite value (a sentinel in `missing_values` counts as none), get no cut:
  `rows_outside` counts them and the run warns. The result is `working_points_per_bin`, in the output and in `run_summary.json`.
- **Efficiency reached and target.** No cut divides rows with equal scores, and a small model gives few distinct scores, so
  `signal_efficiency` can lie well above the target. Quote the value reached. `signal_fraction_at_cut` is the share of the signal
  weight at the score of the cut; more or deeper trees make it smaller.
- **Two uncertainties of the background efficiency,** both one standard deviation from the number of simulated events:

  | Field | Question | Formula |
  |---|---|---|
  | `background_efficiency_uncertainty_fixed_cut` | How well is the background efficiency of *this* cut known? Use it when the cut is now frozen | the weighted formula of [ml-analysis.md](ml-analysis.md) |
  | `background_efficiency_uncertainty_chosen_cut` | How much would the result move if the cut were chosen again on a new sample? Use it to compare bins at equal signal efficiency | var_b + (dε_b/dε_s)² var_s |

  The signal efficiency is fixed by construction, because the cut is chosen on the same rows;
  `signal_efficiency_uncertainty_fixed_cut` says how well the value reached describes this cut on independent events.

  Different bins hold different events, so their uncertainties add in quadrature. Two models scored on the same events are correlated: do not add
  theirs. Draw bootstrap samples of the events, choose both cuts again in each, and take the spread of the difference of the background
  efficiencies. In one synthetic comparison the quadrature sum was 1.9 times the true spread of the difference.

  Checked with synthetic Gaussian scores of known efficiency, 4,000 toys per setting, 0 to 45% negative weights, targets 0.3 to 0.95.
  In the 182 settings without tied scores and with 25 or 200 expected effective entries in the smallest part, the mean chosen-cut
  uncertainty was 0.96 to 1.08 times the spread of the toys, and ±1 standard deviation held the truth in 65% to 71% of them.
  Signal and background had equal numbers of events there, and only 8 of the 182 settings had 45% negative weights.
  The fixed-cut value was only 0.53 to 0.97 times that spread (median 0.70), so it is too small for a comparison at equal signal efficiency.
- **Few signal events with strong separation.** The chosen-cut uncertainty is then too large on average, although every part has 25 or more
  entries: with 4,000 to 150,000 background events at a separation of 2.5 to 3 standard deviations it was 1.16 to 1.34 times the spread
  for 50 signal events and 1.05 to 1.15 times for 100. A bootstrap that repeats the choice gives about the same.
  One value also scatters: by about 14% with 400 events per class, and by 40% to 54% with 50 to 100 signal events.
- **Tied scores.** With many equal scores the choice jumps between a few cuts. The chosen-cut uncertainty is null, with a reason, when two repeated
  choices give the same cut with a chance above 0.42 **[Proposal]**, a limit set on pilot toys. Where it is still given, it is rougher: with scores in steps of 0.1 standard deviations it was 0.96 to 1.12 times the spread and held the truth in 63% to
  71% of the toys, with a background efficiency up to 0.4 standard deviations too high, because the cut takes the whole step.
  These numbers hold for that step only; with steps of 0.15, where about 30% of the toys got a value, it was 1.12 to 1.21 times the spread.
- **Too few events.** An uncertainty needs 10 effective entries, (Σw)²/Σw², **[Proposal]** in the passing part, in the failing part and in the whole of each
  class it uses; with negative weights that can take many more rows. Below that it is null, `statistics` is `statistics-limited`, and
  `limitations` names the part. The rejection 1/ε_b is still given but not measured. Without a passing background row there is no
  rejection: quote an upper limit on the efficiency with `<plugin root>/skills/hep-statistics/scripts/efficiency.py`, starting
  from the raw count in `entries`. When the needed rejection exceeds what the sample can show, as in a search for a rare species,
  only more simulated events or a control sample in data helps.
  Just above the limit the points are a selection: with 10 expected entries (no ties) about half of the toys got a chosen-cut uncertainty, and
  among those the background efficiency was too high by 0.3 standard deviations in the median setting and by 1.1 in the worst. With 15, 0.1 and 0.5.
- **What counts as one event.** The rows with one event key (`event_number`) are one entry of every variance and of the effective entries, also
  when the folds follow runs or periods (`fold_manifest`). Not covered: a condition shared by the events of a run, a
  period or a simulation seed. Where that matters, compare the efficiency between runs or periods; a spread above the quoted
  uncertainties is the missing part.
- **What else is missing.** Another training sample gives other models, and the out-of-fold scores of one sample are not fully independent.
  With XGBoost models trained in 3 folds on 1,500 or 6,000 synthetic events, the fixed-cut uncertainties were 0.84 to 1.02 times the real
  spread, and the chosen-cut one 0.78 to 1.00 times the spread over repeated trainings (51% to 70% of the toys within ±1
  standard deviation). Weak separation and few events are the worst case.
  Weights of a class that cancel up to rounding give a warning and an AUC that is null.
  Data differ from simulation: measure the efficiency of the frozen cut there.

## Resampled training weights and user-supplied folds

Two options of `train_bdt.py` ("XGBoost in an analysis" above has the rest).

**Negative weights: `--negative-weights resample`.** The signed training weights go through `cell_resample`
([ml-analysis-weights.md](ml-analysis-weights.md), "Negative weights", option 2): each negative weight is averaged with those of
its nearest neighbors until the sum is no longer negative. The classifier then learns the signed density, where |w| learns
positive plus negative and `drop` the positive one.

- Cells are formed within one class, in the training part and in the validation part of each fold separately, so no weight
  moves between training, validation and test. The resampled validation weights serve early stopping only; the choice of the
  hyperparameters, metrics, yields and working points use the signed physical weights.
- `resample_scale` is required, because it decides which events are neighbors: `{"pt": 20, "eta": 0.5}`, the change of each
  feature that you regard as equally large, or `"std"` for the standard deviation over the training rows of the fold.
- Missing values are refused unless `resample_missing` declares them, for example `{"dEdx": {"fill": 1.0, "indicator_distance": 5}}`:
  the value used in the distance, and how far, in units of the scale, an event with the feature lies from one without. The BDT itself still
  sees the missing value.
- The run ends as `incomplete` when a negative weight is left: the class has a negative sum in some
  part. For the validation part this holds only with early stopping, since
  nothing else reads these weights. The output gives, per fold, part and class, the number and sizes of
  the cells. A cell of hundreds of events averages over a wide region: compare its extent with the structures the classifier
  should learn.
- Run the same configuration once with `abs-train-signed-eval` and once with `resample`: the other policies ignore the two
  keys, and the difference is the effect of the distorted density that the warning of the run asks for. It also holds the
  statistical noise of the averaged weights, which dominates with few events or a small net weight: repeat both with other
  seeds, or with more events, before you call the difference an effect of the density. With many negative weights and many features the cells become wide
  and the training loses separation; the numbers are in [ml-analysis-weights.md](ml-analysis-weights.md), "Negative weights", option 2.
- For a classifier only: in a regression the averaging would mix events with different targets.

**Folds that follow a run, a period or a simulation seed: `fold_manifest`.** By default events are assigned one by one, so events of
one run are in training and in test. When they share more than their class (a calibration, a beam condition, a generator seed),
make the folds from groups:

```
make_grouped_splits.py events.csv --id-column id --group-column run --mode hash --salt study-a --folds 5 --out folds.json
```

and add `"fold_manifest": "folds.json", "id": "id", "folds": 5` to the configuration of the training.

- `id` is required, and the table and the manifest must hold the same ids. The group columns of the table must give the groups of the
  manifest; their names come from its `assignment` record, otherwise from
  `fold_group_columns`. A manifest that fails `check_split_integrity.py --strict` or its own hash rule is refused, and so is
  one that lies in `--out-dir` under a name that the run writes, such as `fold_manifest.json`: it would be lost.
- Prefer `--mode hash`: a run that is added later then has a defined fold. It balances nothing, so with few groups the folds
  are uneven; `--stratify-column` with random groups balances the classes instead.
- The validation part of each fold holds whole groups too, about `validation_fraction` of the groups and at least two. When every group
  has one class, as with one process per simulation seed, it is drawn within each class. A fold whose training or validation
  part would have fewer than two groups or lack a class is refused.
- `event_number` still names the event. If event numbers start again in every run, write `["run", "event"]`: an event key
  that occurs in two groups is refused, because one event could then be in training and in test.
- Names must be exact, since they are hashed as text. Refused with a manifest: single-precision columns with event numbers from 2^24
  or with fractions such as 0.15, double precision from 2^53, and two texts of one number among the groups (`007` and `7`,
  `0.15` and `0.15000000000000002`). Without a manifest such an event number only gives a warning, and
  `folds.key_types` in the summary records how the column was stored.
- The grouped folds change which events are independent, not the error of the metrics: the spread between folds then contains the
  spread between groups, and few groups give a poor estimate of it.

## Applying a cross-trained BDT to other samples

`<plugin root>/skills/hep-ml/scripts/apply_bdt.py` scores data, a further background or a systematic variation with the
fold models of a `train_bdt.py` run (backend xgboost). Read `--help`; an example call for data:

```
python3 <plugin root>/skills/hep-ml/scripts/apply_bdt.py --run-summary bdt_run/run_summary.json --events data.csv \
  --sample-kind data --region sideband --keep-columns run,mass --out data_scores.csv
```

- **One rule for all samples.** Every event, simulated or real, is scored by the model of its own fold (`own-fold`), as the
  training sample was. A cut or template made with out-of-fold scores then holds for the new sample. The rule is read from
  the run, with the form of each key column. It is never derived from the new sample, where another key type could change it.
- **The average of the fold models is another function.** It often separates better, but a cut set on own-fold scores has
  another efficiency on it: in a toy with depth-6 trees a 10% signal efficiency became 5.7%. Use `--fold-rule average
  --reason TEXT` only when all samples of the analysis can use it. The tool refuses it for samples that may hold training
  events: simulation with a key or group of the training manifest, and data unless the run declares
  `training_sample_kind: simulation`.
- **New runs or periods.** With folds by a group hash, a new group has a defined fold. With another manifest, an event of
  an unknown group gets its fold from the hash of its event key; the output counts these events as `fallback_rows`. The
  scores are then the same mixture of models as in training only if the folds are of similar size. A warning tells when a
  fold fraction differs by more than 0.02 and 3 standard deviations; the standard deviation is that of independent events,
  so with few runs a warning can also come from the size of single runs.
- **Region.** Data need `--region control`, `sideband` or `unblinded`. This is your declaration and is written to the
  output; the tool cannot check it. A blinded signal region is no accepted value: do not score such events in an agent
  session. For data, stdout holds counts but no statistics of the scores.
- **Domain.** Every event is compared with the training range of each feature, and `--domain-events` events (default
  10,000, or `all`) with the full domain model, if the run has one. In `out_of_domain`, 1 is a failed check, 0 all checks
  passed, and empty not checked. The full model flags about 1% of training-like events by construction, so do not cut on
  the flag, and expect `--on-out-of-domain reject` to refuse a large sample. Compare one fraction with this 1%:
  `domain.full_model.flagged / domain.full_model.checked`. `domain.out_of_domain / domain.checked` is larger, because its
  denominator leaves out most events that passed the range check. `domain_check.models` gives the same two numbers for each
  pattern of missing features, beside the fraction that the training run expects (`expected_at_most`, `limit_95`), which is a
  better scale than the 1% after a small training sample. `domain.range_failures` counts among all events; judge it
  against `rows`. A different rate of missing values gives a warning.
- **Output.** A CSV file (id, fold, score, calibrated score, domain flag, kept columns) and a record beside it
  (`FILE.csv.json`) with the model hash, the calibration, the fold rule and the declared region. Name every column that a
  later step needs in `--keep-columns`: label, weights, weight variations, the fitted observable, the bin variable. Files
  whose records differ in model, calibration or fold rule do not belong in one set of templates.
- **Refusals** write no score: a model, manifest or domain model with another hash, a calibration of another model, a
  training event in the wrong fold, a key that does not fit the recorded form, a repeated id. A run folder may be moved.
- **Names of events and groups.** Event number, group and id must give the same text as in training, because the text is
  hashed. A number that is no training text but lies within 1e-6 (relative) of a training number, or of its half- or
  single-precision value, is rejected; so is a whole number written differently (`007` for 7). A value printed with six or
  fewer digits, or in another notation (`0,15`), can still pass as a new group and give a wrong fold. So prefer integers or
  words as group names, and copy the column unchanged into every sample. Event keys and ids that are time stamps lie closer than
  1e-6; for them only 0.001 of the smallest step between training values counts, and noise wider than that is not noticed. In a
  large sample some new events come that near by chance. Many more than chance gives are refused; otherwise the number, examples
  and the expectation are a warning and stand in `not_checked`. Then look at the examples: if they are training events, restore their names.
  Where events come in bursts, chance hides noise in any number of names: only the warning tells. The same holds for noisy names among
  many new ones when each event has several rows: rows with one name look like a burst.
- **Missing values.** Sentinels follow the rule of the training: a sample may hold the declared number in double or in single precision. For runs
  without `"single_precision": true` in `run_summary.json`, whose training did not know the single-precision form, it stays a number.
- **Group names alone are not proof.** When `compared_by` is only `group`, and the sample can hold training events, a wrong or rounded group name that is itself a
  training group (1.05 written as 1.1) cannot be noticed, and its training events can be scored by a model that saw them;
  `unknown_groups` then says 0. Give the training an `id` that names the event, and keep that column in every sample: the
  tool then refuses such events.
- **Events without a group** (empty or null). If the manifest was made with `--null-group-policy own-group`, each is a group of
  its own named by its id, so a training event keeps its fold and a new event gets one like any new group. The sample must
  have the id column of the training. After a training without such events they are refused: leave them out, or train again
  with `own-group`. `events_without_group` counts them.
- **Unknown groups.** When folds follow groups, stderr and `unknown_groups` state how many events are in groups that the
  training did not have, and how many training groups occur. Score the training sample once as a test: the numbers must be
  0 and all.
- **Training events.** Each event is looked up in the training manifest by event key and by id. A training event whose run or
  event number changed, so that it would get another fold, is refused with both fold rules. This needs the training ids:
  give the training configuration an `id` that names the event, not the row, and keep that column in the new sample.
  `compared_by` and `not_checked` say which comparison was possible. Other events that repeat the numbers of the training
  sample are refused too; give them numbers of their own. Between simulation and a run trained on data, or the reverse,
  shared numbers mean nothing and are only stated.
- **Older runs** lack some records. Read `not_checked` in the output, and train again if one of them matters.
