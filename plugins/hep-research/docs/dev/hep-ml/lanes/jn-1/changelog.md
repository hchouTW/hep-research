- hep-ml: `apply_bdt.py` scores events without a group when the training manifest was made with `--null-group-policy own-group`: each is a
  group of its own, named by the id column of the training. Training events keep their fold, new events get one by the rule of the manifest.
  Without the id column, or after a training without such events, the call is refused with the way out; the output has `events_without_group`.
- hep-ml: `apply_bdt.py` says on stderr and in `not_checked` that a wrong group name which is itself a training group cannot be noticed when only
  group names could be compared (`compared_by` is `["group"]`).
- hep-ml: `apply_bdt.py` no longer rejects event keys and ids that are time stamps near the training period: for them the tolerance is 0.001 of the
  smallest step between the training values. A column that holds only single- or half-precision numbers is still refused if one is a rounded training value.
- hep-ml: `apply_bdt.py` writes `domain_check.models`: checked and flagged events per pattern of missing features beside the fraction that
  the training run expects.
- hep-ml: `train_bdt.py` refuses a `fold_manifest` that lies in `--out-dir` under the name of a file that the run writes (it was overwritten), and no longer
  ends when resampled weights stay negative in a validation part that nothing reads (`early_stopping_rounds` 0).
- hep-ml: `run_summary.json` of a run with `fold_manifest` holds `fold_manifest` (path, SHA-256), and `folds.key_types`, `folds.groups_per_fold`,
  `folds.validation_groups_per_fold` and `folds.validation_draw` (lane B2, entered late).
- hep-ml: `check_split_integrity.py` does not call an `assignment` record verified when ids have no group (`ids_without_group`), compares groups with the case rule
  of the record, and reports a huge number in a record as a problem instead of a traceback.
- hep-ml: `make_grouped_splits.py --extend` gives no warning about fractions for a temporal manifest, where they are not used.
- hep-ml: `check_training_inputs.py`: `class-only` counts groups, not rows, for a feature that hardly varies within a group; what only the number of rows
  makes unlikely is in `may_be_chance` (exit 3). Rows without a split up to 1% are named in `not_in_verdict`, and stderr has one line with the verdict.
- hep-ml: `iter_table` in `assets/table_reader.py` has the option `nulls_allowed`: a null in these columns is an empty cell instead of an error.
