# Notes and follow-ups of join JN-3

**What the real files showed.** The chain itself ran without a change: CSV, `.npz`, Parquet and ROOT files with particle lists give the same
network, the same scores and the scores of a forward pass in NumPy. The code changes below come from the list of the join, except one fault
found while reading: `is_sentinel` turned a sentinel beyond the range of float32 into infinity, so that infinite values counted as missing.

**List of the join**

| Item | Result |
| --- | --- |
| 6 skipped CSV cases, copy of `is_sentinel`, stand-in `fill_missing_by_the_interface` | cases run; copy and stand-in removed |
| `matches` of the check tool | uses `training_data.is_sentinel`; `nan` stays its own case |
| split and source checks with the merged `split_test` | `test_check_with_the_real_split_test`: silent for alike runs, a finding for a rescaled validation part and source file |
| warnings of a calibration map | every text of `warnings`, `calibration.warnings` and `map_warnings` once, plus one for biased, worse, undecided, or judged on its fit sample |
| multiclass row with a trained network | `test_known_temperature_of_a_trained_network` |
| D1-R2-1, R2-2, R2-3 | done |
| Q2 row S2 | stays not met (condition judged wrong by the reviewer of Q2), code unchanged |
| Parquet and ROOT particle columns | done for the PFN and ParT-lite |
| GPU check A19 of D1 | not run: no GPU on this site |
| training events in templates (also r1-m1 of JN-2) | counted by `inference.py`, warning there and in `score_systematics.py` |
| r2-m1, r2-m2 of JN-2 | warning names samples and numbers; the silent case stands in help and page |
| JN-2 tests with domain models | the runs have them; every scored sample is checked for `full_model.checked` > 0 |
| option names of a prior change | help, docstring, page |

**For the owner of `interfaces.md`** (I3, sidecar, one optional row):

> | `training_events` | object | Optional (JN-3), written by `inference.py`: `{"status": "checked" or "not-checked", "train": n or null, "val": n or null, "reason": null or text}`. Rows whose id is in the training or validation part of the split that the model was trained on; the numbers are null and the reason is given when it was not checked. An absent key means not checked |

I7: `training_log.json` has `batches_without_penalty` in `train` of every epoch of a run with DisCo.

**Decisions**

- Training events give a warning and no refusal: ids can be equal by chance in another production, and scoring the training part is a
  legitimate check of overtraining.
- Rows that the user declares to be data are counted without a warning: event numbers of data and simulation often overlap, and a warning
  for every such file would be wrong most of the time. A model trained on data (weak supervision) is the exception; the help says so.
- Validation events are counted by `inference.py` without a warning, because the calibration is fitted on them. In templates they give the
  warning, whose text says that the effect is smaller.
- Without a manifest that has the recorded hash nothing is counted and `inference.py` does not warn, only records the reason.
  `score_systematics.py` does warn: a template needs the answer.
- `inference.py` applies a biased map as before and warns; a refusal would break calls that work.
- A manifest whose split tool kept upper and lower case apart is compared without case, as the trainer does.

**Follow-ups**

- JN-1: the fold rule `average` of `apply_bdt.py` with training events has no such record (on its list).
- External scores (`--external-scores`) keep their own leakage check, which refuses.
- No CI job has torch together with pyarrow or uproot, so the list tests of the chain run in the reader job of this join only; the
  torch job of CI runs the chain on `.npz` and CSV.
- `lanes/jn-2/studies/broken_variants.py` names `note_ranges_only`, now `note_files`, and texts that have changed;
  `studies/broken_variants.py` here has the variants for the new code.
