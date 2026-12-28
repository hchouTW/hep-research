# Optional additions to the interfaces

For interfaces.md, in the wording of the review of round 1. All are optional.

- **I1:** `iter_table(..., nulls_allowed=())`: columns of `as_stored` in which a null is an empty cell: NaN in a float column; otherwise `""`, and the other values of that chunk as
  text, so the type can differ between chunks. A null flag, and a null in any other `as_stored` column, is refused.
- **I4:** With a known `mode` and `case_sensitive: true` the check compares ids and groups with case, also without the option; the report then has
  `normalization.case_sensitive_from: "assignment"`. `assignment_check.verified` is true only if every id has a group; otherwise `ids_without_group` gives their number.
- **Stdout of `apply_bdt.py`** (not in the sidecar): `events_without_group`: `{events, in_training, named_by}`, null for folds by formula; `named_by` is null without such events.
  `domain_check.models`: list of `{missing_features, checked, flagged, expected_at_most, limit_95}`, the last two null if the run lacks them.
- Not in the review: rejected input of `check_split_integrity.py` carries `status_label`; near misses among event names (`apply_bdt.py`) stand in `not_checked` and `warnings` as text, without a new field.
