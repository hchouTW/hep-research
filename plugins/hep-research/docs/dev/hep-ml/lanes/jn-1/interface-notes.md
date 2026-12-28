# Optional additions to the interfaces

For interfaces.md; all are optional and no call of the parent changes.

- **I1, `iter_table(..., nulls_allowed=())`.** Columns of `as_stored` in which a null (Parquet, RNTuple) is an empty cell instead of an error. In a float type it is NaN.
  In an integer or text column the whole chunk that holds a null comes as text, with `""` for the null, while a chunk without a null keeps the stored type: the
  type can differ from chunk to chunk, so compare such values as canonical text. Flags (booleans) and lists with a null are refused as before.
- **I4, `check_split_integrity.py`.** A record `assignment` with a known `mode` and `case_sensitive: true` makes the whole check, leakage included, compare with case;
  `normalization.case_sensitive_from` is then `"assignment"`. `assignment_check.verified` is true only when every id has a group; `assignment_check.ids_without_group`
  gives the number of the others and is absent when there are none. Rejected input carries `status_label`.
- **Stdout of `apply_bdt.py`** (not in the sidecar).
  - `events_without_group`: null when the folds follow a formula and not a manifest; otherwise `events` (rows without a group), `in_training` (those whose group
    `<null>:ID` is in the training manifest) and `named_by` (the id column, null when `events` is 0).
  - `domain_check.models`: one entry for each pattern of missing features that the full model checked: `missing_features`, `checked`, `flagged`, and from the training run
    `expected_at_most` and `limit_95` (null for a run that does not record them).
