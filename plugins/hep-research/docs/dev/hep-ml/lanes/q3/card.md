# Write the page on data strategy and the section on training labels from data (lane Q3)

## Background
The trainers of hep-ml take a weight column, but no page says how a control sample becomes training labels: what contamination does to the ranking and to an efficiency, when sWeights may be used and how to train with them, and what a tag-and-probe sample assumes. The page on data strategy names the split tools without a command.

## Objective
A user with a data control sample can decide which labels to train on, run the checks that the choice needs, and knows which number may not be read off the mixed samples. The data page leads from a table of events to a trained model with commands that run as written.

## Scope

### In Scope
- Files owned and changed: `skills/hep-ml/references/data-strategy.md`; the section "Training labels from data" of `skills/hep-ml/references/ml-analysis-decorrelation-and-systematics.md`; `tests/skills/hep_ml/test_lane_q3.py`; this folder; regenerated inventories.
- With `allow`: the module list of the job `bdt-backend` in the workflow file, which must name every test module that needs xgboost.
- WP-Q item 2, acceptance rows "Contamination" and "sWeights".

### Out of Scope
- The other sections of the shared page (E and JN-2, Q1), any script or asset, `ml-analysis-weights.md`.
- Selection and purity of control samples (hep-measurement, hep-detector), the sWeights themselves (hep-statistics).

## Repository Context
- `skills/hep-ml/scripts/train_bdt.py`, `apply_bdt.py`, `make_grouped_splits.py`, `check_split_integrity.py`, `check_training_inputs.py`, `domain_shift_report.py`.
- `adapters/unbinned-fit/assets/unbinned_fit.py`, function `sweights`: weights per event.
- `skills/hep-statistics/references/likelihood-fitting.md`: the conditions of sWeights.
- Known older faults, not repaired here: `cell_resample` with repeated events, the regression report of `train_bdt.py` with signed weights, the domain model with features of very different scale. The pages say so where their advice meets one.

## Technical Approach
1. Read each publication in its own text; record version, page and the words that carry the statement in `sources-and-claims.json`.
2. Toys with a known answer (`studies/label_study.py`): Gaussian features with an analytic optimum.
3. Write the two texts; every command and every block of configuration is taken from the page by the test and run.
4. Run broken variants of the pages and of the formulas against the tests.

## Deliverables
- The page, the section, the test module, `studies/label_study.py` with `studies/label-study-result.json`, `studies/broken_variants.py`, `sources-and-claims.json`, `changelog.md`, `follow-ups.md`, `state.yaml`.

## Acceptance Criteria
All tolerances are fixed here, before the first run. SE is the statistical error of the quantity in one toy.

Toy: four features of unit variance; class one has the mean (0.5, 0.4, 0.3, 0), class two the opposite, so the best AUC is 0.8413. Seeds 20261228 + i.

| Id | Check | Expected value and tolerance | Kind |
| --- | --- | --- | --- |
| R1 | Contamination, exact functions: order of the mixture ratio and of the pure ratio on 100,000 events; mixture odds turned back into pure odds | same order for every pair of neighbours; 1e-9 relative | analytic |
| R2 | Contamination 10% in both samples, `train_bdt.py`, 20,000 events per sample, 10 seeds, judged on 200,000 pure events | mean AUC loss against pure labels at most 0.005, the SE of an AUC on 10,000 test events (0.0039) being the scale of "within error" | simulation |
| R3 | Efficiencies read off the mixtures at 10% | equal to the formula within 4 SE in every seed; the corrected ones equal to the true ones within 4 SE; the interval without knowledge of the contaminant contains the true one | analytic |
| R4 | Derivatives with respect to the two contaminations | central differences, 1e-6 relative | analytic |
| R5 | Purity that depends on a kinematic feature of the training | the optimal mixture classifier loses AUC; reported with integration error below 0.001 | simulation |
| W1 | Mass correlated with a feature in the background, 2,000 events in the sidebands, linear (correlation 0.2) and symmetric about the peak: the commands of the page | found in at least 95 of 100 toys by the comparison meant for it | behavioral |
| W2 | The same without dependence, 200 toys | at most 5% of the toys flagged by either comparison at `--alpha 0.01` | behavioral |
| W3 | sWeights of the adapter, averaged at equal features | equal to the posterior of the signal within 4 SE in 10 bins | published identity |
| W4 | Seven ways to train on two sWeighted samples, 10 seeds | reported, whichever wins | simulation |
| P1 | Tag and probe linked by a hidden variable: the check of the page inside each class | found in at least 95 of 100 toys; without link at most 5% of 200 flagged | behavioral |
| P2 | The same check with both classes pooled, no link, purity differing between the parts | flagged, which shows why it is made per class | control |
| D1 | Every command on both texts, with the page's own configuration | exit code as the page says | behavioral |
| D2 | Every number printed from a toy | equal to `label-study-result.json` at the printed precision | record |
| D3 | Every publication named in the section is in `sources-and-claims.json`, every phrase recorded is on the recorded page | exact, after joining line breaks | record |
| D4 | Each piece of advice that meets a known fault names it in the same section | terms in the test | behavioral |

### Revision 2, after review round 1 (fixed before the runs)

The rows above keep their tolerances. W1, W2, P1 and P2 are repeated with the report of lane N1; a call without a decision (exit code 3) counts as not found and is recorded.

| Id | Check | Expected value and tolerance | Kind |
| --- | --- | --- | --- |
| W5 | sWeighted samples with 10 and 20 features, those after the fourth carrying nothing, 10 seeds: true labels, mass window, `resample`, averaged weights | reported. The default of the page is the way with the smaller mean loss at 20 features if its loss at 4 features is at most 0.002 larger than that of the other; the other way is advised only for numbers of features where its loss is at most 0.002 larger | simulation |
| R6 | Purity that depends on a feature that is left out of the training while a noisy copy stays | AUC with the copy at most 0.001 above the AUC with the feature; without both within 0.001 of the pure one | simulation |
| R7 | N (1 - c1 - c2)^2 as the number of pure events: 3,200 pure against 5,000 at 10% (and 20,000 at 30% from R2), 10 seeds | reported; the page calls it rough and gives the sign of its error | simulation |
| P3 | Link through a measured variable, 200 toys. Tight and loose probes of one class brought to one distribution of it in 10 bins | at most 5% flagged; with a second link of 0.2 standard deviations that the variable does not explain at least 95% flagged | behavioral |
| P4 | The same, but only the classes brought to one distribution | at least 95% flagged, which shows that this is no remedy | control |
| P5 | "Loose" that contains "tight", links 0.4 and 0.25, 100 toys each, beside disjoint samples | fewer links found than with disjoint samples | control |
| T1 | Reversed statements on the pages (review finding m4) | each caught by a test | behavioral |

The text of the section moves to `data-strategy.md`; the heading in the decorrelation page stays, with the main rules and the link. Core-hours: 9 for the lane.

- Broken variants that must be caught: contaminations exchanged in the correction; a derivative with the wrong sign; the option of a command renamed; a group column left out of the split command; |w| recommended for evaluation; a printed number changed in its last digit; a limit removed.
- Gates G1 to G9 and ACC. G7 is `na` if no file that the skill reads first changes, G8 if no script changes.
- Core-hours: 5 for the lane, gate jobs included.
- At most three fix rounds; then stop and report.

## Validation
- The study as one job array; the test module on the login node; G1, lane-level G2 and G3 bdt as jobs.

## Open Questions
- None that blocks.

## References
- Task file: WP-Q item 2, D2, D4, gates G7 and G9, Sections 3.5 and 4.2; `interfaces.md`, "Sections of shared pages".
