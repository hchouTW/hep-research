# Unit FIX-8: training and application of a network agree in precision, ids and particle inputs

## Background
A review of the finished network chain (findings t8-2-M1, m1, m2, m3) found places where training and application differ without a message.

## Objective
A cut or calibration made from the files of `train_classifier.py` holds for the scores of `inference.py`, or the user is told that it does not.

## Scope

### In Scope
- M1: precision of the scores. m1: pages that lead to the options of the trainer. m2: leakage check of `--external-scores`. m3: lists, padded arrays and masks of set models.
- Added later: weights that nobody declared and the critical AUC (T8-3-m2 to m4), the way of a validation block into the `ml-artifact` and the routing part of `ml-analysis.md` (T8-4-1, T8-4-2).
- One look for the same kind of fault at neighbouring places.

### Out of Scope
- m4, m5: calibration warnings and labels (unit FIX-7). `interfaces.md`: words for it in [elsewhere.md](elsewhere.md).

## Repository Context
- Base 08a4bd18b. `skills/hep-ml/assets/`: `train_classifier.py`, `inference.py`, `training_data.py`; `skills/hep-ml/scripts/score_systematics.py`.

## Technical Approach
- **The trainer scores in fp32, whatever the training steps use.** In bf16 a logit has about 8 significant bits, so recorded cuts lie on tied scores; part of the ties falls below the cut in any finer precision, always to
  one side. Taking the training precision in `inference.py` alone would keep these cuts, and every other way to apply the model (export, `load_model` with `predict`) uses fp32.
- **`inference.py` uses the recorded precision** (`--precision recorded`), so files of earlier versions, scored in their training precision, fit their own cuts. Another precision, or a checkpoint that names none, gives a warning.
- An unfinished bf16 or fp16 run of an earlier trainer is not resumed: its best epoch was selected on scores in another precision.
- Set models: lists are taken after a training on masked arrays (the length says the same as the mask); arrays are refused after a training on lists, since nothing tells padding from particles.
  An unused column that looks like a mask is named, not used: the tool cannot know that it is one.

## Deliverables
- Code, tests, two entries of the science-correction ledger with advisories SFA-2026-213 and -214 (140 and 141 before the merge of main), sections in `VALIDATION.md`, page texts, records in this folder.

## Acceptance Criteria
- [x] The scores of a bf16 checkpoint agree with `test_scores.csv` on the CPU, and the same events pass every cut.
- [x] Files of an fp32 training are byte-identical before and after.
- [x] Each repair, broken on purpose, is caught by a named test; an unchanged copy passes.
- [ ] Gates G1 to G8 and an independent review.

## Validation
- `python3 studies/broken_variants.py PLUGIN_ROOT`, result in `broken-variants.json`.
- `python3 studies/efficiency_at_bf16_cuts.py PLUGIN_ROOT RESULT`, result in `efficiency-at-bf16-cuts.json`.

## Open Questions
- [follow-ups.md](follow-ups.md).

## References
- `references/mixed-precision.md`, `references/ml-analysis-validation-and-deployment.md` of the skill.
