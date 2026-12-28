# Correct the verdicts of the domain-shift report (lane N1, fixes N1 and N2)

## Background
`skills/hep-ml/scripts/domain_shift_report.py` decides whether simulation and data agree well enough for a model. Two verdicts are wrong. (N1) A change of correlation between features is not seen: two samples with equal marginals and correlation 0 against 0.8 return `shift_detected: false`. (N2) With `--group-column` the per-feature p-values still treat every row as independent, so samples of one population in 20 runs are called shifted in 25 of 60 trials.

## Objective
The report finds a change of pairwise correlation, holds its declared error rate on ungrouped and on grouped data within the limits below, and says `null` with a reason when it cannot decide.

## Scope

### In Scope
- `split_test`, interface I5 (provided by this lane; no interface is used), with products of feature pairs and the option `bdt`.
- The group bootstrap of the p-values of KS, binned chi2 and the per-period KS.
- The three-valued verdict, `--pairs`, `--classifier`, `--reference-group-column`, `--target-group-column`, `--resamples`.
- The section "Domain-shift report" of the reference page.

### Out of Scope
- Fix N3; ledger, advisories, CHANGELOG and VALIDATION (written once on the P0 branch; the texts are in this record).
- Rows of the package that need other lanes (join JN-6).

## Repository Context
Files the lane edits, all under the plugin root unless noted:
- `skills/hep-ml/scripts/domain_shift_report.py`
- `skills/hep-ml/references/robustness-and-distribution-shift.md`
- `tests/skills/hep_ml/test_domain_shift_verdict.py`, a new test module
- `.github/workflows/tests.yml` at the repository root: one entry in the `bdt-backend` module list
- the generated inventories.

The tests of `tests/skills/hep_ml/test_domain_shift_report.py` stay unchanged and must pass.

## Technical Approach
1. Failing tests first, run on the parent 33407bfa9.
2. Commit N1: design with features, squares and products (columns standardized on the training half, ridge 1e-3, damped Newton steps); halves of whole groups; AUC on the test half; variance from group sums of the influence terms; Welch-Satterthwaite t; half of alpha for each of the two test families; three-valued verdict.
3. Commit N2: centred bootstrap of whole groups on a fixed grid of at most 1,024 cells per feature. Ungrouped rows are drawn as multinomial cell counts, or with weights as normal cell sums of variance sum w^2. More than 1,024 groups are merged at random into 1,024 blocks of whole groups. Number of resamples: max(2,000, 20 x features / (alpha / 2)).
4. Studies as job arrays, then the gates.

Choices fixed here: a grouped sample needs 8 groups for either test (the split test then has at least 3 test groups per sample); 10 training rows per column; 50 features for all products; offsets of a study act on every feature, which is harder than one feature.

5. Round 1 after the review: variance of the AUC from leaving out one group at a time; f = (sum s^2)^2 / sum s^4 - 1 degrees of freedom for the weight shares s of the groups (n - 1 for equal groups; never more than 1 / sum s^2 - 1, by the Hoelder inequality; the card named another inequality until after the runs, nothing else was changed), because in exploratory toys 1 / sum s^2 left 4% to 6% alarms of the classifier test at 2.5% nominal. The same change per left-out group in the bootstrap, with a factor sqrt(f / chi2(f)) per draw. The minimum of 8 counts effective groups, 1 / sum s^2. Each sample alone needs one training row per column.

6. Round 2 after the review: a test that cannot reject never supports "no shift". It counts as not run when (a) its critical value, distance or AUC, is 1 or more, so that even a complete separation is not found, or (b) its degrees of freedom are below a minimum.
   Rule for the minimum, derived from power and written before any run of the new code: the smallest whole f at which Student's t with f degrees of freedom finds a shift of 1 sigma with a power of 95% at the level of the test, with the standard error of 20 runs of equal size per sample (100 rows each, run offsets 0.3 sigma). `studies/minimum_dof.py` computes the two non-centralities, 10.36 for the distance (two-sided level alpha / 2 / features) and 8.16 for the AUC of the test half (one-sided level alpha / 2), and no toy enters. At alpha 0.05 this gives 3 for the distances with 2 features (4 with 5, 5 with 20) and 2 for the classifier; the script computes the number for the level in use.
   Degrees of freedom: for the distances the smaller f of the two samples, because the sample with fewer sets the tail of the draws; for the classifier the Welch-Satterthwaite number that its critical AUC uses. (a) also applies without groups. The rule does not say that a shift is found with fewer than 20 effective groups; the critical values in the output do.

7. Round 3 after the review, a sweep over all paths and conditions (`conditions.md`):
   (a) Every sample of every test, grouped or not, weighted or not, and every period needs 8 effective units, 1 / sum of the squared weight shares of its groups or rows. Below it there is no p-value. In each sample alone the training rows per column count as effective rows.
   (b) A spread that is estimated from a small sample can be far too small, down to zero, when a rare value is missing in it. On c674a00d4 this gave 55 and 38 false alarms in 100 for a value in 1% of the rows, with 8 runs of 10 rows beside 5,000 rows or 20 runs of 100 rows (found in this sweep, before the change). Groups can only add to the spread of independent rows, so a rejection now needs the row-level test too: for the distances the Kolmogorov distribution at the effective number of rows, for the AUC the rank-sum test with the tie-corrected variance of the pooled scores. The critical values are the larger of the two.
   (c) The minimum degrees of freedom stay a rule for groups. For the weights of single rows it is not applied; the study has the cases with one row of 20% and 30% of the weight to test this.

8. Round 4 after the review (new worker): the row-level condition of round 3 used the Kolmogorov distribution, which is far too strict for ties.
   (a) Row-level reference. Under the null both samples have one cumulative distribution F, and rows are independent. For equal weights the cell counts of a
   sample are multinomial with its number of rows and the common cell fractions q; q is estimated from both samples, each with its effective rows
   n = (sum w)^2 / sum w^2, the estimate of least variance. So the draws are exact in the ties up to the error of q. For other weights the content of cell c
   has the mean q and the variance q f / n, where f is the mean weight in the cell over that of the sample (both weighted by the weights). It is drawn as a Poisson count
   times a weight, with this mean and variance, and dividing by the total gives, to first order, the deviation S(c) - F(c) S(all). For weights that do not depend on the feature
   f is 1 on average. The squares of the weights that the rows of the cell show are a lower limit of the variance, because one row can hold much of the weight; the sum over the cells stays 1 / n.
   (The first pilot, 1/20 of the toys, had only q f / n: with one row of 20% in an exponential tail and no groups it gave 9 alarms in 25. The lower limit was added then, before the counted run.)
   Validity: rows independent within the null; at least 8 effective rows (already required); weights within a cell of similar size, or many rows; f of a cell without
   rows of the sample is unknown and taken as 1, or as that of the other sample when larger. Not covered: a value with large weights that only an unweighted other sample shows.
   Neighbouring cells are merged to 256 of equal content when there are more distinct values, which lowers the critical distance of a continuous feature by about 2%.
   For equal weights the asymptotic (Kolmogorov) p-value and critical distance are upper limits of this reference; when both lie below those of the bootstrap nothing is drawn.
   (b) The p-value and critical_d are the larger ones of the bootstrap and of this reference: both have to reject.
   (c) Without groups the asymptotic p-value stays in ks.p (row "N2 unchanged"), but it has the same fault: a flag in 1% against 4% of 2,000 rows was no shift in most
   toys. There ks.p_ties from the same reference decides for features with a value in more than 1/256 of the rows.
   (d) The rank-sum condition of the classifier has the right variance for ties. It took the weights as independent of the score; it uses f now.
   (e) few_values says for at most 20 distinct values which change of a fraction is found and which values could vanish unnoticed.
   (f) A test that has too few rows has one reason word, too-few-groups, because I5 counts each single row as a group and its list of reasons is frozen.

## Deliverables
- The two `sci-fix:` commits, each with its regression test.
- `record/`: this card, `state.yaml`, the study script with results, ledger fields, advisory texts, changelog text, oracle list.
- `evidence/`: one file per gate.

## Acceptance Criteria
All tolerances are fixed before the first run. Base seed 20261228; block j of 25 toys uses seed base + j; the pilot (1/20 of the toys) uses base + 100000 + j and is not counted.

| Row | Cases | Toys | Pass |
| --- | --- | --- | --- |
| N1 power | correlation 0.1 in one pair, 20,000 rows per sample, 2 and 5 features | 100 each | at least 95; 20 features: reported |
| N1 size | equal samples, ungrouped, 2 and 5 features at 2,000 rows, 20 features at 5,000 rows per sample | 400 each | at most 33 (5% + 3 binomial standard deviations = 8.27%) |
| N1 independent | correlation 0.8 and 0.5, 2 features, 20,000 rows; AUC of SciPy's log-likelihood ratio on 400,000 other rows | mean of 4 draws | within 0.01 |
| N2 size | 2 features; both samples in 20 groups of 100 rows; or the reference ungrouped with 2,000 or 20,000 rows; offsets 0, 0.3, 1 sigma; unit and spread (log-normal, sigma 0.5) weights: 18 cases | 1,000 each | at most 100 |
| N2 power | 0.5 sigma shift of one of 2 features, 0.3 sigma offsets, 20 runs of 100 rows per sample | 100 | at least 90 |
| N2 unchanged | ungrouped, unweighted: `ks` equals the parent | 5 draws | exact equality |
| Large shifts | 1 sigma, 10 features, 600 rows; 6 sigma, 2 features | 5 draws each | all `true` |
| Consumers | `write_ml_artifact.py` accepts the block; `examples/ml-classifier-to-inference/` keeps its output | - | tests pass, no diff |
| Evidence | each fix C2 and D2; oracle tests fail on the parent by assertion | - | parent record |

Added in round 1, fixed before the run (same base seed; all rows above are run again with the changed formulas):

| Row | Cases | Toys | Pass |
| --- | --- | --- | --- |
| Unequal runs, size | 2 features, 20 runs of 100 rows on average; log-normal sizes of width 0.5, 1, 1.5, or one run with 50% or 80% of the rows; offsets 0.3 and 1; both samples in runs, or the target beside 20,000 ungrouped rows: 20 cases; also 60 runs of width 1.5, both in runs, 2 cases | 1,000 each | `shift_detected: true` at most 100; undecided reported separately, with the rate among the decided |
| Reported | 8 runs beside 20,000 ungrouped rows, offsets 0.3 and 1; power for a shift of 0.5 sigma with 0.3 sigma offsets and sizes of width 0.5 | 1,000; 100 | no limit |

Added in round 2, fixed before the run (2 features, 20 runs, 100 rows in every other run, 1,000 toys each, both samples in runs unless noted; all earlier rows run again):

| Row | Cases | Pass |
| --- | --- | --- |
| One large run, size | one run with 18%, 20%, 25%, 30% of the rows; offsets 0.3 and 1; both in runs, or the target beside 20,000 ungrouped rows: 16 cases | `true` at most 100 |
| Shift of 1 sigma | equal runs; one run with 18%, 20%, 25%, 30%; offsets 0.3 | `false` at most 50; `null` reported |
| Correlation 0 against 0.8 | the same five sizes, offsets 0.3 | `false` at most 50; `null` reported |
| Reported | shift of 0.5 sigma for the same sizes; 8 equal runs with shifts of 0.5 and 1 sigma; sizes of width 0.5 with a shift of 1 sigma; medians of the critical distance and the critical AUC of every case | no limit |

With 20 runs the minimum of 3 is reached at a share of about 18%. The 18% cases are in the table because 20% to 30% are below it: there `false` cannot occur, and only the 18% cases test the rule where the script still decides.

Added in round 3, fixed before the run (2 features, 1,000 toys each; offsets 0.3 where runs occur; all earlier rows run again except the large input):

| Row | Cases | Pass |
| --- | --- | --- |
| Heavy weights, size | weights of 3,000 single rows log-normal of width 1, 2, 3, 4, or one row with 20%, 30%, 60% of the weight; as reference beside 20 equal runs, as target beside 20 equal runs, and as reference beside 2,000 rows of unit weight: 21 cases; also weights of width 3 inside 20 runs of both samples | `true` at most 100 |
| Rare value, size | the first feature is 1 in a fraction p of the rows and 0 else: 5,000 rows beside 100 rows (p 1%), beside 8 runs of 10 rows (1%, 5%); 20 runs of 100 rows beside 8 runs of 10 rows (1%); 8 beside 8 runs of 10 rows (1%); the first case with this feature alone | `true` at most 100 |
| Reported | 8 equal runs, correlation 0 against 0.8 and 0.95; weights of width 2 beside unit weights, shift 0.5 sigma | no limit |

Added in round 4, fixed before the run (`studies/tied_study.py`, base seed 20261229; every row of the earlier tables is run again with `toy_study.py`, unchanged). x0 is a flag
in 1% or 10% of the rows, a count of mean 0.5, 70% zeros with an exponential tail, or a code in 2% of the rows beside a count; x1 is a flag in 30%. 16 layouts of the two samples: 20 runs of
100 (with and without different runs, unequal sizes, spread weights, weights that depend on x0), 8 runs of 100 or of 10, 2,000 to 5,000 or 100 single rows, one row with 20% of the weight.
The scripts of c674a00d4 and 8687bb2a4 get the same toys.

| Row | Cases | Toys | Pass |
| --- | --- | --- | --- |
| Tied features, size | 5 features x 16 layouts | 500 each | `true` at most 50 |
| Rare value with large weights, size | 5% of the weight in 0.26% of the rows; 20,000 rows beside 800 rows or 20 runs of 40, all weighted alike | 500 each | `true` at most 50 |
| Tied features, power | flag 1% to 4%, flag 10% to 16%, count 0.5 to 0.65, zeros 70% to 62%, code 2% to 5%; 16 layouts | 300 each | `true` in at most 15 fewer than c674a00d4, where that version keeps the size limit; the others reported |
| Tied features, absolute | flag 1% to 4%, 20 runs of 100 in both samples, and 2,000 single rows in both | 300 each | `true` at least 270 |
| Reported | the rare value with large weights beside an unweighted sample | 500 | no limit |

Every size row is judged per comparison, as before; the rate among the decided ones is reported.

Oracles of round 1: the standard error of the AUC against explicit deletion of each group with `scipy.stats.mannwhitneyu` (third-party; relative tolerance 1e-9); the KS p-value of a two-valued feature in 20 + 20 equal runs against `scipy.stats.ttest_ind` (Welch) on the run fractions (third-party; tolerance 0.02 with 40,000 resamples). The enumeration uses 9 + 9 groups, 24,310 multisets each, because 8 unequal groups are fewer than 8 effective ones; the chi2 factors enter at 40 x 40 midpoint quantiles.

Oracles (kind, basis, expected_from):
- N1: AUC of the log-likelihood ratio from `scipy.stats.multivariate_normal` and `scipy.stats.mannwhitneyu` (independent implementation, third-party, third-party-definition), tolerance 0.01. The parent offers `classifier_auc`.
- N1, supporting: t, degrees of freedom and p against `scipy.stats.brunnermunzel` for single rows with unit weights (third-party), relative tolerance 1e-9. New function, so no parent record.
- N2: p-value of the group bootstrap against the full enumeration of all resamples of 8 + 8 groups of a two-valued feature (exhaustive), tolerance 4 standard deviations of the resampling error plus 1/(B + 1). The parent offers `ks.p`.
- N2, supporting: number of false alarms in 40 draws of one population in 20 runs is at most 8 (binomial probability of more at 10%: 1.5%); the parent gives about 40%.

Further report, no gate: size with 8 groups per sample, size with `--classifier bdt`, time and peak memory for 1,000,000 simulated and 100,000 data rows with 20 features.

Core-hours: at most 60 for the lane, studies and gates together.

Added in round 5, after the runs, as findings. These rows were not limits before their run; the limits above stay as they were.

| Row | Cases | Result against the 10% limit of the size rows |
| --- | --- | --- |
| Heavy flag, both samples weighted alike, other weights | 5% of the weight, rows of 5, 20, 50, 100 times the weight; 20,000 rows beside 800 rows, or 20 runs of 40; 400 toys each | 5 and 20: met (2.0% to 7.2%). 50 and 100: **not met** (10.5% to 13.0%; the reviewer has 32 of 224, 14.3%, at 100). The row "Rare value with large weights, size" was run at weight 20 only and holds for that weight only |
| Heavy flag in one weighted sample beside an unweighted one | the same flag, weights 5 to 200; `studies/absent_value.py`, base seed 20261230 | **not met** from weight 20 on (3% to 83%); not covered by the method, marked by `remark` |
| Same decisions as 58b4c036f | `studies/same_decisions.py`: the first 10 toys of all 282 cases of both studies, output compared without the fields of round 5 | 2,820 of 2,820 identical |

## Validation
Lane-level G2 with the importers of the script, G3 with the new module in the `bdt-backend` list, G1, and the studies through the driver. Every new test runs once on the parent or on a broken variant, and the failure is recorded in `record/failing-first.md`.

## Open Questions
- None. The defaults of the task file apply.

## References
- WP-N, Section 4.3 and Appendix C of the task file; I5 in the interface file.
- `docs/maintenance.md`, "Scientific corrections: scope and evidence".
