# Texts for files that lane B2 does not own

**Docstring of `scripts/train_bdt.py`** (lane F2, JN-7)

- In "weights": "resample (cell_resample of assets/hep_metrics.py on the signed weights, within each class, separately in the training and in the
  validation part of each fold; needs "resample_scale"; evaluation keeps the signed weights; incomplete when a negative weight is left)".
- In "folds": "with "fold_manifest" the folds and the validation parts follow the groups of a manifest of make_grouped_splits.py --folds K; every
  validation part holds at least two whole groups, drawn within each class when every group has one class".
- Optional keys: `"resample_scale"` ({feature: number} for every feature, or "std"; required with resample), `"resample_missing"` ({feature: {"fill":
  number, "indicator_distance": number}}), `"fold_manifest"` (path; needs "id"), `"fold_group_columns"` (list; not needed when the manifest has the
  record "assignment").
- Exit codes: 2 also for a manifest that is leaky, incomplete or does not fit the table; 3 also when negative weights are left after the resampling, or
  SciPy is missing.

**`references/multivariate-analysis-bdt-nn.md`, "XGBoost in an analysis"** (section of lane A), in "Negative weights": the list of policies lacks
`resample`; the last sentence should read "`resample` keeps positive weights without |w| (see "Resampled training weights and user-supplied folds")". In
"Cross-training": "or from a manifest, see the same section".

**`README.md` of hep-ml**, line of `train_bdt.py`: "negative weights rejected, |w|, dropped or resampled; folds by event or from a split manifest".

**`assets/fold_rules.py`** needs nothing for this lane. Useful there: the fast ways for whole columns, now in `bdt_folds.key_column` and
`event_keys`, and the search for two texts of one number (`bdt_folds.two_spellings`), so that `make_grouped_splits.py` can refuse such groups when it
makes the manifest; today only the training does.
