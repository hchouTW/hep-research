# Record what apply_bdt.py needs in the run summary of train_bdt.py (lane C2)

## Background

`apply_bdt.py` (lane C1) scores new samples with the fold models of a training run. It can check a new event against the
training domain, compare missing rates and recognize training events only if the training run wrote down what is needed.
Today the run summary has the range of each feature and nothing else of this.

## Objective

A finished training writes the fields of interface I2 that belong to lane C2, and one domain model per frequent pattern of
missing features, whose 1% threshold comes from events that the model was not fitted on. Nothing is guessed: what was not
declared or could not be calibrated is recorded as such.

## Scope

### In Scope

- `skills/hep-ml/assets/bdt_records.py`; `tests/skills/hep_ml/test_bdt_records.py`.
- Fields `id_column`, `rounds_per_fold`, `training_sample_kind`, `missing_rates`, `domain_models`; optional fields
  `domain_not_modelled`, `rounded_sentinels` and, per domain model, `held_out_events` and `flagged_fraction`.
- Configuration keys `training_sample_kind`, `domain_events` (10,000) and `domain_max_patterns` (20).

### Out of Scope

- Reading these fields: lane C1. Folds from a manifest and its fields: lane B2.
- A sentinel in single precision that the trainer does not recognize: counted and warned about here (stderr, stdout, summary).
  The change itself is a follow-up for F2 and C1 together, because one without the other would refuse the training sample.
- CHANGELOG and the docstring of `train_bdt.py`: texts in `changelog.md` and `docstring.md` of this folder.

## Repository Context

Base: integration branch at 19d8f9d2e. Used: `DomainModel` of `check_surrogate_domain.py`, unchanged; the seams of S2.
Interface provided: I2 (part C2). One domain model per pattern for the whole run, not one per fold (I2 and WP-C item 5, confirmed by the
orchestrator): a flag describes the training sample as a whole, not the training part of the event's own fold.

## Technical Approach

1. Patterns of missing values from the feature matrix, column by column.
2. For each of the most frequent patterns with enough rows: a seeded subsample; features shifted and scaled to spread one
   before the fit, and the stored model transformed back, so that the result does not depend on units; a feature that is
   constant in single precision is set aside.
3. Held-out part. The 1% is shared by two statistics, so each threshold is the 99.5% quantile of n held-out values: the one of rank
   ceil(0.995 (n + 1)). This rank exists for n >= 199 only; with fewer events the largest value stands in, and more than 0.5% is flagged.
   So at least 200 events are held out, and at least as many are fitted: **minimum 400 rows per pattern**, otherwise no model and an
   entry in `domain_not_modelled`. Held out are max(20%, min(half, 1,000)) of the events: 300 of 600, 1,000 of 3,000, 2,000 of 10,000.
4. The fraction that a new event of the same population is flagged: for continuous statistics it follows Beta(n + 1 - rank, rank) per
   statistic. Recorded: the sum of the means and the sum of the quantiles at 1 - 0.05/m for m statistics (union bound).

## Deliverables

- The module and its tests; `changelog.md`, `docstring.md`, `follow-ups.md`, `state.yaml` and the study scripts here.

## Acceptance Criteria

Fixed before the first run.

- [ ] `interface_checks.applied_run_problems` accepts real runs: both backends, regression, with and without missing values.
- [ ] `missing_rates`, `rows` and the patterns equal an independent count in the test, exactly; sentinels included.
- [ ] `rounds_per_fold` equals stdout and gives `scores.csv` exactly with the saved models, after early stopping.
- [ ] `id_column` is `column` with the name, or `row-number` with null; `training_sample_kind` is as declared or null; any other
      value gives exit 2 without a traceback.
- [ ] No event of the held-out part is in the fit part, checked by recomputing the thresholds from the stored fit points
      (relative 1e-9), and with groups no group is in both parts.
- [ ] Flagged fraction, 200 models per setting, 4,000 fresh events each, trainings of 400, 600, 2,000 and 10,000 events, and seven
      populations (Gaussian, correlated, heavy-tailed, discrete, rare values with a constant, units from 1e-9 to 1e9, exact
      linear relation): the mean over models is at most `expected_at_most` + 3 standard errors, and at most
      5% + 3 binomial standard deviations of the models lie above `limit_95`. `expected_at_most` is at most 0.01 with two statistics.
- [ ] Units: factors from 1e-9 to 1e9 and shifts per feature change no flag of 2,000 events, except where a statistic is
      within 1e-6 relative of its threshold; an event displaced by 20 standard deviations in the feature with the smallest unit is flagged.
- [ ] The same events in single precision: no more than 0.1% of the flags change.
- [ ] A pattern with fewer than 400 rows, without any feature, or for which the calculation fails has no entry but a reason, and the
      training still ends with exit 0.
- [ ] A sentinel stored in single precision: warning with feature, count and remedy on stderr, stdout and in the summary; scores unchanged.
- [ ] A failed run names domain-model files of an earlier run; `write_ml_artifact.py` accepts the run folder.
- [ ] The comparison cases of S2: exit code, stdout, stderr and all files equal to the parent's byte for byte, after removing the
      declared fields from the JSON of the run summary and stdout (and the hash of the summary and the domain-model outputs from the artifact).
- [ ] 1,000,000 events with 20 features, two of them with gaps: time and peak memory at most 1.10 and 1.05 times the parent's.
- [ ] `apply_bdt.py` of branch `task/hep-ml-c1` reads a real run: scores equal to `scores.csv`, no `not_checked` line about a field of C2.
- [ ] Each broken variant of the code is caught by a named test.
- [ ] G1 to G9.

## Validation

- `tests/skills/hep_ml/test_bdt_records.py`; `flagged_fraction.py`, `compare_with_parent.py`, `record_variants.py` and `timing.py` as jobs.
- Core-hours: at most 25 (G1 to G3 14, comparison 2, study 3, large sample 2, variants 1, one repetition of a part).

## Open Questions

- None that stops the work.

## References

- `docs/dev/hep-ml/hep-ml-task.md`, WP-C items 5 and 7; `docs/dev/hep-ml/interfaces.md` version 4, I2, I3, I7, I9.
- `docs/dev/hep-ml/lanes/s2/seams.md`.
