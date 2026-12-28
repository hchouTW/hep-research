- hep-ml: `hep_metrics.cell_resample` finds the neighbours of the negative events in blocks when there are more than 8 features and that
  is faster. 100,000 events with 20 features and 15% negative weights take 4 s instead of 28 s on 2 cores. Weights and report are
  byte-identical to before.
