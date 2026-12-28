- hep-ml: `assets/train_classifier.py` trains three models for two tasks.
  - `--model mlp|pfn|part-lite`. The set models read particle columns (`--particle-columns`, `--mask-column`) and optional
    event-level features; the multiplicity cap and the truncated fraction are recorded. `PFN` and `ParTLite` have the keyword `n_event`.
  - `--task regression` with the losses `mse`, `l1`, `huber` and `quantile`; `run_summary.json` gets `regression_validation`, with
    the closure on a second sample when `--closure-data` is given.
  - `--disco-lambda` with `--protected-column`: the DisCo penalty on background events. The sculpting on the test split is reported
    with and without the penalty, with the loss of rejection; for this the same model is trained a second time without it.
  - `--parameter-columns`: background gets parameter points drawn from the signal of its split, with a recorded seed.
  - `--missing-values`: declared default values such as -999 become the training mean plus an indicator column. The training
    domain is built from the filled values.
  - `--patience`, `--stop-after-epoch` and `--resume last.pt`; on a CPU a resumed run equals the uninterrupted one exactly.
  - Input tables: CSV and `.npz` through `assets/table_reader.py`, and Parquet and ROOT when that reader has them.
  - **Changed numbers:** `--num-workers` is now 0 by default (it was 2), and without workers the new `--loader memory` indexes whole
    batches (10 to 15 times faster per epoch on 200,000 rows). The order of the batches no longer depends on the workers. A run with
    the old default, or with workers, gets another order from the second epoch on and so other numbers for the same seed; the mean
    AUC over five seeds changed by much less than the spread between seeds. A run with `--num-workers 0` keeps its numbers.
- hep-ml, **changed input rules** of `train_classifier.py`: a class label that is no whole number is refused (1.7 was read as 1), and
  so are a CSV file with blank lines inside, with rows of another length than the header or with repeated column names, and the id or
  label column among the features. `weights.used_in` of a sample with unit weights says `loss` (it was empty, which
  `write_ml_artifact.py` refused).
- hep-ml: `training_data.py` accepts particle masks of the integers 0 and 1 in every function and refuses other values.
- hep-ml: a run of `train_classifier.py` that is refused prints JSON with `status`, `status_label` and `error` on stdout, besides the line
  on stderr. A bad or missing table, or a missing package for its format, leaves no output folder.
