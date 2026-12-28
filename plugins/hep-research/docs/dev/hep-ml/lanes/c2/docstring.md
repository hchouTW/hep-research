Text for the docstring of `scripts/train_bdt.py` (entered by lane F2 in JN-7).

Under "Method":

  records  for apply_bdt.py the run summary has rounds_per_fold, missing_rates, id_column (what the ids are: a column, or row numbers),
           training_sample_kind as declared (null when not), and domain models: for each frequent pattern of missing features one model of
           check_surrogate_domain.py (domain_model_<n>.json), fitted without weights on a seeded subsample of at most domain_events rows.
           It describes the training sample as a whole, not the training part of one fold. The 1% thresholds come from held-out rows; a pattern
           with fewer than 400 rows has none and gets no model (domain_not_modelled). flagged_fraction gives the expected fraction of
           flagged events of the same population and its 95% limit, including 3 / (rows + 1) for each feature that is constant in
           training. Relations between features that hold to within the rounding of float32 are checked to that precision only. A sentinel stored in single precision is not recognized: warning.

In the list of optional configuration keys:

                  "training_sample_kind" ("simulation"|"data"|"mixed"; default: not declared), "domain_events" (10000; 0 for no domain
                  models, otherwise at least 400), "domain_max_patterns" (20)

In the output list: domain_model_<n>.json; "domain_check" on stdout; and in "warnings": a sentinel in single precision.
