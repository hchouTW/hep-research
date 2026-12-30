# Words for files that this unit does not own

## docs/dev/hep-ml/interfaces.md

**Domain model** (record of `check_surrogate_domain.DomainModel` in checkpoints, emulators and the output of the script): `whitener.spread` | list, optional (FIX-9), one number per active feature | Standard deviations by which
the features were divided before the axes were found. `basis` and `null` hold these factors already, so a reader that applies them to centred values needs no change. Absent: a record of an earlier version, or one of
`train_bdt.py`, which has axes of its own (`residual_floor` 0). An earlier record keeps its verdicts, and `DomainModel.warnings(names)` names the features to which it is nearly blind.

**I7, `run_summary.json` of `train_classifier.py`** (new row): `domain_warnings` | list of texts, optional (FIX-9) | Features in an exact relation. Absent: none.

**Outputs on stdout**: `warnings` of `check_surrogate_domain.py` is always there (list, may be empty); `warnings` of `train_emulator.py train` and `predict` only when there is one. `inference.py` puts the texts into its `warnings`.

**`train_bdt.py`**: `signal_label` may be a text, compared with the text of the label without blanks at its ends. `weights.evaluation.weights` is "absolute values of the physical weights" for a regression.

**`write_ml_artifact.py`**: findings on stdout with the code `writer.run_verdict` (severity warning) for a `verdict` or `run_status` that is no pass, in the run summary or in a block `*_validation`. A tool with a new word for a good result adds
it to `GOOD_VERDICTS` there.

## Numbers of the advisories

SFA-2026-143 to 147 are the next free numbers on this branch only. On `main` 140 to 212 and 260 are taken. Whoever merges renumbers from 213 on, in: the advisories, `docs/evidence/sci-fixes.json` (notes), `VALIDATION.md`, `CHANGELOG.md`,
`docs/dev/hep-ml/follow-ups.md`, `tests/tools/test_scifix_advisories.py` and `tests/tools/fixtures/advisory_matrix.json`.

`main` has two more status labels ("illustrative", "provisional") in `check_surrogate_domain.py`; the merge keeps them.
