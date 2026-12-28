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
  the sculpting afterwards with the signed weights. Implementation: `assets/hep_losses.py` (`disco_penalty`).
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
  the grid (declare it as the training domain).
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
   model and the tool does not look for its training events: score the test part of the split, or an independent sample, and
   normalize the weights to it. Choose the bin edges on the nominal scores: scores follow the class ratio of the training
   weights and may fill only a small part of 0 to 1.
2. **Say which events a varied sample holds.** `same-events`: the same simulated events with changed inputs.
   `independent`: another production, such as a second generator. There is no default, because two productions often
   number their events alike, and equal ids would then pass for shared events. A shared event must keep its label and its
   fold (the model that scores it): a changed label is refused when its old or its new sample is in `acts_on`. When the nominal
   files use the same ids in several samples, and one shared id is enough, a changed label cannot be told from one event that
   leaves the selection and another one that enters it. The tool then takes them as different events and only warns with their
   number, although the templates are wrong if labels did change. Give the ids a prefix per file: that makes the check exact.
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
   stdout and stores in no file, so keep that output), and bins that up and down move the same way (`same_direction`):
   that is no ±1σ pair, and the origin of the source has to explain it. `largest_relative_bin_shift` puts the sources to which the
   classifier reacts most first. A shift below its own error is compatible with MC noise, and may still be real; more
   simulation or smoothing tells, not a fit.
   `training_domain` counts the selected events flagged as outside the training domain, not flagged, and not checked; by
   default the full domain model checks only part of a sample, so zero flagged events say nothing about those not checked.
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

In preparation: `<plugin root>/skills/hep-ml/scripts/correct_inputs.py` corrects simulated features to a control sample in data. Until it is built, a valid call returns `incomplete`.

## Training labels from data

Training on data avoids the mismodelling of simulation, but the labels are then not truth. Three sources are in use. Each rests on a
condition that can be checked, and each has a number that must not be read off the labelled samples. The trainers need no option for it:
label and weight are columns of the table. When simulation truth is the better choice: [data-strategy.md](data-strategy.md), "Which labels".

| Source of the labels | Condition | Without further input it does not give |
| --- | --- | --- |
| Two control samples, each enriched in one class | The same two classes in both, each with the same feature distributions in both | Efficiencies, probabilities, density ratios: they need the purities |
| sWeights from a fit of one variable, usually a mass | In every component of the fit, the features are independent of that variable | Anything, if the condition fails: a larger uncertainty does not repair it |
| Tag and probe | In each class, the inputs of the probe are independent of the tag | The performance at other kinematics or occupancy than that of the probes |

For all three: the fitted mass and everything computed from the tag are no features; the split keeps all candidates of one event, both
probes included, on one side; the performance is measured on events that no training step used; blinding holds as for every training on data
([ml-analysis-training-and-data.md](ml-analysis-training-and-data.md), "Training on data and blinding"). The numbers below are from
synthetic samples: four Gaussian features, two classes, best possible AUC 0.841, `train_bdt.py` with 200 trees of depth 3, judged on pure
events; mean and standard deviation over ten samples.

### Contaminated control samples

Let c1 be the fraction of class two in sample one, and c2 the fraction of class one in sample two. With the pure density ratio L the samples
have the ratio `((1 - c1) L + c1) / (c2 L + 1 - c2)`, which rises with L as long as c1 + c2 < 1. So the best classifier of the two samples
ranks events as the best classifier of the two classes does (CWoLa: Metodiev, Nachman, Thaler, JHEP 10 (2017) 174, arXiv:1708.02949, theorem
1, read 2026-12-28). Train on the sample labels as they are. The theorem holds for two classes and unlimited statistics. What is lost with
real samples:

| Contamination of each sample | AUC, 2,000 events per sample | AUC, 20,000 events per sample |
| --- | --- | --- |
| none | 0.821 ± 0.002 | 0.837 ± 0.001 |
| 10% | 0.806 ± 0.004 | 0.834 ± 0.001 |
| 30% | 0.740 ± 0.010 | 0.817 ± 0.002 |

**Prefer purity to size:** in this toy, 20,000 events with 30% contamination were worth no more than 2,000 pure ones.

**Efficiencies are wrong until corrected.** If a cut keeps the fractions e1 and e2 of the two samples, the classes have

```
eff_one = ((1 - c2) * e1 - c1 * e2) / (1 - c1 - c2)
eff_two = ((1 - c1) * e2 - c2 * e1) / (1 - c1 - c2)
```

| True efficiency, class one and two | Read off at c1 = c2 = 10% | Rejection of class two, true and read off |
| --- | --- | --- |
| 0.70 and 0.10 | 0.640 and 0.160 | 10 and 6.3 |
| 0.70 and 0.01 | 0.631 and 0.079 | 100 and 12.7 |

- **The purity is a systematic uncertainty.** With D = 1 - c1 - c2 and d = eff_one - eff_two, an error of c1 changes eff_one by (1 - c2) d /
  D and eff_two by -c2 d / D per unit; an error of c2 changes eff_one by c1 d / D and eff_two by -(1 - c1) d / D. A small eff_two therefore
  needs c2 to much better than eff_two / eff_one: with 0.70 and 0.01, an error of 0.01 on c2 is an error of about 0.008 on eff_two. If c2 is
  not known that well, quote no rejection from this sample.
- **If only a limit c on the contamination is known,** and nothing about the contaminant, the true efficiency lies between (e1 - c) /
  (1 - c) and e1 / (1 - c), cut to 0 and 1.
- **Test the condition:** repeat the correction with a tighter or looser selection of the samples, of another purity. The corrected
  efficiencies must agree. The condition fails for a third kind of event in one sample, and for a control sample whose own selection cuts on
  the features. The training then also learns the contaminant; see the second row of the table on sWeights.
- **Purity that varies with a feature** such as pT is learned as if it separated the classes. With c1 rising from 5% to 45% over a feature
  that does not separate, c2 = 5%, the AUC of the best possible classifier of the samples fell from 0.842 to 0.838. Train without that
  feature, or judge and cut in bins of it: inside a bin the order is right.
- **The output is no probability of a class.** For samples of equal size it stays between c1 / (1 + c1 - c2) and (1 - c1) / (1 - c1 + c2),
  here 0.1 and 0.9. Do not use it as a density ratio.

### sWeights as training weights

The weights belong to hep-statistics
([likelihood-fitting.md](../../hep-statistics/references/likelihood-fitting.md#weighted-unbinned-fits-and-sweights)).
`<plugin root>/skills/hep-statistics/scripts/sweighted_fit.py` states the conditions and tests them for one variable; the function
`sweights` in `<plugin root>/adapters/unbinned-fit/assets/unbinned_fit.py` returns the weights per event from the fitted densities.

**1. Test the independence, in every component.** Absence of a linear correlation is not enough (Dembinski et al., NIM A 1040 (2022) 167270,
arXiv:2112.04574, sec. II, read 2026-12-28). For the background, take the sidebands in data; write the low and the high one to two tables,
then the halves near to and far from the peak:

```
python3 <plugin root>/skills/hep-ml/scripts/domain_shift_report.py --reference sideband_low.csv --target sideband_high.csv \
  --features x0,x1,x2,x3 --control-sample "sidebands, low against high mass" --alpha 0.01
python3 <plugin root>/skills/hep-ml/scripts/domain_shift_report.py --reference sideband_near.csv --target sideband_far.csv \
  --features x0,x1,x2,x3 --control-sample "sidebands, near against far" --alpha 0.01
```

Repeat both with simulated signal, split at the peak. Exit code 1 means that a dependence was found: do not use the sWeights with these
features. With 2,000 sideband events and one feature correlated to 0.2 with the mass, the calls found a linear dependence in 100 of 100 toys
by the first call (6 of 100 by the second) and one symmetric about the peak in 100 of 100 by the second (2 of 100 by the first), so both are
needed. 8 of 200 toys without dependence were flagged by one of the two. Exit code 0 is no proof: small samples hide a dependence; the
background under the peak is not seen; and a dependence that shows only in the relation of several features can be missed
([robustness-and-distribution-shift.md](robustness-and-distribution-shift.md)). With very many events the calls also find dependences too
small to matter; then show by simulation what they do to the final efficiency. For scale: in that toy a background feature with a symmetric
dependence of this size moved the sWeighted mean of the signal by 0.08 standard deviations. If the test fails, remove the feature, fit in
bins of the variable that causes the dependence (often pT), or use the generalized weights of the paper above.

**2. Train without |w|.** Some sWeights are negative by construction, and a flexible model can make the loss arbitrarily low on such events.
The mean sWeight at given features is the probability of the signal there (Borisyak, Kazeev, J. Phys. Conf. Ser. 1525 (2020) 012088,
arXiv:1912.02590, eqs. 5 to 7, read 2026-12-28), so it can be learned first and used as a weight that is not negative. Compared for two
samples of 20,000 events, each half signal and half background, where the background of each sample resembles the other class and differs
from both in one feature that does not separate them (37% of the sWeights are negative):

| Training | AUC between the pure classes |
| --- | --- |
| True labels | 0.835 ± 0.001 |
| Sample as label, sWeights ignored | 0.653 ± 0.002 |
| the same, only events in the mass window | 0.798 ± 0.003 |
| `abs-train-signed-eval` | 0.753 ± 0.002 |
| `drop` | 0.798 ± 0.002 |
| `resample` | 0.832 ± 0.001 |
| Averaged sWeights | 0.831 ± 0.001 |

- **Default: `--negative-weights resample`** with `resample_scale`; one step, and as good here as the averaged weights. It needs continuous
  features. With a few integer features many events coincide, and `cell_resample` can then leave negative weights in place (`train_bdt.py`
  ends as `incomplete`): use the averaged weights instead.
- **Averaged weights:** for each of the two samples run `train_bdt.py` with `"task": "regression"`, `"objective": "rmse"`, the sWeight as
  `label`, a column of ones as `weight` and the same features as the classifier, never the fitted variable. The column `prediction` of
  `scores.csv`, limited to 0 to 1, is the training weight of the classifier (19% of the predictions lay outside and were set to the limit;
  report the share). Ignore the response and resolution that the regression prints: they are ratios to the target, which here is a weight
  and no truth, and with signed weights they use |w|.
- **A mass window is enough when its background is harmless.** In the toy 83% of its events are signal, and the background still cost 0.037
  in AUC. On calibration samples of muons and pions, ignoring the sWeights altogether "also yields good results" (same paper, sec. 4). So
  train the window first, and keep the weights only if they win on the same test events.
- **Evaluate with the signed sWeights,** never with |w| or the averaged ones: efficiency = Σ_pass w / Σ w. Its uncertainty contains that of
  the fit; repeat fit, weights and efficiency on resampled events (hep-statistics). Keep a test sample out of both training steps.

### Tag and probe

The resonance and the tag give the class, and the probe gives the inputs. Leaving the inputs out of the probe selection is not sufficient: a
trigger that used them has already selected the probes. Require that the trigger did not use the inputs, or that the tag fired it
<!-- example: source citation -->(LHCb, EPJ Tech. Instrum. 6 (2019) 1, arXiv:1803.00824, sec. 3, read 2026-12-28)<!-- /example -->. Tag and
probe also share the event: occupancy, period, detector region and, for close pairs, clusters. **Compare the probes of tight and of loose
tags, separately for each class,** in simulation with truth and, where both parts are pure enough, in data:

```
python3 <plugin root>/skills/hep-ml/scripts/domain_shift_report.py --reference probes_tight_tag.csv --target probes_loose_tag.csv \
  --features x0,x1,x2,x3 --control-sample "probes of one class, tight against loose tag" --alpha 0.01
```

- With 2,000 probes and a hidden variable that enters the tag quality and one input (correlations 0.6 and 0.4), the call found the link in
  100 of 100 toys; it flagged 2 of 200 toys without a link.
- Never pool the classes: a looser tag has another purity, and the purity alone makes the samples differ. The pooled call flagged 100 of 100
  toys that had no link (purity 95% and 70%).
- If a link is found, remove its cause: a minimum distance between tag and probe, or equal distributions of the common variable (occupancy,
  period) in both classes by weights. Then test again.
- Probes have their own kinematics. Weight both classes to one spectrum in pT and angle for the training, so that the spectrum does not
  become a feature, and measure the efficiency in bins of these variables. Weights from background subtraction follow the rules for sWeights
  above.
