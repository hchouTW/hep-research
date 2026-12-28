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
- Uncertainties for events that are correlated in groups: the output says that events are taken as independent.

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

- Every defect of the broken-variants study must be caught by at least one test.
- Largest input: 1,000,000 rows with four classes; time and peak memory are reported, no limit.
- Core-hours: 8, gate jobs included. At most three fix rounds.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_calibration_multiclass`; the present tests unmodified.
- The studies in `studies/` as one job array. Gates G1 to G9 and ACC.

## Open Questions
- None that blocks. Step 10 is recorded for the orchestrator.

## References
- Task file, WP-Q items 3 and 4, WP-D item 8; `interfaces.md` I3, I7, I8; `skills/hep-computing/assets/task-template.md`.
