- hep-ml: `assets/inference.py` scores every model that `train_classifier.py` writes: set models (`PFN`, `ParTLite`), regressions
  (raw output) and tables of every format of `table_reader.py` (`--tree` for ROOT).
  - New `--scored-sample FILE` with `--keep-columns A,B`: raw score, calibrated score, domain flag and the kept columns with their
    cells unchanged, and a sidecar `FILE.json` with hashes, calibration and fold rule, for `score_systematics.py` and
    `compare_quantized_scores.py`. It needs unique ids. `--output` is as before: its `score` is the calibrated score.
  - `--calibration` applies temperature and vector scaling to more than two classes; the class names must equal the labels.
  - The domain check uses the `domain_features` of the checkpoint; for set models these are summary features (multiplicity, sums,
    largest values), and the summary says so. Declared sentinels are filled as in training, with their rate beside the training rate.
  - Data and simulation: `--sample-kind` and `--region control|sideband|unblinded`. A label of `--status` other than `synthetic` and
    `asimov` means data. `--scored-sample` needs the region of data; other calls without it work as before and get a warning.
  - A row with a parameter outside the training range of a parameterized model is scored and flagged `outside:parameter:<name>`.
  - A row with a non-finite real particle gets an empty score, as a row with a non-finite feature did before.
  - Scores of present checkpoints do not change (up to 4,096 rows exactly, beyond that and with a calibration within 1e-6).
    **Now refused** (exit 2, nothing written), with the remedy:

    | Refused | Remedy |
    | --- | --- |
    | CSV rows with more or fewer cells than the header, also a comma at the end of the rows only | write the table again with one cell per column |
    | A blank line between rows | remove it |
    | A repeated column name, also of a column that is not used | rename or drop the column |
    | Text behind a quoted cell (`"a" b`) | quote the whole cell |
    | `--id-col ""` (the index column of pandas as id) | give the column a name |
    | A calibration parameter that is text, not finite or not of the right number; a temperature that is not positive; `prior_ratio_change` that is not finite and positive | write the calibration again with `calibration.py` |
    | A two-class calibration that lists classes | drop `classes` |
    | An output that names an input or another output, with a checkpoint or with `--external-scores` | another path |

  - A checkpoint, calibration or split manifest with content of the wrong type gives exit 2 and a reason; several ended in a traceback
    with exit 1, the code for rows outside the training domain. A step with a mean of the wrong length or a standard deviation of zero, an
    unknown task and labels that do not fit the outputs are refused; before, such a checkpoint gave scores.
