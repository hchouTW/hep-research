- hep-ml: `train_bdt.py` is faster with more than 20,000 events and needs less memory. At 200,000 events a run takes about 0.4 of the time with the default
  settings. Most of that comes from the TreeSHAP subsample of the next entry: with `"importance_events": "all"` it is 0.92, and 0.95 with the scikit-learn
  backend. Up to 20,000 events nothing is gained with one grid point. Memory is 0.66 at 200,000 and 0.51 at 5,000,000 events. On the CPU models, scores,
  selection and metrics stay byte-identical.
- hep-ml: **Changed numbers** in `train_bdt.py`: with more than 20,000 events `importance.tree_shap_mean_abs` comes from a random subsample of 20,000
  events. The output says so and gives the error of the draw (`tree_shap_standard_error`). The error is null when fewer than 25 drawn events carry the
  value (`tree_shap_carriers`), as for a flag that is rarely set; a few far values that the draw misses altogether are not noticed. `"importance_events": "all"` gives the earlier values; a number must be at least 1000.
  Gain, cover, models, scores and metrics do not change.
- hep-ml: `train_bdt.py` has the option `device` ("cuda", for the xgboost backend). A run ends as `incomplete` when XGBoost finds no such GPU. It has not
  been tested on a GPU.
- hep-ml: `train_bdt.py` ends with exit 2 and a message where it ended with a traceback: NaN, infinite or mistyped values in the configuration, infinite features
  with the xgboost backend, damaged files, a ROOT branch with fewer entries than its tree, a training that the backend refuses. A run without a result removes the files that it added.
- hep-ml: `train_bdt.py` takes tables that it refused: a null in a feature (missing), a CSV file with a byte-order mark, a Parquet table that repeats a
  column which is not needed, the full name "branch/leaf" of a split ROOT branch.
- hep-ml: `train_bdt.py` refuses input that it took before, each time because a needed value is not certain:
  - a CSV row with more or fewer cells than the header: its cells may be shifted. Empty cells after the last column are taken when every row has
    the same number of them.
  - a CSV file with a quote that is not closed in its line, unless the quoting is correct: the rows up to the next quote were lost without a message.
  - a needed column whose name the table has twice: the last one was taken.
  - a needed `.npz` column longer than the label column: the extra values were ignored.
  - a null in the label (it counted as background), or in the row id, a key or the mass.
  - the name of a ROOT leaf that several split branches have, such as `pt` of `vec` and `mu`: the first one was taken. Write `vec/pt`.
  - a Parquet folder in which a part lacks the label (its events counted as background), the row id or a key. The same for a feature, a weight or a
    mass, which ended in a traceback.
  - `missing_values` that is a list with entries or a text: it was ignored, so the sentinels were used as numbers.
- hep-ml: `train_bdt.py` warns when ids, labels or keys are stored as bytes. It names them b'...', as before; `apply_bdt.py` reads the text inside.
  It also warns when no event of one class has a value of a feature that the other class has, and when a field was added to an RNTuple after its first rows.
- hep-ml: `apply_bdt.py` cannot read three inputs yet that `train_bdt.py` takes: a Parquet folder, the short name of a split ROOT leaf, and an RNTuple field with
  a dot in its name. Write the new events as one table with the feature names.
