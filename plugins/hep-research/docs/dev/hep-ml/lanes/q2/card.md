# Calibrate more than two classes and judge rare signals on log-odds (lane Q2)

## Background
`calibration.py` fits and judges two classes only, although `train_classifier.py` trains more. It judges a map by the calibration error, an absolute difference of probabilities, which vanishes with the prior: odds wrong by a factor of 3 give 0.16 at prior 0.5 and 2e-5 at prior 1e-5, and the outcome can then be `no-op-within-floor`. Lane D2 already applies class calibrations written by hand after I8.

## Objective
One command fits temperature or vector scaling for any number of classes and writes a file that fits I8, with reliability per class and working points on declared ratios p_i / (p_i + p_j). For every two-class or per-class probability it reports the bias of the log-odds per bin with its uncertainty, says when the sample is too small, and bases the outcome on it for rare signals and density ratios. Present calls give the same numbers.

## Scope

### In Scope
- WP-Q items 3 and 4.
- Files owned: `skills/hep-ml/assets/calibration.py`, `tests/skills/hep_ml/test_calibration_multiclass.py`, this folder. Shared lines on record with `allow`: the CHANGELOG entry, the capability-matrix row, regenerated inventories.
- Interface provided: I8. Interface used: the score tables of `train_classifier.py` (`id,label,weight,score_<class>`).

### Out of Scope
- Applying the map (`inference.py`, lane D2); the run through both with a trained network is JN-3.
- Matrix scaling, isotonic maps for more classes, calibration of p_i / p_j pair by pair.

## Repository Context
- `skills/hep-ml/assets/calibration.py`; users: `examples/ml-classifier-to-inference/run.py`, `skills/hep-ml/scripts/write_ml_artifact.py`, `skills/hep-ml/assets/inference.py`.
- `tests/skills/hep_ml/interface_checks.py` has the independent formula and the field check of I8.
- `contracts/validate.py` asks for `calibration.scope` with more than two classes and for a numeric `validation.after`.

## Technical Approach
1. Read columns once; more than two classes when the file has `score_<class>` columns and no `score`. Class order is the column order; `--classes` selects or reorders; with `--run-summary` it must equal its `labels`. An integer label is the class index, any other text a class name.
2. Temperature: one-dimensional bounded fit as for two classes. Vector: damped Newton on C scales and C-1 offsets, first offset 0; a fit that does not converge gives `not-converged`, exit 1 and no calibration block.
3. A prior change for classes (`--class-prior-change CLASS=RATIO`) is added to the log-probabilities before the fit and folded into the map, which is then written as `vector`, because I8 has no other place for it.
4. Classwise reliability: each class against the rest, `ece` is the mean over classes.
5. Working points: the cut is chosen on the fit sample and the efficiencies are measured on the evaluation sample.
6. Log-odds per bin: bias = ln(sum w p / sum w (1-p)) - ln(sum_1 w / sum_0 w), positive when the odds are too high. Variance: sum over events of the squared influence, w^2 [p/P1 - (1-p)/P0 - y/W1 + (1-y)/W0]^2. It holds for signed weights and for a prior set by weights. Bin edges come from the fit sample, so they do not depend on the labels that are judged.
7. One offset over all events: the shift d that solves sum w (y - sigmoid(logit p - d)) = 0, with its sandwich variance.
8. Verdict per table: `biased` when twice the smaller of the two p-values (offset; chi-square of the bins) is below 0.01 **[Proposal]**; otherwise `compatible`, but only when a constant shift by a factor of 1.25 in the odds **[Proposal]** would have been found with 90% probability; otherwise `inconclusive`. A bin needs 10 effective entries per class, planned with 25 **[Proposal]**.
9. Outcome: the present rule on the present numbers, or the same rule on the mean absolute log-odds bias when the weighted prior is below 1% **[Proposal]** or the output is declared a density ratio. Then `validation.metric` names that quantity. Without enough events the outcome is `inconclusive`.
10. Exit code 0 means that the map was fitted and evaluated, as before, also for the outcomes `worse` and `inconclusive`: present calls with small samples must keep working (D3). The outcome, the verdict and a warning say it. This is a decision against the letter of G8, for the orchestrator to confirm.

**Revision 2 (review round 1; fixed before the first run of the changed code)**

Steps 6 to 10 are replaced where they differ. The fits, the maps and every number of the parent stay.

11. **When the normal approximation holds.** A statistic is a sum of independent terms u: w(1-p) for signal and w p for background for the offset, the influence of step 6 for a bin, and w times the change of the loss for the paired test. Its effective number is N = (sum u^2)^3 / (sum |u|^3)^2, which is n for n equal terms and 1/N is the squared skewness of the sum. The one-sided tail of a studentized sum at z changes by the factor 1 + (2 z^2 + 1) phi(z) / (6 (1 - Phi(z)) sqrt(N)) to first order. At z = 2.94 (level 0.01, three tests, two sides) this is 1 + 9.9 / sqrt(N), while the other tail goes to zero. Demanding at most 1.5 times the nominal two-sided rate gives sqrt(N) >= 5, so **N >= 25**. The terms p(1-p) w of the slope of the offset equation need the same.
12. **Terms that the sample does not contain.** A class can be missing exactly where its terms are large: a few background events of large weight at high p. For calibrated log-odds z the densities obey W0 f0(z) = W1 f1(z) exp(-z), so the other class says how large the missing sums are: sum over signal of w exp(-z) g(z)^k times (sum w^k / sum w) of the background. In the range where a class is the more thinly sampled one, the larger of the observed and this expected sum enters N.
13. **Bins** come from the fit sample and are planned with N >= 120 in the evaluation sample, for each class and for the statistic: this finds a factor of 2 in one of 15 bins with 90% probability. A range that cannot be planned so stays a bin that is not judged. Edges lie halfway between distinct scores; scores that agree within 1e-9 are not separated.
14. **Tests per table:** the offset, the largest bin pull and the chi-square of the bins, p = 3 times the smallest p-value, limit 0.01 divided by the number of classes or pairs. `biased`: p below the limit. `compatible`: not biased, at least two bins, all judged, and with 90% probability a common factor of 1.25 and a factor of 2 in every bin would have been found **[Proposal]**. Otherwise `inconclusive`. The output gives the largest average bias of a bin that could have been missed and its range of log-odds, the range judged, and for `inconclusive` the entries found and needed and what helps.
15. **Outcome on the log-odds:** a paired test on the same evaluation events, before and after: the sum of w (loss before - loss after), with the log-loss of the class (or pair) against the rest, divided by its own spread. Better or worse at 0.005 per class or pair (two-sided, half of the limit). Besides, a class is worse when its offset moves away from zero significantly (paired, the other half) and is itself significant after the map. Outcome: `worse` if any class or pair is worse, with its name; else `improved` if any is better; else `biased`, `no-op-within-floor` (all compatible) or `inconclusive` by the verdicts after the map. With more than two classes a worse class also overrules the ECE. `validation` then holds the log-loss and the uncertainty of its change.
16. **Expected power of `improved`:** a common error d of the odds has the expected pull d / (2 s), with s the uncertainty of the offset, half of the pull of the offset itself. With 1,000 signal events (s about 0.035 to 0.045) a factor of 1.25 is called improved in roughly half of the cases, a factor of 1.5 nearly always.
17. **Density ratio with more classes:** ln(p_i / p_j) is tested for every pair on the events of classes i and j; the limit is divided by the number of pairs, and the outcome rests on the pairs.
18. **Groups:** `--group-col` names the unit that carries correlation; terms are summed per group first, and a group in both samples is refused. Repeated ids without it are taken as groups, with a warning.
19. **Verdict and exit code** (decision of the orchestrator, replaces step 10): the field `verdict` is `inconclusive` when the test that the outcome rests on is, or, in a call with a new option or more than two classes, when any class or pair is after the map; these are listed. Such a new call gives `status: incomplete` and exit 3, with the whole output. A two-class call without a new option keeps exit 0 and gets a warning on stderr. No diagnostic may end a call that worked before.

## Deliverables
- The module, its test module, study scripts, a CHANGELOG entry and gate evidence.

## Acceptance Criteria
All tolerances are fixed here, before the first run.

| Id | Check | Expected value and tolerance | Expected value comes from |
| --- | --- | --- | --- |
| M1 | Temperature 3 (and 0.5) for four classes, 200,000 events | within 0.06 | construction of the toy |
| M2 | Vector scaling: labels drawn from the formula of I8 with known scale and offset, 200,000 events | scales within 0.06, offsets within 0.1 | construction |
| M3 | Vector fit with weights, 15% of them negative, against a general minimizer on a loss written separately | parameters within 1e-3, loss within 1e-8 | SciPy |
| M4 | Class functions on two columns (1-p, p) | temperature equal to the two-class fit within 1e-4 | present code |
| M5 | Integer weights and duplicated events; a pair of events with weights +w and -w | parameters within 1e-5 | invariance |
| M6 | Written file | `class_calibration_problems` empty; probabilities equal to `apply_class_calibration` within 1e-9 | shared checks |
| M7 | Reliability of one class | table by hand, 1e-12 | hand calculation |
| M8 | Working points, signed weights and ties included | cut equal to exhaustive search on the fit sample; efficiencies equal to a recount on the evaluation sample, 1e-9 | enumeration |
| M9 | Prior change with a known temperature | map equal to softmax((ln p + ln r) / T) within 1e-9 | formula |
| R1 | Odds wrong by 3 at priors 0.5, 1e-3 and 1e-5 set by weights, 10,000 raw events per class | `biased` before; offset ln 3 within 4 standard errors, standard error below 0.03; after Platt scaling within 4 standard errors of 0 and `improved` | construction |
| R2 | The same without the error | `compatible`, outcome neither `improved` nor `worse` | construction |
| R3 | Toy study, 2,000 toys per case: priors 0.5, 1e-3, 1e-5; unit, spread and 15% negative weights; 100, 1,000 and 10,000 raw signal events | from 1,000 events: pull mean within 0.15, width 0.9 to 1.1, `biased` for calibrated input at most 2%; for 100 events: 0.25, 0.8 to 1.2, 3%. A shift of the reported detectable size is found in at least 85%. `improved` or `worse` for calibrated input at most 5% | definition |
| R4 | Five signal events | `inconclusive` in verdict and outcome, a warning that names the number | definition |
| R5 | Bias and variance of one bin | hand calculation, 1e-12; chi-square tail against SciPy, 1e-10 | SciPy, hand |
| C1 | Calls of the parent: three methods, both binnings, weights, JSON, prior change | every field of the parent output unchanged, bit for bit; new fields beside them. Only for a prior below 1% may `outcome` and `validation` differ | parent commit |
| C2 | Damaged input: wrong types, missing cells, unknown labels, non-finite or huge numbers, broken JSON | exit 2, one JSON object with `status` and `status_label`, no traceback | script contract |
| C3 | Every abbreviated option that worked | still works | parent command line |
| C4 | Single-precision probabilities | accepted; parameters within 1e-4 of double precision | invariance |
| C5 | The tests of lane D2 with this module in its tree, and a file written here read by its `inference.py` | pass; scores equal within 1e-9 | lane D2 |

Rows of revision 2. T = 1,000 toys per case; a rate limit r is met when the count is at most the 99.9% quantile of a binomial distribution with r. The seeds of the recorded run are used only after the rules are frozen in a commit.

| Id | Check | Limit |
| --- | --- | --- |
| S1 | Calibrated input: separation 1.2, 2, 3, 4, 5, 6, 8; priors 0.5, 1e-2, 1e-3, 1e-5; 100, 1,000, 10,000 signal and 10,000 background events; weights of one sign and 15% negative (168 cases). Verdict `biased` before the map | 2% in each case, 1.2% on average |
| S2 | The same, outcome after a Platt map from a fit sample of the same size, all five outcomes counted | `improved` 1%, `worse` 5%, `biased` 10% (the noise of the fit sample is a true error of the map) in each case |
| S2b | S2, only toys whose map has no relevant true error. The error comes from the densities of the generator, no event enters: for the offset and each bin, the exact average of the log-odds after the map minus the exact log-odds, in units of the size that `compatible` promises to find: (limit + 1.28) times the exact uncertainty at this sample size, at most ln 1.25 (offset) and ln 2 (bin). Not relevant: offset, and root of the sum of squares over the bins, at most 0.2; this moves a pull by about 0.85, which raises the rate of a two-sided test at 0.0033 to 2% | outcome `biased`: 2% in each case |
| S2c | S2, only toys whose map has an offset or bin error of at least 0.4 in the same unit (twice the limit) | `improved` or `no-op-within-floor` (all compatible) in at most the mean over the toys of Phi(c - (c + 1.28) e), the chance to miss the error e at the limit c, plus 0.5% for `improved`; `inconclusive` counted apart |
| S3 | A common shift of the stated detectable size, and a factor in one bin (by the signal weights there) of its stated size, wherever at least half of the toys are judged | found in at least 85% |
| S4 | Errors of the shape: odds wrong by 2 for the 10% most signal-like signal events (prior 1e-3, separation 1.2, 600, 1,000, 3,000 signal events); slope 0.67 (prior 0.5, separation 5) | `compatible` while the true average bias of a bin exceeds the size stated as detectable: at most 10% |
| S5 | Odds wrong by 1.25, 1.5 and 3 (prior 1e-3, separation 1.2; 100, 1,000, 10,000 signal events), Platt | `improved`: at least 40% for 1.25 and 95% for 1.5 with 1,000 events; all numbers reported |
| S6 | The files of the review: rare class made worse, pair ratios wrong, repeated ids, tied scores, separated samples | `worse` with the class named; not `compatible` and the pair named; no false `biased` in 200 toys beyond 2%; one bin; same exit code as the parent |
| S7 | Comparison with the parent, extended by saturated and strongly separated samples | as C1, exit code included |
| S8 | Several classes: calibrated input with 3 classes, fractions 0.6, 0.395, 0.005, and as density ratio, 500 toys | any class or pair `biased`: 2% |

S2b and S2c need 100 toys in a case; fewer are reported as "too few toys", not as passed. S2 stays with its limit. In development (200 toys per case, no evidence) its limit for `biased` was exceeded in 13 cases with separation 2 to 4 and prior 1e-2 or below, 21% to 92%: few heavy background events determine the Platt fit, and the map is really wrong. The condition is disputed, S2 is reported as not met, and the re-review decides whether condition or code is wrong (orchestrator).

Changed during development, before the recorded seeds; no limit was touched:
- Step 13: the terms of the bias are planned with N >= 50, twice what step 11 needs; 120 is kept for each class. A bin must also be expected to find a factor of 2. A last range that is too small joins as many neighbours as it needs while two bins remain.
- Step 14: the size a bin can find is computed for a class that is less frequent by a factor f, with its variance, for each class in turn, because the uncertainty at f = 1 promised too much. Without such a size nothing is promised.
- Step 15: N of the paired test is the smaller of the values with the log-odds before and after the map.
- Step 15: where the paired test has too few entries, `biased` before and `compatible` after counts as better.
- Step 14, after the first run on fresh seeds (seed 20261229, run on commit 791b6dc9d; its result stays on record): the size stated for the offset gets a margin of 2.5 / sqrt(N) uncertainties. With N near 25 the judged samples are those that lack heavy events, which moved the pull by -0.46 in one case, and only 78% of the stated shifts were found (S3: 85%). That run also ended early in four shares with an OverflowError in N, now fixed. The changed rule needs another set of fresh seeds.
- Row S3, common shift: the size that the same sample states, not the one of the first toy.
- Row S3 with a factor in one bin: the signal weights there are lowered until the average bias equals the stated size.

**Revision 3 (review round 2; no decision rule, limit or margin changed)**

- Margin of step 14: the number 2.5 is empirical, not derived. It was set after the run with seed 20261229 on the two cases that failed there. The explanation above (the pull shift of -0.46) fits case 37 (78% found) only; case 79 (66% found, mean pull -0.07) is not explained by it. With the margin all cases of the next run on other seeds found at least 89%; it can only make `compatible` rarer.
- Step 20, **the fit sample.** N of step 11 is taken on the fit sample too, before and after the map, the smaller value: for the offset (as in step 11) and for the slope (the terms w (y - q) z and w q (1 - q) z^2). Below 25 the run warns: Platt and vector by the smaller of the two, isotonic by the offset, "does not determine the map"; a temperature by the slope, over the classes that share it by the largest count, "may not determine the temperature". The verdict, the outcome and the exit code do not depend on it. Declared new fields: `fit_sample_terms`, `map_warnings`.
- Step 21: a map after which the log-odds are biased, while they were not found to be biased before it and the paired test does not call the map better, gives the warning to keep the uncorrected scores.
- Review round 3, texts only: with a known prior change given, "the scores before the map" in steps 20 and 21 are the scores with that change applied, without the fitted map, and the message tells how to get them. It adds when the evaluation sample does not decide on these scores either. Page and help say that no warning does not mean a right map far from the overlap of the classes, also in the balanced case, and the study F3 also gives the error of an offset alone.

| Id | Check | Limit |
| --- | --- | --- |
| F1 | Warning of step 20 for Platt at separation 5, priors 1e-3 and 1e-5; for a temperature at separation 6, prior 1e-2 | given |
| F2 | The same for calibrated input at separation 1.2 (priors 0.5, 1e-3), 2 (0.5, 1e-2) and 3 (0.5), 10,000 events per class | not given |
| F3 | `fit_sample_terms.py`: share of maps warned and odds error at the mean of the signal, 26 cases | reported; for a temperature the count does not separate good from bad maps, which the message, help and page say |
| F4 | `same_decisions.py`: every case of the coverage toys against commit c3f1b82e7, new fields and warnings removed | identical |

- Every defect of the broken-variants study must be caught by at least one test.
- Largest input: 1,000,000 rows with four classes; time and peak memory are reported, no limit.
- Core-hours: 25 (raised from 8 by the orchestrator for the fix round), gate jobs included. At most three fix rounds.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_calibration_multiclass`; the present tests unmodified.
- The studies in `studies/` as one job array. Gates G1 to G9 and ACC.

## Open Questions
- None that blocks. Step 10 is recorded for the orchestrator.

## References
- Task file, WP-Q items 3 and 4, WP-D item 8; `interfaces.md` I3, I7, I8; `skills/hep-computing/assets/task-template.md`.
