# Texts for files that this lane does not own

- `CHANGELOG.md`: `changelog.md` of this folder.
- `skills/hep-ml/README.md`: take `generative_report.py` out of the line "In preparation" and add to the list: "`generative_report.py`: generated sample
  against full simulation in bins of the conditions, with one error rate for the whole report and the power for declared distortions; exit 1 when a difference is found, 3 when inconclusive."
- `docs/capability-matrix.md`, row of `generative_report.py`: hep-ml | tested (E1) | synthetic input only: false-alarm rate of the whole report on 14 kinds of
  equal samples, local, correlation, tail, width and zero faults, stated against detected power, closed forms of both distances
  (`tests/skills/hep_ml/test_generative_report.py`, `docs/dev/hep-ml/lanes/i/studies/`).
