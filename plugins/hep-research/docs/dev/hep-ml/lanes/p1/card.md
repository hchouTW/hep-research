# Write the page on machine learning with detector signals and link it from hep-detector (lane P1)

## Background
hep-detector hands four topics to hep-ml: waveform reconstruction, hit and cluster splitting, learned combination of particle identification, and learned digitization. The links end at a general page on classifiers, or there is no link. `references/detector-signal-ml.md` has headings only.

## Objective
A user who follows one of these hand-offs finds the method: which reference to beat, which inputs, labels and splits, how the uncertainty is checked, and the limits beside the recommendation they limit.

## Scope

### In Scope
- Files owned and changed: `skills/hep-ml/references/detector-signal-ml.md`; the hand-off sentence in five pages of `skills/hep-detector/references/` (`front-end-electronics-and-signal-processing.md`, `readout-digitization-and-overlay.md`, `silicon-hit-reconstruction.md`, `cherenkov-ring-reconstruction.md`, `calorimeter-cluster-reconstruction.md`); `tests/skills/hep_ml/test_lane_p1.py`; this folder; regenerated inventories if a gate asks for them.
- WP-P items 1 to 4, 6 and 7, acceptance row "Links", and what the rows "Shrinkage" and "Noise" ask of the page.
- Numbers of lane P2, each with its source row in `numbers-used.json`.

### Out of Scope
- `assets/waveform_regressor.py` (P2); the sections "Validation report" (I) and "Comparing a quantized model" (L); README, CHANGELOG, capability matrix (texts for them in this folder).
- Physics of the front end, clustering and likelihoods: linked, not repeated.

## Repository Context
- hep-detector pages `front-end-waveform-processing.md`, `front-end-calibration.md`, `particle-identification.md`, `multisample-pid-and-reference-pdfs.md` hold the classical methods.
- `tools/check_layering.py`: experiment names in a skill page only inside example blocks.
- `tests/skills/test_reference_links.py`: how anchors are formed.
- Numbers of P2: `docs/dev/hep-ml/lanes/p2/numbers-for-p1.md` on its branch. P2 is in review; the numbers may change until JN-5.

## Technical Approach
1. Read every publication in its own text; record version, place, and the words that carry the statement in `sources-and-claims.json`. A statement that is not found there is left out and listed in `follow-ups.md`.
2. Write the page. Results of publications stand in example blocks with their conditions. Statements without a source are method or arithmetic, and the arithmetic is recomputed in the test.
3. Add or retarget the links in the five pages.

## Deliverables
- The page, five links, the test module, `sources-and-claims.json`, `numbers-used.json`, `studies/check_records.py`, `studies/broken_variants.py`, `texts-for-other-files.md`, `follow-ups.md`, `state.yaml`.

## Acceptance Criteria
All tolerances are fixed here, before the first run.

| Id | Check | Expected value and tolerance | Kind |
| --- | --- | --- | --- |
| L1 | Each hand-off of the four topics in the five pages is a link to the section of its topic; file and anchor exist | exact | behavioral |
| L2 | That section treats the topic: at least 150 words of its own (digitization: 40), no "in preparation", and the terms of its method (list in the test, from WP-P) | exact | behavioral |
| L3 | In the five pages no sentence that names hep-ml as the owner of one of the four topics is without such a link | exact | exhaustive |
| L4 | Text of the five pages without links and white space: equal to the base except the hand-off sentences | exact | comparison with the base |
| C1 | Posterior mean for a flat spectrum near the edge: bias, spread and slope printed in the page against numerical integration | 0.006 (half of the last printed digit is 0.005) | numerical integration |
| C2 | Gaussian spectrum: slope, bias, spread and corrected resolution as printed (formula) against numerical integration, three widths | 1e-6 relative | numerical integration |
| C3 | Two correlated identification variables: claimed, reached and best separation as printed, against covariance algebra; and by simulation of 400,000 pairs with the AUC | 0.006; simulation within 5 standard errors | analytic, simulation |
| C4 | Filter with the wrong noise: the sigma values printed in the page against the matrix formula, pulse and noise as stated in the page | 0.0006 | analytic |
| N1 | Every number of P2 in the page is in `numbers-used.json`, and there equal to the named row of `numbers-for-p1.md` at the named commit | exact text | record |
| S1 | Every arXiv number in the page is in `sources-and-claims.json` with version, read level and place; every key phrase recorded for a claim is found on the recorded page of that version | exact, after joining line breaks | record |
| S2 | No statement of a publication outside an example block; each block carries the date of reading | exact | record |
| M1 | Limits next to the recommendation: in the same subsection as the advice stand the bias at the edge, the sigma that is too small outside the training domain, and channels not seen in training | exact terms | behavioral |

- Broken variants that must be caught: link to the old target; link without anchor; section emptied; hand-off without link; a printed number changed in the last digit for each of C1, C3, C4; sign of the correlation reversed; a limit moved to another section; an arXiv number that is not in the record; a phrase that the source does not contain.
- Gates G1 to G9 and ACC. G3, G7 and G8 are `na` if no backend test, no file the skill reads first and no script changes.
- Core-hours: 12 for the lane, gate jobs included.
- At most three fix rounds; then stop and report.

## Validation
- The test module and both studies on the login node (seconds); G1 and lane-level G2 with the modules of `tests/skills/hep_detector/` that read these pages as jobs.

## Open Questions
- None that blocks.

## References
- Task file: WP-P, D4, gate G9, Sections 3.5 and 4.2; `interfaces.md` I7, I9 and "Sections of shared pages".
