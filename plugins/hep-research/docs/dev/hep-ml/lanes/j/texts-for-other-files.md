# Texts for files that this lane does not own

- `CHANGELOG.md`: `changelog.md` of this folder.
- `skills/hep-ml/README.md`: take `sbi_diagnostics.py` out of the line "In preparation" and add to the list: "`sbi_diagnostics.py`:
  calibration of posterior draws or ratio estimates of any framework, with the power of the report; exit 1 when miscalibrated, 3 when inconclusive."
- `docs/capability-matrix.md`, row of `sbi_diagnostics.py`: hep-ml | tested (E1) | synthetic input only: ranks by enumeration, false-alarm rate of the
  whole report on 12 kinds of correct posteriors, 60 kinds of honest input that must not be refused, known, local and tail faults,
  reported against detected power
  (`tests/skills/hep_ml/test_sbi_diagnostics.py`, `docs/dev/hep-ml/lanes/j/studies/`).
- `skills/hep-statistics/references/ml-assisted-inference.md`, "Simulation-based posteriors" (owner: hep-statistics): "Report coverage as a
  function of the parameter" reads as if a correct posterior were nominal at every parameter value. It is not; see the page section of this lane.
