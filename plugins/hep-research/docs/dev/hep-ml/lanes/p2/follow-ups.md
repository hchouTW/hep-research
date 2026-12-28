# Follow-ups (not part of WP-P)

- Outside the training domain the predicted sigma can be far too small (held-out channels, seed 6: about 0.001 with an error of about 20). The example
  flags such pulses and does not change their sigma. A lower limit on sigma, or a sigma that grows with the distance from the domain, is a method
  of its own and would need its own acceptance.
- `assets/inference.py` does not know the model class of this example; the help says so.
