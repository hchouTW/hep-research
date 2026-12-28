# Text of the CHANGELOG entry (join JN-4)

- hep-ml: `search_hyperparameters.py` accepts `negative_weights: resample` of `train_bdt.py`; it was refused.
- hep-ml: the content check of `--confirm-data` accepts independent tables in which a value occurs once per group at most, such as one row for each
  channel of a run; it refused them when rounded signals repeated between runs. Its messages say what the check cannot tell, and what to do.
- hep-ml: `compare_model_runs.py --baseline-events`: the detectable effect and its text follow `--level`. At 0.95 nothing changes. Seed scores
  keep 5% two-sided at every level.
- hep-ml: search, batch chunks and confirmation are tested with both trainers, for classification and regression, on outer folds of `make_grouped_splits.py`.
- hep-ml: `search_hyperparameters.py` records `OMP_NUM_THREADS` and `MKL_NUM_THREADS` of each network training and warns when
  the successful trials of a search mix settings; a refused split manifest names the missing group, the empty split or the group in two splits.
- hep-ml: `compare_model_runs.py --help` and the pages on ablations and on searches say how far the interval is too narrow when the scores of one arm are skewed
  from seed to seed.
