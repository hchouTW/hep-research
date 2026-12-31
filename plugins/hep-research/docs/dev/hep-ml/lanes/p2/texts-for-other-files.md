# Texts for files that this lane does not own

- `skills/hep-ml/README.md`, row `assets/`: replace "`waveform_regressor.py` (in preparation)" by "`waveform_regressor.py` (regression of
  pulse parameters with a predicted uncertainty, on synthetic pulses, against the optimal filter and a template fit)".
- `skills/hep-ml/references/detector-signal-ml.md`, section "Waveforms" (P1): the words "also in preparation" go; numbers in
  `numbers-for-p1.md` of this folder.
- `docs/capability-matrix.md`, a row of its own: "Regression of pulse parameters with a predicted uncertainty (`waveform_regressor.py`) |
  hep-ml | tested (E1 + PyTorch 2.14.1 on CPU) | synthetic pulses only: filter against `frontend_response.py`, information bound,
  posterior mean by numerical integration, pulls, saturation, noise mismatch, held-out channels (`test_waveform_regressor.py`,
  `docs/dev/hep-ml/lanes/p2/studies/`)".
- `CHANGELOG.md`: `changelog.md` of this folder; the word "stub" in the entry of S1 goes.
