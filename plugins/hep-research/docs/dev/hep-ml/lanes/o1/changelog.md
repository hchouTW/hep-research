# Texts for shared files (lane O1)

Entered by the orchestrator; the lane does not own these files.

## CHANGELOG.md, "Unreleased"

Remove the line of `scripts/check_training_inputs.py` from the list "in preparation" and add:

- hep-ml: new `scripts/check_training_inputs.py` checks a training table before any training: sentinel values (-999, -1, clipped or repeated
  values), constant and class-only features, single features that are implausibly strong, with or without order, one event under several ids, groups in several
  splits, permuted labels, and whether the splits or the source files can be told apart by the features. It changes nothing, and says which
  check could not run or covers a part of the table only (exit 3). Values that
  stand out but may be ordinary (-1 of a charge, 0 in a ratio of counts) are listed separately.
- hep-ml: `assets/table_reader.py` also reads Parquet and ROOT files (TTree and RNTuple). Ids keep their last digit, list columns come
  back unpadded, and a null is refused in an id column. CSV columns without a name (a pandas index) are left out, and a file with another
  suffix is read as CSV.

## docs/capability-matrix.md

- Row "Checks of a training table before training": status `tested (E1)`, evidence: planted sentinels, label copies, duplicated events and
  simulation-only features are found, clean tables pass within the declared error rate, permuted-label AUC against its closed form
  (`test_check_training_inputs.py`; toy study in `docs/dev/hep-ml/lanes/o1/`).
- Row with "table reader and fold rules": replace "ids and chunks of CSV and `.npz` (`test_table_reader.py`)" with "ids, nulls, lists and
  chunks of CSV, `.npz`, Parquet and ROOT (`test_table_reader.py`, `test_table_reader_columnar.py`)".

## skills/hep-ml/README.md

- Take `check_training_inputs.py` out of the list "In preparation".
- In the row `assets/`, `table_reader.py`: "CSV, `.npz`, Parquet, ROOT".
