# Follow-ups of lane D1

| For | What |
| --- | --- |
| D2, JN-3 | A regression model has `output_offset` and `output_scale` in its configuration. `build_model` and `load_model` apply them; a direct `MLPClassifier(...)` would give values in units of the spread |
| O1, JN-3 | Read the mask column with `as_stored`: a mask that comes as float is refused, as I7 says |
| T8 | Lines in `SKILL.md`, the README of the skill and the capability matrix on set models, regression and resume. The decorrelation page can name `--disco-lambda` and `--parameter-columns` |
| Reference pages | A squared-error regression on a skewed target needs a large validation split: with 10,000 events three runs were 0.8, 5.7 and 7.3% off, with 80,000 events 0.6, 1.0 and 2.4%. The help of the trainer says so; a reference page can too |
| Owner of `train_bdt.py` | `regression_checks` weights response, resolution and outliers with \|w\|, the fault of finding D1-R1-1. `_signed_quantiles` in `training_loop.py` has a rule for signed weights; it is NumPy only |
| Owner of `hep_metrics.py` | `cell_resample`: with two events at the same point the neighbour query can return the twin first, so that the cell stops before it holds the negative event itself, which stays negative while `cells_still_negative` is 0. The trainer warns; the cell should start with its seed |
