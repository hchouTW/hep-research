# Texts of lane L for files it does not own

Already on the branch, for the wiring check only: the number of scripts in `skills/hep-ml/README.md` and one short line in `CHANGELOG.md`.
The texts below replace them (lane FIX-4).

**`CHANGELOG.md`**, in place of the short line:

- hep-ml: `scripts/compare_quantized_scores.py` compares the scores of a model and of its quantized version for the same events: score
  differences, migration at declared cuts and at targets for which each model gets its own cut, change of efficiency and rejection
  per class and bin, reachable efficiencies of tied scores, scores beyond the range of a declared number format (clipped, wrapped or other). The
  uncertainties are those of the events that migrate; heavy events and whole groups that did not migrate widen them, and a chosen cut widens them by
  every pair of cuts that the events do not exclude. The verdict is `pass`, `fail` or `inconclusive` against declared tolerances; none has a default.

**`skills/hep-ml/README.md`**, for the list of scripts:

- `compare_quantized_scores.py`: a floating-point model against its quantized version, event by event, from two score files of any tool chain; judged against declared tolerances.

**`docs/capability-matrix.md`**, row "Comparison of a quantized model with its original": status as the page defines it for a tool tested on
synthetic input only (the tool had its row before FIX-3 removed the parked lanes); evidence: closed form for rounded uniform scores, exact counts of clipped scores, exhaustive search over all cuts, toys of
the coverage and of the verdicts, also with a few heavy events, whole groups and targets on held-out models (`tests/skills/hep_ml/test_compare_quantized_scores.py`, study in `docs/dev/hep-ml/lanes/l/`). Not run with the
emulation of a real firmware project.

**`skills/hep-ml/references/export-and-deployment.md`** (no owner in this task; suggestion): the FPGA row and the line "quantization-aware training
(QKeras, Brevitas) before hls4ml" could link to `ml-analysis-validation-and-deployment.md#comparing-a-quantized-model`; hls4ml 1.4.0
deprecates the Keras 2 front end with the first QKeras.

**`VALIDATION.md`**, entry of the lane: base seed 20261228 + task, commands and cases in `docs/dev/hep-ml/lanes/l/studies/`, numbers in `state.yaml`. Covered: rows of the
card. Not covered: scores of a real firmware emulation, weights that depend strongly on the score, weights that the sample lacks.

**`docs/dev/hep-ml/interfaces.md`**: text in `interfaces-i3.md`.
