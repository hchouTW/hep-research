# Follow-ups of lane C1

- I2 has no field for the name of the id column of the training table. `apply_bdt.py` therefore takes `--id-column`, the column `id`, or the
  event key, and must judge from their form whether the manifest ids are event keys, own ids or row numbers. With a recorded name (optional
  field of C2, null for row numbers) it could look the ids up without `--id-column`, and refuse in place of the warning for ids 0 to n-1.
- `calibration.py` does not record for which fold rule its scores were made; `apply_bdt.py` warns when a calibration is used with `average`.
- `scores.csv` of a run is not read: the summary records no hash of it, and no check needs it.
- `inference.py` and `apply_bdt.py` apply the same calibration file; the maps come from `calibration.py` in the latter, and are written
  again in the former. Q2 or D2 could use one function.
- `interface_checks.scored_sample_problems` compares `domain` with exactly three counts, so it reports every sidecar that has the optional
  fields `full_model` and `range_failures`. The tests of this lane compare the counts themselves (`without_counts`); the shared check should
  accept the two fields, then `without_counts` goes. Needed before a test of E reads an output of this tool (JN-1).
- E counts only the flag 1; it could name the rows without a check (`domain.not_checked`).
