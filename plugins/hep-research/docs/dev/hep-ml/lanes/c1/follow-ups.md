# Follow-ups of lane C1

- `id_column` of I2 (written by C2) is read here already. Until a run has it, the meaning of the manifest ids is judged from their form, and ids
  0 to n-1 give a warning in place of a refusal.
- Two samples with different spellings of one group that the training does not know get different folds; no tool compares them.
- `calibration.py` does not record for which fold rule its scores were made; `apply_bdt.py` warns when a calibration is used with `average`.
- `scores.csv` of a run is not read: the summary records no hash of it, and no check needs it.
- `inference.py` and `apply_bdt.py` apply the same calibration file; the maps come from `calibration.py` in the latter, and are written
  again in the former. Q2 or D2 could use one function.
- E counts only the flag 1; it could name the rows without a check (`domain.not_checked`).
