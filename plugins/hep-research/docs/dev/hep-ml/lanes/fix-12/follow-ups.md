# Open points of FIX-12

| Where | What |
| --- | --- |
| `bdt_evaluation.py`, `_uncertainties`, `signal_sigma == 0` (file of FIX-11) | When every signal event has the same share of its rows above the cut, nothing moves the chosen cut and `background_efficiency_uncertainty_chosen_cut` is that of the fixed cut. The sum of the influences is exactly 0 for 2 rows per event (0.00419 reported) and 1e-18 for 3 or 7 rows, and for 4 rows with 3,000 events: then the value is null with a reason. Repair: compare with a small part of the efficiency, not with 0 |
| `compare_model_runs.py`, 10 to 30 seeds | The detectable effect is up to 16% too large (found in 80% to 91% of the toys instead of 80%), at the default level too, because its table is that of Student's interval while the bootstrap decides. Kept: the default numbers must not change |
| `compare_model_runs.py`, arms of different length | The effect uses the smaller number of seeds and its degrees of freedom, at every level as at 95% before. This is cautious; not studied with toys |
| `compare_model_runs.py`, 10 or more seeds at a level above about 0.9999 | The bootstrap interval ends at its largest resample (20,000 by default), so it is narrower than the level says. Existed before |
| `training_data.training_weights`, `negative_weights: resample` | The smallest scale of a feature is 1e-12 in the units of the table, so a feature with a smaller spread (a time of 1e-13 s) hardly enters the distance. Read in the code, not run |
