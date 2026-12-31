# Data Strategy Reference

Which events and labels to train on, how to split them, and what to record. Dataset and loader code:
[data-loading.md](data-loading.md). The one home of grouped and temporal splits is [ml-analysis.md](ml-analysis.md),
"Splits and leakage"; the one home of weights is [ml-analysis-weights.md](ml-analysis-weights.md).

## Which labels

| Situation | Train on | Then |
| --- | --- | --- |
| Simulation describes the inputs in control samples | Simulation truth | Measure the efficiency of the working point in data (scale factors) |
| Some inputs are mismodelled, and a control sample in data has the same objects | Simulation truth with corrected inputs, or without the bad inputs | As above. The ways to correct are compared in [ml-analysis-decorrelation-and-systematics.md](ml-analysis-decorrelation-and-systematics.md), "Correcting simulated inputs to data" |
| Simulation is wrong in ways that cannot be corrected, or does not exist | Control samples in data | "Training labels from data" below: contaminated samples, sWeights, tag and probe, each with the condition to check |

An imperfect simulation in training costs separation, not correctness, as long as signal efficiency and background are measured in data. So data labels
must gain something: compare both classifiers on the same data control sample before changing the source of the labels.

## Labels from simulation truth

In physics the labels usually come from simulation truth matching, not annotators, and their noise is systematic:

- a truth-matching criterion (a cone radius, a hit-sharing fraction, a parton-to-jet assignment) mislabels a fraction
  of objects that depends on kinematics and pileup; vary the criterion and show the effect on the downstream result;
- labels inherit the generator: a different parton shower or hadronization model can change what "signal-like" means
  (compare generators as a systematic);
- wrong labels in the test sample change the measured efficiencies, not only the training. With 10% of each class in the other one, a
  background efficiency of 1% is measured as 7.9% at a signal efficiency of 70% (formula in "Contaminated control samples" below).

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
   number of negative weights left. It is also poor with many features ("sWeights as training weights" below).
5. **Read the domain flags with their limit.** `apply_bdt.py` compares every event with the range of each feature, but only a part of a
   large sample with the full model of the training sample; no flag on an event that was not compared says nothing. The units of the features do not
   matter for new models. A network checkpoint of 0.99.1 or earlier can be nearly blind to features whose spread is more than about 1e5 times
   below the largest one; `inference.py` names them in a warning. Train again then. One extreme training value, such as a marker that was not
   declared or a failed fit, widens the spread of its feature, so unusual events in it look usual. A warning names a feature in which one event makes more than 99% of the
   variance, but not one with several such values: look at the ranges first.
6. **Systematic variations** are scored by the same models, never trained again: `score_systematics.py` (decorrelation page,
   "Systematic variations as templates").

## Training labels from data

Training on data avoids the mismodelling of simulation, but the labels are then not truth. Three sources are in use. Each rests on a
condition that can be checked, and each has a number that must not be read off the labelled samples. The trainers need no option for it:
label and weight are columns of the table.

| Source of the labels | Condition | Without further input it does not give |
| --- | --- | --- |
| Two control samples, each enriched in one class | The same two classes in both, each with the same feature distributions in both | Efficiencies, probabilities, density ratios: they need the purities |
| sWeights from a fit of one variable, usually a mass | In every component of the fit, the features are independent of that variable | Anything, if the condition fails: a larger uncertainty does not repair it |
| Tag and probe | In each class, the inputs of the probe are independent of the tag | The performance at other kinematics or occupancy than that of the probes |

For all three: the fitted mass and everything computed from the tag are no features; the split keeps all candidates of one event, both
probes included, on one side; the performance is measured on events that no training step used; blinding holds as for every training on data
([ml-analysis-training-and-data.md](ml-analysis-training-and-data.md), "Training on data and blinding"). The numbers below are from
synthetic samples: four Gaussian features, two classes, best possible AUC 0.841, `train_bdt.py` with 200 trees of depth 3, judged on pure
events; mean and standard deviation over ten samples.

### Contaminated control samples

Let c1 be the fraction of class two in sample one, and c2 the fraction of class one in sample two. With the pure density ratio L the samples
have the ratio `((1 - c1) L + c1) / (c2 L + 1 - c2)`, which rises with L as long as c1 + c2 < 1. So the best classifier of the two samples
ranks events as the best classifier of the two classes does (CWoLa: Metodiev, Nachman, Thaler, JHEP 10 (2017) 174, arXiv:1708.02949, theorem
1, read 2026-12-28). Train on the sample labels as they are. The theorem holds for two classes and unlimited statistics. What is lost with
real samples:

| Contamination of each sample | AUC, 2,000 events per sample | AUC, 20,000 events per sample |
| --- | --- | --- |
| none | 0.821 ± 0.002 | 0.837 ± 0.001 |
| 10% | 0.806 ± 0.004 | 0.834 ± 0.001 |
| 30% | 0.740 ± 0.010 | 0.817 ± 0.002 |

**Purity or size.** As a rough guide, N contaminated events are worth N (1 - c1 - c2)² pure ones, so compare this number between two
selections. Here 20,000 events at 10% (12,800) are better than 2,000 pure ones. The guide is too hopeful for the less pure sample: at the
same value of 3,200 the AUC was 0.825 for 3,200 pure events, 0.822 for 5,000 at 10% and 0.817 for 20,000 at 30%.

**Efficiencies are wrong until corrected.** If a cut keeps the fractions e1 and e2 of the two samples, the classes have

```
eff_one = ((1 - c2) * e1 - c1 * e2) / (1 - c1 - c2)
eff_two = ((1 - c1) * e2 - c2 * e1) / (1 - c1 - c2)
```

| True efficiency, class one and two | Read off at c1 = c2 = 10% | Rejection of class two, true and read off |
| --- | --- | --- |
| 0.70 and 0.10 | 0.640 and 0.160 | 10 and 6.3 |
| 0.70 and 0.01 | 0.631 and 0.079 | 100 and 12.7 |

- **The purity is a systematic uncertainty.** With D = 1 - c1 - c2 and d = eff_one - eff_two, an error of c1 changes eff_one by (1 - c2) d /
  D and eff_two by -c2 d / D per unit; an error of c2 changes eff_one by c1 d / D and eff_two by -(1 - c1) d / D. A small eff_two therefore
  needs c2 to much better than eff_two / eff_one: with 0.70 and 0.01, an error of 0.01 on c2 is an error of about 0.008 on eff_two. If c2 is
  not known that well, quote no rejection from this sample.
- **If only a limit c on the contamination is known,** and nothing about the contaminant, the true efficiency lies between (e1 - c) /
  (1 - c) and e1 / (1 - c), cut to 0 and 1.
- **Test the condition:** repeat the correction with a tighter or looser selection of the samples, of another purity. The corrected
  efficiencies must agree. The condition fails for a third kind of event in one sample, and for a control sample whose own selection cuts on
  the features. The training then also learns the contaminant; see the second row of the table on sWeights.
- **Purity that varies with a feature** such as pT is learned as if it separated the classes. With c1 rising from 5% to 45% over a feature
  that does not separate, c2 = 5%, the best possible classifier of the samples had an AUC of 0.837 with that feature, 0.837 with only a copy
  of it (noise of a tenth of its range), and 0.841 without both. Train without that feature and without features that follow it; otherwise
  judge and cut in bins of it: inside a bin the order is right.
- **The output is no probability of a class.** For samples of equal size it stays between c1 / (1 + c1 - c2) and (1 - c1) / (1 - c1 + c2),
  here 0.1 and 0.9. Do not use it as a density ratio.

### sWeights as training weights

The weights belong to hep-statistics
([likelihood-fitting.md](../../hep-statistics/references/likelihood-fitting.md#weighted-unbinned-fits-and-sweights)).
`<plugin root>/skills/hep-statistics/scripts/sweighted_fit.py` states the conditions and tests them for one variable; the function
`sweights` in `<plugin root>/adapters/unbinned-fit/assets/unbinned_fit.py` returns the weights per event from the fitted densities.

**1. Test the independence, in every component.** Absence of a linear correlation is not enough (Dembinski et al., NIM A 1040 (2022) 167270,
arXiv:2112.04574, sec. II, read 2026-12-28). For the background, take the sidebands in data; write the low and the high one to two tables,
then the halves near to and far from the peak:

```
python3 <plugin root>/skills/hep-ml/scripts/domain_shift_report.py --reference sideband_low.csv --target sideband_high.csv \
  --features x0,x1,x2,x3 --control-sample "sidebands, low against high mass" --alpha 0.01
python3 <plugin root>/skills/hep-ml/scripts/domain_shift_report.py --reference sideband_near.csv --target sideband_far.csv \
  --features x0,x1,x2,x3 --control-sample "sidebands, near against far" --alpha 0.01
```

Repeat both with simulated signal, split at the peak.

- **Exit code 1 means that a dependence was found:** do not use the sWeights with these features. Remove the feature, fit in bins of the variable
  that causes the dependence (often pT), or use the generalized weights of the paper above.
- **Exit code 3 means no decision,** neither independence nor a dependence: a sample has too few rows for the number of features, or a few
  weights dominate it. `not_run` in the output names the test and the reason. Take more events or fewer features.
- **Exit code 0 is no proof.** Small samples hide a dependence, and the background under the peak is not seen. The calls see changes of each
  feature and of the correlation of pairs, not a dependence that is non-linear between features or needs three of them
  ([robustness-and-distribution-shift.md](robustness-and-distribution-shift.md), "Domain-shift report").

With 2,000 sideband events and one feature correlated to 0.2 with the mass, the calls found a linear dependence in 100 of 100 toys
by the first call (0 of 100 by the second) and one symmetric about the peak in 100 of 100 by the second (1 of 100 by the first), so both are
needed. 5 of 200 toys without dependence were flagged by one of the two. With very many events the calls also find dependences too
small to matter; then show by simulation what they do to the final efficiency. For scale: in that toy a background feature with a symmetric
dependence of this size moved the sWeighted mean of the signal by 0.08 standard deviations.

**2. Train without |w|.** Some sWeights are negative by construction, and a flexible model can make the loss arbitrarily low on such events.
The mean sWeight at given features is the probability of the signal there (Borisyak, Kazeev, J. Phys. Conf. Ser. 1525 (2020) 012088,
arXiv:1912.02590, eqs. 5 to 7, read 2026-12-28), so it can be learned first and used as a weight that is not negative. Compared for two
samples of 20,000 events, each half signal and half background, where the background of each sample resembles the other class and differs
from both in one feature that does not separate them (37% of the sWeights are negative):

| Training | AUC, 4 features | 10 features | 20 features |
| --- | --- | --- | --- |
| True labels | 0.835 ± 0.001 | 0.833 ± 0.001 | 0.833 ± 0.001 |
| Sample as label, sWeights ignored | 0.653 ± 0.002 | - | - |
| the same, only events in the mass window | 0.798 ± 0.003 | 0.795 ± 0.002 | 0.795 ± 0.002 |
| `abs-train-signed-eval` | 0.753 ± 0.002 | - | - |
| `drop` | 0.798 ± 0.002 | - | - |
| `resample` | 0.832 ± 0.001 | 0.825 ± 0.002 | 0.815 ± 0.002 |
| Averaged sWeights | 0.831 ± 0.001 | 0.829 ± 0.002 | 0.828 ± 0.001 |

The features after the fourth carry nothing (-: not measured).

- **Default: averaged weights.** For each of the two samples run `train_bdt.py` with `"task": "regression"`, `"objective": "rmse"`, the sWeight as
  `label`, a column of ones as `weight` and the same features as the classifier, never the fitted variable. The column `prediction` of
  `scores.csv`, limited to 0 to 1, is the training weight of the classifier (19% of the predictions lay outside and were set to the limit;
  report the share). Ignore the response and resolution that the regression prints: they are ratios to the target, which here is a weight
  and no truth, and with signed weights they use |w|.
- **`--negative-weights resample`** with `resample_scale` is one step instead of three, but only for few features (four here; with 10 it was
  already worse). It averages the weights of neighbours, and with many features no neighbour is near: with 20 it lost 0.018 in AUC where the
  averaged weights lost 0.005. It also needs continuous features: with a few integer features many events coincide, and `cell_resample` can
  then leave negative weights in place (`train_bdt.py` ends as `incomplete`). Compare it with the averaged weights on the same test events
  before you rely on it.
- **A mass window is enough when its background is harmless.** In the toy 83% of its events are signal, and the background still cost 0.037
  in AUC. On calibration samples of muons and pions, ignoring the sWeights altogether "also yields good results" (same paper, sec. 4). So
  train the window first, and keep the weights only if they win on the same test events.
- **Evaluate with the signed sWeights,** never with |w| or the averaged ones: efficiency = Σ_pass w / Σ w. Its uncertainty contains that of
  the fit; repeat fit, weights and efficiency on resampled events (hep-statistics). Keep a test sample out of both training steps.

### Tag and probe

The resonance and the tag give the class, and the probe gives the inputs. Leaving the inputs out of the probe selection is not sufficient: a
trigger that used them has already selected the probes. Require that the trigger did not use the inputs, or that the tag fired it
<!-- example: source citation -->(LHCb, EPJ Tech. Instrum. 6 (2019) 1, arXiv:1803.00824, sec. 3, read 2026-12-28)<!-- /example -->. Tag and
probe also share the event: occupancy, period, detector region and, for close pairs, clusters. **Compare the probes of tight tags with those
of loose but not tight ones, separately for each class,** in simulation with truth and, where both parts are pure enough, in data.

Loose working points normally contain the tight ones. No event may be in both tables: shared events make the tables alike and hide a link
without any warning. So take the tight ones out of the loose table and keep one probe per event. The first command
prints the number of shared events and stops; the comparison then does not run, and exit code 1 says nothing about a link. `id` must name the
event (run and event number), not the row, and be written the same way in both tables: `1` and `1.0` count as different.

```
python3 -c "import csv, sys; a, b = ({r['id'].strip() for r in csv.DictReader(open(f))} for f in sys.argv[1:]); sys.exit(f'{len(a & b)} shared' if a & b else 0)" \
  probes_tight_tag.csv probes_loose_tag.csv && \
python3 <plugin root>/skills/hep-ml/scripts/domain_shift_report.py --reference probes_tight_tag.csv --target probes_loose_tag.csv \
  --features x0,x1,x2,x3 --weight-column weight --control-sample "probes of one class, tight against loose tag" --alpha 0.01
```

The column `weight` is 1 in the first comparison. Exit codes as for the sidebands above.

- With 2,000 probes and a hidden variable that enters the tag quality and one input (correlations 0.6 and 0.4), the call found the link in
  100 of 100 toys; it flagged 2 of 200 toys without a link. With the input at 0.25 it found 93 of 100, but 2 of 100 when the loose
  table still contained the tight probes.
- Never pool the classes: a looser tag has another purity, and the purity alone makes the samples differ. The pooled call flagged 100 of 100
  toys that had no link (purity 95% and 70%).
- **If a link is found,** remove its cause, for example by a minimum distance between tag and probe. Or test whether a measured common
  variable (occupancy, period) explains it: inside the class, in each bin of that variable with T tight and L loose probes, give the tight
  ones the weight L / (T + L) and the loose ones T / (T + L), and run the call again. With ten bins of equal size it flagged 0 of 200 toys
  whose link came from that variable, and 200 of 200 with a second link. If the call now passes, measure the efficiency in bins of the
  variable.
- Equal distributions of that variable in the two classes are another step, for the training only: they leave the difference between tight and
  loose inside a class as it is (200 of 200 toys still flagged).
- Probes have their own kinematics. Weight both classes to one spectrum in pT and angle for the training, so that the spectrum does not
  become a feature, and measure the efficiency in bins of these variables. Weights from background subtraction follow the rules for sWeights
  above.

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
