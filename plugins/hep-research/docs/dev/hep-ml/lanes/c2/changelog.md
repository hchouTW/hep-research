CHANGELOG entry of lane C2 (section Unreleased):

- hep-ml: `scripts/train_bdt.py` records what a later scoring of other samples needs. New fields of `run_summary.json`: `id_column`,
  `rounds_per_fold`, `training_sample_kind` (new optional configuration key: `simulation`, `data` or `mixed`; null when not declared),
  `missing_rates`, and `domain_models`, one file `domain_model_<n>.json` for each frequent pattern of missing features with its sha256.
  - A domain model is fitted on at most `domain_events` rows (default 10,000; 0 for none) of the whole training table, without the event
    weights; its 1% thresholds come from held-out rows. It describes the training sample as a whole, not the training part of one fold.
  - A pattern with fewer than 400 rows, or beyond the `domain_max_patterns` (20) most frequent ones, has no model;
    `domain_not_modelled` gives the reason. `flagged_fraction` says how far the 1% can be off for a small sample; it includes
    that a feature which was constant in training can have another value. `dropped_directions`, `constant_features` and
    `rounding_allowance` show what the model cannot see.
  - A column that holds the declared sentinel rounded to single precision gives a warning and the field `rounded_sentinels`: the
    trainer takes such values for numbers, as before.
  - NaN or infinity in `units`, `missing_values` or `hyperparameters` is refused at the start (exit 2); before, the run ended in a traceback
    after the training.
  - Scores, models and all other fields do not change. The output has the new block `domain_check`.
- hep-ml: `scripts/write_ml_artifact.py` lists the files of `domain_models` as outputs (`domain-model:<n>`), and refuses a missing file or
  one with another sha256.
