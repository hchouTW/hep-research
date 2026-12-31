# Search hyperparameters without quoting the maximum as performance (lane G)

## Background
The hep-ml pages ask for grouped or nested cross-validation, a record of every trial, and a confirmation of the winner on events that no trial used. No tool does this. `train_bdt.py` picks a grid point on validation parts that reuse all events, `train_classifier.py` trains one point. The best of many trials is an optimistic number even when nothing can be learned.

## Objective
`search_hyperparameters.py` plans, runs and collects the trials of a grid, a random search or successive halving over the two trainers (or a user command), locally or as a batch campaign, and compares the winner with a reference configuration on events that no trial used, with an uncertainty and an honest verdict.

## Scope

### In Scope
- Files owned and changed: `skills/hep-ml/scripts/search_hyperparameters.py`, the section "Running a hyperparameter search" of `skills/hep-ml/references/ml-analysis-training-and-data.md`, `tests/skills/hep_ml/test_search_hyperparameters.py`, this folder; regenerated inventories if a gate asks for them.
- Interfaces used: I1 (reader), I4 (a split manifest gives the events kept unused, or the outer folds), I6 (per-event scores for `compare_model_runs.py`), I9 (`group_hash`). Interface provided: none; the configuration file is documented in the script.

### Out of Scope
- Submitting a job, or any change under `adapters/batch-schedulers/`. Bayesian optimization.
- The keys `fold_manifest` of `train_bdt.py` (lane B2): not needed, see Technical Approach 2.
- README, CHANGELOG and capability-matrix lines: their text is in `elsewhere.md`, for the owner of these files.

## Repository Context
- `scripts/train_bdt.py` and `assets/train_classifier.py`, used through their command line and the files `scores.csv`, `test_scores.csv`, `model_fold<k>.json`, `run_summary.json` only; `scripts/compare_model_runs.py`; `assets/table_reader.py`; `assets/fold_rules.py`.
- `adapters/batch-schedulers/batch_campaign.py`, `core/partition/engine.py`, and the scheduler shims in `tests/adapters/batch_shims/`.

## Technical Approach
1. `plan` reads the table, checks groups, classes and weights, writes one table per search and the list of trials of one round. `run` executes trials (all, or a range for one chunk) and writes one record per trial, atomically. `collect` ranks them. `confirm` trains winner and reference again and scores the unused events.
2. Folds follow the group columns. The folds are made here, from a salted hash of the group, and given to `train_bdt.py` through an integer key column whose remainder is the fold, its documented rule. The outer folds use another salt than the inner ones.
3. Trial objective, all from the scores file with signed weights: mean of the per-fold AUC, never the pooled AUC; Asimov significance at the best distinct cut of the out-of-fold scores; RMSE; or one number printed by a user command.
4. `nested: true` runs one search inside every outer fold, and one on all events that gives the recommended point. The outer folds give the performance.
5. Halving: within a round all trials have the same budget; the best are promoted; a failed trial is never promoted; the winner comes from the last round only.
6. Confirmation: replicas change the split into training and validation part (default) or resample groups. Identical models in two replicas are refused. Scores of outer folds are replaced by their ranks inside the fold before they are pooled. The interval of a nested comparison is widened by sqrt(1 + K/(K-1)), because the training samples of outer folds overlap.
7. Verdict: `better-than-reference`, `worse-than-reference`, `no-better-than-reference` only when a gain of the declared `smallest_effect` would have been seen, otherwise `inconclusive` (status `incomplete`, exit 3), also below 10 effective groups.

## Deliverables
- Script, page section and test module; studies with their results; `elsewhere.md`; `state.yaml`.

## Acceptance Criteria
All tolerances are fixed here, before the first run. Base seed of the studies: 20261228; toy i uses base seed + i.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| N1 | Null: 60 toys, 300 groups of 4 rows, label of a whole group by a coin, features shared by the group up to a small noise; nested, 3 outer folds, 2 inner folds, 50 random trials. Mean over toys of the reported performance of the selected point | 0.5 within 3 errors of that mean (scatter of toys / sqrt(60)) | exact expectation |
| N2 | Same toys: the best objective of the search on all events, minus the nested performance; and minus 0.5 | mean above 5 of its errors, both | selection effect |
| N3 | Same toys: verdicts `better` or `worse` | at most 7 of 60 together (5% nominal: 8 or more has probability 1.1%), and at most 5 `better` | binomial |
| E1 | Nothing to gain, but real separation: 40 toys, only `subsample` between 0.7 and 0.9 is searched, reference 0.8; 20 trials; 500 groups searched, 500 unused | at most 6 of 40 toys `better` or `worse` | binomial |
| P1 | Gain is there: label from the product of two features, reference with trees of depth 1; 20 toys of the size of E1 | `better` in at least 18 of 20 | power |
| O1 | Halving with a stub objective of known optimum, 27 grid points, factor 3, budgets 1 to 9 | finds the optimum exactly; budget at most half of the full grid | known optimum |
| R1 | A run stopped with SIGKILL and resumed | JSON of `collect` byte-identical to an uninterrupted run | behavioral |
| B1 | Local run and planned chunks through the Slurm shims, halving with three rounds; records of the chunks only | the same table; 1e-12 not needed, identical | behavioral |
| T1 | Trial AUC against an explicit sum over pairs with signed weights; Asimov against the value that `train_bdt.py` reports for the same run; RMSE against a plain loop | 1e-9 | exhaustive, other implementation |
| T2 | Folds and unused events: no group in two folds, in a search and its unused events, or in training and validation | exact | exhaustive |
| T3 | Order of the rows of the table | same objectives, 1e-12, with an id column (halving stub and T1 metric functions); folds identical | invariant |
| V1 | Failed, timed-out, non-finite and eliminated trials | counted and named in `run` and `collect`; no trial missing without a statement | behavioral |
| V2 | Confirmation with identical models in two replicas; with a shared group in the unused table; without unused events | exit 2; exit 2; exit 3 with the label `optimization-biased` | behavioral |
| V3 | Few unused groups, or a smallest effect below the sensitivity | `inconclusive`, status `incomplete`, exit 3 | behavioral |
| V4 | Bad configuration, damaged records, missing backend | exit 2, 2, 3, no traceback; nothing recorded for a missing backend | behavioral |
| V5 | `train_classifier.py`: search and confirmation | same record format and verdicts | behavioral |

- Broken variants that must be killed: rows instead of groups in the folds; the same salt for outer and inner folds; |w| in the objective; pooled AUC; minimum and maximum exchanged; failed trial promoted; winner taken from all rounds; record overwritten or missing trial ignored; confirm events in the search; inconclusive reported as no difference; interval not widened; replica seeds only.
- Gates G1 to G9 and ACC. G4 may show only the lines of `elsewhere.md`.
- Reported without a limit: time and peak memory for the largest table tried; the verdict rates of N3 with the interval not widened.
- Core-hours: 32 (studies 16, G1 1.5, G2 8, G3 2, repeats after review the rest).
- Fix rounds: at most three; after that stop and report.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_search_hyperparameters`; the broken variants on a copy of the needed files; the toy studies as job arrays, after a pilot with 1/20 of the toys.
- Lane-level G2, G1 and G3 as Slurm jobs.

## Open Questions
- None that blocks. Batch chunks for both trainers with the merged lanes B2, D1 and O2: JN-4.

## References
- Task file: WP-G, D2, D3, Sections 3.5, 3.6 (G8), 4.2, 4.3; `interfaces.md` I1, I2, I4, I6, I9.

## Amendment after review 1 (written before any run of the changed code)

**Rule for `no-better-than-reference`, replaces Technical Approach 7.** The verdict says "keep the reference: a gain that matters is not there". That
is a statement about the true gain after the test was seen, so the interval must exclude such a gain: its upper end lies below `smallest_effect`. If
the true gain is `smallest_effect` or more, this verdict is wrong with probability (1 - level)/2 at most. The old rule asked only
whether the test could have seen the gain. That is a property of the design, not of the result: it accepted intervals that contain
`smallest_effect`, and its error could reach 20%. The effect seen with 80% probability is still reported, as a number for planning; it follows `confirm.level`
and decides no verdict. If the interval contains both zero and `smallest_effect`, the verdict is `inconclusive`.

**Several confirmations of one search.** Each one is registered in the search folder before its trainings start. Confirmation k uses the level
1 - (1 - level)/k. By the union bound the probability of at least one false claim in k confirmations is then at most (1 - level)(1 + 1/2 + ... + 1/k).

| Id | Check | Limit | Basis |
| --- | --- | --- | --- |
| C1a | True gain equal to `smallest_effect`; levels 0.9, 0.95, 0.99, 0.999; 1,000 toys each, once with the sample size at which this gain is seen with 80% probability, once with four times that size: `no-better` | at most 20% (coordinator), and at most (1 - level)/2 + 3 binomial errors + 0.005 | coverage |
| C1b | Same toys, first size: `better`, the promise of the reported 80% | 0.80 +- 0.08 | power |
| C1c | True gain zero, four times the size: `no-better` | at least 80% | the verdict must be reachable |
| C1d | True gain half of `smallest_effect`, both sizes: `no-better` with an interval that contains `smallest_effect` | none | rule |
| K1 | Second and third confirmation: number, earlier results, label and level in `confirm` and `collect`; the repeated call keeps its number | exact | behavioral |
| K2 | Unused table with groups written as 0007, 7.0 or 7 + 1e-9, with other group names for identical rows (also in single precision), with ids of the searched table | exit 2 each; discrete features that repeat by chance are accepted, with a statement | behavioral |
| K3 | 3,000 rows searched, 120 unused, `min_child_weight` 30 | the confirmation trains and gives a verdict or `inconclusive` from the comparison | behavioral |
| K4 | SIGTERM and SIGINT during `run` and `confirm` | the command ends within 10 s, its trainings are gone, no record of a stopped trial is written, the repeated call finishes | behavioral |

- E1, P1, N1 to N3 are run again with the limits above, unchanged. More broken variants: fixed 0.975 quantile; the old rule; later confirmation at the
  first level; comparison of group text only; reverse model trained on the unused events alone.
- Core-hours: 40 for the lane (coordinator).

## Amendment after review 2 (written before the studies; row K7 changed after a pilot)

The first wording was committed before the code was changed. Then the reviewer's table of independent samples was run with the changed code (20 toys in
each row, none refused), and three toys for each of 52 rows of the study. K7 was changed between the two, before the study: the first wording asked for "1 event in
1,000 at zero" at all sizes, from 300 rows on. The reason was a calculation, not a failed toy: with ten copies in 300 rows, one value that repeats by
chance lifts the probability above 0.001. The parts on the limit 1 - 2^(1-t) and on the count of values of the same groups are replaced by the amendment after review 3.

**Identical rows, replaces the rule of K2 for content.** The old rule took the expected number from the repetitions inside the searched table
and gave it no uncertainty. New rule, without an assumption on the law of the features, and valid when the two tables follow different laws:

- A value is one combination of features and label in single precision. Only values that occur in at least two groups of the two tables together
  are counted, each once, however many rows have it: a value that is frequent by construction (no hits, a sentinel) counts as one.
- If the two tables are independent, an occurrence of a value in a given group lies in the searched table with some probability x that
  depends on the value. A value with t occurrences is then in both tables with probability 1 - x^t - (1-x)^t, at most 1 - 2^(1-t).
  A value that occurs twice is thus at least as often repeated inside one table as shared by both. The repetitions inside *both* tables measure what
  chance does, and zero of them is a statement with its own uncertainty: k shared values and no repeated one have probability 2^-k at most.
- Values that occur in exactly the same groups are not independent when the features belong to the group. They count as 1 + floor((r-1)/10) for r values.
- The table is refused when the Chernoff bound of the probability of as many shared values is below 0.001. Ten shared values of continuous
  features reach this, nine do not. Fewer are reported as a number in `identical_rows` and `not_checked`, and nothing is claimed about them.
- The message says what was counted and that chance does not explain it; not that they are the same events.

**A confirmation is one table and one tested winner.** The key holds plan, table and the parameters of the tested winners. When a replaced failure
changes the winner, the next call is the next confirmation, with the next number and the stricter level. The new winner follows from the searched events
alone, so the union bound holds also when the decision to go on depended on the first verdict. A recorded verdict is never written again; a
repeated call that finds another result is refused and names the recorded one. Folders `confirmation-<key>` without a record give a warning, count
as confirmations for the level of new ones, and set the label.

**Names equal up to rounding or case.** A name near a known number counts as the same only if one of the two is the other after rounding (to its
decimals, or to single or half precision). Two fractions that merely lie within 1e-6 of each other, such as random numbers or time stamps, are
different. Case is ignored only if no table holds two names that differ in case alone.

| Id | Check | Limit | Basis |
| --- | --- | --- | --- |
| K5 | Independent samples of one law: 3 features of 100, 30 or 10 values, two features rounded to 0.01 or 0.001, 1 event in 1,000 with all features 0; rows 300/300, 1,000/1,000, 1,000/100,000, 3,000/30,000, 20,000/20,000 and the unequal sizes exchanged; 300 toys each | refused in at most 1 of 100 toys in each row | coordinator |
| K6 | As K5, with other laws in the two tables (other probabilities of the values), and with 3 rows for each group that share the event features | at most 1 of 100 in each row | the rule must not need one law |
| K7 | Continuous features, 300 to 20,000 rows in the smaller table: all rows copied; a tenth of the new table copied; a tenth of the searched table copied; also in single precision, with 1 or 3 rows for each group, and, from 1,000 rows on, with 1 event in 1,000 at zero (with ten copies in 300 rows one repeated zero is enough to stay below the limit); 100 toys each. A tenth of a table that has more rows than the other one has is all rows of the other | refused in every toy | coordinator |
| K8 | Another winner on the same table after `run --retry-failed` and after `collect --campaign` | number 2, stricter level, label, both verdicts listed | behavioral |
| K9 | Deleted scores and another result; deleted last record; deleted `confirmations/` | recorded verdict kept, exit 2; warning, stricter level, never "the only confirmation" | behavioral |
| K10 | Fractional names: 1,000 against 1,000 random numbers, time stamps, names that differ in case; the spellings of K2 | accepted; refused | behavioral |

- Limits of the check: fewer than ten copied events are not refused, and copies that repeat in many groups of the new table look like
  discrete features. Both are in the report as a count.
- Not run again, because no line on their path changes (search, folds, training, replicas, comparison, `judge`, level of confirmation 1): N1 to N3, E1, P1
  (toy searches), C1a to C1d. Run again: all tests, all broken variants, and `confirm` at 300,000 rows, whose content check changes.
- Core-hours: 48 for the lane (coordinator).

## Amendment after review 3 (written after a trial of 10 toys for each of 55 cases with a prototype, before the code, its tests and the study)

**The limit for a value that occurs t times.** The former limit took the t places of a value as drawn with replacement. Exact: let the two tables have
n1 and n2 places, and let a value be in a place of table 1 with probability p, of table 2 with probability q, independently. Then i of the t
occurrences lie in table 1 with a probability proportional to C(n1,i) C(n2,t-i) w^i, with the odds ratio w = p(1-q) / (q(1-p)); all other factors depend on t
alone. The value is in both tables unless i = 0 or i = t:

P(both | t) = 1 - (C(n2,t) + C(n1,t) w^t) / sum_i C(n1,i) C(n2,t-i) w^i, and the limit L(t; n1, n2) is its maximum over w.

For t = 2 the maximum is 1 / (1 + sqrt((1-1/n1)(1-1/n2))): 0.5217 for 12 and 12 places, 0.5 for many. For t larger than n1 or n2 it is 1.
This is the reviewer's expression.

**A place is a row, not a group.** With groups as places all groups of a table must have the same p. Groups of unequal size do not: two large runs hold most
repeated values, and a value that is in both is shared, while a repetition inside one of them was not counted. In the trial the exact limit with groups still
refused independent tables in 8 of 8 toys for "one run of 20,000 rows and 50 of 100", for sizes that halve from run to run, and for log-normal sizes. With
rows as places the size of a group does not enter, and repetitions inside a group count. The number of occurrences in a table is then a sum
over its rows, also when every run has its own law of the features; for rare values it follows the same distribution. The price: rows that
repeat inside a group (several candidates with the same features) look like chance and raise the number of copies that is needed.

Two known false refusals (review round 4, repaired in part in join JN-4): (1) a value that a group can hold only once, such as one row for
each channel of a run with an integer signal. Its places are the groups. JN-4 takes the larger of the two limits when no value repeats inside a group and
many repeat inside a table; with a few rows that do repeat, the refusal stays. (2) More than ten rows that all follow from one discrete value
of their group: 60 rows for each of 100 groups and 10,000 values, 29 of 200 independent tables. The message says what to do.

**Values of the same groups.** The former count, 1 + (r-1)//10 for r values of the same groups, favours values spread over many pairs of groups, and those are the
shared ones when one table has few groups. Now one factor holds for all values: with r the number of values that occur in exactly the same groups, cut at 10, the
logarithm of the bound is divided by the mean of r over the values. If all r are equal this is exact for values that depend completely on
each other (Jensen's inequality for the moment generating function). The cut is a [Proposal]: ten copies from ten groups reach 0.001, about 100 from one run.

**Names.** For a name near a known number both neighbours in the list of the known numbers and of their single-precision forms are compared, not only one.

| Id | Check | Limit | Basis |
| --- | --- | --- | --- |
| K11 | L(t; n1, n2) against the enumeration of all subsets for n1, n2 up to 5, all t, over a grid of p and q | never exceeded, reached within 0.001 | derivation |
| K12 | Independent tables with few or unequal groups: 12, 20 or 50 equal runs, 2 against 2, 5 against 50, 1 against 100 and exchanged, one large and 50 small, sizes falling by 0.7 or 0.5, log-normal sizes; 5 laws; the same law in every run, or a law that changes from run to run; 100 toys each | at most 1 of 100 in each row | reviewer; same limit as K5 |
| K5 to K7 | again, unchanged limits, with the changed rule | as above | the rule changed |
| K13 | 2,000 time stamps, copied with 3 decimals, in both directions | all recognized; K10 unchanged | reviewer |

- Broken variants: for the changed lines only. Core-hours: 54 for the lane (coordinator).
