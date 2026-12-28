# Open points of lane Q3

## For JN-6
- The rates of the independence checks were measured with the report of lane N1; nothing to repeat.
- `data-strategy.md` names the section "Correcting simulated inputs to data" (Q1) only as a link; neither text names an option of `correct_inputs.py` or
  the new parts of `calibration.py`. The stub heading exists already. After Q1 is merged nothing has to change here.

## Texts for files that this lane does not own
- `references/ml-analysis-weights.md`, "Negative weights", option 2 (lines 58 to 63), and `references/multivariate-analysis-bdt-nn.md`, lines 164 to 166
  and "Resampled training weights and user-supplied folds" (lines 243 to 262), recommend cell resampling without a condition on the number of
  features. Proposed sentence: "Only for few features: with 20 features no neighbour is near, and the averaging blurs the classes
  ([data-strategy.md](data-strategy.md), "sWeights as training weights")." The numbers there are for sWeights with 37% negative weights;
  simulation with few negative weights was not measured.
- `references/ml-analysis.md`, row "Mass sculpting and decorrelation; ...": "training labels from data" now belongs to `data-strategy.md`. About 70
  bytes; the file is under the limit of G7.
- `references/ml-analysis-training-and-data.md`, CWoLa entry: link to "Contaminated control samples" for the efficiencies.

## Found on the way, not repaired
- `sweights` in `adapters/unbinned-fit/assets/unbinned_fit.py` asks for Newton steps below 1e-12 (relative) and did not end for 2 of 8 samples of
  1,000,000 events (none of 40 samples up to 500,000). It fails with a message, so no wrong result. Owner: hep-statistics.
- `make_grouped_splits.py`: a manifest of random groups has no record `assignment`, so `--extend` needs `--folds` again; the page says so.

## Limits of the study
- One toy (Gaussian features, those after the fourth without information), one BDT setting without a search. The order of the ways to train
  with sWeights depends on how the background looks; the page says for which background it was measured.
