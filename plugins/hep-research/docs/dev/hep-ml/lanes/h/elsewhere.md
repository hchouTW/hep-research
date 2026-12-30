# Texts for files that this lane does not own

The texts for `CHANGELOG.md`, the README of the skill, the capability matrix and map, `VALIDATION.md` and `docs/dev/hep-ml/follow-ups.md` stand in these files since the take-in after train 33.
The checker of FIX-4 (`lanes/fix-4/studies/`) no longer forbids the names of this lane; its lists hold the new numbers.

## docs/dev/hep-ml/interfaces.md, for the orchestrator

- I1, I4, I7 and I9: add lane H to the consumers. No new interface.
- Version 5 says that the parts for the parked lanes H, K and L are out. H is no longer parked; `omnifold_train.py` needs none of the parts that were taken out.
