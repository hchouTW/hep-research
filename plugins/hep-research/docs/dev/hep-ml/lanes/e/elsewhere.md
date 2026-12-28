# Texts of lane E for files it does not own

**`CHANGELOG.md`**, in place of the line on `scripts/score_systematics.py` under "in preparation":

- hep-ml: `scripts/score_systematics.py` turns systematic variations into score templates: a pyhf workspace, the input of
  `syst_templates.py` where that format can hold the set, and a summary. All samples must come from one frozen model. The error of a shift
  counts shared events once, and rows of one collision together. Negative or empty expectations are refused, never clipped; the
  observations are the Asimov sum, not data. Contents that reach zero for |theta| up to 5 are reported, for each source and for all together,
  and so is the number of events not checked against the training domain.

**`skills/hep-ml/README.md`**: take `score_systematics.py` out of the line "In preparation" and add to the list:

- `score_systematics.py`: templates of systematic variations scored by one frozen model, with bin migration and the MC error of each shift (events matched by id, or declared independent); writes a pyhf workspace, a `syst_templates.py` input and a summary.

**`docs/capability-matrix.md`**, row "Templates of variations scored by one frozen model": status as the page defines it for a tool tested on
synthetic input only; evidence: closed form for a shifted Gaussian feature, event and group bootstraps, pyhf expectations and injected
strength, `syst_templates.py` positivity, smooth, prune and symmetrize (`tests/skills/hep_ml/test_score_systematics.py`). Not yet run
with real scores of `apply_bdt.py` and `inference.py` (JN-2).
