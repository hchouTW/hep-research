# Give the BDT working points uncertainties and a cut per bin (lane B1)

## Background

`train_bdt.py` reports, for each target signal efficiency, one cut for the whole sample and two efficiencies without an uncertainty. An
analysis in bins of energy, rigidity or pT needs a cut per bin, and has to know which efficiencies the simulated sample can support.

## Objective

Every working point, global and per bin, has the efficiency reached beside the target, the uncertainty for a given and for a chosen cut,
raw and effective entries, and a mark with a reason where the sample is too small.

## Scope

### In Scope

- `skills/hep-ml/assets/bdt_evaluation.py`; `skills/hep-ml/references/space-and-astroparticle-ml.md`; the section "Working points per bin" of
  `skills/hep-ml/references/multivariate-analysis-bdt-nn.md`; `tests/skills/hep_ml/test_bdt_evaluation.py`; regenerated inventories; this folder.
- WP-B items 2 to 4, and a test that the selection objective keeps the signed physics weights (review of B2, minor 1).

### Out of Scope

- The regression report with |w| in `regression_checks`: a known fault on the author's list. Nothing new is built on it.
- The docstring of `train_bdt.py` (F2, JN-7), CHANGELOG, README and capability matrix: texts in `texts-for-other-files.md`.
- Another cut for the global points: `score_cut` stays as it was, byte for byte.

## Repository Context

Base: integration branch at f89c7abf2. Used: the seams of S2 (`state["event_keys"]`, `numeric_column`, `result_additions`,
`summary_additions`). Provided: the optional field `working_points_per_bin` of the run summary, new fields in the rows of `working_points`.

## Technical Approach

1. Variance from the influence of each row, summed per event before squaring. Fixed cut: the formula of `ml-analysis.md`. Chosen cut:
   var_b + (d eps_b / d eps_s)^2 var_s, with the slope from the two cuts that the same rule gives at the target -+ the uncertainty of the signal efficiency.
   A pilot of 400 toys in 8 settings gave the same numbers as a bootstrap that repeats the choice (ratios differ by at most 0.01), so the
   bootstrap is left out: no seed, no replicas, one pass.
2. The unit is the event key, `state["event_keys"]`, not `split_groups`: a run or seed as unit would need many groups in every bin; what that leaves out
   is written into the output.
3. Each uncertainty needs 10 effective entries ([Proposal], from the task file) in the passing part, in the failing part and in the whole of
   the classes that carry it; otherwise it is null with a reason.
4. `working_point_bins: {"column", "edges"}`: the same function for the rows of each bin.

## Deliverables

- The files under "In Scope"; `studies/` with the toys, the broken variants and the timing; `state.yaml`.

## Acceptance Criteria

Fixed before the first run of the tests and studies (the pilot above came before).

- [ ] Per bin: with the feature itself as score, two bins with separations 1 and 2.5 and 20,000 rows give the analytic background efficiency within 3 of
      the chosen-cut uncertainty, and the analytic signal efficiency within 3 of its uncertainty; the global cut misses the target in each
      bin by more than 10 of its uncertainty.
- [ ] End to end: the signal efficiency recounted from `scores.csv` equals the reported one, and is at least the target.
- [ ] Uncertainties: over 500 toys (test) and 4,000 toys (study), mean quoted uncertainty / spread of its own kind within 10%, for the fixed cut, the
      chosen cut and the signal efficiency; the fixed-cut value is more than 10% below the chosen-cut spread in at least one setting.
- [ ] Study: every setting with at least 20 expected effective entries in every part, with 0, 5, 20, 35 and 45% negative weights, separations
      0.5 to 2.5, targets 0.3 to 0.95, equal and spread (log-normal, 0.5) weights, 1 and 3 rows per event, scores in
      steps of 0.1: coverage of +-1 standard deviation 0.683 +- 0.04, wherever an uncertainty is given.
- [ ] Study, near and below the limit (expected effective entries 3 to 15): the points that carry an uncertainty and miss the truth are at most 0.36 of
      all toys; share of marked points, coverage and bias of the rest are recorded and stated on the page.
- [ ] Study with trained models (xgboost, 3 folds, truth from independent events): recorded and stated, no limit.
- [ ] Zero passing background rows: no rejection, raw count, pointer to `efficiency.py`. Fewer than 10 effective entries: marked, uncertainties null.
- [ ] A bin without a usable class, rows outside the bins, sentinels (also in single precision) and NaN: counted, never dropped silently.
- [ ] Bad configurations and a class whose weights cancel: exit 2, a message, no traceback.
- [ ] Selection objective: equals the value recomputed from the saved models with the signed weights within 1e-6, and differs from the value with the fold weights.
- [ ] Existing calls: `compare_outputs.py` of S2 finds only the declared new fields.
- [ ] Every broken variant is found by a test.

Changed after further pilots (150 to 1,500 toys) and before the formal study; the first version is in the commit of the card:

- The number for "spread" and the step of the tied scores are given.
- "Wherever an uncertainty is given": with scores in steps larger than about 1.5 times the uncertainty of the signal efficiency, the choice jumps
  between two or three cuts. The spread was still described within 15%, but +-1 standard deviation held the truth in only 52% to 78% of the toys. The chosen-cut
  uncertainty is now null there, with a reason. The limits 10% and 0.04 are unchanged and hold for every value that is given.
- The slope comes from 101 repeated choices about the target instead of two; for scores without ties this is the same.
- The first formal study (seeds from 20261228) did not pass: at 25 expected entries the chosen-cut uncertainty was up to 1.15 times the spread, and
  21 settings were outside the limits. Cause of 19 of them: both efficiency curves are those of finite samples, and
  their roughness between the repeated cuts was counted as an effect of the choice. It is now subtracted (expected value in closed form).
  With tied scores the distance of the repeated choices is taken from the reported point and not from their mean, and the
  null begins when two choices give the same cut with a chance above 0.42. This threshold was chosen on pilots of 3,000 toys with other seeds, in which 0.25, 1/3 and 0.42 were
  compared. The limits of this card did not change; the study is repeated with new seeds.
- The study leaves out settings with more than 20,000 events per class (they need too much time) and lists them.

Results (runs in `state.yaml`). Every row is met except the fourth, **which is not met**:

- Repeated study, 1,087 settings run and 263 skipped as too large: 8 settings are outside 10% or 0.04, all with scores in steps of 0.1. The 182 settings
  without ties are inside. Six are the chosen cut at 25 expected entries: five at target 0.95 with a coverage of 0.631 to 0.641, one
  with a ratio of 1.119. Two are the signal efficiency at 200 entries, coverage 0.632 and 0.642. The limit for the coverage is 0.643.
- In seven of the eight the ratio is within 2% to 3% of 1 and even the true standard deviation holds the truth in only 0.637 to 0.656 of the
  toys: the distribution has steps. The eighth is too large, not too small. The threshold was not tuned again to pass; the page gives the numbers.

After review round 1 (code right, condition wrong for tied scores; the row above stays as it is and **not met**):

- What the row judges: 293 of the 1,087 settings have 25 or 200 expected entries. 48 of these have wide weights (log-normal, 1.0), which are listed apart and not
  judged; one of them is outside, with a chosen-cut coverage of 0.640. Of the 63 with tied scores, 31 have a chosen-cut uncertainty in at least a
  quarter of the toys. Outside are 6 of these 31 and 2 of the 63 values of the signal efficiency. Skipped as too large at 45%
  negative weights: all settings with 200 entries and most with 25 (8 of 27 without ties were run).
- Replacement row, proposed by the reviewer **after the results were seen**, for tied scores only: coverage at most 0.04 below that of the
  true spread, mean uncertainty / spread 0.90 to 1.15. Same toys: every judged value is inside; the largest shortfall is 0.034, the ratio 0.96 to 1.12.

## Validation

- Largest input: 1,000,000 rows, 20 bins, 3 targets; time and peak memory recorded, no limit.
- Core-hours: at most 20 (G2 about 8, G1 3, G3 2, comparison 1, studies 4, one repetition of a part).

## Open Questions

- None that stops the work.

## References

- `docs/dev/hep-ml/hep-ml-task.md`, WP-B; `docs/dev/hep-ml/lanes/s2/seams.md`; `docs/dev/hep-ml/interfaces.md`, I2, I3, I9.
