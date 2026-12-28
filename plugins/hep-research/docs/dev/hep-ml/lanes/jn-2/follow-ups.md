# Notes and follow-ups of join JN-2

**What the hand-written samples hid** (no fault in the files of the three tools; the sidecars fit I3)

- Scores follow the class ratio of the training weights. With 9 % signal and no class balancing, no event of the toy reached 0.8, and equal
  bins from 0 to 1 are refused as empty. The page says so now. The toy uses `equal-sum`.
- A run without a domain model (no `domain_models`: older runs, and runs before lane C2 is merged) gives the flag 0 after the comparison
  of ranges alone, so `not_flagged` counts events that no full model saw. The page names `domain.full_model.checked`, and the tool warns.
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

**Review round 1** (one major, four minor)

- r1-M1: with shared ids, a label that changed between an acting sample and one outside `acts_on`, or to a label of `other_labels`, was neither
  refused nor reported. Now it gives the warning with the number. Card row P1 and `test_samples_that_do_not_act` pinned the old behaviour and
  are changed: the expected numbers were 0, 0, 3, 1, 1, 4 for (sig), (top), (top, jets), (sig, top), (sig, jets) and all three; they are 2, 4,
  4, 4, 4, 4, and 3 for (jets), which is new.
- No refusal for the ids that only one nominal sample has. Files that number their events alike have such ids too: signal 1, 2, 3 and background
  1, 2, 4, where signal 3 leaves the selection and background 3 enters it. Per event this is the same as a changed label, so a refusal
  would stop a correct input (the case of `test_changed_label_in_several_files`). Unique ids in the whole set stay the only exact check.
- r1-m2: the pyhf half of W4 is a test of its own and shows a skip. No CI job has xgboost and pyhf together, so this half never runs in CI; CI
  has the written-out likelihood on real scores, and pyhf on hand-made samples. It ran in the G3 job of this lane.
- r1-m3: warning for `domain.full_model.checked` = 0 (card row P3). Every run without domain models gives it. r1-m4: page and help name the
  source of the cut.
- r1-m1 (training events of a network in templates) stays with JN-3, first item below; it is on its list.
- The driver's commit d2a851a23 ("regenerate inventories") also holds the first part of these repairs, because they were edited while
  the take-in still ran. The rest is in the commit after it.

**Follow-ups**

- D2, JN-3: `inference.py` knows the split manifest (`--split-manifest`) and could count the scored events of the training part. Today nothing
  warns when templates of a network hold its training events; the page forbids it.
- Weights of one event in float32 in one file and float64 in the other give a shift of relative size 1e-8 that is no physics. The errors stay
  right, but a bin that nothing enters or leaves then counts as smoothable.
- `lanes/e/studies/broken_variants.py` replaces a text of the label check that has changed; `studies/broken_variants.py` here has the
  variants for the new code.
- `docs/capability-matrix.md` and the README still list the template tool as registered only; the texts are in `lanes/e/elsewhere.md`. Real
  scores of both tools are tested now.
