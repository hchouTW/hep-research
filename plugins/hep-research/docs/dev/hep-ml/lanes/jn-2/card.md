# Join the scoring tools with the template tool on real scores (join JN-2)

## Background
`score_systematics.py` (lane E) was built with hand-written scored samples. `apply_bdt.py` (C1) and `inference.py` (D2) write the real ones. What the hand-written files hid shows only when the chain runs as a user runs it.

## Objective
The rows "Refusal" and "Workspace" of WP-E hold with scores written by both tools, the chain train, apply, templates, fit returns a known injected effect, and `examples/analysis-to-paper/run.py --with-bdt` shows the right use.

## Scope

### In Scope
- New tests: `tests/skills/hep_ml/test_join_templates_bdt.py`, `tests/skills/hep_ml/test_join_templates_torch.py`; their entries in the backend jobs and in `tools/optional_modules.json`.
- Repairs from review 2 of lane E: `skills/hep-ml/scripts/score_systematics.py`, its test module, the section "Systematic variations as templates".
- `examples/analysis-to-paper/run.py`, its test, its line in the capability matrix.
- A fault found by a row: fixed in the file of its lane, on record with `allow`.

### Out of Scope
- Repairs of lane C1 that wait for JN-1; new options; smoothing, pruning and limits (hep-statistics).

## Repository Context
- `interfaces.md`: I2, I3, I9. `train_bdt.py`, `apply_bdt.py`, `train_classifier.py`, `calibration.py`, `inference.py`, `score_systematics.py`.

## Technical Approach
1. Train a small model with the installed trainer on a SYNTHETIC toy with signed weights; score nominal and varied samples with the installed tool as separate files; build templates; fit.
2. Oracles written in the tests: predictions of the saved models by xgboost alone, plain loops over events, a likelihood written out in the test, pyhf, event bootstraps.
3. Repairs and the example step follow, each with a test that fails without it.

## Deliverables
- The tests, repairs and the example step; `studies/broken_variants.py`; `state.yaml`, `changelog.md`, `follow-ups.md`.

## Acceptance Criteria
All tolerances are fixed here, before the first run.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| F1 | Refusal, BDT: samples of two trainings; with and without a calibration; two calibrations; own-fold and average; a sample of kind data; a scored file changed afterwards | exit 2, the message names the reason, nothing written | behavioral |
| F2 | Refusal, network: two checkpoints; with and without a calibration; a sample of kind data; scores of a BDT with scores of a network | as F1 | behavioral |
| W1 | Templates of the training sample scored with `own-fold` against the out-of-fold scores that `train_bdt.py` wrote | 1e-9 relative | other tool |
| W2 | Nominal, weight variation (up, down) and two-sided shape variation in separate files: contents of the workspace against a loop over predictions of the saved models | 1e-9 relative | xgboost, exhaustive |
| W3 | Working point of `train_bdt.py` as `working_point`: nominal efficiency against the one of the training run, varied efficiency against a loop | 1e-9 absolute | other tool, exhaustive |
| W4 | One shared source is one parameter. Expected counts at strength 1.5 and shape source at +1, with the constraint centred there: fit by a likelihood written in the test, and by pyhf where installed | strength within 1e-3, parameter within 1e-2 | closed form, pyhf |
| W5 | Counts of an independent sample with strength 1.5 and the shape source at +1, constraint centred there | strength within 3 errors of 1.5; without the source in the fit it is more than 3 errors off | injection, control |
| W6 | Error of the shape shift of real scores against 2,000 Poisson bootstrap replicas of the events, signed weights | within 10% in every bin; the independent-sample formula fails | resampling |
| W7 | Bin with a negative sum of signed weights; bin without any event | refused, exit 1, nothing written; nothing clipped | behavioral |
| W8 | Network with two classes and with three classes, calibrated: contents against a loop over the scored files; weight and shape variation | 1e-9 relative | exhaustive |
| P1 | Nominal files that share ids across samples: an id that one sample loses and another one gains gives a warning with the number of such ids when at least one of the two samples is in `acts_on`, labels of `other_labels` counted; a sample without any row in the varied files has lost nothing; matching stays by sample and id; unique nominal ids: refused as before | exact counts | by hand |
| P3 | A file with `domain.full_model.checked` = 0 whose events enter templates gives a warning; without the optional entry none | exact count of files | by hand |
| P2 | The page forbids a rate from the `training_domain` counts and names `domain.full_model` | text | review |
| X1 | Default run of the example against the parent, all files | byte-identical | parent |
| X2 | `--with-bdt`: the contents of the templates against a loop over predictions of the saved models; no event of the training in the templates; the sum of a template is the expected yield | 1e-9 relative; 0 events; 1e-9 relative | xgboost, exhaustive |

- Broken variants that must be killed: average used where own-fold is asked; varied sample scored with the fold of the row number; matching by row; weights without sign; calibration not compared; nominal weight used for a weight variation; the warning of P1 left out, limited to changes between two acting samples, or without `other_labels`; the warning of P3 left out or given without cause; the refusal for unique ids left out; the example scores its training events, or uses other events for the variation.
- Gates G1 to G9 and ACC.
- Core-hours: 12 (G1 1.5, G2 6, G3 1.5, repeats the rest).
- Fix rounds: at most three; after that stop and report.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_join_templates_bdt tests.skills.hep_ml.test_join_templates_torch tests.skills.hep_ml.test_score_systematics tests.examples.test_analysis_to_paper`; the broken variants; G1 to G3 as Slurm jobs.

## History
- Review round 1 (r1-M1) changed row P1. Before, the warning was given "only for the samples of `acts_on`", and the code counted an id only when both samples act. One shared id then switched the check off without a word for a label that changes between an acting sample and another one, or to a label of `other_labels`; the parent refused both. Row P3 is new (r1-m3). No tolerance changed.

## Open Questions
- None that blocks.

## References
- Task file: WP-E, WP-C, WP-D item 8, D1, Sections 3.5 to 3.7; `lanes/e/card.md` and its follow-ups.
