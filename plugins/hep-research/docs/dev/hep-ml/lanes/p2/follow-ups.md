# Follow-ups (not part of WP-P)

Rows of the lane's own card that are **not met** (task file, Section 3.8, step 4; ruling of the coordinator after review round 2). The rows are not edited. The rows of
WP-P itself pass.

- W13, not met: the RMS error on held-out channels must be larger in every training. It was smaller for 1 of 20 trainings (seed 6, convolutional: 1.71 against 1.88) and 1 of 10
  (seed 13, convolutional). Wrong condition: 16 channels drawn at random can be harder than 200 others. The mean difference is 0.26 (0.07).
- W21, not met, two causes. Missed warnings on held-out channels, 5 of 20 trainings: wrong code, fixed (channels that were not in training always give a warning). Needless
  warning on two pulses, 1 of 10 trainings (seed 15, convolutional, coverage 70.8%, limit 70.3%): wrong condition, because the errors are not Gaussian and even the exact posterior
  covers 69.6%.
- For a later card: compare the mean over trainings in W13, and the coverage of the exact posterior in W21.

Open points:

- Outside the training domain and on other channels the predicted sigma stays too small (coverage 59% to 62% on held-out channels). The lower limit of sigma only
  removes extreme pulls. A sigma that contains the differences between channels needs a method of its own, for example a scale
  factor per sample from calibration channels, and its own acceptance.
- With `time_jitter` and `second_pulse` together the scan takes minutes per 1,000 pulses. No example uses both.
- `assets/inference.py` does not know the model class of this example; the help says so.
- With `second_pulse.probability` below 1 the generator draws a delay for absent pulses too, and training and the errors of `second_delay` count it where the fit sees a pulse. The network then gives
  coverage warnings (63% to 64% for the delay, 82% for the second amplitude, probability 0.5). A loss and errors for present pulses only would be cleaner. No example uses it.
