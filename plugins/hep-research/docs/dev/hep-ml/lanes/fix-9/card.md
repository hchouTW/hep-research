# Last faults before T8 closes (repair unit FIX-9)

## Background
The audit of hep-ml at 39751d474 found verdicts, numbers and statements that can be wrong without a message. Most of them are older than this task and are in released versions too.

## Objective
No result of the domain check, the seed comparison or the BDT trainer depends silently on the units of a feature, on the direction of a score or on the form of a marker for missing values.

## Scope

### In Scope
- A1: `check_surrogate_domain.DomainModel` dropped directions by their variance in the units of the table. Every user of it: `train_classifier.py`, `inference.py`, `train_emulator.py`, `waveform_regressor.py`, the script; the provider of `adapters/cr-propagation`, which evaluates the stored record itself.
- A2: statements about the weights of regression metrics in `train_bdt.py`; a warning when signed and absolute weights give another mean bias.
- A3: `best_of_n_difference` of `compare_model_runs.py` for scores of which the lower one is better.
- A4: ledger entries, advisories and tests for faults of released versions that this branch has repaired already.
- A5: text as `signal_label`, a list as `--config`, `student_t_quantile` beyond 1000.

### Out of Scope
- Another definition of the regression metrics; the domain model of `bdt_records.py` (own fit, not affected); false alarms of the domain check for a sample in single precision (audit B3); `omnifold_train.py` and the files of lane H, which another worker repairs.

## Repository Context
- Base 39751d474. Interfaces: a stored domain model gets one optional key; words in [elsewhere.md](elsewhere.md).

## Technical Approach
1. The whitener divides each feature by its spread, so the eigen-decomposition is that of the correlation matrix. The spread goes into the stored axes, as `bdt_records.fit_domain_model` does, so a reader of the record needs no change.
2. A constant feature is judged against its own size, not against 1.
3. A record of an earlier version keeps its verdicts, because its thresholds belong to its axes, and the events to fit a new one are not at hand. It gives a warning that names the features to which it is blind.
4. Tests first, failing on the base; then the repair; then broken variants, each of which a test must catch.

## Deliverables
- Code, help, pages, tests, ledger entries, advisories, VALIDATION and CHANGELOG; `studies/broken_variants.py`, `state.yaml`, `follow-ups.md`, `elsewhere.md`.

## Acceptance Criteria
Fixed before the first run of the repaired code.

| Id | Check | Expected |
| --- | --- | --- |
| D1 | Units changed by powers of two between 2^-300 and 2^300 per feature: normal, exactly collinear, constant, zero and heavy-tailed features | statuses and distances identical bit by bit |
| D2 | The same with powers of ten | statuses identical, distances at most 1e-9 apart (relative) |
| D3 | Distances against SciPy `mahalanobis` with the inverse covariance of the same fit part, features of similar spread | at most 1e-9 apart (relative) |
| D4 | Features of similar spread without a dropped direction: new fit against the released code | statuses identical, distances and thresholds at most 1e-9 apart (relative) |
| D5 | Energy in MeV beside two shape features with a broken correlation, through trainer and `inference.py` | the same events flagged in MeV and TeV; above 80% of the broken ones |
| D6 | A record of the released code, with and without dropped directions | statuses as the released code gave, distances at most 1e-12 apart (relative); a warning with the features only when directions were dropped |
| D7 | Domain features in an exact relation | warning that names exactly these features |
| R1 | Regression with negative weights of another response | present numbers identical; warning with both values. Without a difference beyond 3 standard deviations: none |
| R2 | Standard deviation of the difference against the spread of 400 independent samples | at most 15% apart (the spread itself is known to 3.5%) |
| B1 | Best of n, all pairs of two score lists of length 2 and 3 with values 0 to 3, both directions | equal to the brute-force best |
| T1 | `student_t_quantile` against SciPy, tail 1e-12 to 0.4, 1 to 60 degrees of freedom; closed forms for 1 and 2 | at most 1e-8 apart (relative); below a tail of 1e-12 refused; values below 1000 for tails from 1e-7 on unchanged bit by bit (closer to 1 the present sum loses digits) |
| M1 | Markers for missing values in single and double precision, against the same table with NaN and against the `missing` argument of XGBoost | scores identical; at most 1e-6 apart |
| P1 | Parquet parts, every pair of number types | refused, or every value as stored |
| L1 | Text as `signal_label` | the scores of the run with labels 0 and 1 |
| V | Broken variants | each caught by a named test |

- Largest input: none beyond the test samples. Core-hours: 12, gates included.

## Validation
- Own modules and static checks on the login node before the review; G1 to G3 through the driver after it.

## Open Questions
- [follow-ups.md](follow-ups.md).

## References
- Task file: Sections 3.5 to 3.8 and 4.2; `docs/maintenance.md`, "Scientific corrections".
