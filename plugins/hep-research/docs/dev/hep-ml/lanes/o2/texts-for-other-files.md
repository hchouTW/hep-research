# Texts for files that lane O2 does not own

- `skills/hep-ml/README.md`, line of `make_grouped_splits.py`, add: "`--mode hash --salt` gives splits that do not move when groups
  are added; `--extend` adds groups to an old manifest." Line of `check_split_integrity.py`, add: "verifies the splits of a hash manifest
  against its record."
- `skills/hep-ml/references/ml-analysis.md`, after "Composite keys and strata": "**Data that grow:** `--mode hash --salt TEXT` fixes
  the split of each group for good; `--extend OLD_MANIFEST` keeps the splits made in another mode. Otherwise one more run
  moves old training events into the new test split." (G7: about 230 bytes.)
- `docs/capability-matrix.md`, row "Stratified grouped splits": hash mode and extension, evidence `test_make_grouped_splits_hash.py`
  and `docs/dev/hep-ml/lanes/o2/studies/`, tested (E1) on synthetic tables; Parquet and ROOT input only in JN-1.

For lane O1: `read_cells(path, columns, tree=...)` and `table_columns(path, tree=...)` are the only calls made here.

For JN-1: run `test_null_groups_follow_the_policy_whatever_the_format_writes_for_them` with real Parquet and ROOT files.
