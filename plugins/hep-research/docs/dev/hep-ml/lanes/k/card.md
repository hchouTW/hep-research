# Null and injection tests for weakly supervised searches (lane K, WP-K, with the rows of JN-5)

## Background
The weak-supervision page asks for injection tests and "no false bump", and no tool does them. Unit FIX-3 had taken the stub and the places of this lane out.

## Objective
`weak_supervision_tests.py` repeats a selection on samples without signal and says whether it makes a bump, whether the test itself is able to say so, and which injected signal the search finds.

## Scope

### In Scope
- `skills/hep-ml/scripts/weak_supervision_tests.py`; section "Null and injection tests" in `skills/hep-ml/references/ml-analysis-training-and-data.md`; row "Anomaly detection and weak supervision" of `skills/hep-ml/references/ml-analysis.md`; new test module `tests/skills/hep_ml/test_weak_supervision_tests.py`; this folder.
- Registration of lane K only: list `bdt-backend` in `.github/workflows/tests.yml`, `tests/skills/test_cli_robustness.py`, inventories; by order of the coordinator the count of scripts in `skills/hep-ml/README.md` and one line in `CHANGELOG.md`.

### Out of Scope
- Global significance and the choice of the background function (hep-statistics); data of a signal region; event weights; methods that build a background template (CATHODE and others) except through a user command.
- Other words for README, CHANGELOG, capability matrix, VALIDATION and `interfaces.md`: `texts-for-other-files.md`.

## Repository Context
- Used unchanged: `core/stats/background_families.py` (`Model`, `fit`), `core/stats/distribution_tests.py` (`gof_statistic`, `kolmogorov_p`), `skills/hep-ml/scripts/train_bdt.py`, `skills/hep-ml/scripts/search_hyperparameters.py` (start and end of a user command without a shell), `skills/hep-ml/assets/table_reader.py`, `core/status.py`.
- Provided: `anomaly_validation` with `background_only` and `signal_injection`. No contract change.

## Technical Approach
1. **Fit.** Sideband bins and the signal region as one bin with a free yield. The yield saturates this bin, so this is the sideband fit, and the likelihood ratio with and without the yield contains the error of the interpolation. z = sign(yield) sqrt(2 (nll without - nll with)). For a flat background this is the formula of Li and Ma.
2. **Series** on every background sample: random scores ("control"), features permuted among events ("reference"), the chain ("null"). Cut: the same fraction in each fold, ties at random.
3. **Verdict** in the order of the task file. Choices made here:
   - Limit of the control: min(0.2, the mean that the test of the chain would reject). Tighter than the task file: with 500 runs a mean of 0.15 from the fit alone would otherwise be called sculpting.
   - Calibrated z and mean test use Student's t with (reference runs - 1) degrees of freedom, because the width is estimated from as many runs as are judged. For 500 runs this is the normal distribution.
   - KS and mean test have half of the error rate (0.01) each. Power: non-central t of the mean test alone, a lower limit, for a declared shift of the mean calibrated z (0.5 [Proposal]).
   - Fewer than 10 independent runs, or more than 2% of the runs of a series without a result: `inconclusive` [Proposal].
4. **Samples.** Disjoint subsets of whole events or a generator. Equal rows of different events are refused. Runs of a generator that share events count as R / (1 + (R - 1) r) runs, r the shared part of a pair.
5. **Injection** after passed null runs (also after `too-little-power`): Poisson number of signal events with mean fraction x background events in the signal region. **Correlation stress:** x + a sd(x) (m - mean) / sd(m).
6. **Pilots with seeds 9001 to 9108 (not counted).** 1.2 to 2.5 s per chain with 4 processes on a node. Depth 1 with one cut: mean z of the reference -0.43 +- 0.08 (10,000 events) and -0.32 +- 0.07 (5,000). Turn-on: +1.8. Dependence 0.2: not seen in 100 runs; 0.5: mean +1.0. Fractions 0.005 and 0 cannot be told apart with 60 runs, so the grid starts at 0.01.

## Deliverables
- Script, page section, tests, `studies/` with results, `state.yaml`, `texts-for-other-files.md`.

## Acceptance Criteria
Fixed before the first counted run. Toys: `studies/toy_samples.py`, falling mass on 100 to 200, signal region 140 to 160, 10,000 events per run, 5% kept, five features, exponential fit; trees with learning rate 0.1, 50 rounds, 5 folds, depth 3 unless said otherwise. Generator as a command.

| Id | Row | Seed, runs | Condition |
| --- | --- | --- | --- |
| V1 | Valid method, built-in chain | 30101, 500 | KS p of the 500 calibrated null p-values at least 0.01, width from the 500 reference runs; verdict `passed`; uncalibrated spread reported |
| V2 | Same chain as a user command, depth 1, one cut on all scores | 30102, 500 | `inconclusive`, reason `fold-offset`; not `failed` |
| V3 | Control of V2: the same command with the fold | 30103, 500 | KS p at least 0.01, `passed` |
| V4 | Error rate of the verdict with the real trainer | 31000 to 31039, 100 each | at most 3 of 40 `failed` (3 or fewer has probability 0.999 at 1%) |
| V5 | Error rate with real fits and random scores in all series | 32000, 400 tests of 100 runs | at most 11 `failed` (probability 0.999 at 1%) |
| F | Fit control: spectrum with a turn-on, exponential | 30104, 200 | `inconclusive`, reason `background-model` |
| D | Duplicates | test module | bootstrap input: exit 2, nothing written; user folds that split copies: exit 2 |
| S | Sculpting: x0 = N(0, 1) + 0.5 (m - mean) / sd | 30105, 100 | `failed`, reason `sculpting`; 99% lower limit of the share of p-values below 0.05 above 0.05 |
| N | Sensitivity: fractions 0.01, 0.02, 0.04, 0.08 | 30106, 200 | medians after the cut rise strictly from 0 to 0.08; `smallest_useful_fraction` is one of them; above it the median after the cut is larger than before |
| K | No k-folding: one model on all events, with fold labels | 30107, 100 | `failed`, reason `no-k-folding` |
| T | Correlation stress, amounts 0.2, 0.5, 1 | 30108, 100 | found at 0.5 and 1; mean shift rises from 0.2 to 1 |
| B | Broken variants of `studies/broken_variants.py` | - | each is caught by the test module, the unchanged script passes |
| G | Largest input | - | time and peak memory are stated; no condition |

**Fix round 1, conditions fixed on 2026-12-29 before its runs.** Row V2 was met with one seed and did not hold in the review: one of five other seeds gave `failed`, reason `sculpting`. Now a hole of a chain with
one cut on all folds is never `failed`, and such a chain passes only when the reference excludes an offset down to -0.2 by 3 standard errors. A pilot (seed 9201, 40 runs) is not counted.

| Id | Row | Seed, runs | Condition |
| --- | --- | --- | --- |
| V2b | V2 again | 30201 to 30206, 200 each | 0 of 6 `failed`, 0 of 6 `passed` |
| V2c | V2 with many tests: the 1,200 runs of V2b drawn again, with replacement | 30210, 1,000 tests each of 100, 200 and 500 runs | for each size at most 1% `failed` and at most 1% `passed` |
| S2 | Sculpting stays visible with one cut: V2 with the feature of row S | 30207, 200 | `failed`, reason `sculpting`; the share of `failed` in 1,000 redrawn tests of 50 runs is stated, no condition |
| R | Counted runs of the first round | - | the new judgement of their stored z gives the same verdict and reason for all 48 |

- Core-hours of this round: at most 12.

**Fix round 2, conditions fixed on 2026-12-30 before its runs.** The second review found that sculpting with random sign (a bump in one run, a hole in the next) passed. The task text asks for a KS test and a test of the mean only.
New: a third test, whether z spreads more in the null runs than in the reference. The two z of a run can change places when the features do not depend on the mass, so the p-value comes from signs drawn anew, without normal z.
Each of the three tests has a third of the error rate of 1%. It ends as `failed`, reason `random-sign-sculpting`, and not as `inconclusive`: at this error rate a wider spread shows that the features depend on the mass. A pass
also needs a power of 0.8 for a spread ratio of 1.6 (`spread_ratio`, [Proposal]; about 90 runs, so that 100 runs are enough).

| Id | Row | Seed, runs | Condition |
| --- | --- | --- | --- |
| Q1 | Sculpting with random sign, sample of the review, linear classifier with folds | 30301 to 30305, 200 each | 0 of 5 `passed`, at least 4 of 5 `failed` |
| Q2 | Q1 with many tests: its 1,000 runs drawn again, with replacement | 30310, 1,000 tests of 100 runs | at most 35% `passed` |
| Q3 | Same classifier, features independent of the mass | 30306, 200 | `passed` |
| E1 | V5 again with the three tests | 33000, 400 tests of 100 runs | at most 11 `failed` |
| E2 | Error rate with the real trainer: the 4,500 runs of V1 and V4 drawn again, with replacement | 33010, 2,000 tests each of 100, 200 and 500 runs | at most 34 `failed` for each size (1% and 3 standard deviations) |
| R2 | Stored runs of both rounds, judged again | - | same verdict for V1, V3, V2b, F, S, S2, N, K and T; V4 at most 3 of 40 `failed` |

**Added on 2026-12-30 after the third review, before its run.** Row E2 stays recorded as not met at 500 runs (42 of 2,000, limit 34): condition wrong, ruling of the reviewer in round 3. Of 150 pools of 4,500 perfectly good normal
pairs, 22% give more than 34 and 15% give 42 or more. Row E3 replaces it with independent runs.

| Id | Row | Seed, runs | Condition |
| --- | --- | --- | --- |
| E3 | Error rate at 500 runs: linear classifier trained out of fold, features independent of the mass, `studies/independent_study.py` | 34000, 250 tests of 500 runs | at most 8 `failed` (probability 0.999 at 1%); z equal to the fit of the tool within 1e-6 where compared |

- Core-hours of this round: at most 12.
- Gates G1 to G9 for the final head. At most three fix rounds, then stop and report.
- Core-hours: 22 in all, gates and pilots included; limit 33. 4 or 8 cores per task.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_weak_supervision_tests`; `studies/acceptance_study.py`, `studies/decision_study.py`, `studies/check_rows.py`, `studies/broken_variants.py`.

## Open Questions
- None that blocks.

## References
- Task file: WP-K, JN-5, Sections 3.5 to 3.9 and 4; `docs/dev/hep-ml/lanes/fix-3/follow-ups.md`.
