# Data Strategy Reference

Which events and labels to train on, how to split them, and what to record. Dataset and loader code:
[data-loading.md](data-loading.md). The one home of grouped and temporal splits is [ml-analysis.md](ml-analysis.md),
"Splits and leakage"; the one home of weights is [ml-analysis-weights.md](ml-analysis-weights.md).

## Which labels

| Situation | Train on | Then |
| --- | --- | --- |
| Simulation describes the inputs in control samples | Simulation truth | Measure the efficiency of the working point in data (scale factors) |
| Some inputs are mismodelled, and a control sample in data has the same objects | Simulation truth with corrected inputs, or without the bad inputs | As above. The ways to correct are compared in [ml-analysis-decorrelation-and-systematics.md](ml-analysis-decorrelation-and-systematics.md), "Correcting simulated inputs to data" |
| Simulation is wrong in ways that cannot be corrected, or does not exist | Control samples in data | "Training labels from data" in the same page: contaminated samples, sWeights, tag and probe, each with the condition to check |

An imperfect simulation in training costs separation, not correctness, as long as signal efficiency and background are measured in data. So data labels
must gain something: compare both classifiers on the same data control sample before changing the source of the labels.

## Labels from simulation truth

In physics the labels usually come from simulation truth matching, not annotators, and their noise is systematic:

- a truth-matching criterion (a cone radius, a hit-sharing fraction, a parton-to-jet assignment) mislabels a fraction
  of objects that depends on kinematics and pileup; vary the criterion and show the effect on the downstream result;
- labels inherit the generator: a different parton shower or hadronization model can change what "signal-like" means
  (compare generators as a systematic);
- wrong labels in the test sample change the measured efficiencies, not only the training. With 10% of each class in the other one, a
  background efficiency of 1% is measured as 7.9% at a signal efficiency of 70% (formula in "Contaminated control samples" of the
  same page as above).

Inspect the actual data as well: duplicated events, truncated branches, a corrupted file or a default value (-999,
zero for a missing object) are obvious on sight and invisible in aggregate statistics.

## From a table to a trained model

One table for all steps, here `events.csv` with the columns `id,run,event,label,weight,pt,eta,iso`. `id` names the event and is
unique; `run` stands for whatever the events of a group share (run, period, simulation seed).

```
python3 <plugin root>/skills/hep-ml/scripts/check_training_inputs.py --events events.csv --label-column label \
  --group-column run --event-column run,event --weight-column weight --ignore-columns id
python3 <plugin root>/skills/hep-ml/scripts/make_grouped_splits.py events.csv --id-column id --group-column run \
  --label-column label --mode hash --salt study-a --folds 5 --out folds.json
python3 <plugin root>/skills/hep-ml/scripts/check_split_integrity.py folds.json --strict
python3 <plugin root>/skills/hep-ml/scripts/train_bdt.py --data events.csv --config bdt.json --negative-weights reject \
  --out-dir bdt_run
python3 <plugin root>/skills/hep-ml/scripts/apply_bdt.py --run-summary bdt_run/run_summary.json --events control.csv \
  --sample-kind data --region control --out control_scores.csv
```

with `bdt.json`:

```json
{"features": ["pt", "eta", "iso"], "label": "label", "weight": "weight", "id": "id", "event_number": ["run", "event"],
 "fold_manifest": "folds.json", "folds": 5, "backend": "xgboost", "objective": "auc", "training_sample_kind": "simulation",
 "hyperparameters": {"max_depth": [3, 4], "learning_rate": [0.1], "n_estimators": [200]}}
```

1. **Stop at the first exit code that is not 0.** Exit code 1 of the input check names findings to settle before any training
   ([ml-analysis-training-and-data.md](ml-analysis-training-and-data.md), "Input checks before training"); 0 with the verdict
   `values-to-check` still leaves values to look at. The split check gives `incomplete` for missing group or timestamp metadata, never a pass.
2. **Split by hash when more events will come.** A group then has a defined fold for ever: with a table that holds the old and the new events, the
   same command with `--extend folds.json` in place of `--salt` and `--folds` moves no old group and refuses a table that lacks old events. The
   price is balance: with few or unequal groups the folds are uneven. Then use the default mode, random groups, with
   `--stratify-column label --folds 5`, and add `--extend folds.json` to it for later events; without `--extend` it would shuffle all
   groups again.
3. **For a network,** leave out `--folds`: the manifest then holds `train`, `val` and `test`, which `assets/train_classifier.py` reads with
   `--split-manifest`.
4. **Negative weights** need a decision in place of `reject` ([ml-analysis-weights.md](ml-analysis-weights.md), "Negative weights"). Resampling keeps
   the density but can leave negative weights where events repeat in feature space, as with a few integer features: look at the
   number of negative weights left.
5. **Read the domain flags with their limit.** `apply_bdt.py` compares every event with the range of each feature, but only a part of a
   large sample with the full model of the training sample; no flag on an event that was not compared says nothing. For the network trainer and
   `check_surrogate_domain.py`, choose units in which the features have spreads of similar size: a feature with a much smaller spread
   than the others (1e-9 beside 1) is hardly looked at there.
6. **Systematic variations** are scored by the same models, never trained again: `score_systematics.py` (decorrelation page,
   "Systematic variations as templates").

## Leakage beyond splits

- Fit all preprocessing (normalization, imputation, encoders) on the training split only.
- Duplicated or overlapping simulated events (re-used generator seeds, overlapping production requests) between
  training and test inflate results; deduplicate on event identifiers. The input check finds exact copies under another id, not
  rounded ones.
- Simulation-specific artifacts (an exact generator seed, a preprocessing quirk, a detector-simulation shortcut, a
  variable defined only in simulation) can let the model solve an unintended easier problem: target leakage in its
  simulation form ([robustness-and-distribution-shift.md](robustness-and-distribution-shift.md)).
- Labels made from data leak through the variable that made them: the fitted mass, the tag and anything computed from them are no features.
- A pretrained model may have seen the evaluation sample (contamination): check the pre-training samples.

## Imbalance

Imbalance is a metric and threshold problem before it is a sampling problem: use metrics that do not depend on the
class prior (per-class efficiencies at a working point, background rejection; [ml-analysis.md](ml-analysis.md),
"Analysis metrics"), set the working point from the analysis, balance class totals in the training weights
("Class balancing and the prior" in [ml-analysis-weights.md](ml-analysis-weights.md)), and never resample validation or test: they keep the
physics weights with their signs.

## How much simulation

Train on 25%, 50% and 100% of the training groups and plot the validation metric (and, where it is cheap, the downstream
uncertainty). Take whole groups out of the training part only, each smaller sample inside the larger one, so that all points share
validation and test. Repeat with other groups or seeds: the curve is flat when the gain of the last doubling is below the spread between
repetitions, and then more events of the same kind will not help this model. Target generation where the model fails (tails, low-statistics
regions) rather than uniformly. The number of events that counts is that of the weights, `N_eff = (Σw)²/Σw²`, per class.

## Record

Provenance (generator, version, production campaign; for data the selection, the periods and what was subtracted), truth-matching
definition or the source and purity of the labels, known gaps, preprocessing, the split rule and the manifest, and a version identifier
tied to each trained model (the `ml-artifact`). Declare `training_sample_kind` (`simulation`, `data` or `mixed`) in the configuration
of `train_bdt.py`: `apply_bdt.py` then knows whether a data event may have been in the training.
