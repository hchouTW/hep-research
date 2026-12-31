# Words for files that this unit does not own

## docs/dev/hep-ml/interfaces.md

**Domain model** (record of `check_surrogate_domain.DomainModel` in checkpoints, emulators and the output of the script): `whitener.spread` | list, optional (FIX-9), one number per active feature | Standard deviations by which
the features were divided before the axes were found. `basis` and `null` hold these factors already, so a reader that applies them to centred values needs no change. Absent: a record of an earlier version, or one of
`train_bdt.py`, which has axes of its own (`residual_floor` 0). An earlier record keeps its verdicts, and `DomainModel.warnings(names)` names the features that are hidden in it, with the change that is not seen. `whitener.alone` | list of true and false, optional (FIX-9), one per active feature | One training point makes more than
99% of the variance. Only `warnings` reads it.

**I7, `run_summary.json` of `train_classifier.py`** (new row): `domain_warnings` | list of texts, optional (FIX-9) | Features in an exact relation, or with one training point that makes nearly all of the variance. Absent: none.

**Outputs on stdout**: `warnings` of `check_surrogate_domain.py` is always there (list, may be empty); `warnings` of `train_emulator.py train` and `predict` only when there is one. `inference.py` puts the texts into its `warnings`.

**`train_bdt.py`**: `signal_label` may be a text, compared without blanks at its ends; numbers are compared by value (`table_reader.signal_mask`, also in `search_hyperparameters.py`), and an empty or NaN label is refused. `metrics.test.mean_bias_signed_weights` | number or null | Regression only: the mean bias with the signed weights, null when their sum is not positive. `weights.evaluation.weights` is "absolute values of the physical weights" for a regression.

**`write_ml_artifact.py`**: findings on stdout with the code `writer.run_verdict` (severity warning) for a `verdict` or `run_status` that is no pass, in the run summary or in a block `*_validation`. A tool with a new word for a good result adds
it to `GOOD_VERDICTS` there.

## Numbers of the advisories

The advisories of this unit are SFA-2026-217 to 222. On the branch that is merged with `main`, 140 to 212 and 260 are those of `main`, 213 to 215 are 140 to 142 of this branch, and 216 is taken by another entry. So the gap from 143 to 216
exists on this branch only; `docs/evidence/advisories/README.md` lists numbers that were never published and does not name it.

`main` has two more status labels ("illustrative", "provisional") in `check_surrogate_domain.py`; the merge keeps them.
