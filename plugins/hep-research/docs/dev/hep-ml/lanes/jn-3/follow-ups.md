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

**For the owner of `interfaces.md`**

I3, sidecar, one optional row:

> | `training_events` | object | Optional (JN-3), written by `inference.py` for the fold rule `single-model` only. `{"status": "checked" or "not-checked", "train": n, "val": n, "test": n, "unlisted": n, "reason": null or text}`. Number of rows of the CSV file, over all of them (also those without a score or out of domain), whose id is in the training, validation or test part of the split that the model was trained with, and in none of the three; the four add up to `rows`. Ids are compared in the form of `canonical_key` (whole numbers in every spelling are one id) and without case. "checked" with `unlisted` equal to `rows` does not show that the file has no training events: its ids may be spelled in another way. "not-checked": all four numbers are null and `reason` says why. An absent key means not checked. Readers accept a record without `test` and `unlisted` |

I2, `run_summary.json`, only for a run with DisCo:

> | `decorrelation.batches` | integer | Training batches of all epochs (JN-3) |
> | `decorrelation.batches_without_penalty` | integer | Those with too few background events for the penalty, trained without it |
> | `decorrelation.share_without_penalty` | number in [0, 1] | The second divided by the first; above 0.1 the trainer warns [Proposal] |

I7: `training_log.json` has `batches_without_penalty` in `train` of every epoch of a run with DisCo. The rule for sentinels: "A value is a
sentinel s when it equals s, or `float32(s)` if that differs from s by at most 2^-24 of s (not infinity for 1e39, not zero for 1e-50), or,
when s is itself a float32 number with a fraction, its short decimal form (-999.9 for -999.9000244140625)."

**For JN-6: one function for sentinels.** `training_data.sentinel_forms` and `bdt_inputs.sentinel_forms` (branch of F2) are the same rule
written twice, with another argument list. On 5,016 numbers (the table of `test_forms_of_a_sentinel` and random ones from 1e-60 to 1e60)
they give the same lists. That table can serve both sides.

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

- `inference.py` warns when none of the ids is in the split, as the coordinator decided. An independent sample, which is right, gets this
  text, too; it says so first. Declared data get none. `score_systematics.py` does not repeat it; the numbers stand under `inputs` in its summary.
- Bias after a map: the ECE of a good map lies above its floor in about half of the cases, because the floor is the expected ECE. The
  warning therefore needs twice the floor, always together with a significant bias. All numbers are in `bias_after`, also when small.

**Review round 1**

| Finding | Answer |
| --- | --- |
| r1-M1 | fixed: `bias_warnings` in `inference.py`; tests with files of `calibration.py`; rates below. In these files the tables of more classes stand under the plain class name |
| r1-M2, r1-m4 | fixed: `training_data.sentinel_forms`, the rule of F2 |
| r1-m1 | fixed: `test` and `unlisted`, and a warning when no id is listed |
| r1-m2 | not here: on the list of T9 (coordinator) |
| r1-m3 | texts above |

**Follow-ups**

- JN-1: the fold rule `average` of `apply_bdt.py` with training events has no such record (on its list).
- External scores (`--external-scores`) keep their own leakage check, which refuses.
- No CI job has torch together with pyarrow or uproot, so the list tests of the chain run in the reader job of this join only; the
  torch job of CI runs the chain on `.npz` and CSV.
- `lanes/jn-2/studies/broken_variants.py` names `note_ranges_only`, now `note_files`, and texts that have changed;
  `studies/broken_variants.py` here has the variants for the new code.

**Numbers of the acceptance rows** (login node, commit 8bf983fb9)

- Recovery: test AUC 0.7416 filled with the mean, 0.7410 with the sentinel declared as the check found it, 0.6406 undeclared.
- Multiclass: temperature 1.672 for a true value of 1.7 (tolerance 0.06), 20,000 events in the fit sample.
- Maps, run 0764, commit fb5903cfb. Good maps with any text that says the map is wrong, of 300 each (limit 15): Platt 0, temperature 0 and 0
  (three classes), isotonic 5, vector 6. The 5 are the new warning (by its ECE condition); the 6 are "worse" from
  `calibration.py` itself, all with 4,000 events; the new warning never came for a parametric map. A significant bias, without a look at the
  size, would have warned for 71 isotonic, 21 vector and 15 Platt maps. "Does not decide" (not counted): 36 and 25 maps with three
  classes. Biased maps: 20 of 20 warned in each of the 10 cells (3 times and 1.5 times the signal).
- Compatibility: mean test AUC of 5 seeds differs from the parent 33407bfa9 by 0.00006, spread over seeds 0.0043; score files are identical;
  `test_training_pipeline.py` is the file of the parent and passes.
- Overtrained network: background shape 0.55/0.27/0.13/0.05 on training events, 0.34/0.21/0.25/0.20 on test events and 0.32/0.20/0.24/0.24 on new ones;
  warnings for the first only.

**What failed on the way**

- Second round: one of 32 variants survived in run 0764 ("the smallest bin is named"); the test has two large bins now and catches it. The
  tests first looked for the tables under "class NAME", as the review says; the real files have the plain name.

- First gates (6ad0311d9): G2 failed on a subprocess call without a time limit in the new test and on the generated script list. Both corrected.
- Broken variants: two survived (a warning stored as one text; the largest float32 as limit). The tests are stricter now. Two runs of
  the variants were cancelled: every trainer used 4 threads beside three others on loaded nodes. The test and the study use one thread now.
- `bdt-backend` on the last head 8bf983fb9: the first try (run 0700) reached its limit of 45 minutes while the file system damaged Git objects. Six
  errors stand at the end of its output without a traceback, so the log does not prove the cause. The automatic second try stopped at a
  damaged object, which is repaired. The third (run 0718) passed on the same commit: 386 tests, 24 minutes.
- Budget: 23.9 core-hours in the first round instead of 15, 26.9 with the second (hard limit 32). The torch and BDT backends cost 3 to 5 core-hours per round on loaded nodes, the cancelled runs 2.5.
