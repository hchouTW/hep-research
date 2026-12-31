# Two older faults with negative weights (repair unit FIX-11)

## Background
Faults 2 and 3 of [signoff-p0.md](../../signoff-p0.md), part 2. Both are in releases up to 0.101.0.

## Objective
A regression of `train_bdt.py` is selected and evaluated with the signed weights, as a classifier is, and `hep_metrics.cell_resample` leaves no negative weight behind that it does not count.

## Scope
- In: `bdt_evaluation.py`, `bdt_backends.py` (choice of the hyperparameter point), `bdt_weights.py` (texts), `hep_metrics.py`, their pages, tests and records.
- Out: training weights and early stopping, which follow `--negative-weights`; the overtraining distance and the mass sculpting, which use |w| for a classifier too and say so. `apply_bdt.py` and `score_systematics.py`
  compute no metric of a regression.

## Rules
1. A mean uses w; it is null when the sum of w is not positive beyond rounding. An RMSE is null when its mean square is negative. 0 or the root of the absolute value would be a wrong number.
2. A quantile with negative weights is that of `train_classifier.py`: one function, moved to `hep_metrics.signed_quantiles`. The middle between the first and the last crossing; null when n_eff min(q, 1 - q) < 1.
3. Rows without a negative weight keep the released rule, to the last bit, also where rule 2 would say null.
4. A hyperparameter point whose validation RMSE is undefined is not chosen. When no point has one, a run with one point goes on with a warning, and a run with several is refused.
5. A cell starts with its own event; the order of the other events does not change.

## Acceptance Criteria
| Id | Check | Expected |
| --- | --- | --- |
| R1 | Density known in closed form, 200,000 events, 20% negative | median 1 and half width 0.0994 within 0.01; RMSE 1 within 0.03 |
| R2 | Events added together with a copy of opposite weight | all five numbers unchanged within 1e-12 |
| R3 | Same sample through the report of the network trainer | equal within 1e-12 |
| R4 | No negative weight: against the released function | equal to the last bit |
| C1 | Points with a positive sum each | their sums unchanged within 1e-11, no negative weight |
| C2 | Blocks and tree, with equal events | equal to the last bit |
| C3 | No equal events: against the released function | equal to the last bit |
| V | Broken variants | each caught by a test |
