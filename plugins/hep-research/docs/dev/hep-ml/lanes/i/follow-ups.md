# Follow-ups of lane I

- `domain_shift_report.py` (lane N1): with groups in one sample only, a value that lies in one group shows no spread in either sample. Here this gave
  56 alarms in 150 reports for 1% tails before a mark needed 10 expected groups. The bootstrap of N1 has a row-level guard but no such condition; whether its
  distances are affected was not tested.
- Power when only one of the samples has groups is not computed; it would need a model of the group effect in the other sample.
- Low-level inputs (cells) and event weights are not supported.
