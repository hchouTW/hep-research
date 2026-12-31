# Decorrelation, systematic-aware training and simulation-to-data differences

Part of [ml-analysis.md](ml-analysis.md), the hep-ml entry reference for machine learning in an analysis
(read its splits and metrics first). Citations give arXiv identifiers looked up on INSPIRE-HEP or arXiv on
2026-10-13; they point to the method, not to a validated recipe for any experiment.

## Mass sculpting and decorrelation

If the analysis fits a spectrum (mass, or another variable used for background estimation such as an ABCD plane), a
score correlated with that variable sculpts the background after a cut. A smooth falling spectrum can turn into a
peak.

**Diagnose first.** For background events, compare the mass distribution passing and failing a score cut at fixed
ε_S. Report the Jensen–Shannon divergence (`assets/hep_metrics.py`: `mass_sculpting_jsd`) and plot 1/JSD against
1/ε_B. Higher 1/JSD at equal rejection is better. Do this per score category and on independent samples.

The binned JSD is biased upward by statistical fluctuations, increasingly so with more bins and fewer passing events.
At tight working points 1/JSD then measures MC statistics, not sculpting. Compare at fixed binning, and quote the
statistical baseline next to each value: the JSD between two random halves of the failing sample (`baseline=True`).

**Methods**, each a trade-off between rejection and decorrelation:

- **Decorrelated taggers (DDT):** a transformation of a substructure variable that flattens its dependence on a
  scaling variable such as ρ′ (Dolen et al., JHEP 05 (2016) 156, arXiv:1603.00027). Simple and transparent; later
  uses build the correction as a map in (ρ, pT) rather than in one variable (`unverified`: no opened source cited for
  the two-dimensional maps).
- **Planing:** reweight the training samples so signal and background have the same mass distribution. This removes
  mass as a direct discriminant, but does not guarantee independence through correlated features (Chang, Cohen,
  Ostdiek, PRD 97 (2018) 056009, arXiv:1709.10106).
- **Adversarial:** an adversary predicts the mass from the score, and the classifier is penalized for its success
  (Louppe, Kagan, Cranmer, arXiv:1611.01046, NeurIPS 2017). Powerful, but training is unstable and sensitive to the
  adversary's capacity and to λ.
- **DisCo:** add λ·dCor²(score, mass) computed on background events in each batch. It is a differentiable,
  non-adversarial single-objective penalty, typically much more stable than adversarial training (Kasieczka & Shih,
  PRL 125 (2020) 122001, arXiv:2001.05310). Cost is O(B²) per batch, the penalty needs batches of several hundred
  events, and it should be computed in float32 even under mixed precision ([mixed-precision.md](mixed-precision.md)). Use |w| inside the penalty; distance
  correlation is not defined for signed weights. Training on |w| decorrelates the |w|-weighted background, so check
  the sculpting afterwards with the signed weights. In the trainer:
  `assets/train_classifier.py --disco-lambda LAMBDA --protected-column mass`, which also trains the reference without the penalty; the
  penalty alone is `disco_penalty` in `assets/hep_losses.py`.
- **Moment decomposition (MoDe):** constrains the score's conditional distribution to a chosen order in mass (flat,
  linear, ...). This allows controlled rather than zero dependence (Kitouni et al., JHEP 04 (2021) 070,
  arXiv:2010.09745).

Validate the background parameterization in each score category after decorrelation. Using an adversarial or DisCo
objective does not itself establish independence; the measured sculpting on independent samples does.

## Parameterized and systematic-aware training

- **Parameterized networks:** feed the physics parameter θ (a mass hypothesis, a coupling) as an input and train over
  a grid of θ. One network then interpolates between grid points (Baldi et al., EPJC 76 (2016) 235,
  arXiv:1601.07913). Background events have no θ: assign each one a θ drawn from the signal training distribution,
  otherwise θ itself identifies the class. Validate at θ points held out from training, and never extrapolate beyond
  the grid (declare it as the training domain). `assets/train_classifier.py --parameter-columns NAME` draws the background
  parameters, reports the AUC per grid point and records the range, which `assets/inference.py` checks.
- **Nuisance-aware training:**
  - **Augmentation:** train on systematic variations so the score is less sensitive to them.
  - **Parameterization:** give the nuisance ν as an input, for later profiling.
  - **Adversarial pivoting:** make the score invariant to ν (the original use case of the Louppe et al. pivot).
  Lower sensitivity to a nuisance is not automatically better, because data can constrain the nuisance in the fit.
  Judge on the expected total uncertainty of the parameter of interest.
- **Inference-aware objectives:** optimize the expected uncertainty of the parameter of interest, nuisances included,
  through a differentiable approximation of the likelihood. Examples are INFERNO (De Castro & Dorigo, CPC 244 (2019)
  170, arXiv:1806.04743) and neos (Simpson & Heinrich, arXiv:2203.05570). The statistical model they approximate
  must match the final one; hand the final evaluation to hep-statistics.

## Simulation-to-data differences

A model trained on simulation is applied to data whose input distributions differ. The robustness questions are in
[robustness-and-distribution-shift.md](robustness-and-distribution-shift.md). The HEP methods are:

- **Measure, don't assume:** compare score distributions in data and simulation in signal-depleted control regions,
  per period and kinematic bin, with the inputs' systematic variations propagated through the frozen network.
- **Scale factors:** measure the efficiency of the working point in data and simulation on a control sample
  (tag-and-probe or a pure selection). Apply the ratio, binned in the variables it depends on, as a correction with
  uncertainty. A continuous score needs a shape calibration (per-score-bin factors or an iterative fit) rather than
  one factor. The measurement itself is hep-detector's (tag-and-probe, efficiency); the requirement to do it is
  this skill's.
- **Classifier reweighting (DCTR-type):** train a classifier between simulation and data (or between two generator
  setups) in a control region, then reweight the simulation with w = f/(1−f) (Andreassen & Nachman, PRD 101 (2020)
  091901, arXiv:1907.08209). That form holds for equal total training weight per class. Otherwise multiply by
  Σw_sim/Σw_data, or apply the odds correction above. Before using it:
  - calibrate f;
  - renormalize the weights, and report any clipping of large weights with its effect;
  - check that signal contamination of the control region is negligible;
  - report the effective sample size after reweighting;
  - state the extrapolation from the control region to the signal region, which is an assumption, not a result.
- **Domain-adversarial training:** makes the representation indistinguishable between simulation and data (Ganin et
  al., arXiv:1505.07818). It can hide a real mismodeling and puts data into the training. It still needs the
  control-region validation above and must respect blinding: no signal-region data in training.

## Systematic variations as templates

When the score is the fitted observable, every systematic source needs varied score templates. The tool is
`<plugin root>/skills/hep-ml/scripts/score_systematics.py` (configuration keys in `--help`); it writes the templates and
the error of every difference. The fit, smoothing and pruning are hep-statistics'.

1. **Score each variation again with the same frozen model** (`scripts/apply_bdt.py`, `assets/inference.py`), keeping
   label, weight and weight variations with `--keep-columns`. A shifted energy scale moves events between score bins; a
   weight cannot describe that. Only sources that change weights and nothing else (pileup, efficiency corrections)
   are weight columns of the nominal sample. Samples that differ in model hash, calibration or fold rule are refused.
   No event may be scored by a model that was trained on it, in the nominal or in a varied sample. `apply_bdt.py` with
   `own-fold` ensures this, so the training events of a cross-trained BDT can be used. A network of `inference.py` has one
   model: score the test part of the split, or an independent sample, and normalize the weights to it. `inference.py` compares the
   ids with the split manifest of the training and counts training, validation, test and unlisted events (`training_events` in its output and in
   the sidecar); this tool warns when a file with such events, or one that was not checked, enters a template. Choose the bin edges on the nominal scores: scores follow the class ratio of the training
   weights and may fill only a small part of 0 to 1.
2. **Say which events a varied sample holds.** `same-events`: the same simulated events with changed inputs.
   `independent`: another production, such as a second generator. There is no default, because two productions often
   number their events alike, and equal ids would then pass for shared events. A shared event must keep its label and its
   fold (the model that scores it): a changed label is refused when its old or its new sample is in `acts_on`. When the nominal
   files use the same ids in several samples, and one shared id is enough, a changed label cannot be told from one event that
   leaves the selection and another one that enters it. The tool then takes them as different events and only warns, with
   the two samples, the number of such ids and how many left and entered, although the templates are wrong if labels did change.
   It is silent about labels changed from a sample that has no row in the varied files, because files with only some of the
   samples are allowed: look at `only_varied` in the diagnostics. A prefix per file for the ids makes the check exact.
3. **Read the errors.** The MC error of a shift is not that of two independent histograms. With the change
   d = w(varied) − w(nominal) of one event in one bin, its variance is Σd²:

   | Event | Adds to the variance of the shift |
   | --- | --- |
   | Shared, same bin | (w′ − w)², zero for an unchanged weight |
   | Shared, changes bin | w² in the old bin, w′² in the new one |
   | In one sample only, or independent | its own w² |

   Several rows of one collision (jets, counter-events of an NLO generator) fluctuate together: name the collision in
   `group_column`, and d is summed per collision before squaring. Equal group values in two samples are different
   collisions, as in separate productions that number their events alike. If one collision has rows in several samples
   (jets of different flavour), set `"groups_span_samples": true`. Weights keep their sign.
4. **Look at the diagnostics** per variation and sample: yield change, largest bin shift over its MC error, events that
   changed bin, change of the working-point efficiency (`working_point`: the `score_cut` that `train_bdt.py` prints on
   stdout and stores in no file, so keep that output; it is a cut on the raw `score`, and the tool applies it to that column also when the
   templates use `calibrated_score`, unless `working_point_column` names another one), and bins that up and down move the same way (`same_direction`):
   that is no ±1σ pair, and the origin of the source has to explain it. `largest_relative_bin_shift` puts the sources to which the
   classifier reacts most first. A shift below its own error is compatible with MC noise, and may still be real; more
   simulation or smoothing tells, not a fit.
   `training_domain` counts the selected events flagged as outside the training domain, not flagged, and not checked; by
   default the full domain model checks only part of a sample, so zero flagged events say nothing about those not checked.
   `warnings` repeats what the calibration file said about its map when a calibrated column is used, and `input_status_labels` has the labels of
   the samples, of the training run and of the calibration.
   Form no rate from these counts: every event outside a feature range is flagged, whether the full model checked it or not.
   The rate of the full model is `domain.full_model.flagged / domain.full_model.checked` in the sidecar of a scored sample of
   `apply_bdt.py`. If `domain.full_model.checked` is 0 there, only the feature ranges were compared, and the tool warns.

**Outputs**

| File | Content |
| --- | --- |
| `workspace.json` | HistFactory JSON for pyhf. A source that moves signal and background is one parameter. The MC error of all samples is one `staterror`; it describes the nominal templates, not the noise of the shifts |
| `shape_limit_input.json` | Input of `<plugin root>/skills/hep-statistics/scripts/syst_templates.py`. Written only when every source moves signal or background but not both and the size limits hold; otherwise the summary gives the reasons |
| `template_summary.json` | Bins, templates, errors, diagnostics, hashes, defaults taken |

Neither file holds observed counts. The observations are the expected sum, labelled Asimov, and `n` of the second file is
that sum rounded: use `--compare-on asimov`, the default there. Data are filled in after unblinding.

**Normalization and interpolation.** A `histosys` holds the whole shift, the change of the total yield included, and adds it.
A yield change of ±30% therefore gives 10% of the yield at θ = −3 and a negative one at −4, where a multiplicative term
(`normsys`) stays positive. Split a large normalization effect off as a source of its own `[Proposal]`. pyhf reads
`histosys` with `code4p`; the key `interpolation` applies to the shape-limit input only.

**One-sided variations** get `lo_data` equal to the nominal and the mark `two_point`; nothing is mirrored. If a symmetric
effect is justified, then in this order:

1. `syst_templates.py symmetrize --method mirror-up`, with the declaration `symmetric-effect`;
2. set `down_err` of the result to the values under `set_after_mirror_up` in the summary, because the mirrored side has the
   same MC error;
3. `syst_templates.py smooth`.

`smooth` needs an error above zero in every bin. A bin that no event enters or leaves has none; such a variation is marked
`not-smoothable` and should be used as it is, or with wider bins. `smooth` also takes the bins as independent, while
migration makes neighbouring shifts anticorrelated.

**When the shape-limit input is not written**, usually because a source moves signal and background, `syst_templates.py`
cannot read the set: its `positivity`, `symmetrize`, `smooth` and `prune` take that file only. Nor does anything that they
make return to `workspace.json` by itself. The route for such a source:

1. Run the tool once per sample, with only this source and `"acts_on"` set to that sample. Each run writes a shape-limit
   input. Several background samples need one run each, with the others in `other_labels`: the file holds their sum.
2. Treat each file with `symmetrize` and `smooth`, with the same method and settings for all samples. Without smoothing, a
   mirrored side is 2 × nominal − `hi_data`.
3. Enter `up` and `down` of the results as `hi_data` and `lo_data` of the modifier with this name in the same samples of the
   first `workspace.json`. The common name keeps it one parameter. Record the change; the summary still describes the
   untreated templates.
4. Check the positivity of the edited model with `expected_actualdata` of pyhf. Pruning needs a fit of the full model with and
   without the source.

**Low counts and signed weights.** A negative content, or a bin with nothing expected, nominal or varied, is refused and never
clipped. So is a bin without background in the nominal: zero simulated events do not mean zero background, and `staterror`
has no uncertainty there. Merge bins or simulate more; `"empty_background": "allow"` is for a background that is known to
vanish. Bins with a relative MC error above 20% `[Proposal]` give a warning, because a Gaussian term is then a poor description.

**Contents that reach zero.** Between and beyond the templates a content can fall to zero, also inside |θ| < 1, where `code4p` is a
polynomial: a one-sided source that raises a bin to 18 times its content gives zero at θ = −0.18.

- *Checked*, for every sample and bin, with `code4p` up to |θ| = 5 in steps of 0.01: each source alone, and all sources at one
  common |θ| with the worst sign of each. `zero_contents` in the summary lists every case; the worst ones are warnings, no
  refusal.
- *Not checked*: sources at different |θ| (one source far out and the others at zero is covered by the first check), the
  strength and the `staterror` parameters.
- *What to do*: merge bins; split off the normalization; or restrict the parameter, for example with
  `{"name": "scale", "bounds": [[-2, 2]]}` in `parameters` of the measurement in `workspace.json`. A bound is a choice to be
  reported, and a fit that ends on it is no result.

## Correcting simulated inputs to data

When the inputs of a classifier are mismodelled, there are three ways to correct simulation. They answer different questions,
and only the third one changes the inputs.

| | Event weights (above: classifier reweighting) | Scale factors of a working point | Corrected input values |
| --- | --- | --- | --- |
| Changes | weight of the event | weight of selected and rejected events | the values of the features, per object |
| Keeps | all values and their relations inside the event | the score and its inputs | event weights and yields, the rank of an object among its equals (same conditions and earlier features) |
| Can not fix | values that simulation does not produce; the effective sample size falls | the shape of the score, other cuts, correlations with other variables | relations with variables outside the chain; anything the control sample does not show |
| Uncertainty enters as | alternative weights | the error of the factor, per bin | replicas of the correction, plus the non-closure in a second sample |
| Use when | the event kinematics or the composition are wrong | one fixed cut is used | the score is used as a shape, or in a cut that may still move |

**Chained quantile regression** replaces a value y by Q_data(F_sim(y | c) | c): the value that has the same rank in data, at equal
conditions c (kinematics, pileup). The features form a chain, and each one is also conditional on those before it, so that
correlations are corrected as well. A Higgs-to-two-photons analysis used it for the shower-shape and isolation inputs of its photon identification, derived with
tag-and-probe electrons from Z → ee and 21 quantile BDTs per variable (arXiv:2208.12279, Section 4.2.3; the chain of regressors
goes back to arXiv:1211.6581). **Normalizing flows** do the same for all features at once: a flow with a boolean condition is trained on
simulation and data, and its inverse is evaluated with the condition switched (Daumann et al., Comput. Softw. Big Sci. 8 (2024) 15,
arXiv:2403.18582). They need no order of the features, but a deep-learning training and a smoothing of
discontinuous features. This skill has no tool for them; the checks below apply unchanged.

The tool is `<plugin root>/skills/hep-ml/scripts/correct_inputs.py` (extra `bdt`; configuration keys in `--help`).

1. **Choose the features.** Correct quantities that describe the detector response (shower shapes, isolation, hit counts). Whatever
   differs between the samples is absorbed: background, trigger effects, a selection made in one sample only, and also
   a real physics difference. The closure test can not tell these apart, because the correction is made to pass it. So never correct
   the observable, or a variable that follows the physics under study, and never use data of a blinded region.
2. **Choose the conditions.** Every variable on which the mismodelling depends and that is distributed differently where the
   correction is used. A missing one gives perfect closure in the control sample and none elsewhere.
3. **Name a validation sample** nearer to the use: other kinematics, another process, a loosened selection. The configuration
   requires it. The transfer from the control sample is an assumption, and this is its only test; it says nothing about differences
   that neither sample shows (electrons for photons). Its rows must be new: copies are refused, also in single precision, and equal ids are reported.
4. **Read both verdicts.** The correction is fitted on half of the groups (events, runs) of the control sample. Closure is measured on the
   other half and on the validation sample, never on the rows of the fit, with signed weights and at equal conditions: a second
   classifier, fitted on other rows, weights the simulation to the conditions of the data for this comparison only.
5. **Propagate the uncertainty** (below), and look at `correction_out_of_domain` in every corrected table.

| Verdict | Meaning | Exit |
| --- | --- | --- |
| `closes` | Every KS distance, every difference of a rank correlation and every declared cut is below its tolerance, its error included | 0 |
| `does-not-close` | At least one is above, its error included | 1 |
| `inconclusive` | The samples are too small for this tolerance, or simulation and data still differ in the conditions. This is no agreement | 3 |

**How many rows a tolerance needs.** Share of 200 synthetic experiments with verdict `closes` (two continuous features, two conditions, rows
per sample before the split, the same number as `ks` and `correlation` tolerance; no false `closes` occurred in any of them). This is the verdict of
the held-out half alone. The tool closes only when the validation sample closes too, which happens less often:

| Rows, weights | tolerance 0.03 | 0.05 | 0.07 | 0.10 | true largest difference after the correction (median; 95% below) |
| --- | --- | --- | --- | --- | --- |
| 2,000, equal | 0 | 0 | 0 | 1% | 0.060; 0.104 |
| 10,000, equal | 0 | 8% | 49% | 93% | 0.025; 0.046 |
| 10,000, 20% negative | 0 | 0 | 7% | 62% | 0.028; 0.050 |
| 40,000, equal | 25% | 97% | 100% | 100% | 0.013; 0.025 |
| 40,000, 20% negative | 1% | 71% | 97% | 100% | 0.015; 0.026 |

In 1,000 toys per case, a difference exactly at the tolerance was called `closes` in at most 5.5% and `does-not-close` in at most 3.2%;
a difference of twice the tolerance was never missed as `closes` in more than 0.1%, but often ended `inconclusive`. Groups that share an offset, more features and
spread weights cost further rows. Set the tolerance by the effect
on the result, before the run; loosening it until the verdict is `closes` makes the verdict worthless.

**What the verdict does not see: tails and narrow structures.** A KS tolerance d allows an absolute error d on the efficiency of any cut on one
feature. Example: 40,000 rows, tolerance 0.05, and 2% of the validation data in a tail at y = 3 to 6 that simulation lacks. The verdict is `closes` (KS
0.025, upper bound 0.030), while the cut y > 3.2 keeps 0.0034 of the corrected simulation and 0.0214 of the data, a factor of 6. A narrow bump
with 3% of the rows closes as well (KS 0.020). So d must be well below the efficiency of your tightest cut. If it can not be, name the cut:
`"cuts": [{"name": "tight", "above": {"y": 3.2}, "tolerance": 0.002}]` compares the share of rows that pass, in both samples, with an absolute
tolerance of its own. Of 40,000 rows 20,000 are judged; at an efficiency of 0.0034 the error alone then
adds 0.001 to the bound, so a tolerance of 0.001 needs about four times the rows. To close, at least 25 effective
rows of each sample must pass the cut and 25 must fail it: with fewer the error is not known, and the entry stays `inconclusive`. A distance needs
25 rows that differ from the most common value of the feature, a correlation 25 rows in which both columns do. With `group_column` these rows
must come from at least 10 effective groups in the judged half (20 equal runs before the split; clearly more for a cut whose passing rows
differ from run to run). Two independent features that leave their most common value in fractions p1 and p2 of the rows need about
25/(p1 p2) judged rows per sample; with fewer, correct them in separate configurations or accept `inconclusive`. A condition that is a rare flag can therefore
block every feature: drop it, or cut on it. `reason_entry` names the columns.

**What it does not see either.** A dependence among three or more variables; differences inside a kinematic bin (name
`condition_bins` for these); and background in the data, which the correction reproduces together with the signal. Declare the fraction
f that is left in `target_background_fraction`: a KS distance to the pure sample can be larger by up to f, and the bound is widened by it.
For correlations there is no such bound. Better, subtract the background with weights. The split test of `domain_shift_report.py` is in the
report too, without a part in the verdict: with enough rows it finds any imperfect correction. With groups in both tables `same_group_kind` tells it whether
they are one kind of thing. By default they are if both tables name the same column; files beside runs under one name need `false`, or equal
samples can look different. Each `split_test` in the report states the value used.

**Order and kinds of features**

- *Order.* With exact quantiles every order gives a correct joint distribution, but not the same values. Errors add up along the chain: put
  first what matters most to the classifier, and compare two orders. `"chained": false` corrects each feature alone and leaves the correlations wrong.
- *Spike* (isolation of exactly zero, a default value): declare it with `spike_at`. Its fraction is corrected as well: rows
  that leave the spike, chosen at random among equals, get the values next to it, and the rank order is kept. Only one spike, at the edge of the distribution.
  The random choice weakens the relation to variables outside the chain: in a test a rank correlation of 0.755 became 0.697.
- *Bounds* (`lower`, `upper`): no corrected value crosses a declared bound. Beside a spike the bounds hold for the other values, so declare
  `"spike_at": -999, "lower": 0` for a default beside positive values. Without a declaration a tail can go negative.
- *Integer* features are smeared over their unit interval, corrected and rounded. With few possible values an error stays that more rows do not remove,
  because the distribution is interpolated between 21 levels: for a count from 0 to 3 (binomial, p from 0.5 to 0.7) the probability of 0 came out as
  0.045 for a true 0.027, and as 0.030 with `"quantile_levels": 99`. Raise the levels for such features and look at their KS distance.
- Random numbers follow `id_column`, not the order of the rows, so a variation of the same events moves the same rows. A value repeated by more than 1% of the
  control or validation rows is refused unless declared. Repeated values apart from the others, such as a few -999, are corrected like measured values
  and named in one warning per column, also for `--apply` tables: read these.
- Use only stored corrections from a source you trust: the hashes find damage, not intent, and a forged tree file can crash xgboost.
- *Data are never corrected.* The map leads from simulation to data; applied to data it would move them away from themselves and count the
  difference twice. The tool refuses the files given as data; it can not recognise other data files.
- *Relations between features* that hold by construction (one isolation sum is never below another) are not kept. Correct the
  difference as a feature of its own, with `"lower": 0`.
- *Negative weights* are refused unless `"negative_weights": "average"` is set. Training then uses the regression of the signed weight on the conditions and
  features, which keeps the density (the idea of neural resampling, Nachman and Thaler, PRD 102 (2020) 076004,
  arXiv:2007.11586). This also covers sWeights and a subtracted background. Training on |w| would correct to another distribution.

**Uncertainty of the correction**

1. *Statistical:* `replicas` refits on resampled groups of the derivation half. Every corrected table is also written once per replica, with
   the same columns. Score each one with the frozen model; the standard deviation of the final result over the replicas is the uncertainty. The
   errors of single rows are strongly correlated and must not be added in quadrature.
2. *Transfer and method:* the non-closure of the validation sample, propagated to the result; the difference between two orders of the chain or two control
   samples. A `closes` bounds each distance by the tolerance, so an effect of that size stays possible.
3. *Extrapolation:* rows outside the conditions or features of the control sample are corrected with the nearest trees and flagged. Give them
   an uncertainty as large as the correction, or extend the control sample `[Proposal]`.

A classifier trained on corrected simulation needs the correction to be made on rows that it is not tested on, and its efficiency in data still
has to be measured (scale factors above): closure of the inputs is no measurement of an efficiency.

## Training labels from data

Training on data avoids the mismodelling of simulation, but the labels are then not truth. The rules, the commands for the checks and
measured examples are in [data-strategy.md](data-strategy.md), "Training labels from data". The main ones:

- **Two control samples of different purity:** train on the sample labels as they are. The order of the events is that of the pure classes when both
  samples hold the same two classes with the same feature distributions, and the contaminations add up to less than one. Efficiencies read off the samples are wrong until they are corrected with the purities.
- **sWeights:** only when the features are independent of the fitted variable in every component of the fit; test this first. Train with
  averaged weights, never with |w|, and evaluate with the signed ones.
- **Tag and probe:** test inside each class whether the inputs of the probe depend on the quality of the tag, with tables that share no event.
- **Always:** the fitted mass and everything computed from the tag are no features; all candidates of one event stay on one side of the split.
