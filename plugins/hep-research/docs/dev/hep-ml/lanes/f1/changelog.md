- hep-ml: `hep_metrics.cell_resample` finds the neighbours of the negative events in blocks when there are more than 8 features and that
  is faster. For 100,000 events with 20 features and 15% negative weights it was 7 to 9 times faster than before (about 4 s instead of 28
  to 38 s) in jobs with 2 cores; the earlier function used one of them, the blocks use both. Weights and report are byte-identical to before.
