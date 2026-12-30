# Robustness and Distribution Shift Reference

Evaluating a model beyond IID performance before it is trusted for a physics claim. Production drift:
[monitoring-and-lifecycle.md](monitoring-and-lifecycle.md); slices: [evaluation-strategy.md](evaluation-strategy.md);
calibration under shift: [uncertainty-and-calibration.md](uncertainty-and-calibration.md); the HEP methods (control
regions, reweighting, scale factors): [ml-analysis-decorrelation-and-systematics.md](ml-analysis-decorrelation-and-systematics.md), "Simulation-to-data differences".

| Shift | What moved | Research-time check |
|---|---|---|
| Covariate | input distribution | compare input features between training and the target population |
| Label | class fractions | compare the class marginals, not only accuracy |
| Concept | the input-output relation | needs labels on the shifted population |
| Domain | the data-generating process (simulation vs data, one detector period vs another) | evaluate on the target domain itself |
| Out-of-distribution | inputs unlike training | check that the domain flags fire (`check_surrogate_domain.py`) |
| Nuisance | a variable the output should not depend on | stratify by it |

Progression, scaled to the stakes of the claim: IID -> slices -> known nuisance variations -> domain shift -> OOD ->
the failure envelope. Passing one stage says nothing about the next.

**Simulation is not data by default.** Ask which inputs the simulation may mismodel and how sensitive the model is to
exactly those; whether the known nuisances (detector response, background composition, generator choice) were varied
in the evaluation, not only in training; whether performance was measured on data at all; whether it depends on
simulator artifacts (a seed, a generator-specific correlation): a drop under a simulation change that should not
matter physically is diagnostic; and whether calibration and uncertainty survive the move, not only point
predictions. Deliver which stages ran and which were skipped, per-nuisance slices, the simulation changes tested, and
the conditions under which the output should not be trusted.

## Domain-shift report

`<plugin root>/skills/hep-ml/scripts/domain_shift_report.py` compares a reference sample (simulation) with a target
sample (data or a control region). Per feature: the weighted Kolmogorov-Smirnov distance and p-value, the
Wasserstein-1 distance and a binned chi2; also a per-period breakdown, the drivers (features passing a Bonferroni
threshold, by distance) and `pair_drivers` (the pairs with the largest change of correlation). It writes the
`domain_shift` block of the ml-artifact (`--domain-shift-out`, for `write_ml_artifact.py --domain-shift`); what was
done about a shift (`--outcome`, with `--nuisance` for bounded-by-nuisance or uncorrected) is the analyst's declaration.

**Classifier test.** A classifier is trained on half of the groups (`--group-column`; without it each row is a group)
and its AUC on the other half is compared with 0.5. The error of the AUC comes from leaving out one test group at a time,
and the quantile from Student's t with Welch-Satterthwaite degrees of freedom from the weight shares of the groups, so 10
data runs count as 10 at most, even beside a million simulated events, and as fewer when one run holds much of the data.
The result depends on the split, so fix `--seed` before looking.
- The default logistic fit uses the features, their squares and the products of pairs. It sees shifted means, widths and
  correlations. It does not see higher moments, non-linear dependence, or dependence among three or more features, and
  heavy tails (log-normal, Cauchy) hide a change of correlation: transform such features first, for example with the
  logarithm. The output repeats this in `blind_to`. `--classifier bdt` (extra `bdt`) sees part of the rest, with less
  power for a small change of correlation.
- It needs 10 training rows per column counted over both samples together, and one effective row per column in each
  sample alone: a large simulation can carry a small data sample over the first limit, and the test then has little
  power. With F features there are 1 + 2F + F(F - 1)/2 columns.
  Above 50 features, name the products with `--pairs a:b,a:c` or use the BDT; no pair is dropped silently.

**Enough units.** Both tests need 8 effective units in every sample, 1 / sum of the squared weight shares of its groups, or
of its rows without a group column. Weighted simulation with a few dominating events fails this: 3,000 events with one
that holds 60% of the weight count as 2.8. Then there is no p-value, only the distances; the same holds for a period.

**Without a group column** rows count as independent, and nothing in the output can warn you. If rows belong together, equal
samples are called shifted: with a flag shared by whole runs, beside 5,000 single rows, in 83 of 120 comparisons for 2% of 40
runs, 93 for 5% of 40 and 80 for 1% of 100. That is more than in release 0.93.0 (28, 61 and 21). Give the group column of every sample that has runs or
events with several rows. The group is the smallest independent unit: a file or job number is one only when its rows depend on each other.

**Grouped data.** Rows of one run or event move together, so many rows are little evidence. With a group column the
p-values of the distances come from a bootstrap of whole groups within each sample, not from the number of rows.
- `--group-column` names the column in both samples; `--reference-group-column` and `--target-group-column` when the
  names differ or only one sample is grouped (simulation without runs). Rows without a group column count as one group
  each. Two different names mean different kinds of group: equal labels are then unrelated, and a shift must also be larger than what
  missed groups could explain (next section). Groups of one kind, such as runs in both samples, take one name.
- Choose the largest unit that varies as a whole (run, period, simulation seed), not the event, when runs differ. When files only divide a
  simulation, its unit is the event (or the row): files beside runs under one column name give the false alarms described below.
- What counts is the effective number of groups, 1 / sum of the squared weight shares: 20 equal runs count as 20, but 20
  runs of which one holds half of the rows count as 4.
- One large run can take the power away even above 8. A test also counts as not run when its critical value
  (`ks.critical_d` per feature, `critical_auc`) is 1 or more, so that even a complete separation would not be found, or
  when its degrees of freedom (`groups.*.dof` for the distances, `classifier_test.dof`) are below
  `limits.dof_feature_distances` or `limits.dof_classifier`: the fewest that find a shift of one width in 20 equal runs
  with a power of 95% (3 and 2 for 2 features at `--alpha 0.05`). With 20 runs the distances stop when the largest run
  holds more than about 18%; the classifier test then depends on where the split puts that run, which is no reason to try
  other seeds.
- `not_run` names the sample and the number found and needed. More runs, or runs of more equal size, help; more rows in
  the same runs do not, and neither does splitting a long run (its rows still move together) or merging the short ones.
- More than 1,024 groups are merged at random into 1,024 blocks, and a feature is compared on at most 1,024 cells; the
  output gives the numbers used (`groups`, `ks.cells`) and the `limits`.
- Few groups can miss a rare value and then show too little spread, so a rejection also needs the test for independent
  rows: the distance is compared with draws from the pooled fractions of the values, at the effective numbers of rows,
  and `ks.p` and `ks.critical_d` are the larger ones of the two tests. That does not cover two cases, in which the
  difference looks significant; look at the distance first.
  - Similar numbers of groups that are not of the same kind, but have one column name: a flag in 2% of the rows of each of 40 simulation files beside a flag shared by 2% of
    40 runs is `true` for equal samples in 48% of 240 comparisons (100 beside 100: 13%). Give the events as groups, no group column for the simulation, or at least two different names: then
    the condition of the next section applies.
  - A value with large weights that a weighted sample does not contain, beside an unweighted sample that does, for example
    weighted simulation beside data in runs. Nothing in the data shows these weights, and the report says `true` when
    such a flag is missing and the other sample has enough rows, or groups, with it: up to 81% false alarms in the table below. `remark`, also in the
    `domain_shift` block, then names the values: the distance rests on values that a sample with unequal weights lacks. A
    real loss looks the same. Check whether that sample can hold these values and with which weights, in its rows before the
    selection or in a larger sample, before you call it a shift. The remark looks at the distances only: a shift that comes
    from the classifier test alone never has one, so a report without it does not exclude a missing value of large weight.
- The two samples are resampled independently. When they share runs and the fluctuations of these runs, the test is
  conservative.
- `--seed` drives the split and the resampling. The default number of resamples is max(2000, 40 F / alpha).

**Groups in one sample only, clearly more groups in one, or groups of different kinds** (simulation without runs, or with events as groups, beside data in runs). Whole runs can share a value, for example a flag of a dead
module in 2% of the runs. Then 40 runs hold none of it in 45% of the cases, and the single rows of the simulation cannot show that
the value comes in runs. So a rejection of either test also needs a test that allows for groups the sample has missed: the
fractions of the groups are compared with the fraction of the single rows by a likelihood ratio over all laws they could
follow. A value of the fraction h that no group has gets the probability (1 - h)^groups, however many rows there are.
- If only this test does not reject, there is no verdict: `shift_detected: null`, reason `too-few-groups`, and `not_run.detail` says
  which share of missed groups would explain the difference. `ks.p_hidden_groups` is the p-value. More groups settle it, or a group column for
  the other sample if it has groups (its smallest independent unit); more rows do not.
- With groups in **both** samples the condition applies when one has at least 1.5 times the effective number of groups of the other (`groups.*.effective`; for a
  period, its own groups against the reference). Both samples then have a free law of their group fractions, and groups count by weight. `not_run.detail`
  names both numbers. Without it, a value that many groups show and few groups miss was a false shift ever more often as the ratio
  grows: up to 5%, 9%, 37% and 35% of 240 comparisons at the ratios 1.6, 3, 12 and 60 for one flag, now at most 0.4%. From about 1.5 on, missed groups alone would exceed
  the level of a single test. Below it nothing is added for groups of one kind (one column name).
- Two parts of one table are another case: their groups come from one population for certain. There `check_training_inputs.py` asks `split_test` for
  `one_population=True`, which deals the whole groups out again at random and finds far smaller differences. Do not use it for simulation beside data.
- With **two different names** of the group columns the condition applies at every ratio, because the spread between groups of one kind says nothing about the values that
  groups of the other kind have missed. 16 cases of files beside runs, or runs beside runs, gave no false shift in 240 comparisons each, with no decision in 3% to 52%; under one name the 40 files beside 40
  runs at 2% gave 39%. The price: table "one name, two names" below. So give runs of both samples one name, and never give one name to files and runs.
- So weak shifts are harder to find from this ratio on: 0.3 width between runs with offsets 0.3 is found in 97% of the cases with 56 beside 40 runs and in 58% with 64
  beside 40 (table below). With 20 runs the step is larger: 20 runs of 100 rows without offsets, shifted by 0.2, 0.3 and 0.5 width, are `true` in 97%, 100% and 100%
  of the cases beside 28 runs, and in 0%, 3% and 100% beside 40, the others without a decision; with offsets of 0.3 the shift of 0.5 is
  `true` in 100% and 62%. Similar numbers of runs in both samples avoid this. For groups of one kind this loss is
  avoidable in principle: the larger sample shows how often a value is shared, which the condition does not use; a permutation of whole groups between the samples would. Do not merge or drop groups to get below the ratio: that hides that groups share values.
- What a sample in groups holds **less** of than the single rows is decided only if the share that is missing is large: about 22% with 20
  groups, 12% with 40, 5% with 100 and 2.5% with 200 for one flag among two features at `--alpha 0.05`; for a feature with many values 30%,
  17%, 7% and 4%, in the part of its range where the samples differ most. What it holds more of, and a shifted continuous feature, is found much as before (table below).
- `critical_d`, `critical_auc` and `few_values.change_of_fraction_found` do not contain this condition; `few_values.loss_not_found` does.
- It takes the content of a group as independent of its size. Groups that hold the value and are much larger than the others bring false shifts
  back: with 5% of 40 groups, 3 to 10 times larger, 12% to 14% of 120 comparisons beside single rows and 7% to 23% beside 2,500 groups.
  Groups that the sample has missed do not show it, so the output cannot warn.
- A column in which every row is its own group counts as no groups.

**Features with few distinct values** (flags, counts, many zeros, codes). The usual p-value of the distance is made for
continuous features and is far too large here. With a group column the draws above are right for ties. Without one
`ks.p` stays the usual value, and for a feature with a value held by more than 1/256 of the rows `ks.p_ties`, from the
same draws, decides; `ks.decided_by` names the one that decided. `few_values`, for at most 20 distinct values, says
what could be found: `change_of_fraction_found` is the change of the fraction of rows at or below a value that counts
as a shift (a true change of this size is found in about half of the cases, a clearly larger one nearly always), and
`loss_not_found` lists the values whose complete loss, the others keeping their proportions, would stay below it (a
loss in the middle of the range makes a distance of only about half its fraction). Both are `null` when the distances
did not run. Read it before trusting `false` for a flag. The p-values per period without groups are still the usual
ones.

**Verdict.** The feature distances and the classifier test each get half of `--alpha`.

| `shift_detected` | When | Exit code, `domain_shift.status` |
|---|---|---|
| `true` | a test that ran rejects | 1, `checked` |
| `false` | both ran, neither rejects | 0, `checked` |
| `null` | otherwise; `not_run` names the test and the reason | 3, `not-checked` |

With large samples tiny shifts are significant: read the distances and the driver ranking, then decide whether the
shift matters for the output (slices of the score, not only the inputs). `false` is no proof of agreement:
`critical_auc` and `ks.critical_d` are the smallest AUC and distance that the tests would have called a shift
(`classifier_critical_auc` and `ks_critical_d` in the `ml-artifact`). An
`--outcome no-shift` beside an open verdict gets a `remark`: the report does not support it.

Measured on synthetic Gaussian features at `--alpha 0.05` (offsets are run-to-run, in units of the width of a feature).
Rates are per comparison, those without a decision included: that is what `--alpha` limits. Among the decided comparisons
`true` is more frequent, because one test that rejects is enough for `true` but `false` needs both tests: with 8 runs,
offset 2 and 10 features 4.5% of all and 13% of the decided ones (66% `null`, 400 comparisons). With one run of 20% to 30%
the distances do not run, so `true` is the only possible decision and its share among the decided ones says nothing.

| Equal samples | False alarms |
|---|---|
| no groups; 2, 5, 20 features (2,000, 2,000, 5,000 rows per sample) | 3.8%, 6.8%, 5.0% of 400 |
| 2 features, 20 runs of 100 rows in both samples, or in the target beside 2,000 or 20,000 ungrouped rows; offsets 0, 0.3, 1; unit or spread weights | 1.5% to 5.0% of 1,000 in 18 cases |
| 8 runs of 100 rows in both samples; offsets 0.3, 1 | 2.2%, 3.5% of 400 |
| 8 runs of 100 rows beside 20,000 ungrouped rows; offsets 0.3, 1 | 2.6%, 4.8% of 1,000 |
| 20 runs of unequal size, log-normal of width 0.5; both samples in runs, or beside 20,000 ungrouped rows | 1.4% to 3.0% of 1,000 in 4 cases; no decision in 4% to 6% |
| the same, width 1 and 1.5 | 0% to 0.9%; no decision in 64% to 77% and 91% to 98% |
| the same, one run with 18% of the rows | 1.3% to 1.7%; no decision in 15% to 52% |
| the same, one run with 20%, 25% or 30% | 0.7% to 2.1%; no decision in all others |
| the same, one run with 50% or 80% | no decision in any of 8,000 |
| 3,000 ungrouped rows with log-normal weights of width 1, 2, 3, 4; beside 20 runs (either way round) or 2,000 unit rows | 3.6% to 4.4%, 1.9% to 3.0%, 1.0% to 2.0%, 0.3% to 0.7% of 1,000; no decision in 0%, 15% to 23%, 58% to 65%, 86% to 89% |
| the same, unit weights and one row with 20%, 30%, 60% of the weight | 1.2% to 2.3%, 0%, 0%; no decision in 37% to 47%, 91% to 98%, all |
| a value in 1% or 5% of the rows; 80 or 100 target rows, single or in 8 runs, beside larger samples or 8 such runs | 0.9% to 4.2% of 1,000 in 6 cases |
| features with few distinct values or many zeros (below); 80 cases with and without runs and weights, also weights that depend on the feature | 0.4% to 6.4% of 500 |
| a flag with 5% of the weight whose rows weigh 20 times the others; 20,000 rows beside 800 single rows, both samples weighted alike | 7.4% of 500 |
| the same, weighing 5, 50, 100 times: above the nominal rate from about 50 on, mostly from the classifier test, and without a `remark` | 5.0%, 12.5%, 13.0% of 400 |
| the same beside 20 runs of 40 rows, weighing 5, 20, 50, 100 times | none of 400; no decision in 2%, 7%, 11%, 24% |
| groups in one sample only, a flag shared by whole groups: 0.5% to 30% of 20 to 200 groups, either sample; 28 cases | 0% to 0.8% of 400; no decision in 3% to 84% |
| the same as a rare value, spike or category of another feature, several flags, unequal groups, few single rows, weights, BDT; 22 cases | 0% to 0.5% of 400; no decision in 2.5% to 51% |
| groups in both samples, 10 to 100 beside 1.6 to 62.5 times as many; the same kinds of shared value, offsets, weights that depend on the feature; 61 cases | 0% to 1.2% of 240; no decision in 0.8% to 82% |
| groups in both samples, 1 to 1.4 times as many; one, two and five flags; 7 cases | 1.2% to 5.0% of 240 |

The other rows with groups in one sample were measured before the test for missed groups; it can only lower their rates and
raise the part without a decision.

| Not covered: a flag with large weights in one sample only; weight of its rows | 5 | 20 | 50 | 100 | 200 |
|---|---|---|---|---|---|
| 5% of the weight; 20,000 unit rows beside 20 weighted runs of 40 rows | 0% | 0% | 0% | 0% | 0% |
| the same, no decision | 4% | 16% | 42% | 82% | 100% |
| 5% of the weight; 20,000 unit rows beside 800 single weighted rows | 3% | 20% | 50% | 67% | 81% |
| 2% of the weight; 5,000 weighted rows (simulation) beside 20 unit runs of 100 rows (data) | 0% | 0.2% | 11% | 36% | 61% |

These are false alarms among 400 comparisons each. Every false alarm of the last two rows in which the flag was really missing had the `remark`;
in the row with 800 single weighted rows 30 of 883 had none, all 11 at weight 5 among them. This holds for a flag. When the heavy rows
are a tail of a continuous feature (5% of the weight, rows 100 times heavier, 20 weighted runs of 40 beside 20,000 unit rows), 15 of 60
comparisons were `true` before the test for missed groups, 8 of them by the classifier test alone, and only 6 had a `remark`. In five kinds of real shift between weighted samples it appeared in 0% to
2.5%.

| Real change, 2 features, runs of 100 rows, offsets 0.3 | `true` | `false` | `null` |
|---|---|---|---|
| shift of 1 width, 20 equal runs | 100% | 0% | 0% |
| the same, one run with 18%; 20% to 30% | 98%; 54% to 62% | 0.5%; 0% | 2%; 38% to 46% |
| correlation 0 against 0.8, 20 equal runs | 100% | 0% | 0% |
| the same, one run with 18%; 20% to 30% | 78%; 59% to 60% | 0%; 0% | 22%; 40% to 41% |
| shift of 0.5 width, 20 equal runs | 98% | 2% | 0% |
| the same, one run with 18%; 20% to 30% | 61%; 44% to 47% | 24%; 0% | 15%; 53% to 56% |
| 8 equal runs, shift of 0.5; 1 width | 51%; 99% | 49%; 0.6% | 0%; 0% |
| 8 equal runs, correlation 0 against 0.8; 0.95 | 90%; 88% | 10%; 12% | 0%; 0% |

| Real change, 2 features, groups in one sample only (200 comparisons each) | `true` | `null` |
|---|---|---|
| flag in 1% of the single rows, 4% of the rows in 40 groups of 50, in either sample | 100% | 0% |
| flag in 4% of the single rows, 1% of the rows in 40 groups | 0.5% | 99.5% |
| a flag of 30% that 40 groups have lost; of 10%, 100 groups | 100%; 100% | 0%; 0% |
| a flag of 5% that 40, 100, 200 groups have lost | 0%, 47%, 100% | 100%, 53%, 0% |
| shift of 0.3 width, 40 groups of 50 without offsets, in either sample; with offsets 0.3 | 100%; 90% | 0%; 10% |
| shift of 0.2 width, 40 groups of 50; 0.1 width, 100 groups of 200 | 86%; 99.5% | 14%; 0.5% |
| shift of 0.5 width, offsets 0.3, 20 runs of 100, equal; unequal (log-normal, width 0.5) | 99.5%; 96% | 0.5%; 2% |
| 8 runs of 100, offsets 0.3, shift of 0.5; 1 width | 16%; 99.5% | 62%; 0.5% |
| correlation 0 against 0.3; 0.5, 40 groups of 50 | 82%; 100% | 18%; 0% |
| correlation 0 against 0.1, 100 groups of 200 beside 20,000 rows | 58% | 42% |

| Real change, 2 features, groups in both samples, 40 groups of 50 rows beside more (100 comparisons each) | `true` | `null` |
|---|---|---|
| shift of 0.5 width, offsets 0.3; flag in 1% against 4% in the 40; beside 2,500 groups, 40 as target or as reference | 100% | 0% |
| a flag of 30% that the 40 groups have lost; correlation 0 against 0.5; beside 2,500 groups | 100% | 0% |
| shift of 0.5 width, offsets 0.3; correlation 0 against 0.5; beside 64 groups | 100%; 97% | 0%; 3% |
| shift of 0.3 width, offsets 0.3; beside 56, 64, 80, 120, 2,500 groups | 97%, 58%, 68%, 80%, 91% | 0%, 37%, 30%, 18%, 9% |
| flag in 4% against 1% in the 40; beside 2,500 groups | 0% | 100% |

| Real change, 2 features, runs of 50 rows in both samples (100 to 200 comparisons each) | `true`, one name | `true`, two names |
|---|---|---|
| 40 beside 40, shift of 0.5 width, offsets 0.3; a flag of 30% lost; correlation 0 against 0.8 | 100% each | 99%, 100%, 100% |
| 40 beside 40, shift of 0.3 width without offsets; with offsets 0.3 | 100%; 94% | 80%; 33% |
| 40 beside 40, correlation 0 against 0.5 | 100% | 64% |
| 40 beside 40 or 100 beside 100, flag in 1% against 4%; 40 beside 40, 4% against 1% | 100% each | 0% each |
| 20 beside 20, offsets 0.3, shift of 0.5; 1 width | 99%; 100% | 23%; 100% |
| 100 beside 100, offsets 0.3, shift of 0.3 width | 100% | 99% |

With two names nearly all others have no decision.

Before the test for missed groups all changes in groups of one sample only but the unequal runs (96%) and the 8 runs with a shift of 0.5 width (78%) were `true` each time. The price
is paid for weak changes in few groups, where a few missed groups would explain the difference.

| `true` for a real change of a feature with few distinct values (300 comparisons each) | 20 runs of 100 rows in both | 8 runs of 100 in both | 5,000 rows beside 8 runs of 10 | 2,000 single rows in both | 5,000 beside 100 single rows |
|---|---|---|---|---|---|
| flag in 1% against 4% | 100% | 71% | 1% | 100% | 52% |
| flag in 10% against 16% | 99% | 69% | 6% | 100% | 32% |
| count of mean 0.5 against 0.65 | 99% | 60% | 0.3% | 100% | 28% |
| zeros in 70% against 62%, exponential tail | 99% | 44% | 0% | 100% | 27% |
| code in 2% against 5%, beside a count of mean 3 | 18% | 4% | 0% | 32% | 6% |

A rare code beside other values is hard to see, because a change of 3% must beat the spread of all the other values: use a
separate flag for it (the first row).

So `false` with 8 runs does not exclude a shift of half a width: the median critical distance is 0.22 there and 0.12 with 20
equal runs, while that shift makes a distance of about 0.19. Nor does it exclude a change of correlation: 0 against 0.95 was
missed in 12%. Unequal runs cost power or the decision.
Without groups a correlation of 0.1 in one pair at 20,000 rows per sample was found in 100 of 100 cases with 2 and with 5
features, in 76 with 20 features, and in 75 with 2 features and the BDT.

Without groups the binned chi2 p-value uses chi2 with bins - 1 degrees of freedom, which holds only for unweighted or
uniformly weighted samples; when the event weights differ between bins (reweighted simulation) its distribution is not chi2.
For a test of the binned shapes calibrate it with toys, as hep-statistics `sensitivity_and_gof.py compare-weighted`
does from the two weighted histograms ([inference recipes](../../hep-statistics/references/inference-recipes.md#goodness-of-fit)).

## Detector configuration change (eras)

A hardware or calibration change (an added or removed layer, a new readout, a changed trigger) splits the data into
eras: a domain shift with a known boundary, which the analysis records as eras in its measurement spec. Choose one of:
- **per-era training**: one model per era; simplest to validate, but each era needs enough training data;
- **era conditioning**: one model with the era as an input; it shares statistics but must be checked era by era;
- **common features only**: train on inputs that exist and mean the same in every era; loses what the change added;
- **missing-feature indicators**: the new inputs plus an indicator that they are absent, never a silent fill value.
Whatever the choice: per-era calibration of the output, per-era working points (a fixed cut on the score does not
give a fixed efficiency across eras), and efficiencies measured in data per era (tag-and-probe or control samples),
not taken from simulation. Grouped splits keep each era's periods apart (`make_grouped_splits.py`, a composite key
with the era). The executable BDT path is `train_bdt.py`, described in [multivariate-analysis-bdt-nn.md](multivariate-analysis-bdt-nn.md) ("XGBoost in an analysis").

General two-sample and goodness-of-fit tests (hep-statistics): `domain_shift_report.py` stays the domain-shift tool;
for a test of equal distributions of unbinned, weighted, multivariate events with permutation or centered-bootstrap
p-values (energy, MMD, kNN, Anderson-Darling, KS), and for goodness of fit with fitted parameters, see the
hep-statistics [two-sample tests](../../hep-statistics/references/two-sample.md).
