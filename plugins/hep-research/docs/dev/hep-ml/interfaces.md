# Interfaces, version 11

Version 11 (FIX-11): the metrics of a regression of `train_bdt.py` use the signed weights and can be null (I2); see "Domain model and outputs of FIX-9". No new key.

Version 10 (FIX-9, all optional): `spread` and `alone` in the domain model, `domain_warnings` (I7), `mean_bias_signed_weights` and text labels of `train_bdt.py`, `writer.run_verdict`; see "Domain model and outputs of FIX-9".

Version 9 (FIX-7, all optional): labels and calibration warnings in the sidecar (I3), who writes `status` (I2), labels and biases in the calibration file (I8), `working_point_column` of `score_systematics.py`.

Version 8 (FIX-8, all optional): the precision of the scores (I3, I7), `stored_as` of a set table (I7), `assignment` in every mode of `make_grouped_splits.py` (I4).

Version 7: lane H is merged. It is a consumer of I1, I4, I7 and I9; `omnifold_train.py` adds no interface and needs none of the parts that version 5 took out.

Version 6: `one_population` in the split test (I5; FIX-5); the parts for lane L are back (I3), and so are the page section and the tool of lane K. Additions only.
`weak_supervision_tests.py`: `--config` and `--out-dir` are required. `--background` is required unless the configuration has a `generator`; `--signal` only with
`injection`. The stub of S1 required all four, so every call that was valid then still is.

Version 5 (after JN-6): the parts for the parked lanes H, K and L are out (`score_pair_problems`, the file of another tool, their page sections); every other part is built,
no script is a stub. One function for sentinels, `table_reader.sentinel_forms`.

Additions after the joins JN-1, JN-3 and JN-7, all optional: `nulls_allowed` (I1), case rule and `ids_without_group` (I4), standard output of `apply_bdt.py` and `training_events` (I3), `decorrelation` keys (I2), forms of a sentinel (I7).
Version 4: the reader accepts what the tools read before (unnamed columns, other suffixes, I1; O1), a sentinel also matches in single
precision, names of the indicators, `parameterization` (I7; D1, D2).
Version 3: a `hash` record in a manifest is verified (I4; producer O2, consumer B2). No valid manifest changes.
Version 2 (before any lane that uses them started): a null in `read_cells` comes back as `None` (I1); lane B2 writes `folds.validation_salt`
(I2); class probabilities of other tools are `probability` (I3); rows with a non-finite particle at inference and 0/1 masks (I7).

Early part, written at T0 for lanes A, N1 and N3. S1 completes the table (I1, I3, I4, I7 to I9 and the rest of I2) and
adds one fixture and one test per interface. An optional field may be added at any time; any other change goes through
the orchestrator ("Changing an interface" in the task file).

## I2, part of lane A: additions to `run_summary.json`

Existing fields keep their names and meaning. All numbers are finite JSON numbers.

| Field | Type | Meaning |
| --- | --- | --- |
| `folds.key_columns` | list of strings | The columns of `event_number`, in the order in which they are hashed |
| `folds.key_forms` | object, column to `"integer"` or `"text"` | The form to which each key column was brought before both hashes |
| `folds.method` | string, as before | `event number mod K` or `sha256(event key) mod K`, with K as a number |
| `weights.training.scale` | object | `option`: `"mean-one"` or `"none"`; `factor_per_fold`: list of K numbers, the mean \|w\| by which the training weights of the fold were **divided**, after class balancing, if any; 1.0 with `none` |
| `weights.class_balancing` | `"none"` or `"equal-sum"` | Existing field, now with a second value |
| `weights.training.class_factors_per_fold` | list of K objects `{"signal": x, "background": y}`, or null | The factors by which the weights of each class were **multiplied** before the division above; null with `none` |

Order for one fold: policy for negative weights, class factors, division by the mean |w|, rounding to float32.
The fold index is the test fold k; the model is the one that never saw fold k. Early-stopping weights take the same
factors. `write_ml_artifact.py` must accept the summary as before.

## I5: split test of `scripts/domain_shift_report.py` (lane N1)

```python
split_test(Xr, wr, gr, Xt, wt, gt, *, alpha, seed, classifier="logistic", pairs="all", same_group_kind=True, one_population=False) -> dict
```

- `Xr`, `Xt`: float arrays, rows by features, finite. `wr`, `wt`: non-negative weights. `gr`, `gt`: one group label per row
  as stored, or None for ungrouped rows (each row is a group).
- `alpha`: error rate of this test alone. The caller does the halving. `seed`: integer; the same inputs and seed give the same result.
- `classifier`: `"logistic"` or `"bdt"` (needs the extra `bdt`). `pairs`: `"all"`, or a list of pairs of feature indices.
- `same_group_kind`: a label that occurs in both samples goes to the same side in both. False when the two group columns
  name different kinds of group. False also asks for the test for missed groups (below) at every ratio of the numbers of groups; pass true when
  both samples have groups of one kind. `correct_inputs.py` takes it from the user, default: true if both tables name the same group column; its
  record states the value used.
- `one_population`: the groups of both arguments are for certain draws from one population, such as two parts of one table; not for simulation
  beside data. Needs `same_group_kind=True`, otherwise `InputError`. Adds the key `condition_for_few_groups`: `permutation`, `missed-groups` or
  null (not needed, or no test). `p` and `critical_auc` include the permutation. With `permutation` also `permutation_draws` (integer; null if
  there are too few ways to deal), and, if the mean group sizes differ by a factor of 2 or more, `group_size_ratio` (number) and
  `group_size_note` (text).
- The reference is class 0, the target class 1; AUC = P(score of target > score of reference), ties count half.

| Returned key | Type | Meaning |
| --- | --- | --- |
| `status` | `"ok"` or `"not-run"` | Whether the test is valid |
| `reason` | null, or `"too-few-groups"`, `"too-few-rows-per-column"`, `"not-converged"`, `"too-many-pairs"`, `"missing-dependency"` | Set exactly when `status` is `"not-run"` |
| `rejects` | bool, or null when not run | The verdict at `alpha`, one-sided (AUC above 0.5) |
| `auc`, `auc_se` | number or null | AUC on the test half; its standard error, the root of V_r + V_t |
| `t`, `dof`, `p` | number or null | Statistic, Welch-Satterthwaite degrees of freedom, one-sided p-value; `t` and `dof` are null at zero variance, `p` is then 0 (AUC above 0.5) or 1 |
| `perfect_separation` | bool | Both variance terms are zero and the AUC is 1 |
| `n_test_groups` | object `{"reference": n, "target": n}` | G_r and G_t |
| `n_train_rows`, `n_columns` | integers | Size of the fit |
| `critical_auc` | number or null | The smallest AUC that rejects at `alpha` with this standard error and these degrees of freedom (power input) |
| `classifier`, `alpha`, `seed` | as given | |

Optional keys (N1, reviews 1 and 2): `n_eff_test_groups` and `n_train_rows_per_sample`, objects like `n_test_groups`, with the effective number
of test groups (1 / sum of the squared weight shares) and the training rows of each sample; `reason_detail`, text or null, what was found, what is
needed and what helps. `too-few-groups` also covers too few effective groups or degrees of freedom, and a critical AUC of 1 or more: such a test
could not reject. `auc`, `auc_se`, `dof` and `critical_auc` may then have values, while `rejects`, `t` and `p` are null. So a consumer reads
`status` first and never takes a test that did not run as "no shift".
Test for missed groups (FIX-2): `too-few-groups` also when one sample has at least 1.5 times the effective groups of the other, or is the only one
without groups, or the groups are of different kinds, and groups that the smaller sample missed could explain the difference. `p` is then the larger of
both p-values at every level.

A test that cannot run is returned as `"not-run"`; it is no exception. Bad input (shapes, non-finite values, negative
weights, unknown option) raises `ValueError`. Every key is always present. No value is NaN or infinite.

## I6: per-event scores for `scripts/compare_model_runs.py` (lane N3)

`--baseline-events FILE --variant-events FILE [--metric auc|rmse]`, each file `.npz` or CSV with a header, one row per test event:

| Column | Needed | Meaning |
| --- | --- | --- |
| `id` | yes | Event id, unique, compared as text |
| `label` | yes | 0 or 1 for `auc`, the numeric target for `rmse` |
| `weight` | no, default 1 | Signed physical weight |
| `group` | no, default each row | Group of the test sample (run, event); compared as text |
| `score_<seed>` | at least 2 columns | Score of the model trained with this seed; `<seed>` is any text |

- Both files hold the same ids; rows are matched by id, in any order. Label, weight and group must agree. Otherwise exit 2.
- Seeds are paired when both files have the same set of seed names; otherwise the seed part is that of two independent arms.
- `auc` is higher-is-better and `rmse` lower-is-better; `mean_difference` is positive when the variant is better.
- Output, besides the present fields: `uncertainty` `{"test_sample_variance": , "seed_variance": , "dof": , "n_groups": , "n_seeds": , "resamples": }`
  and `comparison_kind`: `"per-event"` or `"seed-scores"`. The interval is Student-t with Welch-Satterthwaite degrees of freedom.
- Seed scores alone: a verdict for an interval that excludes zero starts with `seed-difference-only`.

---

# Rest of the table, written by S1

**How to use it.** Each interface has a fixture in `tests/skills/hep_ml/fixtures/interfaces/` and a check in
`tests/skills/hep_ml/interface_checks.py`. A check returns a list of problems; an empty list means that the file or call fits.
The producer and every consumer call the same check in their own test module:

```python
from tests.skills.hep_ml import interface_checks as checks
self.assertEqual(checks.scored_sample_problems(path), [])
```

`test_interfaces.py`, `test_interfaces_bdt.py` and `test_interfaces_torch.py` run every check on its fixture and on a broken
variant of it, and on the real producer as soon as that is merged.

**General rules**

- JSON is strict: no NaN, no infinity. A value that does not exist is null; "optional" means that the key may be absent.
- Hashes are written `sha256:<64 hex digits>`, except the present field `split_manifest_sha256` of `train_bdt.py`, which has no prefix.
- Text files are UTF-8. A CSV file has a header row, `,` as separator, and numbers written with `repr`, so that a float64 survives.
- Exit codes and run statuses of every script: `core/status.py`. 0 `ok`; 1 `failed` or `refused`; 2 `rejected`; 3 `incomplete`,
  `not-run` or `missing-dependency`. No script is a stub any more.
- An error of a function is an exception (below); the script turns it into the exit code.

## I1: `assets/table_reader.py` (lane O1)

```python
table_columns(path, *, tree=None) -> list[str]
read_table(path, columns=None, *, as_stored=(), dtype="float64", tree=None) -> dict[str, ndarray]
iter_table(path, columns=None, *, as_stored=(), dtype="float64", chunk_rows=100_000, tree=None, nulls_allowed=()) -> iterator of such dicts
read_cells(path, columns=None, *, tree=None) -> dict[str, list]
```

| Argument | Meaning |
| --- | --- |
| `path` | The format follows the suffix: `.csv`, `.npz`, `.parquet` and `.root`. Every other suffix (`.txt`, `.dat`, none) is read as CSV, as the tools did before; a file that is no text is refused with that hint |
| `columns` | The wanted columns, also the order of the result; null: all |
| `as_stored` | Columns that come back as stored: ids, event numbers, groups, class names |
| `dtype` | Float or integer type of all other columns, for example `"float32"`; any other type is refused. An integer type is read exactly (2^53 + 1 keeps its last digit); 1.7, `nan` or a number outside the type is refused |
| `chunk_rows` | Largest number of rows of a chunk; null: one chunk. The first chunk comes also for a table without rows |
| `tree` | Name of the tree of a ROOT file; refused for `.csv` and `.npz` |
| `nulls_allowed` | `iter_table` only (JN-1): columns of `as_stored` in which a null is an empty cell: NaN in a float column; otherwise `""`, and the other values of that chunk as text, so the type can differ between chunks. A null flag, and a null in any other `as_stored` column, is refused |

- First axis = rows, the same length for every column. An `.npz` array may have more axes (rows × particles × features).
- `as_stored`: CSV gives text exactly as in the file. Arrays keep their type: text (`U`), integer (`i`, `u`), float (`f`), bool (`b`).
  Never through float: `007` stays text and 9007199254740993 keeps its last digit.
- A list column (Parquet, ROOT) comes back as an object array with one float array per row. It is not padded.
- `read_cells` returns Python lists of the stored values and needs only the standard library for CSV.
- Unnamed CSV columns (the index column of pandas, a comma at the end of the header) are accepted. `table_columns` and a call without
  `columns` leave them out; their cells are not converted, but every row still needs the same number of cells. An unnamed column can not be asked for.
- Non-finite numbers are returned, not refused (float types). An empty CSV cell in a numeric column is refused.
- A blank CSV line is refused; only after the last row of a table with several columns it is no row. With one column an empty cell is
  written `""`.
- There is no comment syntax. A line that starts with `#` is the header or a row like any other, so a comment line is refused when its
  number of cells differs, and is a data row when it does not.
- Null values (Parquet, ROOT). `read_cells` returns `None` for a null, so that a caller can apply its own rule (`--null-group-policy`); O1
  builds this, and a caller without such a rule must refuse the row. In an `as_stored` column a null is refused with its column and row: an id, event number,
  group or class name must exist, and a column with nulls must never be converted to float to make room for them. In a column of a
  float type a null becomes NaN; in one of an integer type it is refused.
  A row of a list column whose list is null: `read_cells` returns `None`, the other calls refuse it with column and row. An empty list is
  a valid row with no entries and is never confused with a null list.
- `TableError` (a `ValueError`): unreadable, cut or corrupted file, unknown format, missing or repeated column, ragged row, text in a numeric column,
  pickled array; exit 2. `MissingDependency` (an `ImportError`, with `package` and `install`): exit 3, status `missing-dependency`.

## I2, rest: additions to `run_summary.json` by lanes B2 and C2

All of them are optional: a run of an older version lacks them. The last column says what a
consumer does then.

| Field | Type | Meaning | Absent |
| --- | --- | --- | --- |
| `folds.k` | integer ≥ 2 | Number of folds (present field) | – |
| `folds.method` | string | Besides the two values of lane A: `"group hash mod K"` (rule in `assignment`, I9 `group_fold`) and `"manifest"` (only the manifest knows the folds) | – |
| `folds.salt` | string or null | Salt of the group hash; null for every other method | null |
| `folds.validation_salt` | string or null | Written by lane B2, not by A. Salt of the group order that gives the validation part of a run with `fold_manifest`: `assignment.salt` if the manifest has one, otherwise the fixed text `validation`. For a test fold, the remaining groups (text as in the manifest's `groups`) are ordered by `group_hash(group, validation_salt)`, smallest first, equal hashes by the text, and the first ones are taken. Always written with the methods `group hash mod K` and `manifest`; null otherwise | null |
| `folds.key_types` | object, optional (B2) | Name of each key or group column to the type in which the table stored it | Unknown |
| `folds.groups_per_fold`, `folds.validation_groups_per_fold` | list of K integers, optional (B2) | Groups in the test part and in the validation part of each fold; only with `fold_manifest` | Unknown |
| `folds.validation_draw` | string, optional (B2) | `within each class` or `all groups`: from which groups the validation part was drawn; only with `fold_manifest` | Unknown |
| `fold_group_columns` | object or null | `{"columns": [names in hash order], "case_sensitive": bool}` of a run with `fold_manifest`; null otherwise | null |
| `assignment` | object or null | The record of the manifest (I4), copied unchanged; null when the manifest has none | null |
| `id_column` | object, optional (C2) | `{"name": column of the training table that gave the ids of `scores.csv` and of the manifest, or null, "kind": "column", "event-key" or "row-number"}` | A consumer states that it could not tell what the ids are. `name` may be set for every `kind`; it is null when no single column gave the ids |
| `rounds_per_fold` | list of K integers ≥ 1 | Trees that prediction uses, in fold order | Read `best_iteration` from the model file |
| `training_sample_kind` | `"simulation"`, `"data"`, `"mixed"` or null | As declared in the training configuration; null: not declared | null |
| `missing_rates` | object, feature to number in [0, 1] | Unweighted fraction of rows without a finite value, after sentinels became NaN; every feature is listed | Not compared |
| `domain_models` | list | One entry per frequent pattern of missing features; see below | Ranges only (`training_domain`) |
| `status` | list of strings | As before; in `train_bdt.py` now `--label` and, when it is given, `--status` (FIX-7) | Missing without both |

Only for a run with DisCo, all optional (JN-3; `train` of every epoch in `training_log.json` has `batches_without_penalty` too):

| Field | Type | Meaning |
| --- | --- | --- |
| `decorrelation.batches` | integer | Training batches of all epochs |
| `decorrelation.batches_without_penalty` | integer | Those with too few background events for the penalty, trained without it |
| `decorrelation.share_without_penalty` | number in [0, 1] | The second divided by the first; above 0.1 the trainer warns [Proposal] |

Entry of `domain_models`:

| Key | Type | Meaning |
| --- | --- | --- |
| `missing_features` | list of strings, in feature order | The pattern: the features that are missing in these rows; `[]` for complete rows. Unique in the list |
| `features` | list of strings | The other features, in feature order: the columns of the model |
| `file` | string | File name in the folder of `run_summary.json`: JSON of `DomainModel.to_dict()` |
| `sha256` | string | Hash of that file |
| `rows` | integer | Training-table rows with this pattern |
| `events` | integer ≤ `rows` | Rows of the subsample on which the model was fitted |
| `seed` | integer | Seed of the subsample |
| `held_out_events` | integer, optional (C2) | Rows of the subsample that set the thresholds and were not used in the fit; absent: unknown |
| `flagged_fraction` | object, optional (C2) | `{"expected_at_most": number or null, "limit_95": number or null, "reason": string or null}`: fraction of new events of the same population that the model flags, bound on the expectation and 95% upper limit of this training; both null, with a reason, when several rows share a group; absent: unknown |
| `dropped_directions` | integer ≥ 0, optional (C2) | Directions that are not whitened, because their spread is at most 100 times the float32 rounding along them; checked only through the residual; absent: unknown |
| `constant_features` | integer ≥ 0, optional (C2) | Features with a single value in the fitted rows; an event is flagged when its value lies outside the range of all training rows of the pattern. Each adds 3/(rows + 1) to both numbers of `flagged_fraction` (capped at 1); absent: unknown |
| `rounding_allowance` | number from 0 to 0.1, optional (C2) | Largest fraction by which rounding raises the Mahalanobis or k-NN threshold; thresholds of zero and the residual threshold are not included; absent: unknown |

There is one model per pattern for the whole run, not one per fold: a flag describes the training sample as a whole.

Further optional fields of the summary, written by C2:

- `domain_not_modelled`: object `{"rows": integer, "patterns": [at most 20 of {"missing_features": list, or null for rows with an infinite value,
  "rows": integer, "reason": string}], "further_patterns": integer, "reason": string or null}`: rows without a model. `reason` is set when no pattern
  was looked at; `domain_models` is then absent. Absent: older run.
- `rounded_sentinels`: object, feature to `{"declared": number, "stored": number, "rows": integer}`: rows that hold the declared sentinel in
  another precision. With `"single_precision": true` in the step "missing-value sentinels to NaN" of `preprocessing` (written since JN-7) they were trained as
  missing values, by the forms of `table_reader.sentinel_forms`; without that key as numbers. Absent: none found, or older run.

A pattern without an entry is `domain: not-checked`. The scikit-learn backend writes the same fields; its models are not saved.

## I3: scored sample (lanes C1 and D2; read by E and L)

One CSV file, one row per event, and a sidecar JSON file whose name is the CSV name with `.json` added (`scores.csv.json`).

| Column, in this order | Type | Meaning |
| --- | --- | --- |
| `id` | text | Event id as stored, unique in the file |
| `fold` | integer 0 to K−1, or empty | Fold of the event, also with the rule `average`; empty for a single model |
| `score` | number, or empty | Raw model output; empty when an input is not finite, so that no score exists |
| `calibrated_score` | number, or empty | Only with a calibration |
| `out_of_domain` | `0`, `1` or empty | Empty: not checked |
| `ood_reasons` | text | Optional, for people |
| kept columns | as in the input | The columns of `--keep-columns` in the order given, with the cell text (CSV) or the stored value unchanged |

- More than two classes: `score_<class>` and `calibrated_score_<class>` for every class, in label order, in place of `score` and `calibrated_score`.
- Kept columns keep their names. A kept column whose name is one of the columns above (any `score_…` too) is refused, exit 2.
- What a kept column means (label, weight, weight variation, second observable, bin column) is declared to the reader of the file, not here.

| Sidecar key | Type | Meaning |
| --- | --- | --- |
| `format` | `"hep-ml-scored-sample/1"` | |
| `scores_sha256`, `rows` | string, integer | Hash and number of rows of the CSV file |
| `score_columns`, `calibrated_score_columns`, `kept_columns` | lists of strings | Column names; the second is `[]` without a calibration |
| `score_kind` | `"probability"` or `"value"` | Class probability, also one computed by another tool, or any other output (a regression, an uncalibrated score) |
| `model_hash` | string | The `model_hash` of the training run |
| `calibration` | null or object | `{"sha256": hash of the calibration file, "method": string}` |
| `fold_rule` | object | `{"rule": "own-fold", "average" or "single-model", "k": integer or null, "method": folds.method or null, "salt": string or null, "reason": string or null, "fallback": string or null}`. `reason` is set exactly for `average`; `k`, `method` and `salt` are null for `single-model`. `fallback`: see below |
| `fallback_rows` | integer, optional | Rows that got their fold from the fallback; present exactly when `fallback` is set, 0 when no row needed it |
| `sample_kind` | `"simulation"`, `"data"` or null | null: not declared |
| `region` | `"control"`, `"sideband"`, `"unblinded"` or null | Set for `data`, null for simulation. The user's declaration, not a check |
| `domain` | object | `{"checked": n, "out_of_domain": n, "not_checked": n}`, numbers of rows. Optional (C1, D2): `"full_model": {"checked": n, "flagged": n}` and `"range_failures": n`; only `flagged / checked` of the full model compares with the quantile of the domain model (1%) |
| `status_label` | string | Artifact label of the inputs (`--status`) |
| `training_events` | object | Optional (JN-3), written by `inference.py` for the fold rule `single-model` only. `{"status": "checked" or "not-checked", "train": n, "val": n, "test": n, "unlisted": n, "reason": null or text}`. Number of rows of the CSV file, over all of them (also those without a score or out of domain), whose id is in the training, validation or test part of the split that the model was trained with, and in none of the three; the four add up to `rows`. Ids are compared in the form of `canonical_key` (1, 1.0, "1" and "1.0" are one id; "1e0", "01" and "+1" are others) and without case. "checked" with `unlisted` equal to `rows` does not show that the file has no training events: its ids may be spelled in another way. "not-checked": all four numbers are null and `reason` says why. An absent key means not checked. Readers accept a record without `test` and `unlisted` |
| `scoring_precision` | object | Optional (FIX-8), written by `inference.py` for a network: `{"used": ..., "recorded": ... or null, "training": ... or null}`. Absent: single precision |
| `calibration_warnings` | list of strings | Optional (FIX-7), only with a `calibration`. What the file of `calibration.py` says about its map: how it was judged, and every warning; without the path of the file. An empty list means that there was nothing to say. Missing in older files: a reader says that it does not know. Not part of what the samples of one set must share; `calibration` is, as before |
| `input_status_labels` | list of strings | Optional (FIX-7). Labels of the training run and of the calibration. `status_label` stays the label of the sample. A consumer carries both |

**Fallback.** With the method `manifest`, a group that the manifest does not know has no fold. Its events then get
`event_fold(event_key, K)` with the event key as text, in the recorded `folds.key_forms`, so always hashed, also for one integer column.
`fallback` is then `sha256(event key) mod K`. It is written for every sample scored with the method `manifest`, whether a row needed it or
not, so that `fold_rule` stays equal; it is null or absent for every other method.

**Stdout of `apply_bdt.py`** (JN-1; not in the sidecar): `events_without_group`: `{events, in_training, named_by}`, null for folds by formula;
`named_by` is null without such events. `domain_check.models`: list of `{missing_features, checked, flagged, expected_at_most, limit_95}`, the last
two null if the run lacks them.

**Two or more scored samples**

| Use | Must be equal | May differ | Check |
| --- | --- | --- | --- |
| One template set (E) | `model_hash`, `calibration`, `fold_rule`; `scoring_precision.used`, with absent equal to fp32 (FIX-8) | The events | `template_set_problems(paths)`; the precision is checked by `score_systematics.py` |
| A model and its quantized version, event by event (L) | The ids, as sets of text; with two sidecars also `score_kind`, `score_columns` and `fold_rule` | `model_hash` and `calibration`, which L reports; the order of the rows | `score_pair_problems(first, second)` |

L also takes a file of another tool, without a sidecar. That file needs the columns `id` (unique) and `score`; an empty score is a missing
one, other columns are ignored unless the user names them. L then compares `score` only, reports the hash of the file with
`model_hash: null` and `calibration: null`, and names the file as "without a sidecar". What the sidecar would have said (score kind, fold
rule) is not assumed to be equal: L reports it as not checked. A sidecar that exists must fit its file, otherwise exit 2. A calibrated
score is compared only when both files have one. Fixture without a sidecar: `scored_sample_other_tool.csv`.

## I4: split manifest with `assignment` (lane O2)

The manifest is as before: split name to list of ids, `groups`, and the other reserved keys. The new reserved key `assignment` is
optional. `check_split_integrity.py` wants an object with a known `mode`, and verifies a `hash` record: every
group must be in the split that the rule below gives, otherwise the check fails and names the first groups. Lane B2 does the same before it
trains on such a manifest, because new samples are later assigned by the rule. The other modes have no rule to verify.

| Key | Type | Meaning |
| --- | --- | --- |
| `mode` | `"hash"`, `"random-groups"` or `"temporal"` | |
| `salt` | string or null | Set exactly for `hash` |
| `seed` | integer or null | Set exactly for `random-groups` |
| `folds` | integer ≥ 2, or null | Number of folds; the splits are then `fold0` to `fold<K-1>` |
| `fractions` | list of 3 numbers, or null | train, val, test; set exactly when `folds` is null |
| `group_columns` | list of strings | In the order in which they enter the group text |
| `case_sensitive` | bool | The case rule: how group values are normalized with `canonical_key` |
| `tool_version` | string | Plugin version |

- `make_grouped_splits.py` writes `assignment` in every mode (FIX-8), so only manifests of earlier versions and of other tools lack it. `inference.py --external-scores` takes the case rule from it; without the
  record, a manifest that lists ids which differ in case only is read with case, any other without.
- With a known `mode` and `case_sensitive: true` the check compares ids and groups with case, also without the option; the report then has
  `normalization.case_sensitive_from: "assignment"`. `assignment_check.verified` is true only if every id has a group; otherwise
  `ids_without_group` gives their number (JN-1).
- Text of a group, as in `groups`: `canonical_key(value, case_sensitive)` for one column, `json.dumps([...])` of these for several.
- `hash` with folds: split `fold<k>` with k = `group_fold(group, salt, K)`. `hash` with fractions: with u = `group_fraction(group, salt)`,
  train for u < f_train, val for u < f_train + f_val, otherwise test. The splits follow from the record alone.
- A manifest that was extended (`--extend`) keeps `mode: hash` only if every group still follows the rule.

## I5: check

`split_test_problems(result)` checks the keys, types and couplings of the table above. Fixture `split_test.json`: one valid result with the
status `ok`, one `not-run`. Shared input for a call: `split_test_inputs()`.

## I6: check

`event_score_problems(path)` checks one file, `event_score_pair_problems(baseline, variant)` that two files fit together. Fixtures
`event_scores_baseline.csv` and `event_scores_variant.csv` (3 seeds, 2 rows per group, rows in another order).

## I7: trainer modules (S1, then lane D1)

The modules are in `assets/`: `training_data.py` (NumPy only), `training_models.py` and `training_loop.py` (PyTorch). No function takes a
command-line namespace. P2 and other users with their own arrays need only the last two.

```python
# training_data
read_events(path, manifest, *, id_column="id", label_column="label", weight_column=None, features=None, label_names=None,
            units_file=None, grouping_key=None) -> events
assign_splits(events) -> {"train": rows, "val": rows, "test": rows, "unassigned": n, "groups": {id: group}}
run_split_check(manifest, output_dir) -> {"tool", "result": "pass" | "fail" | "not-run", "report", "detail"}
training_weights(y, w, n_classes, *, negative_weights="signed", class_balancing="none", x=None, resample_max_cell=200)
            -> (keep mask, weights, record)
fit_standardization(x_train, features) -> step        apply_preprocessing(x, steps, features) -> model inputs
domain_record(x_train, groups_train, quantile, seed) -> training_domain
first_particles(particles, mask, max_particles) -> (particles, mask)
fit_particle_standardization(particles, mask, particle_features) -> step
apply_particle_preprocessing(particles, mask, steps, particle_features) -> particle input [N, P, F]
summary_features(names, particles, mask, particle_features, event_values=None, event_features=None) -> [N, len(names)]
# training_models
register_model(name, factory)        build_model(config) -> torch.nn.Module
# training_loop
batch_loader(inputs, targets, weights, *, extra=(), batch_size, seed, num_workers=0, pin_memory=False) -> batches
fit(model, batches, validation, loss, settings, on_epoch=None) -> state
predict(model, inputs, *, device="cpu", precision="fp32", batch_size=4096, output_kind="probability") -> float64 array
save_checkpoint(path, state, metadata, config)        load_model(path, device="cpu") -> (model, checkpoint)
```

| Object | Definition |
| --- | --- |
| `config` of a model | Plain types: `"type"` (registered name) and the keyword arguments of the class. A caller adds its class with `register_model`; a taken name is refused |
| Output of a model | `[N, C]`: one logit for two classes, one column per class for more, one column per output of a regression. Never `[N]` |
| `batches` | Iterable once per epoch. A batch is `(input, ..., targets, weights, extra, ...)`; the model is called with the inputs, for example particles and mask. `batch_loader` takes one input array or a tuple of them |
| `extra` | More float32 columns, one value per row, for example the protected variable of DisCo or an event-level quantity of the loss. `settings.extra_columns` is their number (default 0). They follow the weights in the batch, go to the loss and never to the model |
| `validation(model)` | A number, lower is better. It may use the validation split only |
| `loss(outputs, targets, weights, *extra)` | A scalar tensor, normalized by the sum of \|weights\| of the batch |
| `settings` | `FitSettings`: `epochs`, `learning_rate`, `weight_decay`, `grad_clip`, `precision`, `device`, `n_classes`, `validation_name`, `extra_columns`, `keep_best` |
| `state` | `model`, `optimizer`, `scheduler`, `scaler`, `epoch` (from 0), `best` `{"name", "value", "epoch"}`, `history`. `on_epoch(state, improved)` gets the same |
| `history` | Per epoch `{"epoch", "train": {"loss_weighted", "nonpositive_net_weight_batches", "batches"}, <validation_name>: value}` |
| `inputs` of `predict` | One array, or a tuple of arrays. A boolean array stays boolean, everything else becomes float32. No rows give an empty array with the usual other axes |
| `output_kind` | `"probability"`: P(signal) `[N]` for one logit, `[N, C]` for several; `"raw"`: model output `[N, C]` |

After `fit` the model holds the weights of the best epoch, unless `keep_best=False`. Optional settings may be added (early stopping, resume).
Errors: `InputError` of `training_data` and `ValueError` (exit 2); `FitError` when nothing can be selected (the script decides).
Resume (FIX-8): a `last.pt` whose scores were not made in fp32 is refused.

**Checkpoint:** a dictionary of plain types and tensors, loaded with `weights_only=True`. Keys: `epoch`, `model_state_dict`,
`optimizer_state_dict`, `scheduler_state_dict`, `best_metric`, `best_metric_name`, `best_epoch`, `config`, and `metadata`:

| Key of `metadata` | Type | Meaning |
| --- | --- | --- |
| `task` | `"classification"` or `"regression"` | |
| `model` | object | The model configuration, input of `build_model` |
| `features`, `units`, `labels` | list, object, list | Event-level input columns (for sets the event features, `[]` without any), the units of these and of the particle features, class names in index order; for a regression the name of the target |
| `preprocessing` | list of steps, applied in order | `{"step": "missing-values", "features": {name: [sentinels]}, "fill": {name: number}, "indicators": [names]}` (D1) `{"step": "standardize", "features", "mean", "std"}` and, for sets, `{"step": "standardize-particles", "features", "mean", "std"}`. In this order, each at most once |
| `training_domain` | object | As `domain_record` writes it; its columns are the `domain_features` |
| `weights`, `seeds`, `precision`, `grouping_key`, `split_manifest`, `split_manifest_sha256` | as today | |
| `scoring_precision` | `"fp32"`, `"bf16"` or `"fp16"`, optional (FIX-8) | Precision of the scores from which epoch, working points and score files were made; the trainer writes `"fp32"` whatever `precision` says. Absent: the scores were made in `precision`. Same key at the top level of `run_summary.json`. A checkpoint with neither key says nothing about precision: `inference.py` takes fp32 and warns |
| `inputs` | object, optional (D1) | `{"kind": "table"}`, or `{"kind": "sets", "particle_features": [...], "mask": name or null, "event_features": [...], "max_particles": n, "truncated_fraction": x}`, see "Set models". Absent: a table. Optional (FIX-8): `"stored_as": "arrays"` or `"lists"` of the training table. After `"lists"` padded arrays are refused; absent: not known, arrays are taken. A table of lists needs no column for `mask` |
| `domain_features` | list of strings, optional for a table, required for sets (D1) | Columns of the domain check, in order. Table: names of `features`; absent: `features`. Sets: names of the closed list below |

An indicator column is 1.0 where the value was a sentinel and 0.0 elsewhere. The indicators follow the features in the order of the
list and are not standardized; `standardize` names only the features.

**Sentinels.** A value is a sentinel s when it equals s, or `float32(s)` if that differs from s by at most 2^-24 of s (not infinity for 1e39, not
zero for 1e-50), or, when s is itself a float32 number with a fraction, its short decimal form (-999.9 for -999.9000244140625), because a
table may hold single precision. The rule is one function,
`training_data.is_sentinel(values, sentinels)` (D1), which training, filling and the missing rates of D2 share. The entries of `indicators`
are the names of the new columns, `<feature>_missing`, in the order of `features`.

**`parameterization`** (object, optional, D1): `columns`, `seed` and `range` (parameter to [smallest, largest] value in training). The range is
part of the training domain: D2 flags a row with a parameter outside it as `out_of_domain`, with its own reason, and still scores it.

**Values of the domain check.** Event-level values, of a table and of the event features of a set model, enter `domain_record` (D1) and
the domain check (D2) after the step `missing-values`, with the sentinel replaced by its fill value and without the indicator columns, and
before `standardize`. So a sentinel never widens the training domain. Particle values enter as stored (below). Because a filled value
looks like an ordinary one, the step `missing-values` may carry the optional field `training_missing_rate` (object, feature to unweighted
fraction of training rows with the sentinel; written by D1); D2 reports the rate of its sample beside it, and says so when it is absent.

**Set models** (`inputs.kind` is `sets`). `training_data.py` has the functions, so that D1 and D2 compute the same numbers.

- **Stored particles.** One table column per name of `particle_features`: an `.npz` array `[N, P]`, or a list column of a Parquet or ROOT
  table, whose lists have one length per row. `mask` names a column `[N, P]` of an `.npz` table; null: list columns, or arrays without
  padding, where every entry is a real particle. **True (or the integer 1) is a real particle**, False or 0 is padding. Every
  function that takes stored values, `summary_features` included, converts an integer 0/1 mask and refuses any other value (D1).
- **Cut.** `first_particles` keeps the first `max_particles` real particles of a row in their stored order, moves them to the front and
  puts zeros behind. `truncated_fraction` is the unweighted fraction of training rows that lost a particle.
- **Preprocessing.** `standardize-particles`: `(value - mean) / std` for every real particle, `features` equal to `particle_features`. Mean
  and std run over all real particles of the training split after the cut, unweighted; std has the divisor n. A constant feature is
  refused. Padding is zero after the step. A non-finite value of a real particle is refused; `missing-values` applies to event features only.
  At inference D2 takes the rows with such a particle out before these functions run and writes an empty score for them (I3); the
  other rows are scored.
- **Input order of the model:** `(particles [N, P, F] float32, mask [N, P] bool)`, and with event features `(particles, mask, event
  features [N, E] float32)`, where the event features have passed the steps `missing-values` (indicators appended) and `standardize`.
- **Model types** of `build_model`: `PFN` (`n_feat`, `hidden`, `latent`, `pool`, `n_out`) and `ParTLite` (`n_feat`, `dim`, `heads`, `depth`,
  `ff`, `dropout`, `n_out`), wrapped so that the output is `[N, C]`. `n_feat` is F, `n_out` is C. For event features D1 adds the keyword
  `n_event` (default 0), the number of columns of the third input.
- **Closed list of summary features** for `domain_features`; the raw particle values before the cut and before any preprocessing are used (event features: see "Values of the domain check"), so
  that an event with too many particles is seen:

| Name | Formula |
| --- | --- |
| `multiplicity` | Number of real particles |
| `sum:<particle feature>` | Sum of the feature over the real particles; 0 for a row without any |
| `max:<particle feature>` | Largest value over the real particles (the leading value); 0 for a row without any |
| `<event feature>` | Its value |

An event feature must not have one of the first three names. A new name for this list is an interface change. Fixture of a set model:
`checkpoint_metadata_sets.json`.

## Domain model and outputs of FIX-9 (version 10)

Domain model: the record of `check_surrogate_domain.DomainModel` in checkpoints, emulators and the output of the script. All fields are optional.

| Field | Type | Meaning | Absent |
| --- | --- | --- | --- |
| `whitener.spread` | list, one number per active feature | Standard deviations by which the features were divided before the axes were found. `basis` and `null` hold these factors already, so a reader that applies them to centred values needs no change | A record of an earlier version, or one of `train_bdt.py`, which has axes of its own (`residual_floor` 0). An earlier record keeps its verdicts, and `DomainModel.warnings(names)` names the features that have only one common limit in it, with this limit |
| `whitener.alone` | list of true and false, one per active feature | One training point makes more than 99% of the variance. Only `warnings` reads it | Not known |
| `domain_warnings` in `run_summary.json` of `train_classifier.py` (I7) | list of texts | Features in an exact relation, or with one training point that makes nearly all of the variance | None |
| `metrics.test.mean_bias_signed_weights` in `run_summary.json` of `train_bdt.py` (I2) | number or null | Regression only: the mean bias with the signed weights; null when their sum is not positive. Since version 11 `mean_bias` is the same number | A classification, or an earlier version |

- Since version 11 (FIX-11) `weights.evaluation.weights` of `train_bdt.py` is "signed physical weights" for a regression too, as before version 10. `rmse`, entries of `rmse_per_fold`, `mean_bias`, `mean_objective`,
  `outlier_fraction`, `response` and `resolution` of a regression can be null when there are negative weights.
- `signal_label` of `train_bdt.py` may be a text, compared without blanks at its ends; numbers are compared by value (`table_reader.signal_mask`, also in `search_hyperparameters.py`). An empty or NaN label is refused.
- Standard output: `warnings` of `check_surrogate_domain.py` is always there (a list, may be empty); `warnings` of `train_emulator.py train` and `predict` only when there is one. `inference.py` puts the texts into its `warnings`.
- `write_ml_artifact.py` prints findings with the code `writer.run_verdict` (severity warning) for a `verdict` or `run_status` that is no pass, in the run summary or in a block `*_validation`. A tool with a new word for a good result
  adds it to `GOOD_VERDICTS` there.

## I8: calibration file for more than two classes (lane Q2, read by D2)

The file is the output of `calibration.py`. For two classes nothing changes. For C > 2 classes the block `calibration` has:

| Key | Type | Meaning |
| --- | --- | --- |
| `method` | `"temperature"` or `"vector"` | |
| `classes` | list of C strings | Class names in the order of the scores; present exactly for C > 2. They must equal the `labels` of the model, otherwise the calibration is refused |
| `params` | object | `{"temperature": T}` with T > 0, or `{"scale": [C numbers], "offset": [C numbers]}`; also `"input": "log-probability"` |
| `fit_sample`, `validation`, `sample_check`, `outcome`, `warnings` | as for two classes | |

With z_c = ln p_c (p clipped at 1e-12), the calibrated probabilities are softmax(z / T), or softmax(scale · z + offset).
`model_hash` stays at the top level. Optional at the top level, `ratio_working_points`: a list of
`{"numerator": class, "denominator": class, "target_efficiency", "cut", "numerator_efficiency", "denominator_efficiency"}` with the score
p_i / (p_i + p_j) of the calibrated probabilities and the cut "score ≥ cut".

For any number of classes, optional (FIX-7): `input_status_labels`, the labels of the training run, only with `--run-summary`; `bias_warnings`, the size of every bias of the log-odds after the map, also in
`warnings` and `calibration.warnings`.

**Checkpoint of `train_classifier.py`** (FIX-7): `metadata.status`, a list of strings with the labels of the run summary. Older checkpoints: `config.status`.

**Configuration of `score_systematics.py`** (FIX-7): `working_point_column`, text or null: the column that `working_point` cuts on. Null: the raw score that belongs to `score_column`.

**A further tool** reads `--status` through `hand_over.parse_with_label`, takes a warning through `label_warnings` and the text of a calibration file through `calibration_warnings`.

## I9: `assets/fold_rules.py` (S1; frozen)

```python
key_form(values) -> ("integer" | "text", keys)        keys_in_form(values, form) -> keys
event_key(parts) -> str                               event_number(key) -> int | None
event_fold(key, folds) -> int                         assign_event_folds(columns, folds, forms=None, method=None) -> dict
is_validation(key, fraction) -> bool
group_hash(group, salt) -> int      group_fold(group, salt, folds) -> int      group_fraction(group, salt) -> float
```

H = the first 16 hexadecimal digits of the SHA-256 of the string (UTF-8), as an integer.

| Function | String that is hashed | Result |
| --- | --- | --- |
| `event_fold` with an int | none | key mod K |
| `event_fold` with a str | the event key: `ev-7`, or `["1", "12"]` for several columns (`json.dumps`) | H mod K |
| `is_validation` | `validation:<event key>` | H / 2^64 < fraction |
| `group_fold`, `group_hash` | `["group", "<salt>", "<group>"]` (`json.dumps`, ASCII) | H mod K, H |
| `group_fraction` | the same | (H >> 11) / 2^53, in [0, 1) |

- **Key form.** Integer: every value is an integer, a whole-number float below 2^53, or text that is a plain decimal integer without leading
  zeros or plus sign after a zero fraction is removed. Otherwise text. Keys are text in both forms, case is kept. Negative zero (-0.0 in an
  `.npz` array, `-0` or `-0.0` as text) is the integer key `0`.
- **Method.** One key column whose keys are all whole numbers (also `007`): `event number mod K`; otherwise `sha256(event key) mod K`.
- **New sample.** Pass the recorded `forms` and `method`. A value that does not fit gives `ValueError`.
- The numbers of twelve keys in `test_fold_rules.py` were computed with `sha256sum` and Perl.

## Sections of shared pages

Each lane edits only its own heading (level 2) in a shared page. The headings are fixed, because other pages link to them.

| Page in `references/` | Heading | Lane |
| --- | --- | --- |
| `multivariate-analysis-bdt-nn.md` | XGBoost in an analysis | A |
| | Working points per bin | B1 |
| | Resampled training weights and user-supplied folds | B2 |
| | Applying a cross-trained BDT to other samples | C1 |
| `ml-analysis-decorrelation-and-systematics.md` | Systematic variations as templates | E |
| | Correcting simulated inputs to data | Q1 |
| `ml-analysis-training-and-data.md` | Input checks before training | O1 |
| | Null and injection tests | K |
| `ml-analysis-validation-and-deployment.md` | Comparing a quantized model | L |
| `hyperparameter-search.md` | Running a hyperparameter search | G |
| `data-strategy.md` | Training labels from data | Q3 |
| `fast-simulation-validation.md` | Validation report | I |
| `sbi-training.md` | Diagnostics from files | J |

`references/detector-signal-ml.md` has the links that WP-I (heading "Learned digitization") needs.
