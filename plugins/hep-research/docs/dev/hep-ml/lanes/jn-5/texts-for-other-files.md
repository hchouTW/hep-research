# Texts for files that this join does not own (T9)

Unchanged from lanes P1 and P2: `lanes/p2/texts-for-other-files.md` (README, CHANGELOG) and `lanes/p1/texts-for-other-files.md` (CHANGELOG). One
row of `docs/capability-matrix.md` is needed, not two; it replaces "page `references/detector-signal-ml.md` with headings only":

- "Machine learning on detector signals (waveforms, clusters, particle identification) | hep-ml | tested (E1 + PyTorch 2.14.1 on CPU) for waveforms, the
  other topics are method text | page `references/detector-signal-ml.md`, closed-form tables recomputed in `test_lane_p1.py`; asset `waveform_regressor.py`, synthetic
  pulses only: filter against `frontend_response.py`, information bound, posterior mean, pulls, saturation, noise mismatch, held-out channels
  (`test_waveform_regressor.py`); the same pulses through `train_classifier.py` and `train_bdt.py` (`test_join_pulses.py`)".
