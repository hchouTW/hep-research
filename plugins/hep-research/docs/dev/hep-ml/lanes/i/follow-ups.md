# Follow-ups of lane I

- Done by FIX-2 (`lanes/n1/one-sided/port-card.md`): groups in one sample only are compared, and the case "groups-in-one" of the study is restored there.
- Power when only one of the samples has groups is not computed; it would need a model of the group effect in the other sample.
- Low-level inputs (cells) and event weights are not supported.
- Kernel distance: the jackknife error follows the estimate (correlation 0.84 in 1,500 toys; exact value more than two errors above the estimate in 6.5%), so the
  row "closed form, kernel" is not met. The estimate itself is unbiased. An interval on another scale could mend it; the distances decide nothing.
- Row "hundred-events" demanded `inconclusive` in all of 51 reports of equal samples. One had a false alarm, which an error rate of 5% allows. The row was set wrongly
  and stays not met; none of the 51 was `no-difference-found`.
- Conditions that vary inside a group are compared only if both samples hold the same lists. A test for other lists needs a model of what the rows of a group share.
- The ratio of two spectra is fitted with smooth terms. Peaks of 1% to 4% in one spectrum gave no excess of alarms in 60 toys each, but no proof covers sharp forms.
- With 16,000 rows and 3 tilted conditions 14 of 100 reports had a bin that was not compared: the check after the matching sees what the terms leave.
