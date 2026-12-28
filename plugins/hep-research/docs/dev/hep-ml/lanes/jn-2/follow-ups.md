# Notes and follow-ups of join JN-2

**What the hand-written samples hid** (no fault in the files of the three tools; the sidecars fit I3)

- Scores follow the class ratio of the training weights. With 9 % signal and no class balancing, no event of the toy reached 0.8, and equal
  bins from 0 to 1 are refused as empty. The page says so now. The toy uses `equal-sum`.
- A run without a domain model (no `domain_models`: older runs, and runs before lane C2 is merged) gives the flag 0 after the comparison
  of ranges alone, so `not_flagged` counts events that no full model saw. The page names `domain.full_model.checked`.
- `inference.py` writes `domain.full_model` for parameterized models only; the page names `apply_bdt.py` for that rate.
- Labels are compared as text: a float column of an `.npz`, Parquet or ROOT file gives `1.0`. The refusal shows the labels that were found.
- The working points of `train_bdt.py` are on stdout only, not in `run_summary.json`.

**Setup of the tests changed after the first run, no tolerance changed:** class balancing of the toy; bin edges of the calibrated score and of
the network; the moved samples are stored in the opposite order, so that matching by row fails.

**First run of G1 (f4a3e48a3): failed** in the naming check, on four names in the two new test modules (`setUpModule`, `data`, `test_data`).
They are renamed or gone; every gate is repeated on the new head.

**First run of the broken variants:** three survived. The calibrated scores of the network were not tested against their map (test added); a
filter of the label check was dead code (removed); the variant "other events for the variation" of the example changed all samples alike (variant
corrected).

**Follow-ups**

- D2, JN-3: `inference.py` knows the split manifest (`--split-manifest`) and could count the scored events of the training part. Today nothing
  warns when templates of a network hold its training events; the page forbids it.
- Weights of one event in float32 in one file and float64 in the other give a shift of relative size 1e-8 that is no physics. The errors stay
  right, but a bin that nothing enters or leaves then counts as smoothable.
- `lanes/e/studies/broken_variants.py` replaces a text of the label check that has changed; `studies/broken_variants.py` here has the
  variants for the new code.
- `docs/capability-matrix.md` and the README still list the template tool as registered only; the texts are in `lanes/e/elsewhere.md`. Real
  scores of both tools are tested now.
