# Correct simulated input variables to data with chained quantile regression (lane Q1)

## Background
A classifier trained on simulation meets data whose inputs are distributed differently. hep-ml covers event weights and scale factors, but not changing the input values themselves, an established third way (WP-Q item 1; OQ-10: quantile regression with BDTs ships, flows are documented only). The correction is learned in a control sample and used elsewhere; that transfer is an assumption, and a correction can look perfect on the rows it was fitted to.

## Objective
`correct_inputs.py` learns a conditional, chained correction in a control sample, judges it on independent rows of the control sample and on a declared validation sample with three possible verdicts, gives the statistical uncertainty of the correction as replicas, and applies it to other simulated tables with a flag per row where it extrapolates.

## Scope

### In Scope
- Files owned and changed: `skills/hep-ml/scripts/correct_inputs.py`, the section "Correcting simulated inputs to data" of `skills/hep-ml/references/ml-analysis-decorrelation-and-systematics.md`, `tests/skills/hep_ml/test_correct_inputs.py`, this folder; regenerated inventories.
- Interfaces used: I1 (reader), I5 (`split_test`), I9 (`event_key`, `group_fraction`). Interface provided: none; the configuration file is documented in the script.

### Out of Scope
- A flow as a tool; the selection and purity of the control sample (hep-measurement, hep-detector); JN-6. README, CHANGELOG and capability-matrix lines: their text is in `elsewhere.md`.

## Repository Context
- `skills/hep-ml/assets/table_reader.py`, `skills/hep-ml/assets/fold_rules.py`, `skills/hep-ml/scripts/domain_shift_report.py`, `core/status.py`, `tests/skills/hep_ml/interface_checks.py`.
- xgboost 3.4.1 `reg:quantileerror` with a list of quantiles; it refuses negative weights.

## Technical Approach
1. Split both control samples by group into a derivation half and a closure half. Fit on the first only.
2. For feature k of the declared order, fit the conditional quantiles in simulation given (conditions, uncorrected features before k) and in data given (conditions, features before k). Apply y' = Q_data(F_sim(y | c, y_1..y_k-1) | c, y'_1..y'_k-1). A least-squares offset (linear and squared terms) is taken out before the trees, because shrunken shallow trees underfit a strong linear dependence.
3. Spike at the edge of a distribution (isolation of exactly zero): probability of the spike from a BDT, and a random position inside the spike that depends only on the id of the row and the seed. Integer features: the same random number smears them over their unit interval. An undeclared repeated value is refused.
4. Negative weights: refused by default; with `"negative_weights": "average"` training uses the regression of the signed weight on (conditions, features), which keeps the density. Closure always uses the signed weights.
5. Closure compares distributions at equal conditions: the simulation is reweighted in the conditions with a classifier fitted on other rows.
6. Verdict against tolerances that the user declares: `closes` if every distance |F_sim - F_data| at every point and every |difference of a rank correlation| is below its tolerance with its one-sided upper bound; `does-not-close` if one of them is above with a simultaneous lower bound; otherwise `inconclusive`. Errors from the group sums of the influence terms. A declared background fraction f of the data widens the KS bounds by f.
7. Replicas: refits on resampled groups of the derivation half, written as tables with the same column names.

## Deliverables
- Script, page section and test module; `studies/` (broken variants, verdict rates, chain study, large input) with results; `elsewhere.md`; `state.yaml`.

## Acceptance Criteria
All tolerances are fixed here, before the first run of the built tool. "KS" is the largest distance of the distribution functions, "correlation" that of rank scores.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| A1 | WP-Q "Correction": two features, correlation 0.3 in simulation and 0.7 in data, shift 0.2, width ratio 1.15; 40,000 rows per sample. On the held-out half | largest KS at most 0.02; largest correlation difference at most 0.02; \|AUC - 0.5\| of `split_test` with the BDT falls by at least 5; verdict `closes` at tolerances 0.03 and 0.04 | known truth |
| A2 | The same with `"chained": false` | correlation difference above 0.02 (expected about 0.38), verdict `does-not-close` | known truth |
| A3 | The split-test verdict is in the output with its row numbers, and does not enter the verdict | present | interface I5 |
| A4 | WP-Q "Transfer": the mismodelling depends on a condition, and the validation sample lies outside the range of the control sample; second case: it depends on a variable that is not a condition and differs between the samples | control `closes`, validation `does-not-close`, exit 1; first case: at least 95% of the validation rows are flagged | known truth |
| B1 | Corrected value against the exact map of A1 (closed form), RMS difference over rows, 40,000 rows per sample | at most 0.10 for both features (unit width) | closed form |
| B2 | Spike: fraction 0.3 in simulation and 0.5 in data, and the reverse, both depending on a condition | spike fraction in every third of the condition within 0.02 of the truth; KS of the tail at most 0.03 | known truth |
| B3 | Integer feature, Poisson of mean 4 against 5 | every probability within 0.015; all values whole | closed form |
| B4 | Signed weights: 20% negative in simulation, sign fraction depending on the feature; and a data sample with a subtracted background (weights of both signs) | KS against a pure sample at most 0.03; with \|w\| in training more than 0.03 | known truth |
| B5 | Identical populations | RMS change of a value at most 0.10; verdict never `does-not-close` in 5 seeds | known truth |
| B6 | Both orders of the chain in A1 | both meet A1's KS and correlation limits | known truth |
| B7 | The samples differ in the conditions only (mean of an exponential 1.0 against 1.3) | RMS change of a value at most 0.10; KS after the matching below 0.02; without the matching the verdict is not `closes` | known truth |
| C1 | Verdict rates, no fit: 1,000 toys per case; true KS or correlation difference exactly at the tolerance: rate of `closes`; no difference and exactly at the tolerance: rate of `does-not-close`. Cases: 500 to 50,000 rows; weights equal, spread, 20% negative; ungrouped, 12, 20 and 100 groups with a group offset of 0.3; 1, 3 and 8 features | at most 5% plus 3 binomial standard deviations ungrouped; at most 10% with 20 or more groups; with 12 groups at most 12% | known truth |
| C2 | Power in the cases of C1: rate of `closes` without a difference, and of `does-not-close` at twice the tolerance | reported without a limit, in the page | - |
| C3 | Whole tool, 200 toys per case (2,000, 10,000 and 40,000 rows; equal and different conditions; signed weights): the true KS and correlation distance of the fitted correction from 200,000 fresh rows, against the verdict | `closes` although the truth is above a tolerance, and `does-not-close` although it is below: each at most 5% of the toys plus 3 standard deviations | known truth |
| C4 | Replicas: standard deviation over 10 replicas of the efficiency of a cut after the correction, against the scatter over the toys of C3 at 10,000 and 40,000 rows | ratio of the mean variance to the true variance, as a root, between 0.75 and 1.5 | known truth |
| D1 | Bad input: missing file, column, unknown or repeated key, NaN, undeclared spike, id used twice, validation sample equal to the control sample, negative weights, too few rows, existing output, damaged correction folder | exit 2 (too few rows: 3), JSON with the reason, no traceback, nothing written | behavioral |
| D2 | xgboost missing | `missing-dependency`, exit 3, nothing written | behavioral |
| D3 | Same input and seed twice; rows in another order for `--apply`; a table split in two; a stored correction applied later | identical corrected values per id | invariant |
| D4 | Rows outside the conditions of the derivation half, in a gap of them, or outside the range of a feature | flagged; at most 1% of rows of the same population flagged by the distance rule | known truth |
| D5 | Background of fraction f declared | `closes` only if the bound plus f is below the tolerance | by hand |
| E1 | Added after review round 1, limits fixed before the run. Whole tool, 80 toys per case (10,000 and 40,000 rows) for a first feature with a spike at its bound 0, with a spike at -999 beside a body above 0, with two bounds, and with whole numbers; a correlated continuous feature follows. Verdict against the true distances from 100,000 fresh rows | as C3: false `closes` and false `does-not-close` each at most 5% plus 3 standard deviations (12.3%) at every tolerance | known truth |
| E2 | In E1, corrected values beyond a declared bound, or not whole for an integer feature | none | invariant |
| E3 | In E1, replicas (5 and 4) against the scatter over toys, efficiency of a cut on both features | as C4: ratio between 0.75 and 1.5 | known truth |
| E4 | In E1, a declared cut on the first feature that keeps about 1% to 5%: verdict of the cut against the true difference, tolerances 0.002 to 0.03 | as E1 | known truth |
| E5 | 24 random configurations of three features (kind, bounds, spike at a bound or far, either edge), rows beyond the range of the fit, random numbers 0 and nearly 1 | no value beyond a declared bound; whole numbers stay whole; no other value equal to the spike in single precision | invariant |
| E6 | Added in review round 2, before the change. A cut may close only when at least 25 effective rows of each sample pass it and 25 fail it. Derivation: the standard error of an efficiency e is sqrt(e(1 - e)/n), estimated from the smaller of the two counts; with no failing row it is 0, the bound is the bare difference, and any tolerance closes. The 25 counts rows: it is about how well a count of rows gives its own error. The spread between groups is another matter; the t quantile covers it, and the passing and the failing rows must each come from at least 10 effective groups, as in C1. (Corrected in review round 3: round 2 asked for 25 groups, for which this derivation gives no reason.) With at least 25 rows on both sides, 200,000 binomial draws per case (200 to 20,000 rows, 0.1 to 400 expected rows on the smaller side, true difference at the tolerance) give a rate of `closes` of at most 5.2%, against up to 86% without the rule. The three cases of the review expect 0.1 and 3.1 failing rows, 0.01 and 5, 0.5 and 3 | rate of `closes` 0 in these three (25 failing rows do not occur); at most 5% plus 3 standard deviations (7.3%, 800 toys) in every case of the reviewer's script; with 12 and 20 groups at most 12% and 10%, the limits of C1 | by hand, known truth |
| E7 | The same fault elsewhere: a distance or a correlation of a column in which nearly all rows have one value, and samples or bins with few rows. Closing needs, in each sample, 25 effective rows away from the most common value, from at least 10 effective groups. A correlation of two columns rests on the rows in which both differ from their common value, so the 25 rows are counted there. For a continuous column the points in the tails have few rows on one side, but the middle of the distribution then sets the bound (1.65 sqrt(0.5/n) for equal samples) | rate of `closes` 0 for 5,000 rows, 1 in 10,000 against 0.0031 off the common value, tolerance 0.003; at most 7.3% for a deviation in a tail at the tolerance, 30 to 1,000 rows; 0 to 7.3% for two columns with 40 rows off the common value at the tolerance and beyond; a continuous feature with 12 and 20 groups closes without a difference as in C2 (above 70%), and at the tolerance within the limits of C1 | known truth |

- Broken variants that must be killed: closure on the derivation rows; conditioning on corrected instead of uncorrected features in simulation; quantiles of the two samples exchanged; |w| in the closure; no matching of the conditions; groups ignored; `inconclusive` reported as `closes`; the validation sample ignored; replicas without resampling; spike random number from the row number; no flag outside the domain; matching fitted on the judged rows.
- Gates G1 to G9 and ACC. G4 may show only the lines of `elsewhere.md`.
- Reported without a limit: time and peak memory for fitting 200,000 rows per sample with 5 features and applying to 1,000,000 rows.
- Core-hours: 62, set by the coordinator in review round 2; 59 and 54 in round 1, 40 before (C3 and C4 15, C1 3, G1 to G3 12, repeats after review the rest).
- Fix rounds: at most three; after that stop and report.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_correct_inputs`; the broken variants on a copy of the needed files; the studies as Slurm arrays, seed = base seed 1000 + task.
- Lane-level G2, G1 and G3 as Slurm jobs.

## Open Questions
- None that blocks. `split_test` comes from lane N1; until it is merged the runs use the file of its branch.

## References
- Task file: WP-Q, WP-N fix N1, D1 to D5, Sections 3.5, 3.6, 4.2; `interfaces.md` I1, I5, I9.
- CMS Collaboration, arXiv:2208.12279, Section 4.2.3; arXiv:1211.6581; arXiv:2403.18582.
