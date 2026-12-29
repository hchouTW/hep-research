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

This skill covers the classifier training, weight clipping and calibration, the ensemble over seeds, and bootstrap
resampling of data for the statistical uncertainty. Choosing the regularization, coverage and bias tests, and the
final binned result belong to hep-statistics.

## Input checks before training

Run `<plugin root>/skills/hep-ml/scripts/check_training_inputs.py` on the training table before any trainer (`.csv`, `.npz`, `.parquet` or
`.root`). It reports and changes nothing. Exit code 0: every requested check compared the whole table and found nothing; 1: something
was found; 3: nothing was found, but a check could not run or covers a part of the table only (`not_run` says which and why). Give `--group-column`, `--event-column` and the split; without them the checks that need them are `not-requested`.

| Finding | What it means | What to do |
| --- | --- | --- |
| `usual-default`, `far-spike` | -999, -1 or a like value stands for "not there" | Declare it with `--missing-values`; -999.9 also matches its float32 form, and `declared_without_rows` lists a declaration that matches nothing. For a BDT give it as `missing_values`; a network needs a fill value from the training split and an indicator |
| `repeated-extreme`, `repeated-value` | One exact value is far more frequent than the values next to it: clipping, a filled-in zero, a saturated channel | Look at its origin. If it is real (an isolation of exactly 0), declare it with `--real-values` |
| `constant`, `class-only` | A feature that does not vary, or does not vary within one class, such as a variable that only simulation fills | Remove it |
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
- **A split needs enough groups.** If the others together have 1.5 times as many, it can miss a value that whole groups share, and
  a difference that this could explain is not decided (`too-few-groups`, exit 3). In 20 toys per case with 100 rows per run and small run
  offsets, a feature moved by 1 standard deviation was found in none for 10 runs beside 50, in all for 20 beside 40; a move of 0.3
  in none for 20 beside 100, 3 for 30 beside 150, 16 for 40 beside 200. 10 runs beside 50 did show a move of 3 in all.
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

## Running a hyperparameter search

`<plugin root>/skills/hep-ml/scripts/search_hyperparameters.py` searches over `train_bdt.py`, `assets/train_classifier.py` or your
own program, records every trial, and tests the winner on events that no trial used. The configuration keys are in `--help`.

```bash
S="<plugin root>/skills/hep-ml/scripts/search_hyperparameters.py"
python3 "$S" plan    --config search.json --out-dir search_run             # tables, folds, list of trials
python3 "$S" run     --manifest search_run/search.json --jobs 4            # repeat it after an interruption
python3 "$S" collect --manifest search_run/search.json                     # every trial, failed ones too, and the winner
python3 "$S" confirm --manifest search_run/search.json --jobs 4            # winner against the reference
```

```json
{"trainer": "train_bdt", "events": "events.npz", "features": ["pt", "eta", "iso"], "label": "is_signal", "weight": "w",
 "group": ["run", "event"], "folds": 4, "nested": true, "outer_folds": 5, "seed": 1,
 "method": "random", "trials": 40, "objective": "auc",
 "ranges": {"max_depth": {"kind": "integer", "low": 2, "high": 7}, "learning_rate": {"kind": "log", "low": 0.02, "high": 0.3}},
 "fixed": {"n_estimators": 300}, "trainer_options": {"negative_weights": "abs-train-signed-eval"},
 "confirm": {"replicas": 5, "smallest_effect": 0.005}}
```

**The value of the winner is not its performance.** It is the largest of many noisy numbers, on the events that chose it. With no
signal at all the best of many trials still lies above an AUC of 0.5. `collect` therefore labels it `optimization-biased`. Quote
`performance` from `confirm`, which needs events that no trial used:

| Unused events | How | What the number describes |
|---|---|---|
| Outer folds | `nested: true` | The search procedure: each outer fold has its own search and may have another winner. Costs `outer_folds + 1` searches; all events are used |
| Test split | `split_manifest` with a split `test` | The selected point |
| Second sample | `confirm --confirm-data FILE`; no event in common with the searched table | The selected point |

Without them `confirm` ends with `incomplete`. New seeds do not replace them: they use the events that chose the winner again, and a BDT
without row or column subsampling gives the same model for every seed. `confirm` refuses replicas that are the same model.

**Verdict.** Winner and reference (default: the trainer's own defaults, so declare your present configuration as `reference`) are
each trained several times and compared by `compare_model_runs.py` on the unused events, with an interval for test sample and replicas:

- `better-than-reference`, `worse-than-reference`: the interval excludes zero.
- `no-better-than-reference`: it includes zero and excludes a gain of `smallest_effect`. Keep the reference. If the true gain is that
  large, this verdict is wrong with probability (1 - level)/2 (2.5% at the default level 0.95).
- `inconclusive` (exit 3): it includes both, or fewer than 10 effective groups are unused. This is no sign that the two are equal.

The interval is too narrow when the performance of one arm is skewed from replica to replica (hardly trained, or some trainings fail). Synthetic
networks and simulated scores, 5 replicas: 90 to 93% coverage at 95%, and an unstable winner of equal mean AUC was called better in 8% of the toys instead of
2.5%. Look at the `score_<replica>` of each training; train further or use 20 replicas, 10 did not repair it.

Set `smallest_effect` from what matters to the analysis before the search, not from the result. `detectable_effect` is the true gain
that is seen with 80% probability at `confirm.level`. It tells how many events a next test needs and decides nothing: a test that could have seen a
gain has not excluded it when the interval contains it.

**Only the first confirmation is a fresh one.** Each call with other events, or with another winner (a retried trial can change it), is registered
before it starts and keeps its number and verdict; `confirm` and `collect` list all. From the second on, all carry the label
`repeated-confirmation`, and number k uses the level 1 - (1 - level)/k. The probability of at least one false claim in k confirmations is then
at most (1 - level)(1 + 1/2 + ... + 1/k): 7.5% for two at 0.95. Report all of them, not the best. Scores whose record was removed give a
warning and count as a confirmation. A confirmation whose record and scores were both deleted is not noticed, nor one in another search folder.

**What `--confirm-data` checks.** It refuses a group or id of the searched table, compared by value (`007` and 7 are the same run). Case is ignored
(`Run1` and `RUN1`) unless two names of one table differ only in case; `not_checked` then says so. It counts the rows with the features and
label of a searched one. Values that repeat by chance (few possible values, rounding, no hits) do so inside the two tables too, so **copies are
refused only when they clearly outnumber the values that repeat inside the tables**: the limit is a probability of 0.001 [Proposal]. With
continuous features, ten copied events from ten groups reach it, or about 100 from one run. With 1% of 3,000 events written
twice in both tables, 100 copied events passed. Not checked in practice: a table with several equal rows
per event, or with one row for each channel of a run (at a noise of one count, one copied run of three passed). Use an `id` column or the original group names. What passes is in `identical_rows` and `not_checked` and is yours to explain. A copied event with
other features (calibration, rounding) and other names is not noticed.

Independent tables can be refused too. Known cases: more than ten rows follow from one discrete value of their group; one row for each
channel of a run with an integer signal, when the runs have a common offset (pedestal, temperature) or a few rows repeat inside a run. An `id`
column does not change that. If you know that the samples are independent, put both into one table and search with `nested: true`, or with
`split_manifest`: `{"train": [ids], "test": [ids], "groups": {id: group}}`, the second sample as `test`. Contents are not compared there.

The training samples of outer folds overlap, so their results vary together. The interval of a nested search is therefore widened by
sqrt(1 + K/(K-1)) for K outer folds. The factor follows from the corrected resampled t-test (Nadeau and Bengio, NIPS 12, 1999, p. 310: the
variance between J splits times 1/J + n2/n1, here with J = K and n2/n1 = 1/(K-1)). There it multiplies the variance between splits, and it can
be too large or too small; here it is applied to a bootstrap variance of the unused events, a [Proposal]. In toys without a gain it was
conservative: with 600 to 1,500 groups the interval excluded zero in 0.4% to 1.7% of the toys even without it (5% is nominal). With 300 groups
8 of 60 did so without it and none with it. It costs sensitivity; a test split or a second sample needs no such factor.

The verdict holds for this training sample and rests on AUC or RMSE, also when the objective is the Asimov significance or a user
command. For Asimov, `performance` also gives the significance on the unused events, with each cut chosen on the
other half of the groups; it scales with the yields of these events and has no uncertainty.

**Choices that matter**

- `group` names the columns whose rows belong together (run, event, simulation seed). Folds, outer folds and replicas follow whole groups.
- Halving (`method: halving`) saves budget by dropping points after few trees or epochs. It favours points that learn fast: a small
  learning rate can lose in an early round. Start with a budget at which the ranking already means something.
- A winner under `at_the_edge_of_its_range` asks for a wider range, in a new search with a new `--out-dir`.
- The unused events are used once. A second search tuned after looking at `confirm` needs new ones.
- The search reads the table it is given. Do not give it observed data of a blinded signal region ("Training on data and blinding" above).

**Batch.** `plan --chunk-size N` prints the command for `<plugin root>/adapters/batch-schedulers/batch_campaign.py plan`; submitting stays with
that tool and your approval, and the search folder must be visible from the nodes. Then `collect --campaign <campaign_dir>`; the adapter's
`merge` would add objectives up. Halving needs one campaign per round: `plan --round 1` after round 0 is collected, and so on. A chunk
without output counts as `missing` until it is run again or `--missing-as-failed` declares it failed. `confirm` is one call, or one job: with
300,000 searched and 300,000 unused events, 10 features, 2 replicas and one core 3 to 4 minutes and 1.1 GB; one million is not measured.
Ctrl-C and SIGTERM end the running trainings too; repeat the command to go on.

## Null and injection tests

In preparation: `<plugin root>/skills/hep-ml/scripts/weak_supervision_tests.py` tests whether a selection makes a bump, and what it can find. Until it is built, a valid call returns `incomplete`.

## OmniFold training tool

In preparation: `<plugin root>/skills/hep-ml/scripts/omnifold_train.py` trains the two reweighting steps and writes per-event weights. Until it is built, a valid call returns `incomplete`.
