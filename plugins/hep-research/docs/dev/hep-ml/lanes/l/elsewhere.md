# Texts of lane L for files it does not own

**`CHANGELOG.md`**, in place of the line on `scripts/compare_quantized_scores.py` under "in preparation":

- hep-ml: `scripts/compare_quantized_scores.py` compares the scores of a model and of its quantized version for the same events: score
  differences, migration at declared cuts and at targets for which each model gets its own cut, change of efficiency and rejection
  per class and bin, reachable efficiencies of tied scores, clipped and wrapped scores of a declared number format. The uncertainties are
  those of the events that migrate. The verdict is `pass`, `fail` or `inconclusive` against declared tolerances; none has a default.

**`skills/hep-ml/README.md`**: take `compare_quantized_scores.py` out of the line "In preparation" and add to the list:

- `compare_quantized_scores.py`: a floating-point model against its quantized version, event by event, from two score files of any tool chain; judged against declared tolerances.

**`docs/capability-matrix.md`**, row "Comparison of a quantized model with its original": status as the page defines it for a tool tested on
synthetic input only; evidence: closed form for rounded uniform scores, exact counts of clipped scores, exhaustive search over all cuts, toys of
the coverage and of the verdicts (`tests/skills/hep_ml/test_compare_quantized_scores.py`, study in `docs/dev/hep-ml/lanes/l/`). Not run with the
emulation of a real firmware project.

**`skills/hep-ml/references/export-and-deployment.md`** (no owner in this task; suggestion): the FPGA row and the line "quantization-aware training
(QKeras, Brevitas) before hls4ml" could link to `ml-analysis-validation-and-deployment.md#comparing-a-quantized-model`; hls4ml 1.4.0
deprecates the Keras 2 front end with the first QKeras.
