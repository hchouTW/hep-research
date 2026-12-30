# Follow-ups of lane K

- **Gap in the task file, closed by a tighter limit.** Step a of WP-K lets a mean z of up to 0.2 of the fit alone pass. With 500 runs the mean test of step c rejects from 0.12 on, so the fit would be
  called sculpting. The limit is now the smaller one of 0.2 and what step c would reject.
- **Not done, not asked for:** event weights; a narrower training sideband in the built-in path; templates as background estimate; runs split over a job array (one job with `--jobs` is enough: 500 runs take 13 to 17 minutes on 4 cores).
- `search_hyperparameters.py` holds the functions that start and end a user command (`command_arguments`, `call`, `ended_by_signals`). Two scripts use them now; a module in `assets/` would be the better place.
- **One cut on all folds (review K1-M1).** The first version judged a hole of such a chain like one of a chain with folds, and called it sculpting in one of five seeds of the review. Now such a chain is `failed` for a
  bump only, and passes only when the reference excludes an offset down to -0.2 by 3 standard errors. The price: a good chain with one cut and no offset ends as `fold-offset` in most tests with up to 200 runs
  (normal toys: 88% at 100 runs, 71% at 200, 19% at 500). The way out is the column `fold`.
- **Constant scores (review K1-m3)** end as `inconclusive`, reason `random-cut`, when more than half of the kept events were drawn from equal scores: a pass would say something about random events, not about the
  classifier. Above 10% there is a note. A bump that such scores make is still `failed`.
- **Equal rows declared as expected (review K1-m2).** Only runs that are equal as a whole can be recognized then, and count as one. A generator whose runs share a part of their events is not noticed in this mode; the note is in
  `anomaly_validation` too.
- **Row E2 of fix round 2 is not met at 500 runs:** 42 of 2,000 redrawn tests `failed`, the limit was 34 (100 runs: 30, 200 runs: 30). The limit was wrong for this design: all tests are drawn from one pool of 4,500 runs and share its
  chance deviations. `studies/finite_pool.py` repeats this with perfectly good normal z. Ruling of the reviewer in round 3: condition wrong. Of 150 perfectly good pools
  22% give more than 34 and 15% give 42 or more. Row E3 replaces it: 0 of 250 independent tests of 500 runs with a trained linear classifier `failed` (limit 8). With the BDT the same was not done: about 0.1 core-hours per test in one process,
  so about 200 core-hours to tell 2% from 1%; its stored z have the same shape as the reference (ratio of the spreads 1.02).
- **Few runs.** "3 standard errors" in steps a and b is a t test for few runs: with 12 runs chance exceeds it in 1.2% (two-sided) instead of 0.3%. Steps c and d allow for this.
- **Gap in the task text (review K2-M1).** Step c of WP-K asks for a KS test and a one-sided test of the mean. Neither sees sculpting with random sign, a bump in one run and a hole in the next, with 100 runs: the mean is zero and
  the KS test is weak against a larger spread. A third test compares the spread of the null runs with that of the reference. It has its own third of the error rate, so step d (power) now covers the spread too.
- **Wrong fold labels (review K2-m3).** Folds that depend on the resonant variable are refused (chi-square against its quarters, p below 1e-9). Shuffled labels cannot be told from right ones: the tool sees no model. The page says so.
- **Source of a number on the page (review K2-m4).** The 500 runs with one cut and the reference at -0.15 +- 0.05 are seed 71003 of the first review (its record: `K1-M1`). Its z values are not in this folder; the verdict follows from its numbers
  and the present rule. The one with -0.23 is seed 30102, judged again from its stored z (row R).
