# Interfaces, version 1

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
split_test(Xr, wr, gr, Xt, wt, gt, *, alpha, seed, classifier="logistic", pairs="all", same_group_kind=True) -> dict
```

- `Xr`, `Xt`: float arrays, rows by features, finite. `wr`, `wt`: non-negative weights. `gr`, `gt`: one group label per row
  as stored, or None for ungrouped rows (each row is a group).
- `alpha`: error rate of this test alone. The caller does the halving. `seed`: integer; the same inputs and seed give the same result.
- `classifier`: `"logistic"` or `"bdt"` (needs the extra `bdt`). `pairs`: `"all"`, or a list of pairs of feature indices.
- `same_group_kind`: a label that occurs in both samples goes to the same side in both. False when the two group columns
  name different kinds of group.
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
