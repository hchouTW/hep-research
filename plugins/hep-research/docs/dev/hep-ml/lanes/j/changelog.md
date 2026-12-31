In place of the line on `scripts/sbi_diagnostics.py` in the entry of S1:

- hep-ml: `scripts/sbi_diagnostics.py` checks posterior draws (ranks of the true value, distance to random points, bins of a quantity computed
  from the data, width against the prior) and ratio estimates p1/p0 (reliability, normalization, E0[r] = 1 and E1[1/r] = 1) from files of any
  framework. The error rate is that of the whole report. It is inconclusive when a declared fault would be missed at the given sample size,
  when draws that were called independent are not, or when rare large ratios dominate a mean; a data column that was computed from the true
  value or from the draws is named and not used, as far as this can be recognized. `references/sbi-training.md` no longer asks for coverage in bins of the
  true parameter: a correct posterior is not nominal there.
