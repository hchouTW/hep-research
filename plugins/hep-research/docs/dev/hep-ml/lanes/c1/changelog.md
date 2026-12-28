CHANGELOG entry of lane C1 (section Unreleased), in place of "scores a systematic variation ..." in the list of tools in preparation:

- `scripts/apply_bdt.py` scores data, further backgrounds or variations with the fold models of a `train_bdt.py` run, each event by the
  model of its own fold, with the fold rule, key forms and salt that the run recorded; events of groups that a manifest does not know get
  the hash of their event key. `--fold-rule average` needs a reason and is refused for samples that may hold training events; a
  training event that would get another fold than in training, found by event key or id, is refused with both rules. Key, group and id
  names that are numbers are compared by value with the training, and a value that agrees without being the same text is rejected; when
  folds follow groups, `unknown_groups` and stderr state the events in groups that the training did not have. Data need a
  declared `--region` (control, sideband, unblinded). Models, manifest and domain models are checked by hash, and a refused run writes no
  score. Output: a CSV file and a record beside it, the input of `score_systematics.py`.

Texts for the shared pages (written by one hand at T9):

- `docs/capability-matrix.md`, row "Fold models of a cross-trained BDT applied to other samples": tested; evidence
  `tests/skills/hep_ml/test_apply_bdt.py` (training sample gives its out-of-fold scores exactly, folds against hashlib, calibration maps in
  closed form, study of the averaged score) and `test_apply_bdt_formats.py`.
- `skills/hep-ml/README.md`: take `apply_bdt.py` out of "In preparation"; add "`apply_bdt.py`: scores of data and other samples with a
  trained BDT, by the fold rule of the training run".
