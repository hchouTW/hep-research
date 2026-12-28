- hep-ml: `assets/inference.py` scores every model that `train_classifier.py` writes: set models (`PFN`, `ParTLite`), regressions
  (raw output) and tables of every format of `table_reader.py` (`--tree` for ROOT).
  - New `--scored-sample FILE` with `--keep-columns A,B`: raw score, calibrated score, domain flag and the kept columns with their
    cells unchanged, and a sidecar `FILE.json` with hashes, calibration and fold rule, for `score_systematics.py` and
    `compare_quantized_scores.py`. It needs unique ids. `--output` is as before: its `score` is the calibrated score.
  - `--calibration` applies temperature and vector scaling to more than two classes; the class names must equal the labels.
  - The domain check uses the `domain_features` of the checkpoint; for set models these are summary features (multiplicity, sums,
    largest values), and the summary says so. Declared sentinels are filled as in training, with their rate beside the training rate.
  - A row with a non-finite real particle gets an empty score, as a row with a non-finite feature did before.
  - Scores of present checkpoints do not change (up to 4,096 rows exactly, beyond that and with a calibration within 1e-6).
    **Now refused** (exit 2): a CSV input with rows of different length, blank lines between rows or repeated column names; a
    calibration with a temperature that is not positive; an output path that names an input.
