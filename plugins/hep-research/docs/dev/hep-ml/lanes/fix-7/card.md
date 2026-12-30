# Hand-overs of the BDT chain (repair unit FIX-7)

## Background
The integration review of the chain `train_bdt.py`, `calibration.py`, `apply_bdt.py`, `score_systematics.py`, `export_bdt.py`, `write_ml_artifact.py` found four major and two minor faults: each tool is right alone, and information is lost between two of them. The review of the network chain added two minor ones of the same kind.

## Objective
A warning, a status label and the number of trees that one tool of the chain records reach the tools after it.

## Scope

### In Scope
- M1: `apply_bdt.py` passes on every warning about a calibration map; one implementation, in `assets/calibration.py`, for `inference.py` too; the texts in the sidecar; `score_systematics.py` reports them.
- M2: status labels from `train_bdt.py` through the run summary, the sidecar and the template summary to the artifact. The same for `calibration.py --run-summary` and `inference.py` (m4 of the network review).
- M3: `export_bdt.py` exports the trees that the run used. Correction of a released tool: own commit, ledger entry, advisory.
- M4: the column that `working_point` cuts on. m1: luminosity of the Asimov objective. m2: id column in the Run line of `check_training_inputs.py`. m5 of the network review: a null in the help of `score_systematics.py`.
- One look at the neighbouring hand-overs for the same kind of fault.

### Out of Scope
- Files of lane H, statistics of the calibration, training of networks, the parts of `inference.py` that FIX-8 changes.

## Repository Context
- Base 08a4bd18b. Interfaces I2 (run summary) and I3 (scored sample): optional additions only, words in `elsewhere.md`.

## Technical Approach
1. Reproduce each fault on the base with the files of the review.
2. Tests first, failing on the base; then the repair; then broken variants, each of which a test must catch.

## Deliverables
- Code, help, pages, tests; ledger entry, advisory, VALIDATION and CHANGELOG; `studies/broken_variants.py`, `state.yaml`, `follow-ups.md`, `elsewhere.md`.

## Acceptance Criteria
Fixed before the first run of the repaired code.

| Id | Check | Expected |
| --- | --- | --- |
| E1 | `Booster.predict` with its defaults on the exported JSON and UBJSON files of a run with early stopping, against `scores.csv` | at most 1e-6 apart (single precision), and more than 1e-3 for the unrepaired export |
| E2 | The same without early stopping | equal; the file is byte-identical to that of the base |
| E3 | Export with every possible best round of a model, all inputs of a finite feature grid, against models trained with exactly that many rounds | at most 1e-6 apart |
| E4 | Export against `XGBClassifier.predict_proba` of XGBoost, which reads the best round itself | at most 1e-6 apart |
| E5 | ONNX and TMVA files against `scores.csv` | at most 1e-5 apart where the package is installed; otherwise "not run" |
| W1 | Files of `calibration.py`: biased, undetermined map, own fit sample, good map | `apply_bdt.py` and `inference.py` report the same texts; nothing for the good map; the sidecar holds them; templates on the calibrated score warn, on the raw score not |
| L1 | Labels `synthetic` given to the training only | in the run summary, the sidecar, the template summary and the artifact |
| L2 | A label that contradicts those of the run | warning in each tool; the labels of the inputs stay |
| C1 | `score_cut` with `score_column: calibrated_score` | efficiencies of the training run, at most 1e-9 apart |
| N1 | Outputs of unchanged calls with old inputs | numbers identical |
| V | Broken variants | each caught by a named test |

- Largest input: none beyond the test samples. Core-hours: 5, gates included.

## Validation
- Own modules and static checks on the login node before the review; G1 to G8 as jobs after it.

## Open Questions
- None that blocks.

## References
- Task file: Sections 3.5 to 3.8 and 4.2; `interfaces.md`, I2 and I3.
