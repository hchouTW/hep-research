- hep-ml: `train_bdt.py --negative-weights resample` trains on cell-resampled weights, class by class and separately in the training and
  the validation part of each fold; evaluation keeps the signed weights. `resample_scale` is required, `resample_missing` declares missing
  values; a negative weight that is left gives `incomplete`.
- hep-ml: `train_bdt.py` takes folds from a manifest of `make_grouped_splits.py --folds K` (`fold_manifest`, `fold_group_columns`). The validation part
  then holds whole groups, drawn within each class when every group has one class. Leaky, incomplete or foreign manifests, inexact names and
  parts with fewer than two groups or without a class are refused.
- hep-ml: `run_summary.json` of `train_bdt.py` has the new fields `fold_group_columns`, `assignment`, `folds.salt`, `folds.validation_salt` and
  `folds.key_types`, and `fold_manifest` when one is used. An event number stored in a type that has lost digits, or one number written
  in two ways, gives a warning. The split check runs in the same process. Scores and models of existing calls are unchanged.
