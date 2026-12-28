# Text of the CHANGELOG entry (join JN-3)

- hep-ml: `inference.py` counts the rows that the model was trained on (`training_events`, also in the sidecar of a scored sample) and warns
  when there are any; `score_systematics.py` warns when files with training or validation events of a network, or files that were not
  checked, enter templates.
- hep-ml: `inference.py` passes on every warning of a calibration file and warns when the map is biased, worse than none, undecided or
  judged on its own fit sample; outcome and verdict stand in the summary.
- hep-ml: `train_classifier.py` records the number of batches without the DisCo penalty and warns above 10 %. `config.json` is written, and
  old checkpoints are removed, only when the training starts, so a refused run leaves the files of an earlier one alone.
- hep-ml: a declared missing value beyond the range of float32 (such as 1e39) no longer matches infinity.
- hep-ml: `score_systematics.py` names the samples and the numbers when shared ids look like changed labels.
- hep-ml: the network chain is tested on CSV, `.npz`, Parquet and ROOT files with particle lists against forward passes in NumPy.
