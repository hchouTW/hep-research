# Texts for files that this lane does not own

## CHANGELOG.md, in place of the short line of this branch

- hep-ml: `scripts/omnifold_train.py` trains the reweighting steps of OmniFold with XGBoost or the network trainer and writes a weight per event for every iteration,
  member, bootstrap replica and alternative prior, with binned summaries and their replica covariance. Fakes, inefficiency, background and negative weights
  are required declarations; one that is missing, or that the table contradicts, is refused. The verdict is inconclusive when few groups carry the
  measured sample, the simulation or the weights, when a test without the classifier finds measured events where the simulation has almost none (or the other way
  round), when the unfolded
  simulation does not describe the measured sample (also in tests of means, widths, pairs and cells that involve no classifier) or moves away from it again, and when the last iteration still changed the result (unless stopping early is declared). It prefers no iteration and claims no coverage: `references/omnifold-training.md`.

## skills/hep-ml/README.md

- The list of scripts: "`omnifold_train.py`: per-event weights of an unbinned unfolding (OmniFold), all iterations, cross-fitted, with replicas and alternative priors;
  exit 3 when inconclusive." The counts of helpers and references are already raised on this branch.

## docs/capability-matrix.md

- hep-ml | OmniFold training: `omnifold_train.py` | tested (E1), synthetic input only | closed form of the iterations for Gaussians with both backends, the D'Agostini
  iterations of `core/stats` in the binned limit, numerical integration with fakes, inefficiency and background
  (`tests/skills/hep_ml/test_omnifold_train.py`, `docs/dev/hep-ml/lanes/h/studies/`); no real data, no coverage claim.

## VALIDATION.md

- The tables of `studies/result.json` and `studies/support-result.json`, `studies/drift-result.json` and `studies/feature-result.json`, with the commit named in `state.yaml`.

## docs/dev/hep-ml/interfaces.md

- I1, I4, I7 and I9: add lane H to the consumers. No new interface.
