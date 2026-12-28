# Follow-ups of lane F1

- **Cells that miss their own seed (present before this lane, kept because the weights must stay identical).** If another event has exactly
  the coordinates of the seed, the tree may list it first. If its weight is not negative the cell closes with that one event: the seed
  stays negative and nothing is resampled, although the cell counts as resolved. Smallest case: x = 0, 0, 1, 2 with weights -1, 1, 1, 1
  comes back unchanged. In the study sample of 30,000 events that each occur twice (20 features, 15% negative), 1,831 events stay
  negative with `cells_still_negative` 0. Eq. (2.2) starts the cell with the seed, so the seed should come first. The repair changes
  results and needs a scientific-fix record and the maintainer's sign-off. The docstring describes the behaviour.
- **For lane B2:** refuse on `n_negative_after > 0`, not on `cells_still_negative`, for this reason.
- **For the owner of `training_data.py`:** its record gives `n_negative`, but it prints no warning when events stay negative after
  `resample`.
