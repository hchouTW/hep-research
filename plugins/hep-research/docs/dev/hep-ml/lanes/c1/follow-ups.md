# Follow-ups of lane C1

- `id_column` of I2 (written by C2) is read here already, with or without a name for the kinds `event-key` and `row-number`. Until a run has it, the meaning of the manifest ids is judged from their form, and ids
  0 to n-1 give a warning in place of a refusal.
- Two samples with different spellings of one group that the training does not know get different folds; no tool compares them.
- A group name that lost its value (printed with few digits, or in a notation that is no number here) cannot be recognized. It is a new
  group, or by chance another training group, and its events can be training events in another fold. Only the statement `unknown_groups` and a compared
  id column show it. The random test counts these cases separately. An `id` in the training configuration closes the gap; C2 and B2 could
  ask for it when folds follow groups.
- `calibration.py` does not record for which fold rule its scores were made; `apply_bdt.py` warns when a calibration is used with `average`.
- `scores.csv` of a run is not read: the summary records no hash of it, and no check needs it.
- `inference.py` and `apply_bdt.py` apply the same calibration file; the maps come from `calibration.py` in the latter, and are written
  again in the former. Q2 or D2 could use one function.
- E counts only the flag 1; it could name the rows without a check (`domain.not_checked`).
