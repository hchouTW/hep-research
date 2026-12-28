- hep-ml: `train_bdt.py` gives every working point an uncertainty for the cut as it is and one for a cut that is chosen again on each sample, the
  rejection, raw and effective entries, and a mark with a reason where fewer than 10 effective entries carry a number. The new key
  `working_point_bins` gives a cut per bin of any column. Cuts and efficiencies of existing calls do not change; the output has more fields.
- hep-ml: `train_bdt.py` ends with exit code 2 and a message when the physical weights of a class sum to 0 in the sample or in a fold.
  When they cancel up to rounding, a warning says so and the AUC concerned is null.
