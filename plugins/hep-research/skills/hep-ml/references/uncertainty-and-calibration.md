# Uncertainty and Calibration Reference

Whether a model's confidence and predictive uncertainty can be trusted as stated, a question separate from accuracy.
Metrics: [evaluation-metrics.md](evaluation-metrics.md); behaviour under shift:
[robustness-and-distribution-shift.md](robustness-and-distribution-shift.md). (Predictive calibration, not the
quantization calibration of [efficient-finetuning.md](efficient-finetuning.md).)

## Confidence is not calibration

A softmax of 0.99 means the model is confident, not that it is right 99% of the time; networks are commonly
overconfident, most of all far from the training data. Better predictive performance does not imply better
downstream inference (estimates, intervals, significance): each is a separate claim.

**Aleatoric** uncertainty (irreducible noise; a well-specified model predicts it, for example a heteroscedastic
regression) and **epistemic** uncertainty (limited data or knowledge; it must grow far from the training data, or the
estimate is untrustworthy) call for different responses; do not merge them into one number.

## Measuring calibration

NLL and the Brier score are proper scoring rules. ECE bins predictions by confidence and compares with the observed
rate: it depends on the binning, can hide miscalibration within a class or slice, says nothing about sharpness (always
predicting the base rate is "calibrated"), and has a finite-sample floor (`assets/calibration.py` reports it). Report a
reliability diagram with the scalar, per slice. With event weights, compute all of them weighted.

**Rare signals and density ratios.** ECE is an absolute difference of probabilities and vanishes with the prior: odds
wrong by a factor of 3 give about 0.16 at prior 0.5 and 2e-5 at 1e-5. There, judge the log-odds: `assets/calibration.py`
reports their bias per bin and one common offset, with uncertainties (block `log_odds`), and bases its outcome on them
below a class fraction of 1 % or with `--output-semantics density-ratio`. Two fields are called verdict.

The one at the top level says what the map did: `improved`, `worse`, `biased`, `no-op-within-floor` or `inconclusive`. `no-op-within-floor`
means that the map changed nothing that the test can see; it does not mean calibrated. `log_odds.after.verdict` (one per class with more than
two) says whether the scores are calibrated after the map: `biased`, `compatible` or `inconclusive`. A biased one is a warning with its size, also
in the calibration block and on stderr, whatever the top level says.

What to do with that warning: read the size. Exactly calibrated scores get it in about 1 % of the calls, but a fitted map has the statistical error of its
fit sample, and the test can find it. With fit and evaluation samples of equal size good maps got the warning in up to 11 % of toy samples
(temperature, Platt, vector scaling) and in 12 % to 32 % (isotonic); with a rare signal in 8 % (temperature) and 24 % (Platt). So compare the bias with
the accuracy that the analysis needs, and with the error that the fit sample gives: for the offset of a Platt or isotonic map about the
printed uncertainty times the square root of evaluation over fit events, for a temperature less, because it fits no offset (not measured for a vector map). A bias of that size is the noise of the fit, and a larger fit sample makes it go away (Platt: 10 of 300 maps, 1 of
100 with ten times the fit events). A much larger one is an error of the scores that the map cannot describe, or another class fraction.

- `inconclusive`: too few events carry the test, or it could not have found a common factor of 1.25 or a factor of 2 in
  every bin. The comment names the range and what is lacking. The map is written, not shown to be right (exit 3 with new
  options or more than two classes).
- `compatible` covers average errors of a bin down to the stated size (for the common offset with a margin set from toys, not derived), not smaller ones and not errors that cancel inside it.
- `improved` and `worse` come from the log-loss before minus after on the same events (p < 0.005 each). A map that moves every log-odds by at
  most 1e-6 (above 1: 1e-6 of its size) changes nothing. This covers the rounding of log-odds in single precision, not that of stored probabilities near 1. With 1,000 signal
  events a common error by 1.25 is called `improved` in about half of the cases, one by 1.5 nearly always.

A rare signal and classes 2 or more standard deviations apart are a trap: a few heavy background events at high score
determine a fitted offset. With 10,000 events of positive weight per class, 10 % to 20 % of the Platt maps fitted to calibrated
toy scores were really biased at a signal fraction of 1 %, and 30 % to 85 % at 0.1 % or below (separation 2 to 4). Beyond 4 it is
worse, and the evaluation sample no longer shows it: at separation 5 and 0.1 %, half of the maps had the odds of a typical
signal event wrong by more than 3.9, a tenth by more than 27.

`map_warnings` (also on stderr) says when fewer than 25 effective terms of the fit sample carry a Platt, isotonic or vector
map, and when the log-odds are biased after the map and were not found to be before it. Then keep the uncorrected scores or,
when a prior change was given, the scores with the known prior change applied, without the fitted map:
`hep_metrics.undo_prior_shift` for two classes; for more, multiply every `score_<class>` by the ratio of its class (1 if none
was given) and divide by the sum over the classes. The message adds when the evaluation sample does not decide on those
scores either. If they are biased themselves, enrich the background in the signal-like range (more events of smaller weight),
or give known class fractions with `--prior-ratio-change` (two classes) or `--class-prior-change` (more) and `--method temperature`,
which always fits a temperature on top. `inference.py` applies any map, also a biased one, repeats every warning of its file, and says it itself when an older file lacks the warning about a clear bias; `apply_bdt.py` does the same.

An offset alone is less wrong there than a Platt map, but not determined either: at 0.1 % the odds of a mean signal event
were wrong by 1.09 against 1.14 (median) at separation 3 and by 1.4 against 3.9 at 5. A temperature is better determined, but
the count does not tell its good maps from its bad ones: below 25 terms the odds were right within 5 % at separations 3 and 4
and 0.1 %, and wrong by 3 at separation 6 and 1 %. Its message says "may not". No warning does not mean that the map is right
far from the overlap of the classes, also with balanced classes: at separation 5 these odds were wrong by about 1.4 to 1.6
(median) with Platt or a temperature, and only 10 % of the maps were warned about.

Not shown: for well separated classes nearly every fitted map in the toys had a real error, so about half of the sample
types studied (most of those 4 or more standard deviations apart) had too few correct maps to say how often a correct map is
called `biased` there. For scores that are calibrated before any map that rate was measured everywhere and stayed below 2 %.

For a density ratio with more classes every pair is tested, because calibrated classes do not imply calibrated ratios.
Uncertainties take events, or the groups of `--group-col`, as independent, and are too large for samples normalized to
fixed class totals (about 2 times at a separation of 1.2 standard deviations, 1.2 times at 3). All this judges the sample
given, not the data.

## Calibration and uncertainty methods

No single technique is universally correct; match the method to what is actually
needed:

- **Temperature scaling** - a single learned scalar rescaling logits post-hoc, fit on a
  held-out set. Cheap and effective for in-distribution miscalibration; does not fix
  miscalibration under distribution shift and does not change ranking/accuracy.
- **More than two classes** - temperature or vector scaling, softmax(scale · ln p + offset) with
  one scale and offset per class (`assets/calibration.py --method vector` on `score_<class>`
  columns). Vector scaling can change the ranking and the most probable class. Judge each class
  against the rest; for a cut on p_i / (p_i + p_j) use `--working-point I/J=EFF`.
- **Deep ensembles** - train several models from different seeds/initializations;
  disagreement across members is an epistemic-uncertainty signal. Costs N times the
  training and inference compute; the seed variance already measured for
  [ablation-and-design-review.md](ablation-and-design-review.md) purposes is a
  by-product worth reusing here.
- **MC-dropout-style approximations** - keep dropout active at inference and sample
  multiple forward passes. Cheaper than a real ensemble, but the resulting uncertainty
  quality depends heavily on the dropout placement/rate used in training and is a
  weaker approximation than an ensemble; validate it against a held-out calibration
  check rather than assuming it works.
- **Predictive intervals** - report a range, not only a point estimate, when the
  downstream use consumes the spread (error propagation, decision thresholds).
  Validate empirical coverage (does the true value fall inside the interval at the
  stated rate?) rather than trusting the interval's construction.
- **Platt scaling** - a logistic fit sigmoid(a·logit + b) on the held-out sample; unlike
  temperature scaling it also fits an offset, so it can absorb a class-prior shift.
  `assets/calibration.py --method platt` (Platt's original reference is `unverified`
  here: not opened).
- **Isotonic regression** - a monotone, non-parametric map (pool-adjacent-violators);
  needs more calibration data than a one- or two-parameter fit and is the most
  optimistic when judged on its fit sample. `assets/calibration.py --method isotonic`
  (it refuses negative weights unless cells are merged).
- **Prior correction** - a classifier trained under one class ratio estimates p(s|x)
  under that ratio; `f_phys = r·f / (r·f + 1 − f)` maps it to the physics ratio
  ([ml-analysis-weights.md](ml-analysis-weights.md), "Class balancing and the prior";
  `assets/hep_metrics.py undo_prior_shift`, `calibration.py --prior-ratio-change`).
  Temperature scaling cannot do this.
- **Conformal prediction** - wraps any trained model in prediction sets that contain the
  true outcome at a chosen rate without distributional assumptions, given exchangeable
  calibration and test samples (Angelopoulos & Bates, arXiv:2107.07511, abstract, read
  2026-10-14). The guarantee is marginal and breaks under the data/simulation shift a
  physics deployment usually has; check exchangeability first.
- **Selective prediction / abstention** - allow the model to decline to predict below a
  confidence threshold. Only meaningful if the confidence used to gate is itself
  calibrated; an uncalibrated confidence produces an abstention policy that abstains on
  the wrong cases.

## When an ML uncertainty is a measurement systematic

- **A frozen score used as an observable** (a cut or a template variable) needs no
  ensemble or seed nuisance: any fixed function of the inputs is a valid observable, and
  the analysis calibrates the distribution of the score in data and simulation (its
  systematics are those of the inputs, propagated through the fixed function). Seed or
  ensemble spread measures how optimal the selection is, not a bias of the result.
- **A learned quantity used inside the likelihood** (a density ratio, a likelihood ratio,
  a posterior, a surrogate prediction) is part of the model: its training uncertainty
  (ensemble spread, finite training statistics, calibration residual) biases the result
  and must enter as a nuisance or a coverage-checked correction. Hand the treatment to
  hep-statistics ([ml-assisted-inference.md](../../hep-statistics/references/ml-assisted-inference.md)).
- **A regressed correction** (energy, momentum) carries its non-closure and the in-situ
  data/simulation scale and resolution difference as systematics
  ([multivariate-analysis-bdt-nn.md](multivariate-analysis-bdt-nn.md), "Regression targets").

## Uncertainty under distribution shift

Calibration measured in-distribution routinely fails to hold under shift, and the
failure direction is usually overconfidence, not underconfidence - a model tends to
stay confident on inputs it has never seen. Re-measure calibration on the shifted
population itself; do not extrapolate an in-distribution ECE/reliability diagram to a
claim about shifted behavior. See
[robustness-and-distribution-shift.md](robustness-and-distribution-shift.md).

## Deliverables

- Which uncertainty is being reported (aleatoric, epistemic, or both, and how they were
  separated).
- Calibration metric(s) used, with their known blind spots stated, plus a reliability
  diagram.
- Per-slice calibration, not only aggregate.
- The calibration method used (if any) and what it was validated against (a held-out
  set, not the same set it was fit on).
- Whether calibration was re-checked under the shift the deployment will actually see.
- For any downstream scientific claim: the specific downstream validation performed,
  not only the predictive-metric improvement.
