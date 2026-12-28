# Follow-ups of lane F1

- **Cells that miss their own seed (present before this lane, kept because the weights must stay identical).** If another event has exactly
  the coordinates of the seed, the tree may list it first. If its weight is not negative the cell closes with that one event: the seed
  stays negative and nothing is resampled, although the cell counts as resolved. Smallest case: x = 0, 0, 1, 2 with weights -1, 1, 1, 1
  comes back unchanged. In the study sample of 30,000 events that each occur twice (20 features, 15% negative), 1,831 events stay
  negative with `cells_still_negative` 0. Eq. (2.2) starts the cell with the seed, so the seed should come first. The repair changes
  results and needs a scientific-fix record and the maintainer's sign-off. The docstring describes the behaviour.
  How often it happens (script of the reviewer of round 1, base function, 20,000 events, 15% negative, weights -1 and 1; continuous means
  10 normal features):

  | Sample | Negative before | Still negative after | `cells_still_negative` |
  | --- | --- | --- | --- |
  | Continuous | 3,024 | 0 | 0 |
  | Continuous, rounded to 0.001 | 3,024 | 0 | 0 |
  | Bootstrap sample, copies keep their weight | 3,025 | 0 | 0 |
  | Bootstrap sample, weights independent of the copy | 3,024 | 986 | 0 |
  | Four integer features | 3,024 | 2,908 | 0 |
  | One feature rounded to 0.1, two integer features | 3,024 | 748 | 0 |
  | Continuous, 5% of the rows set to one default value | 3,024 | 164 | 0 |

- **For lane B2:** refuse on `n_negative_after > 0`, not on `cells_still_negative`, for this reason.
- **For the owner of `training_data.py`:** its record gives `n_negative`, but it prints no warning when events stay negative after
  `resample`.
