# Running a hyperparameter search

What a search must respect in an analysis is in [ml-analysis-training-and-data.md](ml-analysis-training-and-data.md), "Hyperparameter search";
search strategies and budgets in general are in [training-at-scale.md](training-at-scale.md).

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
- The search reads the table it is given. Do not give it observed data of a blinded signal region
  ([Training on data and blinding](ml-analysis-training-and-data.md#training-on-data-and-blinding)).

**Batch.** `plan --chunk-size N` prints the command for `<plugin root>/adapters/batch-schedulers/batch_campaign.py plan`; submitting stays with
that tool and your approval, and the search folder must be visible from the nodes. Then `collect --campaign <campaign_dir>`; the adapter's
`merge` would add objectives up. Halving needs one campaign per round: `plan --round 1` after round 0 is collected, and so on. A chunk
without output counts as `missing` until it is run again or `--missing-as-failed` declares it failed. `confirm` is one call, or one job: with
300,000 searched and 300,000 unused events, 10 features, 2 replicas and one core 3 to 4 minutes and 1.1 GB; one million is not measured.
Ctrl-C and SIGTERM end the running trainings too; repeat the command to go on.
