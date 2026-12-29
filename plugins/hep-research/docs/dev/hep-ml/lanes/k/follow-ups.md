# Follow-ups of lane K

- **Gap in the task file, closed by a tighter limit.** Step a of WP-K lets a mean z of up to 0.2 of the fit alone pass. With 500 runs the mean test of step c rejects from 0.12 on, so the fit would be
  called sculpting. The limit is now the smaller one of 0.2 and what step c would reject.
- **Not done, not asked for:** event weights; a narrower training sideband in the built-in path; templates as background estimate; runs split over a job array (one job with `--jobs` is enough: 500 runs take 13 to 17 minutes on 4 cores).
- `search_hyperparameters.py` holds the functions that start and end a user command (`command_arguments`, `call`, `ended_by_signals`). Two scripts use them now; a module in `assets/` would be the better place.
- **V2 is met with little margin.** The offset between folds at depth 1 was -0.43 +- 0.08 and -0.32 +- 0.07 in the pilots and -0.23 +- 0.05 in the counted run; the limit of the task file is -0.2. A pooled cut with a
  smaller offset is not called `fold-offset`; the note "one cut was made on the scores of all folds" is always there.
- **Few runs.** "3 standard errors" in steps a and b is a t test for few runs: with 12 runs chance exceeds it in 1.2% (two-sided) instead of 0.3%. Steps c and d allow for this.
