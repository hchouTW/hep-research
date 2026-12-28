# Add resampled training weights and user-supplied folds to the BDT trainer (lane B2)

## Background

`train_bdt.py` refuses negative weights, or trains on |w| or without them. Both change the learned density, and the reference asks for a
comparison with a resampled training, which had to be made by hand. Folds follow the event number only, so events of one run or
simulation seed are in training and test at the same time.

## Objective

`--negative-weights resample` trains on cell-resampled weights, and `fold_manifest` makes the folds and the validation parts follow
whole groups. Without the new keys every number stays as it was.

## Scope

### In Scope

- `assets/bdt_weights.py`: policy `resample`, keys `resample_scale` and `resample_missing` (WP-B item 1).
- `assets/bdt_folds.py`: keys `fold_manifest` and `fold_group_columns` (WP-B item 5); faster keys, split check in the process (WP-F item 3).
- The section "Resampled training weights and user-supplied folds" of the BDT page; the lines on cell resampling in
  `references/ml-analysis-weights.md`.
- `tests/skills/hep_ml/test_bdt_folds_and_weights.py`.

### Out of Scope

- `cell_resample` itself (lane F1), also its defect that a duplicate of a seed can stay negative.
- `fold_rules.py`, the reader, the command line: used, not changed. Texts for them are in this folder.

## Repository Context

Parent: S2 (75f8dcb13). Interfaces used: I1, I4, I9. Provided: I2, the part of B2 (`folds.salt`, `folds.validation_salt`,
`fold_group_columns`, `assignment`). Seams: `docs/dev/hep-ml/lanes/s2/seams.md`.

## Technical Approach

1. Resampling inside `fold_weights`, before the class factors: per class, separately in the training rows and in the validation rows of each
   fold. `resample_scale` is required: a positive number per feature, or `"std"` for the standard deviation over the training rows of the fold.
   Missing values are refused unless `resample_missing` gives a fill value and the distance of the indicator.
   A run ends as `incomplete` when `n_negative_after` > 0. Selection and evaluation keep the signed weights. Classification only.
2. Folds from a manifest `fold0` to `fold<K-1>`: strict split check of the input, with the hash record; all ids of the table and no others;
   the group columns of the table give the groups of the manifest; one event key lies in one group.
3. Validation part by the rule of I2, within each class when every group has one class. Refused when training or validation has fewer than two
   groups or lacks a class.
4. Names: with a manifest, floats that have lost the value (from 2^24 in single precision), fractions in a type narrower than double, and two
   spellings of one number among the groups are refused. Without a manifest such event keys keep their folds, as before, and the
   run warns; `folds.key_types` records the stored type.
5. Keys of columns that hold only integers, whole floats or text are formed without the general function; equal to `fold_rules.py` by test.

## Deliverables

- The files above; `state.yaml`, studies, `changelog.md` and `texts-for-other-files.md` here.

## Acceptance Criteria

Fixed before the first run. Exact unless a number is given.

- [ ] No event of a test fold enters a cell: changing weights and features of fold k leaves the training weights of fold k bit-identical, and the
      same between the training and the validation part.
- [ ] Resampled weights of each part equal a direct call of `cell_resample` on its rows; the sum per class and part is kept within 1e-9 relative.
- [ ] Toy with clustered negative weights (known signed densities, 20,000 events, 2 features): the mean |score - truth| on independent points is
      smaller with `resample` than with `abs-train-signed-eval`, for each of 5 seeds and both backends, at most 0.7 times as large on average.
- [ ] Early stopping works with both backends; missing values and infinities are refused, or handled as declared; remaining negative weights give `incomplete`.
- [ ] Without negative weights `resample` gives the scores of `reject`, byte for byte.
- [ ] A leaky manifest, one with a gap, one with ids that the table lacks, wrong groups, and a damaged hash record are refused, exit 2, no traceback.
- [ ] 10 signal-only and 10 background-only groups in 5 stratified folds train; no group is in two of the parts of any fold.
- [ ] The validation groups equal those from hashes computed in the test by the written rule of I2, with `hashlib` only.
- [ ] The summary passes `fold_record_problems` and `applied_run_problems`, and `write_ml_artifact.py` with `contracts/validate.py`.
- [ ] Names: event numbers from 2^24 and 0.15 in float32, 0.15000000000000002 beside 0.15, `007` beside 7 are refused as groups.
- [ ] Without the new keys: the comparison `compare_outputs.py` of S2 finds only the added fields, over all its runs; scores, models, manifests and
      split reports are byte-identical.
- [ ] Fast keys, folds and validation parts equal those of `fold_rules.py` for random columns of every type.
- [ ] Every broken variant of the study is found by a test.

## Validation

- Broken variants (`broken_variants.py`), the toy (`density_toy.py`), S2's `compare_outputs.py`, time of the keys and the check at 200,000 events.
- Largest input: 1,000,000 rows, 20 features, 5,000 groups for the folds; 100,000 rows with 15% negative weights for the resampling; time and
  peak memory recorded, no limit.
- Core-hours: at most 22 (G2 about 8, G1 3, G3 2, comparison 2, studies 2, one repetition).

## Open Questions

- None that stops the work.

## References

- `docs/dev/hep-ml/hep-ml-task.md`, WP-B items 1 and 5, WP-F item 3; `docs/dev/hep-ml/interfaces.md`, I1, I2, I4, I9.
