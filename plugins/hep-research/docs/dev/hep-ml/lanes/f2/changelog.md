- hep-ml: `train_bdt.py` is faster and needs less memory: only the needed columns are read, as arrays; `tree_method` "hist" makes one matrix per
  fold for the whole grid; only the models of the best grid point are kept. On the CPU models, scores, selection and metrics stay
  byte-identical.
- hep-ml: **Changed numbers** in `train_bdt.py`: with more than 20,000 events `importance.tree_shap_mean_abs` comes from a random subsample of 20,000
  events. The output says so and gives the error of the draw (`tree_shap_standard_error`). `"importance_events": "all"` gives the earlier values.
  Gain, cover, models, scores and metrics do not change.
- hep-ml: `train_bdt.py` has the option `device` ("cuda", for the xgboost backend). A run ends as `incomplete` when XGBoost finds no such GPU. It has not
  been tested on a GPU.
- hep-ml: `train_bdt.py` ends with exit 2 and a message where it ended with a traceback: NaN, infinite or mistyped values in the configuration, infinite features
  with the xgboost backend, damaged files, a training that the backend refuses. A run without a result removes the files that it added.
- hep-ml: `train_bdt.py` now refuses tables whose content was guessed before: a CSV row with another number of cells than the header, a blank line between
  rows, repeated column names, `.npz` columns longer than the label column, a null id, label, key or mass, and ids, labels or keys stored as bytes,
  dates or decimals. A feature stored as decimals is refused too. A null in a feature counts as missing.
