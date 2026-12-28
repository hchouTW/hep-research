# Texts for files that lane P1 does not own

- `docs/capability-matrix.md`, row "Machine learning on detector signals": replace "page `references/detector-signal-ml.md` with
  headings only" by "page `references/detector-signal-ml.md`: waveforms, cluster and hit splitting, learned particle identification,
  digitization, deployment; closed-form tables recomputed in `tests/skills/hep_ml/test_lane_p1.py`; asset `waveform_regressor.py`
  (synthetic pulses)". Status as decided at the join.
- `CHANGELOG.md`: the line of the page exists. Add: "Seven pages of hep-detector now link to the section of
  `detector-signal-ml.md` that treats the topic they hand over (waveforms, digitization, cluster splitting in silicon and
  calorimeters, combined particle identification)."
- `docs/reference-inventory.md` and other generated lists: regenerate with their tools after the merge.
