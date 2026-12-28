# Follow-ups of lane I

- `domain_shift_report.py` (lane N1): with groups in one sample only, a value that lies in one group shows no spread in either sample. Here this gave
  56 alarms in 150 reports for 1% tails before a mark needed 10 expected groups. The bootstrap of N1 has a row-level guard but no such condition; whether its
  distances are affected was not tested.
- Power when only one of the samples has groups is not computed; it would need a model of the group effect in the other sample.
- Low-level inputs (cells) and event weights are not supported.
- Kernel distance: the jackknife error follows the estimate (correlation 0.84 in 1,500 toys; exact value more than two errors above the estimate in 6.5%), so the
  row "closed form, kernel" is not met. The estimate itself is unbiased. An interval on another scale could mend it; the distances decide nothing.
- Row "hundred-events" demanded `inconclusive` in all of 51 reports of equal samples. One had a false alarm, which an error rate of 5% allows. The row was set wrongly
  and stays not met; none of the 51 was `no-difference-found`.
