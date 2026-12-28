- hep-ml: `scripts/make_grouped_splits.py --mode hash --salt TEXT`: the split of a group depends only on the group and the salt,
  so groups that are added or removed later move no other group. With fractions or `--folds K`; the summary gives the expected
  scatter of the fractions.
- hep-ml: `make_grouped_splits.py --extend OLD_MANIFEST`: old groups keep their split, new groups are assigned by the present
  modes (random groups, folds, strata, temporal). Without a new option manifests are byte-identical to before.
- hep-ml: `make_grouped_splits.py` reads `.npz` too, through `assets/table_reader.py` (and `.parquet` and `.root` with `--tree` as soon as that
  reader does). A CSV file that the shared reader refuses gives a warning; with a new option it is refused.
- hep-ml: manifests made with a new option hold the record `assignment`. `check_split_integrity.py` refuses a record that is no
  object also when it is empty (`[]`, `""`, `0`).
