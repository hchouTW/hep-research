CHANGELOG entries of lane A (section Unreleased). NEXT-n: the next free advisory numbers.

- sci-fix BDT-WEIGHT-SCALE (S1, advisory SFA-2026-NEXT-1; affected since 0.14.0): `train_bdt.py` divides the training weights of each fold by their
  mean |w| (`training_weight_scale`: `mean-one`, the default, or `none`). Before, small weights fell below the absolute split limits of XGBoost and
  scikit-learn, and the run ended with `ok` and an AUC near 0.5. **Changed results**: every run whose mean |w| is not 1. A selected fold model without a
  split now gives `failed` (exit 1) and leaves no `run_summary.json`; a class with too little training weight gives a warning. An integer weight
  equals that many copies of an event only with `none`.
- `train_bdt.py`: new option `class_balancing: equal-sum`, per fold and on training weights only; the factors are in the run summary.
- sci-fix BDT-ASIMOV-TIED-SCORES (S1, advisory SFA-2026-NEXT-2; affected since 0.14.0): with `objective: asimov`, `train_bdt.py` evaluates cuts only between
  distinct scores. **Changed results**: Z and the selected model no longer depend on the row order of the file (example: 10.59 with the signal rows
  first and 1.71 in mixed order; now 1.71 for both). New output `asimov_best_cut` (cut, s, b, background n_eff), a warning below 10 effective
  background entries, and the option `asimov_min_background_neff`.
- sci-fix BDT-EVENT-KEY-FORM (S2; affected since 0.14.0): `train_bdt.py` keeps event numbers above 2^53 exact and gives each key column one form,
  recorded in `folds.key_forms`. **Changed results**: the folds of event numbers above 2^53 (with 2 or 4 folds such input was refused), of float-typed
  keys and of text keys with a zero fraction. Integer keys below 2^53 keep their folds.
- robust-fix: `train_bdt.py` refuses an event-number column whose length differs from the label column (exit 2 instead of a traceback, or of silently
  ignoring extra rows before). After `failed` it names the files of an earlier run that are still in `--out-dir`.
