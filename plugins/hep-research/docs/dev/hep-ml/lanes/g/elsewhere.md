# Texts of lane G for files it does not own

**`CHANGELOG.md`**, in place of the line on `scripts/search_hyperparameters.py` under "in preparation":

- hep-ml: `scripts/search_hyperparameters.py` searches hyperparameters of `train_bdt.py`, `train_classifier.py` or a user command by grid, random
  search or successive halving, with grouped folds and one record per trial (failed and timed-out ones too). `plan`, `run`, `collect`; a
  stopped run is resumed, and the trials can run as a campaign of the batch adapter. The value of the winner carries the label
  `optimization-biased`. `confirm` compares it with a reference configuration on events that no trial used (outer folds, a test split or a
  second table) and says better, worse, no better (a gain of the declared smallest effect is excluded) or inconclusive. Every confirmation of a
  search, also of another winner on the same events, is registered, numbered and listed; later ones use a stricter level.

**`skills/hep-ml/README.md`**: take `search_hyperparameters.py` out of the line "In preparation" and add to the list:

- `search_hyperparameters.py`: hyperparameter search (grid, random, halving) with grouped or nested folds, a record of every trial, batch chunks, and a confirmation of the winner against a reference on unused events.

**`docs/capability-matrix.md`**, row "Hyperparameter search with a budget record": commands `plan`, `run`, `collect`, `confirm`; status as the page
defines it for a tool tested on synthetic input only; evidence: null toys (nested performance, selection effect, verdict rate), a stub
objective with a known optimum, resume after SIGKILL, chunks through the scheduler shims (`tests/skills/hep_ml/test_search_hyperparameters.py`). Not
yet run with the merged `fold_manifest`, network trainer of WP-D and O2 manifests together (JN-4).
