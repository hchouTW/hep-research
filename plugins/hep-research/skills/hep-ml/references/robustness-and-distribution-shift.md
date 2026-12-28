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

**Grouped data.** Rows of one run or event move together, so many rows are little evidence. With a group column the
p-values of the distances come from a bootstrap of whole groups within each sample, not from the number of rows.
- `--group-column` names the column in both samples; `--reference-group-column` and `--target-group-column` when the
  names differ or only one sample is grouped (simulation without runs). Rows without a group column count as one group
  each. Two different names mean different kinds of group: equal labels are then unrelated.
- Choose the largest unit that varies as a whole (run, period, simulation seed), not the event, when runs differ.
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
  - A rare condition shared by whole runs: a few percent of the runs have it, none of the runs taken does, and the other
    sample has no runs.
  - A value with large weights that a weighted sample does not contain, beside an unweighted sample that does, for example
    weighted simulation beside data in runs. Nothing in the data shows these weights, and the report says `true` each time
    such a flag is missing: the false alarms are as frequent as that, up to 83% in the table below. `remark`, also in the
    `domain_shift` block, then names the values: the distance rests on values that a sample with unequal weights lacks. A
    real loss looks the same. Check whether that sample can hold these values and with which weights, in its rows before the
    selection or in a larger sample, before you call it a shift. The remark looks at the distances only: a shift that comes
    from the classifier test alone never has one, so a report without it does not exclude a missing value of large weight.
- The two samples are resampled independently. When they share runs and the fluctuations of these runs, the test is
  conservative.
- `--seed` drives the split and the resampling. The default number of resamples is max(2000, 40 F / alpha).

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
`critical_auc` and `ks.critical_d` are the smallest AUC and distance that the tests would have called a shift. An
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
| a flag with 5% of the weight whose rows weigh 20 times the others; 20,000 rows beside 800 rows, single or in 20 runs, both samples weighted alike | 7.4%, 5.8% of 500 |
| the same, weighing 5, 50, 100 times: above the nominal rate from about 50 on, mostly from the classifier test, and without a `remark` | 5.0%, 12.5%, 13.0% (single), 2.0%, 10.5%, 11.8% (runs) of 400 |

| Not covered: a flag with large weights in one sample only; weight of its rows | 5 | 20 | 50 | 100 | 200 |
|---|---|---|---|---|---|
| 5% of the weight; 20,000 unit rows beside 20 weighted runs of 40 rows | 4% | 16% | 42% | 67% | 83% |
| 5% of the weight; 20,000 unit rows beside 800 single weighted rows | 3% | 20% | 50% | 67% | 81% |
| 2% of the weight; 5,000 weighted rows (simulation) beside 20 unit runs of 100 rows (data) | 4% | 4% | 12% | 37% | 62% |

These are false alarms among 400 comparisons each. Whenever the flag was missing in the weighted sample the verdict was
`true`, and the `remark` was there each time. This holds for a flag. When the heavy rows are a tail of a continuous feature
(5% of the weight, rows 100 times heavier, 20 weighted runs of 40 beside 20,000 unit rows), 15 of 60 comparisons were `true`, 8
of them by the classifier test alone, and only 6 had a `remark`. In five kinds of real shift between weighted samples it appeared in 0% to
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

| `true` for a real change of a feature with few distinct values (300 comparisons each) | 20 runs of 100 rows in both | 8 runs of 100 in both | 5,000 rows beside 8 runs of 10 | 2,000 single rows in both | 5,000 beside 100 single rows |
|---|---|---|---|---|---|
| flag in 1% against 4% | 100% | 71% | 2% | 100% | 52% |
| flag in 10% against 16% | 99% | 69% | 8% | 100% | 32% |
| count of mean 0.5 against 0.65 | 99% | 60% | 8% | 100% | 28% |
| zeros in 70% against 62%, exponential tail | 99% | 44% | 4% | 100% | 27% |
| code in 2% against 5%, beside a count of mean 3 | 18% | 4% | 1% | 32% | 6% |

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
