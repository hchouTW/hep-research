In place of the line on `scripts/generative_report.py` in the entry of S1:

- hep-ml: `scripts/generative_report.py` compares a generated sample with full simulation in bins of the conditions: chi-square, tails and
  shares below a threshold per feature, and the split test of `domain_shift_report.py`. The error rate is that of the whole report, also with
  groups, ties and zeros. A different spectrum of the conditions is matched and not called a fault. It is inconclusive when a test did not run,
  when files share events, or when a declared distortion would be found in some bin with a power below 0.8. It reports the weakest distortion that is found, and
  Fréchet and kernel distances with errors and a floor brought to the size of the comparison. `references/fast-simulation-validation.md` no longer says that
  an AUC of 0.5 means indistinguishable.
