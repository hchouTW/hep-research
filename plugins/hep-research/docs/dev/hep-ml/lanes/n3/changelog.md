- sci-fix MODEL-COMPARISON-TEST-SAMPLE (S2, advisory SFA-2026-<number>; affected since 0.3.0): `compare_model_runs.py` no longer calls a variant
  better or worse from seed scores alone. All seeds are scored on one finite test sample, which favours one model by chance: two
  models of equal true AUC (5 seeds, 2,000 test events) were called different in 57 of 60 trials. **Changed results**: for an
  interval that excludes zero the verdict starts with `seed-difference-only` and speaks of this test sample; numbers and the
  "Not supported" text stay. New: per-event scores (`--baseline-events`, `--variant-events`, `--metric auc|rmse`, optional weights and groups)
  give an interval that covers the test sample and the seeds; only these can give "Supported". Every report has the new fields
  `comparison_kind` and `uncertainty`. A comparison without an estimable uncertainty is `incomplete`, exit 3. With 2 or 3 seeds whose spread dominates, the
  interval is too narrow (13% and 8% false differences at 5% nominal); the help says so.
