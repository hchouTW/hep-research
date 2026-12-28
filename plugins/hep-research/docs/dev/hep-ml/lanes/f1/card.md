# Faster cell resampling with the same weights (lane F1)

## Background
`cell_resample` of `assets/hep_metrics.py` asks a k-d tree for the neighbours of every negative event. In 20 dimensions the tree loses its advantage: 131 s for 100,000 events with 15% negative weights in the task file, growing faster than linearly. Lane B2 will call the function per class in the training and the validation part of every fold.

## Objective
The same function, with the same weights and report, in under 30 s for 100,000 events, 20 features and 15% negative weights on 2 cores.

## Scope

### In Scope
- Files owned and changed: `cell_resample` and its private helpers in `skills/hep-ml/assets/hep_metrics.py`; `tests/skills/hep_ml/test_hep_metrics_cell_resample.py`; this folder; regenerated inventories if a gate asks for them.
- Interface used and provided: the present signature `cell_resample(x, w, metric_scale=None, max_cell=None)` and the present report keys. No entry of `interfaces.md` changes.

### Out of Scope
- The method (seed order, distance, eq. 2.2), any refusal of an input that works now, `references/ml-analysis-weights.md` (lane B2) and the CHANGELOG (text in `changelog.md`).

## Repository Context
- Callers: `skills/hep-ml/assets/training_data.py`; later `assets/bdt_weights.py` (B2).
- Existing tests: `tests/skills/hep_ml/test_audit_metric_layer.py` (brute-force reading of eq. 2.2).

## Technical Approach
1. Seeds in blocks: a matrix product gives, for every event, a lower bound of its squared distance to the seed (squared norms scaled down by more than the rounding error). Events below a threshold are candidates; every other event is at least as far as the threshold.
2. Candidates are measured again in float64 from the unchanged coordinates and sorted. The sequential loop, which reads the current weights, takes the cell from this list.
3. The list is used only if it proves the answer: the cell and the next event lie below the threshold and all their distances differ by more than rounding (1e-12 relative). Otherwise, for equal distances and for cells that outgrow the list, the present tree loop decides, so its order of ties is kept.
4. Few dimensions, or data that is effectively of few dimensions: the tree is faster and is kept. The choice is made by timing a few seeds; it cannot change the result.
5. Memory of a block is bounded, independent of the number of events. Neighbour lists are not stored.

## Deliverables
- The function, its docstring with cost and memory, the test module, `studies/`, `changelog.md`, `state.yaml`.

## Acceptance Criteria
All tolerances are fixed here, before the first run. "Parent" is the function at the base commit 5c3d65b85.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| P1 | Weights and report against the parent: 1, 2, 9, 12 and 20 features; 5% to 60% negative; weights of one size and of many; `metric_scale`; `max_cell` 1, 2, 3, 5, 200; both routes forced | bytes equal | parent |
| P2 | Same with equal distances: duplicated points, integer features, all points equal | bytes equal | parent |
| P3 | Same with features of scale 1e-3 to 1e6, with two clusters 2e8 apart, with float32 input | bytes equal | parent |
| P4 | The timed input (100,000 events, 20 features, 15% negative) | bytes equal | parent |
| B1 | Own brute force (every distance in exact rational arithmetic, all events sorted, small samples without equal distances) | 1e-12 relative | exhaustive |
| B2 | One negative event of weight -1.5 between positive events of weight 1 at distances 1, 2, 3 on a line: cell of 3, factor 0.5/3.5 | 1e-15 | by hand |
| C1 | Sum of weights in clusters 1e3 apart, each with a positive sum, and in total | 1e-12 of the sum of absolute weights | conservation |
| N1 | No negative weight; only negative weights; zero rows; one row; input arrays afterwards | unchanged weights with 0 cells; as parent; empty; as parent; not modified | parent, by hand |
| N2 | NaN or infinity in x, or a scale of zero; wrong shapes | ValueError as in the parent | parent |
| N3 | A seed absorbed by one cell and made negative again by a capped cell before its turn | bytes equal, and the case occurs in the test | parent |
| T1 | 100,000 events, 20 features, 15% negative, 2 cores, median of 3, parent in the same job | under 30 s | WP-F |

- Broken variants that must be noticed: tie check removed; threshold check removed; norms not scaled down; candidates not sorted; weights of the block start used in the loop; seeds without a row skipped; cap off by one; sum of the cell not kept.
- Gates G1 to G9 and ACC. No fix may loosen a row above.
- Reported without a limit: time and peak memory for 10,000 to 1,000,000 events; 30% and 45% negative; samples with every event duplicated.
- Core-hours: 14 (G1 2, G2 6, G3 1, timing 2, repeats after review the rest).
- Fix rounds: at most three; after that stop and report.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_hep_metrics_cell_resample tests.skills.hep_ml.test_audit_metric_layer`
- `studies/broken_variants.py`, `studies/resampling_cost.py`; lane-level G2, G1 and G3 as Slurm jobs.

**Measured after the build**
Everything else in this card is as fixed before the first run (`card.sha256.fixed-before-first-run`). Commit d90c44311, 2 cores, 20 normal features, 15% negative; "added" is the growth of the peak memory during the call. The parent uses one core, the new code both.

| Events | New | Parent | Added memory, new / parent |
| --- | --- | --- | --- |
| 10,000 | 0.13 s | 0.37 s | 28 / 3 MB |
| 30,000 | 0.59 s | 3.2 s | 75 / 6 MB |
| 100,000 (median of 3) | 3.94 s | 28.2 s (27.3 to 56.8) | 171 / 23 MB |
| 300,000 | 32 s | not run | 247 MB |
| 1,000,000 (largest input) | 364 s | not run | 494 MB |

| Other samples | New | Parent |
| --- | --- | --- |
| 30,000 events, 30% negative | 0.92 s | 28.7 s |
| 30,000 events, 45% negative (cells up to 784 events) | 5.2 s | 32.4 s |
| 30,000 events, each occurring twice | 0.85 s | 1.05 s |
| 100,000 events, one feature 10,000 times wider | 0.47 s | 0.47 s |
| 100,000 events, four latent dimensions | 1.27 s | 1.24 s |
| 30,000 events, 12 features | 0.65 s | 1.21 s |
| 100,000 events, 6 features / 1 feature | 0.76 / 0.35 s | 0.76 / 0.34 s |

Weights and report equal the parent's in every case that ran both.

## Open Questions
- None that blocks.

## References
- Task file: WP-F item 4 and its row "Resampling", WP-B item 1, Section 4.2.
- Andersen and Maier, arXiv:2109.07851, eq. (2.2), as cited in the function (claim scifix:C27).
