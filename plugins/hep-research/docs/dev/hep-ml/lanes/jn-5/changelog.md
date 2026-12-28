# Text of the CHANGELOG entry (join JN-5)

- hep-ml: pulses of `waveform_regressor.py` are tested through `make_grouped_splits.py`, `train_classifier.py` and `train_bdt.py`: resolution and
  shrinkage against the optimal filter and the posterior mean, weights that replace the spectrum, a factor on all weights, and two known pulse
  shapes against their likelihood ratio (`test_join_pulses.py`).
- hep-ml: `references/detector-signal-ml.md` says to keep the filter or a converged fit where it is as good, gives the levels of both saturation results, and
  says how to train on recorded pulses, and is 1.2 KB shorter. The help of `waveform_regressor.py` gives the coverage of the first amplitude too when the second pulse can be absent.
