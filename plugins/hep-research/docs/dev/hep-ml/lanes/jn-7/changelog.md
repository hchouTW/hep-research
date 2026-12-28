- hep-ml: **Changed numbers** in `train_bdt.py`: a number declared in `missing_values` is also recognized when the table stores it in single precision, as in a
  float32 column (-999.1 is -999.0999755859375 there); before, these values were trained as numbers and only a warning said so. With such a number declared, its
  short form -999.1 is recognized too. The warning and `rounded_sentinels` stay and say that the values were taken as missing; the preprocessing step in
  `run_summary.json` has `"single_precision": true`. Scores change only for tables with such values. The bin column of `working_point_bins` follows the same rule.
  `apply_bdt.py` does not know the rule yet: for a sample with the sentinel in single precision it ends with exit code 2. Write the declared number into
  that column in double precision until then.
- hep-ml: `train_bdt.py` refuses to write over files of the user (exit 2, before anything is read): `--data`, `--config` or `fold_manifest` that is one of the
  files that the run writes into `--out-dir`, a link there under such a name, and an `--out-dir` inside a folder of Parquet parts. Before, these files were lost.
- hep-ml: `working_point_bins` with a column of integers uses the edges as given. Before, half-integer edges between 8.4 and 16.8 million were rounded to an
  integer, and one value moved to the next bin.
- hep-ml: the help of `train_bdt.py` describes resampled weights, folds from a manifest, working points per bin and the domain models. New there: store new events
  with at least 9 digits, or as float32 or float64, when features have an exact relation (with 6 digits 42 to 75% of good events were flagged); after a small
  training sample the domain check is weaker (600 rows: 52.8% of the changed events flagged, against 56.0% for a check with more false flags, 1.03% against 0.43%).
