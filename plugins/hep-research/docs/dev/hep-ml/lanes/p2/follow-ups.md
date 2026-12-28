# Follow-ups (not part of WP-P)

- Outside the training domain and on other channels the predicted sigma stays too small (coverage 59% to 62% on held-out channels). The lower limit of sigma only
  removes extreme pulls. A sigma that contains the differences between channels needs a method of its own, for example a scale
  factor per sample from calibration channels, and its own acceptance.
- With `time_jitter` and `second_pulse` together the scan takes minutes per 1,000 pulses. No example uses both.
- `assets/inference.py` does not know the model class of this example; the help says so.
