# Disposition of review round 4 (reviewed head 8687bb2a4), second worker

| Finding | Disposition |
| --- | --- |
| R4-1 major, row-level condition far too strict for ties | fixed in 8903872f5, aae3242b8 and 6f98cec3a: reference drawn from the pooled cell fractions (`row_level_test`, `cell_spread`) |
| R4-2 minor, p-value cut off at the threshold | fixed in 8903872f5: the larger p-value is reported |
| R4-3 minor, `not_run` for effective training rows; two reason words | fixed in 8903872f5: detail and `n_eff_train_rows_per_sample`; `too-few-groups` in both tests, the word that I5 allows (each single row is a group there) |
| R4-4 minor, NaN for a period of weight zero | fixed in 8903872f5: `null` |

**Beyond the finding.**
- The same fault without groups. The asymptotic p-value missed a flag in 1% against 4% of 2,000 rows in two thirds of the cases, in the released script too. `ks.p` stays (acceptance
  row "N2 unchanged"), the new `ks.p_ties` decides for features with ties.
- The classifier path was right for ties. It took the weights as independent of the score; with a flag that carries 20 times the weight this raised the alarms (`tied-study.json`, "heavy flag").
- Card limit on power: at most 5% of the toys below c674a00d4. Met in all cases with a limit; the largest losses are 13 of 300. They come with fewer false alarms: two conditions must hold.

**Order.** The card and both study scripts were frozen before the counted runs (`studies/frozen.sha256`). Two pilots and a trial of 100 toys with other seeds came before. The first pilot showed
the false alarms of one heavy row in a thin tail; the code was corrected (aae3242b8). In the trial the generator of "weights of the feature" drew without replacement from a small pool
and so made a real shift; it was corrected. No limit changed after a run.

**Not covered,** said on the page: a value with large weights that a weighted sample does not contain, beside an unweighted one (13.6% alarms at 5%), and a rare condition shared by whole runs.
