- hep-ml: `assets/waveform_regressor.py`, a worked example of a regression on detector pulses with a predicted uncertainty: a small
  convolutional or dense network trained through the trainer modules, a generator of synthetic pulses (shape, correlated noise, jitter,
  second pulse, saturation, channels), and the classical estimators to compare with: the optimal filter with the noise of the sample
  under test, a template fit with free time or a second pulse, and the posterior mean.
  A template fit that is not converged is refused as reference. The report gives bias, spread and the
  resolution corrected for the response in bins of truth, pulls and coverage (pulses outside the training domain apart, with warnings), saturated pulses, and held-out channels.
  `train_regressor` and `estimate` take the user's own arrays. All results of the example are synthetic.
