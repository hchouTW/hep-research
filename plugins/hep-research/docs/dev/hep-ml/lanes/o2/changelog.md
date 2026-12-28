- hep-ml: `scripts/make_grouped_splits.py --mode hash --salt TEXT`: the split of a group depends only on the group and the salt,
  so groups that are added or removed later move no other group. With fractions or `--folds K`; the summary gives the expected
  scatter of the fractions and warns when it is large.
- hep-ml: `make_grouped_splits.py --extend OLD_MANIFEST`: old groups keep their split, new groups are assigned by the mode of the old
  manifest (random groups, folds, strata, temporal, hash), with its recorded fractions, folds and salt. Without a new option
  manifests are byte-identical to before; the JSON of a refused call has the new key `status_label`.
- hep-ml: `make_grouped_splits.py` reads `.npz` too, through `assets/table_reader.py` (and `.parquet` and `.root` with `--tree` as soon as that
  reader does). A CSV file that the shared reader refuses gives a warning; with a new option it is refused.
- hep-ml: manifests made with a new option hold the record `assignment`. `check_split_integrity.py` verifies a record of the mode
  `hash`: if a group is not in the split that the rule gives, the check fails (`failure_kind` `assignment-rule`). A record with an unknown
  mode fails too, and one that is no object is refused also when it is empty (`[]`, `""`, `0`).
