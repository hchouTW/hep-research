# Build apply_bdt.py: score data and other samples with a trained k-fold BDT (lane C1)

## Background

`train_bdt.py` writes k fold models and the out-of-fold scores of its own training sample. Nothing in the plugin scores
another sample with them. An analysis needs that for data, for further backgrounds and for systematic variations, by the
same rule as for the training sample (decision D1); otherwise data and templates describe different observables.

## Objective

`scripts/apply_bdt.py` scores a table with the fold models and the recorded fold rule of a training run, writes the scored
sample of interface I3, and refuses every call whose result would be wrong or whose region is not declared, without
writing a score.

## Scope

### In Scope

- `skills/hep-ml/scripts/apply_bdt.py`; the section "Applying a cross-trained BDT to other samples" of
  `skills/hep-ml/references/multivariate-analysis-bdt-nn.md`.
- `tests/skills/hep_ml/test_apply_bdt.py`, `tests/skills/hep_ml/test_apply_bdt_formats.py`.
- Regenerated inventories, and the records in this folder.

### Out of Scope

- What training records (WP-C items 5 and 7, first part): lane C2. Folds from a manifest at training: lane B2.
- Parquet and ROOT in `assets/table_reader.py`: lane O1.
- CHANGELOG, README and capability matrix: the texts are in `changelog.md` of this folder.

## Repository Context

Base: integration branch at e53f68aa4. Interfaces used: I1 (reader), I2 (run summary), I4 (manifest), I9 (fold rules).
Provided: I3 (scored sample), with `fallback` and `fallback_rows`. Used from the plugin: `DomainModel` of
`check_surrogate_domain.py`, the maps of `assets/calibration.py`, `core/status.py`.

## Technical Approach

1. Read the run: the files next to `run_summary.json` first, then the recorded paths; the hash decides. Check the recorded
   fold rule against every entry of the training manifest.
2. First pass over the id, key and group columns: folds, unique ids, training events, all refusals.
3. Second pass in chunks: features, scores, domain, kept columns, written to a temporary file that gets its name only when
   everything has passed.
4. A field that an older run lacks follows the column "Absent" of I2, and the output lists what was not checked.

## Deliverables

- The script, the page section and the two test modules.
- `state.yaml`, `changelog.md`, `follow-ups.md` and the mutation record in this folder.

## Acceptance Criteria

All tolerances are fixed here, before the first run.

- [ ] Identity: applied to the training sample, id, fold and score equal `scores.csv` as text, exactly; with early
      stopping (at least one fold uses fewer trees than it has), missing-value sentinels, JSON and UBJSON models.
- [ ] Round trip: for a run with the method `group hash mod K`, every event of new runs gets the fold computed in the test
      with `hashlib` from the text of I9: exact.
- [ ] Leakage: simulated training events with `average` give exit 1; a data event with the same key does not when the run
      declares `training_sample_kind: simulation`, and does when it declares nothing.
- [ ] Unknown groups: folds from the hash of the event key, exact against `hashlib`; on a toy without shift the scores of
      4,000 new events agree with the out-of-fold ones of 4,000 training events, Kolmogorov-Smirnov p > 0.001.
- [ ] Key types: integer, float, text with a zero fraction give identical folds and scores in CSV and `.npz`, and in
      Parquet as soon as the reader has it; a key that does not fit an integer column gives exit 2.
- [ ] Bias shown: 2 folds, depth 6, 300 trees, 8,000 training events; cut for 10% signal efficiency from 100,000
      independent signal events; on another 100,000 the own-fold efficiency is within 3 standard deviations
      (binomial, of both samples) and that of the averaged score is more than 10 below.
- [ ] Wrong model: one changed byte gives exit 1; a moved run folder gives the same scores.
- [ ] Every refused or rejected call leaves the output folder exactly as it was.
- [ ] Region: data without `--region` and any other value than `control`, `sideband`, `unblinded` give exit 2; so does a
      region for simulation.
- [ ] Calibration: temperature, Platt, isotonic and a prior shift against the closed form, absolute 1e-12.
- [ ] Domain: a point outside a training range and a point inside all ranges that breaks the correlation are flagged; a
      pattern without a model is empty; the counts of the sidecar fit the column.
- [ ] The scores do not depend on `--chunk-rows`: files identical byte for byte.
- [ ] `interface_checks.scored_sample_problems` and `template_set_problems` accept real outputs.
- [ ] G1 to G9.

Added in review round 3, before the first run of its test. The tolerances above are unchanged.

- [ ] Names by value: in a randomized test over stored forms of the training sample's own group values, every event gets the fold of the
      training or the run is rejected, for every form that keeps the value. A form that loses it (6 or fewer digits) must give events
      in unknown groups that the output counts, except where the shortened text is itself a training text.
- [ ] New groups on the same grid as the training are accepted, or rejected with a remedy; steps of 0.01 at 1,000 are tested.

### Tolerances of the comparison of names

A name that is a number but no training text is compared with the training numbers c of its column, and with what half and single
precision make of the fractions among them. It is rejected when |v - c| <= max(1e-6 |c|, 1e-3 s), with s the smallest step between two
training numbers (1e-6 when there is only one number).

- Relative part, upper limit of the noise: rounding to single precision 2^-24 = 6.0e-8; printing with 7 digits 5e-7; together 5.6e-7. A
  grid of N additions in double precision gives at most about N x 1.1e-16. So 1e-6 holds all of them. Printing with 6 digits changes a value by up to
  5e-6 and is not covered.
- Relative part, lower limit of real steps: training groups that differ by more than 1e-6 relative stay apart. Steps of 0.01 at 1,000 are
  1e-5, ten times more. Closer groups (time stamps with fractions, for example) are rejected when they are new; the message says to give them names that are no
  numbers.
- Absolute part, for values near zero, where rounding noise has the size of the grid and not of the value: a grid of N steps in single
  precision has a noise of about 2 N s 2^-24, below 1e-3 s for N < 8,000. A real new group is a whole step away, 1,000 times more.
- Half precision is compared through its own values (step 2^-11 relative), not by a wider tolerance, which would merge real groups. A new
  group that equals the half-precision value of a training fraction is rejected although it may be real (at 1,000 with steps of 0.01: the
  multiples of 0.5, one new group in 50).
- Two whole numbers are compared exactly: neighboring event numbers are 1e-9 apart.

## Validation

- Broken variants that a test must catch: averaged models as default, method derived again from the new sample, all trees
  instead of the recorded number, no hash check, no check for training events, fallback on the group instead of the event
  key, `--region` not required, the output written before the last check.
- The same tests on the output of `train_bdt.py` of lane A.
- Largest input: 1,000,000 events of 20 features in CSV; time and peak memory are recorded, no limit.
- Core-hours: at most 20, of which G2 about 8.

## Open Questions

- None that stops the work.

## References

- `docs/dev/hep-ml/hep-ml-task.md`, WP-C and Section 4; `docs/dev/hep-ml/interfaces.md`, version 2.
