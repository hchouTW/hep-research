# Open points of lane Q3

## For JN-6
- The section calls `domain_shift_report.py` with `--reference --target --features --control-sample --alpha`; these options exist before and after
  N1. The rates printed (rows W1, W2, P1, P2 of the card) were measured with the version before N1. After N1 repeat
  `studies/label_study.py checks` (ten indices, about 0.1 core-hours), merge, and run `studies/check_records.py`: the new version tests pairs of features
  and halves the error rate per test, so the rates will move. Then the remark that a dependence in the relation of several features can be missed can be made
  weaker, and exit code 3 (no decision) needs a word.
- With N1, add `--group-column` to the calls for samples whose runs share an offset. The present version gives false alarms there, so the page
  does not recommend it.
- `data-strategy.md` names the section "Correcting simulated inputs to data" (Q1) only as a link; neither text names an option of `correct_inputs.py` or
  the new parts of `calibration.py`. The stub heading exists already. After Q1 and Q2 are merged nothing has to change here.

## Texts for files that this lane does not own
- `references/ml-analysis.md`, row "Mass sculpting and decorrelation; ...": add "training labels from data (contaminated samples, sWeights, tag and
  probe)". About 70 bytes; the file is under the limit of G7.
- `references/ml-analysis-training-and-data.md`, CWoLa entry: link to "Contaminated control samples" for the efficiencies.

## Found on the way, not repaired
- `sweights` in `adapters/unbinned-fit/assets/unbinned_fit.py` asks for Newton steps below 1e-12 (relative) and did not end for 2 of 8 samples of
  1,000,000 events (none of 40 samples up to 500,000). It fails with a message, so no wrong result. Owner: hep-statistics.
- `make_grouped_splits.py`: a manifest of random groups has no record `assignment`, so `--extend` needs `--folds` again; the page says so.

## Limits of the study
- One toy (four Gaussian features), one BDT setting without a search. The order of the ways to train with sWeights depends on how the background looks; the
  page says for which background it was measured.

## Size of the decorrelation page
- 26,265 bytes with this section, above the soft limit of 24,576 of `reference_inventory.py` (a warning, no gate); the section of Q1 adds about 10 KB. A
  page of its own for "Correcting simulated inputs to data" and "Training labels from data" would solve it, but the headings are fixed by the
  interfaces. Decision of the orchestrator, for T9.
