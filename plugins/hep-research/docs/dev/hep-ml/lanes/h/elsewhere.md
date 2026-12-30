# Texts for files that this lane does not own

The texts for `CHANGELOG.md`, the README of the skill, the capability matrix and map, `VALIDATION.md` and `docs/dev/hep-ml/follow-ups.md` stand in these files since the take-in after train 33.
The checker of FIX-4 (`lanes/fix-4/studies/`) no longer forbids the names of this lane; its lists hold the new numbers.

## docs/dev/hep-ml/interfaces.md, for the orchestrator

- I1, I4, I7 and I9: add lane H to the consumers. No new interface.
- Version 5 says that the parts for the parked lanes H, K and L are out. H is no longer parked; `omnifold_train.py` needs none of the parts that were taken out.

## Words of the whole-branch review (T8H, repair unit FIX-9), 2026-12-30, for the owner of these files

- `CHANGELOG.md`, entry of `scripts/omnifold_train.py`. After "The verdict is `ok` or `inconclusive` (exit 3, the files are written)": "It holds for the last iteration only; `checks` has `enough_events` per iteration,
  which counts events and is no verdict. Verdict, reasons and warnings stand also in `reweighting_validation`, so the `ml-artifact` carries them."
  In "**Limits**": "Good results are often `inconclusive`: 218 of 371 (59%) in a blind search where at most 35% was the condition, 157 of 297 (53%) with 4 or more iterations where it was 20%, and 13 of 20 `ok` in one of ten fixed cases
  where 70% was the condition. These conditions are not met." The words "`ok` speaks of means and yield" become "`ok` speaks of means and yield after the last iteration".
- `VALIDATION.md`: the rows X1 and X2 under "Not met" are right as they stand.
- `lanes/fix-4/studies/numbers-read.json`: the README line of the tool has two new numbers, 59% and 35%. Run `check_texts.py --accept-numbers` after reading them; if a row in `numbers.json` is wanted, the record is `h/card.md`,
  "218 of 371 (59%; 4 or more iterations 157 of 297, 53%)".
- `write_ml_artifact.py`: it writes the artifact of an `inconclusive` run with exit 0 and no message. The artifact now says so inside `reweighting_validation`; a note of the writer for a block with `verdict: inconclusive` would help all tasks.
