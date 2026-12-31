# Correct the model-comparison verdict for the finite test sample (lane N3)

## Background
`compare_model_runs.py` takes its interval from the spread over training seeds only. All seeds are scored on one finite test sample, which favours one model by chance. Two models of equal true AUC, 5 seeds and 2,000 test events were called "Supported ... better" or "worse" in 57 of 60 trials (task file, Appendix C). Severity S2: wrong verdict. First release with the script: 0.3.0.

## Objective
The tool says that a variant is better or worse only when the interval covers both the test sample and the seeds; from seed scores alone it states a seed difference on this test sample, and nothing more.

## Scope

### In Scope
- Files owned and changed: `skills/hep-ml/scripts/compare_model_runs.py`, `skills/hep-ml/references/ablation-and-design-review.md`, `tests/skills/hep_ml/test_compare_model_runs_test_sample.py`; regenerated inventories if a gate asks for them.
- Interface provided: I6 of `interfaces.md`, version 1. Interfaces used: none.
- Ready texts for the ledger entry, the advisory, CHANGELOG and VALIDATION, in this record folder.

### Out of Scope
- The ledger, advisory, CHANGELOG and VALIDATION files themselves (written once in T2).
- Metrics other than AUC and RMSE; multiple-comparison corrections; the numbers of the seed-score path.

## Repository Context
- The present script needs the standard library only; `tests/skills/hep_ml/test_hep_ml_skill.py`, `test_audit_small_corrections.py`, `test_small_corrections_oracles.py`, `test_audit_cli_contract.py`, `test_compare_model_runs_direction.py`, `tests/core/test_stats_resample.py` and `tests/skills/test_cli_robustness.py` use it.
- Exit codes and run statuses: `core/status.py`. Evidence rules: `docs/maintenance.md`.

## Technical Approach
1. Seed scores alone: same numbers; the verdict of an interval that excludes zero starts with `seed-difference-only` and says "on this test sample".
2. Per-event scores (I6). D = mean over seeds of metric(variant) - mean over seeds of metric(baseline), sign by metric.
   - Test-sample variance: paired bootstrap over test groups, seeds fixed, one multiplicity per group for both models and all seeds, times G/(G-1).
   - Seed variance: variance of the paired seed differences over S; for different seed names the sum of the two arms' variances of the mean.
   - Interval: Student-t with Welch-Satterthwaite degrees of freedom. The test part has n_eff - 1, with n_eff the Kish effective number of groups, for AUC the smaller one of the two classes. A rare class therefore does not get normal quantiles; for balanced ungrouped data it differs from G - 1 only where both are large.
   - Chance variation of single scores between seeds enters both parts; this makes the interval wider, never narrower.
3. No verdict (`status: incomplete`, `verdict: inconclusive`, exit 3) if n_eff < 2, if more than 1% of the resamples leave the metric undefined, or if the estimated variance is zero while the difference is not.
4. Missing NumPy: `missing-dependency`, exit 3. Input that contradicts I6: `rejected`, exit 2.

## Deliverables
- Script, reference page and test module in one commit with the prefix `sci-fix:`.
- Study scripts and results; the record texts for T2; gate evidence.

## Acceptance Criteria
All tolerances are fixed here, before the first run.

| Id | Check | Expected value and tolerance | Kind, basis, expected_from |
| --- | --- | --- | --- |
| E1 | All C(6,3)^2 = 400 test samples of a finite population on which two models have equal AUC: rate of "Supported" from seed scores | at most 5% | exhaustive, exhaustive, exhaustive; must fail on the parent |
| E2 | Samples for which SciPy's paired bootstrap over events of the AUC difference (AUC from scipy.stats.mannwhitneyu) contains zero, while the seed interval excludes it: the text claims no better model | no "Supported" in any | independent-implementation, third-party, third-party-definition; must fail on the parent |
| E3 | Text for seed scores starts with `seed-difference-only`, says "on this test sample"; "Not supported" stays; numeric fields equal scipy's t interval | exact text; 1e-8 of the width | behavioral |
| U1 | Weighted AUC with ties against scipy.stats.mannwhitneyu (unit and integer weights as copies) and against an exhaustive pair sum (signed weights) | 1e-12 | third-party; exhaustive |
| U2 | Test-sample variance against the exact bootstrap variance: all 5^5 resamples of 5 groups enumerated, AUC and RMSE | 5 standard errors of the bootstrap variance | exhaustive |
| U3 | Interval and dof against Welch-Satterthwaite with scipy.stats.t | 1e-8 of the width; dof 1e-9 relative | third-party |
| U4 | Row order, id renaming in the same order, monotone score map (AUC), common weight factor: same result. Swapped arms: sign flips | 1e-12 | invariant |
| U5 | Integer weights equal copies grouped with their original | 1e-9 relative | invariant |
| U6 | Every refusal of I6: exit 2, no traceback; NumPy missing: exit 3; no verdict: exit 3 | exact | behavioral |
| S1 | Size: equal models, 5% nominal, 400 toys, 2,000 events; 3, 5, 10 seeds; ratio of the standard errors test sample / seeds 3, 1, 0.3 | false "Supported" at most 9% (5 and 10 seeds), at most 12% (3 seeds) | general-result |
| S2 | Size with 40 groups of 50 events and group offsets, 5 seeds, ratio 3; and the same with 10% of the events of weight -1 | at most 9% | general-result |
| S3 | Negative control of S2: the same toys without the group column | above 9% | control |
| S4 | Power: true AUC difference 0.03, 20,000 events, 5 seeds, seed spread of the AUC 0.003 | found, with the right sign, in at least 95 of 100 toys | analytic truth |
| S5 | Appendix C toy through the command line, per-event scores | at most 9 of 60 (upper 0.1% point of a 5% rate) | general-result |
| S6 | Reported only: 20 positives in 2,000 events, 5 seeds; time and memory of the largest input | - | - |

- Seeds: toy number i of configuration c uses `SeedSequence([20261228, c, i])`; S5 uses 0 as Appendix C does. The result does not depend on the number of array tasks. Studies use 1,000 resamples; the default of the tool is 2,000.
- Mutants that must be killed: revert of the verdict text; seed part dropped; test part dropped; groups ignored; normal quantile instead of Student-t; bootstrap not paired; sign of `rmse`.
- Gates G1 to G9 and ACC. G4 may show only the missing CHANGELOG and ledger lines, which T2 writes.
- After review 1, reported only and without a gate: size with 2 and 3 paired seeds and 2 against 10 unpaired seeds, ratios 3, 1, 0.5, 0.3, 0.15, 2,000 toys each, base seed 20261229 (`studies/few_seeds.py`). No tolerance above was changed.
- Core-hours: 20 for the lane, gate jobs included. Studies: about 2.
- Fix rounds: at most three; after that stop and report.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_compare_model_runs_test_sample` on the parent and on the fix; mutants on a copy.
- The study as a job array through the driver, pilot with 1/20 of the toys first.
- Lane-level G2 with `tests/core/test_stats_resample.py`; G1 and G3 as jobs.

## Open Questions
- None that blocks. The scatter of one bootstrap variance at 100 resamples (the smallest number accepted) is 14%, which moves a 5% size to about 5.3%.

## References
- Task file, WP-N fix N3, Sections 3.5, 3.6, 4.2, Appendix C; `interfaces.md` I6; `docs/maintenance.md`.
