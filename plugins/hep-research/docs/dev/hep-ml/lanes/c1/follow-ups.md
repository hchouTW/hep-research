# Follow-ups of lane C1

- I2 has no field for the name of the id column of the training table. `apply_bdt.py` therefore takes `--id-column`, the column `id`, or the
  event key. C2 could record it as an optional field.
- `calibration.py` does not record for which fold rule its scores were made; `apply_bdt.py` warns when a calibration is used with `average`.
- `scores.csv` of a run is not read: the summary records no hash of it, and no check needs it.
- `inference.py` and `apply_bdt.py` apply the same calibration file; the maps come from `calibration.py` in the latter, and are written
  again in the former. Q2 or D2 could use one function.
- A failing comparison of thousands of folds in `test_apply_bdt.py` takes unittest about 20 minutes to print its difference. A passing run is not affected.
