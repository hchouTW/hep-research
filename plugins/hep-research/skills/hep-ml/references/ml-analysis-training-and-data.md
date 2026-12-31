# Training choices: hyperparameters, inputs, training on data, weak supervision, ML unfolding

Part of [ml-analysis.md](ml-analysis.md), the hep-ml entry reference for machine learning in an analysis
(read its splits and metrics first). Citations give arXiv identifiers looked up on INSPIRE-HEP or arXiv on
2026-10-13; they point to the method, not to a validated recipe for any experiment.

## Hyperparameter search

Search with the analysis metric, not the training loss alone, and with folds that respect the grouping key (grouped
k-fold, `make_grouped_splits.py --folds K`): an ungrouped search selects configurations that exploit leakage. When the
selected model's performance is also reported, use nested cross-validation (an inner grouped search inside each outer
grouped fold) or a test split never used in the search. Seed every trial, record all trials, and confirm the winner
with more seeds ([reproducibility.md](reproducibility.md), [ablation-and-design-review.md](ablation-and-design-review.md));
budget-saving strategies are in [training-at-scale.md](training-at-scale.md).
`scripts/search_hyperparameters.py` runs such a search: [hyperparameter-search.md](hyperparameter-search.md).

## Validate the inputs before training

Before a simulation-trained model is trained, compare every input feature between data and simulation in a control
region (shapes, correlations between pairs, out-of-range and default values such as -999 or zero-filled missing
objects). A feature the simulation mismodels becomes a model the simulation mismodels, and a domain-shift check after
training cannot say which input caused it. Drop, correct or carry as a nuisance any input that fails, and record the
comparison with the training record.

## Training on data and blinding

Weakly supervised and data-driven methods train on data, so the training itself can unblind. Classification without
labels (CWoLa: a classifier trained to separate two mixed samples, for example a signal region and a sideband;
Metodiev, Nachman & Thaler, JHEP 10 (2017) 174, arXiv:1708.02949, read 2026-10-14) and CATHODE (a density estimator
trained outside the signal region, interpolated into it and used to sample background, then a classifier of data
against those samples; Hallin et al., PRD 106 (2022) 055006, arXiv:2109.00546, read 2026-10-14) both look at
signal-region data; DCTR (a classifier-based full phase-space reweighting, also used to tune simulation to data;
Andreassen & Nachman, PRD 101 (2020) 091901, arXiv:1907.08209, read 2026-10-14) does when it is trained on data.
Before such a training, the blinding policy (hep-measurement) must say which data the training may see, and the training,
selection and test samples must keep the signal region's results hidden until unblinding: k-fold over the signal
region with the score of each event from a model that never saw it, no hyperparameter tuning on the signal region,
and checks run first on sidebands or on simulation with an injected signal. Record what data the model saw in the
training record.

**Freeze before training.** Before the first training run, write a `decision_record`
(`contracts/schemas/decision_record.json`) that fixes the training set-up:

- `category`: `"other"` (the closed list has no ML category);
- `decision`: the labels, the features (and any variable deliberately excluded, such as the resonance mass), the
  training domain (which samples and regions the training may see) and the SHA-256 of the split manifest file;
- `artifacts`: the split manifest as `{ref, sha256}`, with the same file SHA-256;
- `seen`: bound to the analysis's exposure record: `through_seq` = the number of entries that existed at decision
  time, `entries_sha256` = the canonical SHA-256 of exactly those entries.

Check it with `python3 contracts/lineage.py decision <record> --exposure <exposure record>` (exit 0 = the binding holds;
it also prints the exposure at decision time, which should be `unexposed` for a training that must not see the signal
region). Later appends to the exposure record keep the binding; an edited history, a `seen` that leaves out entries
dated before the decision, or a decision dated before entries it counts fail. It also opens each `artifacts[].ref`
(relative to the record's folder, or to `--artifacts-root DIR`) and fails when the file's SHA-256 differs or the file
is missing (`lineage.artifact_mismatch`, `lineage.artifact_missing`). It does not read the `decision` text: check that
the SHA-256 written there is the one in `artifacts`, and refuse a split that no longer matches. A changed split, feature list or training domain is a
new decision record (`supersedes` the old one), not an edit. Example: `assets/pretraining-decision.example.json` with
`assets/pretraining-exposure.example.json` and `assets/pretraining-split.example.json` (synthetic).

## Weak supervision and anomaly detection

- **CWoLa (classification without labels):** train on two mixed samples with different signal fractions. If the
  features of signal and background have the same distribution in both mixtures, the optimal mixed-sample classifier
  is optimal for signal versus background (Metodiev, Nachman, Thaler, JHEP 10 (2017) 174, arXiv:1708.02949; see
  also Komiske et al., PRD 98 (2018) 011502, arXiv:1801.10158). The assumption is the method: test it.
  Efficiencies from such samples: [data-strategy.md](data-strategy.md), "Contaminated control samples".
- **Resonant searches:**
  - **CWoLa hunting:** signal region against sidebands in mass (Collins, Howe, Nachman, PRL 121 (2018) 241803,
    arXiv:1805.02664). Requires features independent of mass for the background; otherwise it manufactures a bump.
  - **CATHODE:** learns the background density in the sidebands, interpolates it into the signal region, samples
    it, and classifies data against the samples (Hallin et al., PRD 106 (2022) 055006, arXiv:2109.00546).
  - **CURTAINs:** transforms sideband events into the signal region with a conditional flow (Raine et al., Front.
    Big Data 6 (2023) 899345, arXiv:2203.09470).
  - The LHC Olympics 2020 report compares methods on common benchmarks (Kasieczka et al., Rep. Prog. Phys. 84
    (2021) 124201, arXiv:2101.08320).
- **Validation required:**
  - injection tests over a range of signal fractions, including zero (no false bump);
  - k-folding so no event is selected by a model trained on it;
  - background-only closure with the full selection;
  - look-elsewhere treatment, handed to hep-statistics.
  `weak_supervision_tests.py` runs the first three: "Null and injection tests" below.
- **Density-based anomaly detection:** ANODE learns the data density in the sidebands and interpolates it into the
  signal region to form a data-to-background likelihood ratio; its authors report robustness against systematic
  differences between signal region and sidebands (Nachman & Shih, PRD 101 (2020) 075042, arXiv:2001.04990, abstract
  read 2026-10-14). CATHODE (above) samples from such a density and classifies. Every weakly supervised method depends
  on its background-modelling assumption (features independent of the resonant variable, or a correctly
  interpolated density): test it with injection at zero signal and with features correlated with the mass.
- **Unsupervised (background-only) anomaly detection:** train on background or on data dominated by it, score
  departures; validate on background only (no false excess after the full selection) and with injected signals of
  several types and sizes, because sensitivity depends on what the score rewards.
- **Autoencoder anomaly scores** reward low complexity: they flag events that are hard to reconstruct, not events
  that are rare, so a simple signal can score as "normal". Define what "anomalous" means against a background model
  before trusting a reconstruction-error cut.

## Null and injection tests

`scripts/weak_supervision_tests.py` repeats a selection that was trained on data-like samples (CWoLa hunting) many times and answers two questions:
does it make a bump without signal, and which signal does it find? It runs on simulation or on recorded sidebands with a window inside them,
never on data of a signal region.

```bash
python3 <plugin root>/skills/hep-ml/scripts/weak_supervision_tests.py --background background.npz --signal signal.npz \
  --config search.json --out-dir null-tests --jobs 8 --status synthetic
```

```json
{"features": ["tau21", "tau32"], "resonant_variable": "mjj", "range": [2500, 4500], "signal_region": [3300, 3700],
 "background_function": {"family": "expo-poly", "order": 2}, "background_sample": "simulation",
 "events_per_run": 20000, "selected_fraction": 0.01,
 "classifier": {"train_bdt": {"folds": 5, "backend": "xgboost", "objective": "auc",
   "hyperparameters": {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [50]}}},
 "injection": {"fractions": [0.005, 0.01, 0.02, 0.05], "runs": 50}}
```

**Your own selection** goes in as `"classifier": {"command": "python3 train.py {events} {scores}"}`. It reads a table with `row`, `event`, the features, the
resonant variable and `in_signal_region`, and writes `row`, `score` and `fold`. Make the folds from `event`. The command runs
without a shell.

**Always write the column `fold`.** Without it, or with one fold only, even a good chain mostly ends as `fold-offset` with up to 200 runs (in normal toys without any offset 88% of the tests with 100 runs,
71% with 200, 19% with 500): the tool can only make one cut on all scores, and it passes this only when the runs exclude an offset between the folds. A bump is still found. To avoid it, add the column. It must name the model that
scored the row. Folds that depend on the resonant variable are refused, because they hide a bump. Other wrong labels, for example shuffled ones, cannot be seen: the offset stays, and may be called `sculpting` or pass. For a score that was trained on
other data, any label with several values will do, for example `event` modulo 5.

**Record.** Copy the block `anomaly_validation` of the output into the run summary of the training under this name, then run `scripts/write_ml_artifact.py`.

**What one run does.** Train signal region against sidebands, score each event by a model that has not seen it, keep the same fraction of events in
each fold, fit the sidebands and compare the signal region with them. The local z is the signed root of the likelihood ratio.

**How to read the verdict:**

| `reason` | Meaning | What to do |
| --- | --- | --- |
| `background-model` | The fit alone makes a bump or a hole: random events show it too | Another `background_function` or `range`. Nothing is known about the selection yet |
| `no-k-folding` | Features that know nothing of the mass still give a bump | Score each event by a model that has not seen it; keep the mass and the region out of the score |
| `fold-offset` | One cut on the scores of all folds: an offset between folds makes a hole, or cannot be excluded | Same fraction in each fold: write the column `fold` |
| `sculpting` | The selection makes a bump, or a hole, without signal | Decorrelate or drop the feature that follows the mass ([decorrelation](ml-analysis-decorrelation-and-systematics.md)) |
| `random-sign-sculpting` | A bump in some runs, a hole in others: z spreads more than with features that know nothing of the mass, and this matters more than its mean. The noise of a run decides which side the classifier prefers | As for `sculpting`. Until then a local significance is too large |
| `random-cut` | Most kept events were drawn at random from equal scores, so the classifier was hardly tested | Scores with more different values; check that it learned anything |
| `too-little-power` | Nothing was found, but the test was too weak to say so | More runs; the output says how many |
| `no-bump-found` | Passed: a mean shift of `smallest_shift_found` upward, or a spread of `smallest_spread_ratio_found` times that of the reference, would have been found. No power is stated for a hole; a clear one is named | Then read the injections |

- **Number of runs.** With the defaults about 90 runs are needed: 55 for a shift of the mean z by 0.5, 90 for a spread 1.6 times that of the reference. Smaller ones need more: a pass with 100 runs says
  nothing about a spread 1.4 times as large. A sample of simulation cut into
  disjoint subsets often gives fewer; a generator (`"generator": "make_toys {seed} {out}"`) gives as many as you like.
- **No bootstrap.** A classifier recognizes the copy of an event that it was trained on, and that makes a bump. Equal rows are refused. If you
  cannot avoid resampling, name the original event in `event_column`: its copies then stay in one fold. Smeared or rounded copies are not noticed.
- **The spread of z is not 1.** Scores of different folds are correlated: in the toys below it was 1.10 to 1.19 instead of 1. The tool takes the width from runs with
  permuted features. Never calibrate on the null runs of your own chain: that hides the bump they are there to show.
- **Injection.** `smallest_useful_fraction` is the smallest fraction of your list from which on the median z reaches `target_z` and is higher than without
  the cut. It holds for this signal, these features and this number of events only. Injected events are drawn from one signal file, so the runs share some.
  The null runs cannot see sculpting that starts only when there is signal to learn from: background that looks like the signal is then kept too, and `z_after` counts it as signal. So the kept background alone
  is fitted as well (`background_alone`), and a note appears when its mean z is above zero.
- **`correlation_stress`** adds a declared dependence on the mass to one feature and shows the false bump that it would make. It is linear only.
- **Local significance only.** Trials over mass windows, cuts and models belong to hep-statistics.
- **Not covered:** event weights; sidebands for the training that are narrower than those of the fit (use a command); a background estimate from a template
  instead of a fit. The null runs test the selection as configured: a search tuned afterwards needs new ones.
- **What the toys gave** (synthetic; falling mass, 10,000 events per run, 5% kept, five features, 5 folds, 50 trees, exponential fit):

  | Case | Runs | Result |
  | --- | --- | --- |
  | Features independent of the mass, depth 3 | 500 | passed; mean z -0.06 +- 0.05 |
  | The same, depth 1, with the column `fold` | 500 | passed; mean z -0.01 +- 0.05 |
  | The same, depth 1, one cut on all scores, 6 seeds | 200 each | 6 of 6 inconclusive, `fold-offset`; reference -0.29, -0.46, -0.35, -0.40, -0.27, -0.21 (+- 0.08) |
  | The same, two more seeds | 500 each | `fold-offset`; reference -0.23 and -0.15 (+- 0.05). Both are stored z judged again, not new runs; the second (null -0.24 +- 0.05) is from a review, where an earlier version called it `sculpting` |
  | One cut on all scores, and one feature follows the mass (slope 0.5) | 200 | failed, `sculpting`: mean +0.67; found in 95% of redrawn tests with 50 runs |
  | Spectrum with a turn-on, first-order exponential | 200 | inconclusive, `background-model`: +1.7 for random events |
  | One feature follows the mass with a slope of 0.5 sd per sd | 100 | failed, `sculpting`: mean +0.95, 22% of the p-values below 0.05 |
  | The same with a slope of 0.2 | 100 | not found |
  | One feature shifted so that region and sidebands have nearly equal means, linear classifier, 5 seeds | 200 each | 5 of 5 failed, `random-sign-sculpting`: spread 1.23 to 1.48 times that of the reference. Of redrawn tests with 100 runs 19% passed |
  | Random scores in all series (false alarms) | 400 tests of 100 | 6 failed (1.5%) |
  | Linear classifier, features independent of the mass (false alarms) | 250 tests of 500 | 0 failed |
  | Trained on the events that it scores | 100 | failed, `no-k-folding`: +12 |
  | Signal of 1, 2, 4, 8% of the background in the signal region | 200 each | median z 0.3, 0.7, 1.4, 2.7 before and 0.7, 2.0, 4.2, 9.0 after the cut |

  500 runs took about 13 minutes with 4 processes. 5,000,000 background events (100 runs) took 4 minutes and at most 0.9 GB per process.

## ML unfolding (training side)

**OmniFold** unfolds in full phase space by iterative classifier reweighting (Andreassen et al., PRL 124 (2020)
182001, arXiv:1911.09107):

- **Step 1:** reweight simulation at detector level to data.
- **Step 2:** pull the step-1 weights back to particle level. Train a particle-level classifier between the
  generator carrying those weights and the generator with the previous iteration's weights; this turns per-event
  weights into a function of particle-level features. Push those weights forward to the next iteration.
- **Iterations:** the number of iterations acts as the regularization.

- **Unmatched events:** simulated events that pass the particle-level selection but not the detector-level one
  (inefficiency) and the reverse (fakes, events with no particle-level match) must enter the iterations explicitly;
  the unfolded result is otherwise biased by the simulation's efficiency and fake rate. State how they are handled.
- **Prior dependence:** the result depends on the starting simulation at finite iterations; repeat with a reweighted
  or alternative generator as the prior and carry the difference.

This skill covers the classifier training, the ensemble over seeds, and bootstrap resampling of data and simulation. Choosing the
regularization, coverage and bias tests, and the final binned result belong to hep-statistics
([unfolding](../../hep-statistics/references/unfolding.md)). What the published measurements chose is collected in the practical guide
(Canelli et al., Eur. Phys. J. C 86 (2026) 106, arXiv:2507.09582), summarized in [omnifold-training.md](omnifold-training.md).

## OmniFold training tool

`<plugin root>/skills/hep-ml/scripts/omnifold_train.py` trains these steps with XGBoost or the network trainer and writes per-event weights for
every iteration: [omnifold-training.md](omnifold-training.md).

## Input checks before training

Run `<plugin root>/skills/hep-ml/scripts/check_training_inputs.py` on the training table before any trainer (`.csv`, `.npz`, `.parquet` or
`.root`). It reports and changes nothing. Exit code 0: every requested check compared the whole table and found nothing; 1: something
was found; 3: nothing was found, but a check could not run or covers a part of the table only (`not_run` says which and why). Give `--group-column`, `--event-column` and the split; without them the checks that need them are `not-requested`.

| Finding | What it means | What to do |
| --- | --- | --- |
| `usual-default`, `far-spike` | -999, -1 or a like value stands for "not there" | Declare it with `--missing-values`; -999.9 also matches its float32 form, and `declared_without_rows` lists a declaration that matches nothing. For a BDT give it as `missing_values`; a network needs a fill value from the training split and an indicator, which `assets/train_classifier.py --missing-values` makes |
| `repeated-extreme`, `repeated-value` | One exact value is far more frequent than the values next to it: clipping, a filled-in zero, a saturated channel | Look at its origin. If it is real (an isolation of exactly 0), declare it with `--real-values` |
| `constant`, `class-only` | A feature that does not vary, or does not vary within one class, such as a variable that only simulation fills | Remove it. The trainers call a column of floats constant when its range is below 1e-14 of its largest value, so subtract an offset from large numbers (times in ns since 1970) first; a constant that carries single-precision rounding still varies |
| `implausibly-strong` | One feature alone separates a class (AUC of at least 0.99) | Find out how it is computed. Truth information, or a selection that differs between the classes, is the usual cause. For a feature that is this strong for a known reason use `--accept-features`; the report lists it |
| `separates-without-order` | One feature alone separates a class, but not by large or small values: a particle code, or a value near zero against values far on both sides. Its rank AUC can be 0.5 | As above |
| `equal-features-under-different-events` | One event under several ids, which every split by id lets through | Remove the copies, or give them one id |
| `event-in-several-groups`, `group-in-several-splits` | The group is not the unit that carries the correlation, or the split breaks it | Choose the group again, then split again |
| `permuted-labels-are-learned` | An event with one id is in several groups, so that it is in the training and the test folds, and a classifier learns its random label. `event-in-several-groups` names the events; this check shows what they are worth | As above |
| `split-recognized-from-features` | The splits do not have the same distribution. A split by time does this for a good reason | Split again, or state the difference |
| `source-recognized-from-features` | Files of one class and one process differ: another generator setting, calibration or selection | Settle which file is right before training on both |

- **Permuted labels are permuted by whole group** when each group has one class, and otherwise by whole event over the sample. A permutation
  within groups keeps the class fraction of each group, so a clean table then gives an AUC above 0.5.
- **Files are compared only within one class and one declared process** (`--process-column`). Without it the comparison is reported and does
  not enter the verdict, since files of different processes differ for good reason.
- **Declare the group for the split and source tests.** With rows as units, the offsets of single runs look like a difference between the
  splits. A file that is itself the group cannot be judged.
- **A split needs enough groups.** If the others together have 1.5 times as many, it can miss a value that whole groups share. A difference is
  then a finding only if it is also larger than when the whole groups of the table are dealt out again at random
  (`condition_for_few_groups`: `permutation`). At a level of 5% a flag shared by 10% of the runs was a false finding for 10 runs
  beside 50 in 4.2% of 2,000 toys (14% without this condition). With 100 rows per run, small run offsets and a level of 1%, a move of 1
  standard deviation was found in 100 of 100 toys, one of 0.3 in 78 for 10 runs beside 50 and in 99 for 20 beside 40.
  - Below 8 effective groups in a part nothing is decided (`too-few-groups`, exit 3): 5 runs show no difference, however large.
  - It assumes that nothing but chance decided which group went where. Folds and fractions of `make_grouped_splits.py` keep the level: 0.2% to 4.5% false
    findings at 5% in 11 cases; their balancing makes the test find less, not more.
  - Parts whose groups differ much in size (files with long and short runs, a split by time) can exceed the level if whole runs share a value. With a flag in
    10% of the runs and no difference, 12 runs of 120 rows beside 60 of 30 were a false finding in 10% of 2,000 toys at a level of 5%, 12 of 200 beside 60 of 15
    in 13%, as many as without this condition; 12 of 30 beside 60 of 120 in 3%. From a ratio of 2 of the mean sizes on, `group_size_ratio` and
    a note say so: look for a value shared by the few largest runs before you act on the finding.
  - Above 2,000 held-out groups, or a level per test below 0.00025, a wider condition is used (`missed-groups`), which ends as `too-few-groups` more often.
    Near these limits a test takes up to a minute if it finds something or the table has more than a million rows.
- **What the permuted labels do not see:** a copy under another id. It gets a label of its own, so the AUC stays 0.5 even for a table given
  twice. Exact copies under other ids are found by the check `duplicates`.
- **One file for a class and process** cannot be compared with anything; `not_in_verdict` names it. If that holds for all of them, a comparison
  asked for with `--source-column` is incomplete.
- **Rows without a split:** with more than 1% of them the split check counts as incomplete, although it compares the others; fewer are
  named in `not_in_verdict`.
- **Exit code 0 with the verdict `values-to-check` is not a clean table.** Some values stand out, but a rule lets them through because ordinary
  features have them too. They are no findings; `values_to_check` lists each with its share, the reason and the two options that declare it:

  | Reason | Ordinary case | Default that looks the same |
  | --- | --- | --- |
  | `charge-or-flag` | -1 beside 1 without 0 (a charge) | -1 for "none" in a count that starts at 1, or in a flag |
  | `code-or-parameter-point` | A far value among fewer than 50 repeated ones: a mass point, a particle code | 50 in a jet count that starts at 1 |
  | `whole-numbers` | A frequent count | One value filled into a feature of many whole numbers |
  | `many-values-repeat` | 0, 1/2 or 1 in a ratio of counts | 0 filled into such a ratio |
  | `negative-among-counts`, `nines-near-the-range` | A code -2; 999 in a feature that reaches 957 | The same values for "not there" |

- **What the rates are** (100 toy tables per setting, 20,000 rows). 1 to 8 default values at 2% or 5% of the rows each, inside or outside the range of a
  continuous feature: all were findings. -1 in a count that starts at 1, an extra 0 in a ratio of counts, and a value inside many whole numbers,
  at 2% or 10%: never a finding, always listed. Ratios of Poisson counts with eight pairs of means from 3/5 to 50/60, and the fraction of
  used hits, without any default: no finding, but a listed value in 42% to 100% of the tables (2,000 rows: 0% to 100%).
- **Ordinary features that are findings.** An isolation of exactly 0 in a continuous feature, or a real saturation: declare them with `--real-values`.
- **Few groups.** If each group has one class, `implausibly-strong` and `separates-without-order` count groups, not rows, and also the number of
  features. With 10 or fewer groups per class even a label copy cannot be told from a run offset: the feature is then in `may_be_chance`, exit
  code 3. With 20 per class it was a finding in all toys. `class-only` counts groups in the same way for a feature that hardly varies within a
  group, such as a flag per run: with few runs one class can have one value by chance. Something that varies within the runs of one class and is
  constant in the other is a finding with two runs already. Without `--group-column` the tool cannot know this, and takes run offsets for leaks.
- **Large tables.** Above `--max-probe-rows` (20,000) the permuted labels use a random sample of whole events; `sampled` says so.
- **False alarms.** The split and source tests share an error rate of `--alpha`, 5% by default. In toys with 40 to 2,000 groups, 4% to 7% of
  clean tables were flagged; with rows as units instead of the 40 runs it was 57%. The other checks flagged none.
  1,000,000 rows with 20 features take about 40 s and 1 GB.
- **Not covered:** a copy under another id that is not exact (rounded, in single precision, shifted by 1e-9); a leak that only a combination of
  features shows; a feature whose classes alternate within 1% of its rows; and a default inside the range of a feature of small whole numbers, of one with
  fewer than 50 distinct values (cos theta in steps of 0.05), or of a rounded one where it is less than `--spike-ratio` times as frequent as
  its neighbors. An empty report is no proof of a clean table.
- Do not run it on observed data of a blinded region: it prints values and fractions of the features.
