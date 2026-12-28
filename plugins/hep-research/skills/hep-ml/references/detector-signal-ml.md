# Machine Learning on Detector Signals

Learned estimators on front-end signals: waveforms, clusters of hits, the combined identification of particles. This
page covers the training side: reference to beat, inputs, labels, splits, and the uncertainty of the learned estimate.
The physics of the front end, the classical estimators and the validation of the reconstructed object are hep-detector's
([front-end electronics and signal processing](../../hep-detector/references/front-end-electronics-and-signal-processing.md),
[front-end waveform processing](../../hep-detector/references/front-end-waveform-processing.md)).

What a network shows on simulated signals holds for the simulated pulse shape, noise and channels. Label a gain that was
not repeated on recorded signals of known truth as "simulation only". This applies to every number on this page, unless
its text says "data". Statements from publications stand in marked blocks with version, place and date of reading.

## Waveforms

### The reference to beat

For one pulse of known shape and time in Gaussian noise of known covariance, the
[optimal filter](../../hep-detector/references/front-end-waveform-processing.md#amplitude-and-time-from-sampled-waveforms)
reaches the information bound: no estimator has a better amplitude resolution at equal bias. A network that seems to
beat it there has seen the truth (leakage), is compared at unequal bias (below), or faces an unfair reference. A gain is
possible where an assumption of the filter fails: overlapping pulses, unknown time or shape, saturated samples,
non-Gaussian noise. A fair reference has:

- the same samples as the network. If the network sees earlier samples, so must the filter or the template fit;
- the noise covariance of the sample under test, not of an older run or of white noise;
- free parameters where the network must cope with a variation (time, second pulse, baseline), bounded to the ranges on
  which the network was trained. A constraint against a baseline shift costs the filter noise; a network that never saw a
  shift does not pay this price and is not protected either.

| Target | Output | Reference | Result to show |
| --- | --- | --- | --- |
| Amplitude or energy | Mean and log σ | Optimal filter | Bias and resolution against amplitude |
| Time, relative to the sampling clock | Mean and log σ | Joint fit of amplitude and time; constant fraction | Bias against amplitude (time walk), resolution against amplitude and phase |
| Number of pulses | Classes 0, 1, 2, more | Template scan | Correct, merged and false extra pulses against time difference and amplitude ratio |
| Two overlapping pulses | Amplitudes and times, ordered in time | Template fit with two pulses | RMS error and bias of each amplitude against the time difference |
| Pulse-shape class | Probability | Ratio of tail to total charge | Misidentification at fixed efficiency, in bins of energy |

Where two pulses nearly coincide, their order carries no information and each output tends to the mean of the two;
report the sum there.

### Inputs

- **Pedestal.** Subtract the pedestal of the channel and period, or give the samples before the pulse and let the network
  use them. Do the same in training and in use. Vary the offset in training by its measured spread.
- **Scale.** Divide by one constant per channel, for example the noise per sample. Scaling each pulse to its own maximum
  removes the amplitude, unless the factor is an input as well.
- **Saturation.** A clipped value looks like a measured one. Add one flag per sample, and the gain range if there are
  several. Train on saturated pulses, or flag them and give no estimate; without either, neither the estimate nor its σ
  can be trusted.
- **Phase.** If the trigger or the arrival time moves against the sampling clock, draw this phase anew for every training
  pulse from its measured distribution. A network trained at one phase does not know the others.
- **Noise.** Next section.

### Noise

Train with the noise that the detector has: recorded pedestal or random-trigger traces, or Gaussian noise with their
autocorrelation, never white noise because it is simple. Add no simulated noise to a trace that already has noise
([overlay rules](../../hep-detector/references/readout-digitization-and-overlay.md#overlay-and-premixing)). A noise
trace used in training must not return in the test sample.

Synthetic pulses, `waveform_regressor.py --example noise`: a network trained on white noise and tested on noise with the
correlation 0.7 per sample. Pulse CR-(RC)⁴ with its peak at 1.8 sampling periods, 10 samples from 3 periods before the
peak, amplitudes in units of the noise per sample; mean and, in brackets, scatter of five training seeds.

| Noise of the test pulses | σ of the matched filter | σ of the filter for white noise | Network: resolution / matched filter | Network: pull width |
| --- | --- | --- | --- | --- |
| White, as in training | 0.793 | 0.793 | 1.000 (0.001) | 1.00 (0.00) |
| Correlated | 0.825 | 1.232 | 1.50 (0.03) | 1.54 (0.01) |

The network behaves like a filter with stale weights: its resolution is 50% worse than the matched filter's, and its σ is
too small by a third. Trained on the correlated noise it reaches the matched filter again (ratio 1.000 (0.001), pull
width 1.00 (0.00)). The check of the training domain does not find this error: it flags 1.8% (0.4%) of the pulses,
against about 1% by construction. So compare the autocorrelation of current pedestal data with that of training, and
retrain when the weights of the filter would be renewed.

### Labels

| Label from | Good for | Cannot teach |
| --- | --- | --- |
| Charge injection | Linearity, gain, saturation, known overlaps | The sensor's pulse shape and its fluctuations; the [injected pulse differs](../../hep-detector/references/front-end-calibration.md#calibration-of-the-electronics) from the physics pulse |
| Laser or LED | Time, relative intensity, saturation | Pulse shape and light distribution of particles; the true charge of a pulse, unless a monitor measures it |
| Test beam | Response to real particles at known energy | Other channels, angles, rates and ages of the detector; the charge of a single pulse, because the shower or the deposit fluctuates |
| Simulated pulse on recorded noise | True amplitude, time and number of pulses, any overlap | Whatever pulse shape, crosstalk or nonlinearity the simulation lacks |
| Another estimator (filter, fit) | A fast copy of it | How to remove the bias of that estimator, which is copied |

Train where the truth is known, and measure bias and resolution again on a source that was not used for training.

### Splits by run and by channel

Pulses of one run share pedestal, noise and temperature; pulses of one channel share shape and gain. These are two
questions, and each needs its own split with `make_grouped_splits.py`:

- `--group-column run`: the known channels at another time.
- `--group-column channel`: channels not seen in training. Needed whenever the network will run on more channels than it was
  trained on, or after channels were replaced.
- `--group-column run channel` answers neither: a group is then one pair, and the same channel is in training and test.
- Copies of one pulse (shifted, with new noise or new photon statistics) keep the group of the original.

Report both results side by side, next to a filter with the nominal shape and one with the constants of each channel.
Channels count as single trials: the uncertainty of the result on new channels, and of any result with few training
channels, comes from the number of channels, not of pulses. On channels not seen in training the predicted σ was
too small in a synthetic test ([Predicted uncertainty](#predicted-uncertainty)). Calibrate gain and shape per channel
first; a network does not replace that.

<!-- numbers pending: example `channels`, mixed channels next to held-out channels, with uncertainties over channels -->

### Comparing at equal bias

With squared error or a Gaussian likelihood as the loss, the ideal regressor gives the posterior mean under the spectrum
of the training sample. It shrinks towards that spectrum: large amplitudes come out too small, small ones too large.
Its spread is then smaller than that of the filter although nothing is measured better.

Flat training spectrum, distances in units of the filter's standard deviation σ_F, ideal estimator (numerical
integration; the lower edge is the mirror image):

| Bin below the upper edge | Bias | Spread of estimate − truth | Slope of the response |
| --- | --- | --- | --- |
| 0 to 1 σ_F | −0.64 | 0.56 | 0.51 |
| 1 to 2 σ_F | −0.26 | 0.75 | 0.73 |
| 2 to 3 σ_F | −0.08 | 0.90 | 0.89 |
| 3 to 4 σ_F | −0.02 | 0.97 | 0.97 |

The optimal filter has bias 0, spread 1 and slope 1 in every bin. A trained network shows the same at the edge: bias
−0.64 (0.02) and spread 0.56 (0.01) in the last bin (synthetic, `--example single-pulse`, five seeds). With a slope below
1, spread / slope is the resolution at equal bias; it does not fall below σ_F.

For a Gaussian spectrum of mean μ and width S everything is exact: slope `k = S²/(S² + σ_F²)`, bias `(k − 1)(A − μ)` at
the amplitude A, spread `k σ_F`, so spread / slope = σ_F at every amplitude. The RMS error over the whole spectrum is
`√k σ_F`, smaller than that of the filter, but only for this spectrum.

- Correct the response in bins of the true amplitude first, then compare resolutions, only at least 3 σ_F inside the
  training range. There, the network of the example has the resolution of the filter: ratio 1.000 (0.001).
- Train on a range wider than the range of use by at least 3 σ_F at each end, on a flat spectrum or with weights that
  make it flat. A steep spectrum gives a bias everywhere, not only at the edge.
- An RMS error over the training spectrum contains this effect. Never call it a resolution.
- A good pull width does not exclude the bias: over the whole sample of the example the pull has the width 1.00 (0.00).

<!-- example: source citation -->
Squared-error regression learns the posterior mean of the training sample, so a calibration made this way depends on
the training spectrum and can be biased even if the test sample has the same spectrum; resolutions are to be compared
only after calibration (R. Gambhir, B. Nachman, J. Thaler, Phys. Rev. D 106 (2022) 036011, arXiv:2205.05084v2,
eqs. 2-8 and sec. III.A, read 2026-12-28).
<!-- /example -->

### Predicted uncertainty

Let the network give a mean and log σ and train with the Gaussian likelihood. Then test σ like any other result: width
of the pull (estimate − truth) / σ and coverage of ±1 σ and ±2 σ, in bins of amplitude and of the predicted σ, separately
for saturated and overlapping pulses. A width of 1 for the whole sample can hide opposite errors.

**This σ describes pulses like those of training.** Outside the training domain it can be far too small, and no single
check finds every case:

- **Other noise:** pull width 1.54 (0.01) in the example under [Noise](#noise). Only pedestal data shows the cause.
- **Channels not seen in training:** flagging pulses outside the training domain removes the extreme pulls but does not
  restore the coverage. In one synthetic training 57.6% of the pulses that were **not** flagged lay within one σ (57.0% of
  all pulses, in single channels between 14% and 90%), instead of 68%. Measure the coverage on held-out channels, and quote
  it next to the pull width, which a few pulses can dominate.
- **Saturated pulses:** the flag per sample finds them; train with them or give no estimate.

<!-- numbers pending: example `saturation`, pull width with and without saturated pulses in training -->

The predicted σ holds the noise, not the ignorance of the network
([uncertainty and calibration](uncertainty-and-calibration.md)). If it cuts events or weights a fit, show that it orders
pulses by their true error.

<!-- example: source citation -->
- The Gaussian likelihood divides the gradient of the mean for each event by its predicted variance. Badly fitted regions
  then count less and less, and the mean can stay poor. Remedy of the authors: weight the loss of each event by σ^(2β)
  without a gradient through this factor; β = 0.5 was generally the best compromise in their tests, which hold no
  detector data (M. Seitzer et al., ICLR 2022, arXiv:2203.09168v2, secs. 3 and 4.1, read 2026-12-28). A simple check: does
  a squared-error loss reach a smaller RMS error?
- One simulated calorimeter cell with a network that predicts an uncertainty (evidential regression): the authors
  call the uncertainty consistent on average, with a Gaussian of width 0.75 fitted to the core of the pull. Its
  correlation with the actual error is weak, so it cannot be used directly to reject badly reconstructed events
  (G. Aad et al., Eur. Phys. J. C 86 (2026) 111, arXiv:2510.11469v3, sec. 4.2, read 2026-12-28).
<!-- /example -->

### Overlapping pulses

Here the single-pulse filter is no longer the best estimator, and a network may win. The reference is a template fit with
two pulses, whose amplitudes and times are free within the ranges of training. Check that the fit finds its global
minimum: a poor search makes any network look good. Show RMS error and bias against the time difference, and state the
training spectrum, because the network knows it and an unconstrained fit does not. Next to it, show how often one pulse
is called two: a network that always finds a second pulse has a perfect separation curve.

<!-- numbers pending: example `two-pulses`, network against template fit in bins of the delay; time against the time fit -->

<!-- example: source citation -->
Published comparisons, all on simulation, and what the reference was (all read 2026-12-28):

- One liquid-argon calorimeter cell at 200 collisions per crossing: standard deviation of about 80 MeV for dense and
  convolutional networks and about 90 MeV for the optimal filter. The filter used five samples from the deposit on and
  none before, the networks four and up to 28 before it; the authors find the earlier samples essential (ATLAS
  liquid-argon readout: G. Aad et al., arXiv:2510.11469v3, secs. 2, 3.2, 5, table 1, fig. 8). A filter or a fit with the
  same earlier samples is not shown.
- Cherenkov and scintillation light in crystals: a dense network against a template fit. At 10.4 MHz sampling the
  compressed networks have an error of the ratio of the two signals of 5.8%, 8.1% and 11.5% in three crystals, against
  6.1%, 6.9% and 11.4% for the fit at 3.125 GHz (L. Wu et al., arXiv:2604.26090v1, preprint, table 2). The fit uses one
  constant uncertainty for all samples (sec. 3.1) although the signal is a sum of single photons; a fit with the photon
  statistics is not shown. Each simulated event enters five times with new photon statistics (sec. 2); the text does not
  say whether these copies stay in one split.
- Overlapping silicon-photomultiplier pulses at 5 GS/s: a small convolutional network finds two peaks with more than 95%
  probability from a separation of 20 cm in the fibre (1 ns) on; at zero separation the probability is not zero either,
  because noise can make a second peak (J. Damgov et al., arXiv:2609.22269v1, preprint, secs. 4.3 and 5, fig. 11).
<!-- /example -->

### Training example

`<plugin root>/skills/hep-ml/assets/waveform_regressor.py` generates synthetic pulses (shape, noise covariance, second
pulse, saturation and channels are inputs), trains a small convolutional or dense network with a predicted uncertainty,
and compares it with the optimal filter or a template fit. It contains no detector's constants, and its results are
labelled synthetic:

    python3 "<plugin root>/skills/hep-ml/assets/waveform_regressor.py" --example noise --out-dir ml-work/noise

Repeat the examples with your own pulse shape and covariance before you choose a network. Architectures:
[sequence models](sequence-models.md); training loop: [training-loop.md](training-loop.md).

## Cluster and hit splitting

Clusters, charge sharing, position estimators and splitting at local maxima are in
[silicon hits](../../hep-detector/references/silicon-hit-reconstruction.md) and
[calorimeter clusters](../../hep-detector/references/calorimeter-cluster-reconstruction.md). A learned splitter works on the
clusters they define, in two steps:

1. **Number of particles** per cluster as a class (1, 2, 3 or more). Inputs: the charges in a fixed window around the
   centroid, cell sizes, layer, angle of incidence if known, flags for dead and saturated cells.
   - The output is a probability only for the mixture of the training sample. Particle density changes that mixture:
     correct the prior ([class balancing and the prior](ml-analysis-weights.md)) or choose the threshold from the merged and
     split rates in bins of density.
   - Say what counts as a particle: delta rays, conversions and secondaries need a rule, in training and in the test.
2. **Position** of each particle, with an uncertainty per object. One network per number of particles is the simple form.
   - Train on the true number, but test with the number that step 1 gives, because that is what the user gets.
   - Order the particles by a coordinate, or take the smallest loss over the assignments, in training and in the test alike.
   - Position regression shrinks as amplitude regression does: show the mean residual against the true position inside
     the cell. References: the eta or template method for one particle, a fit with two particles for two.

**Checks.** Pull width and coverage of the position uncertainty in bins of number of particles, cluster size, angle and
separation. Residuals of merged or wrongly split clusters are not Gaussian, and one σ per object cannot describe two peaks:
quote the coverage and the tails, or predict a binned density.

**Result.** At one working point, always together: the **merged rate** (two particles called one) against separation and
charge ratio, and the **split rate** (one particle called two) against cluster size, charge and angle. Then the effect
on tracks or showers: efficiency, duplicates, shared clusters, resolution.

**Charge of a nucleus.** A network that estimates the charge from cluster signals is judged against the likelihood of the
measured charge templates ([multisample identification](../../hep-detector/references/multisample-pid-and-reference-pdfs.md)).
Abundances differ by orders of magnitude between neighbouring charges, so a network trained on the natural mixture pulls
rare charges towards the common neighbour: train with equal weight per charge, and give the leakage from each neighbour in
bins of signal and period, measured in data with a charge tag that shares no layer with the network.

**Limits.** The network learns the charge sharing of its simulation. Radiation damage, a new bias voltage or another
sensor type changes it: hold out sensors and periods as for channels above, and retrain with the conditions. Do not trust
the predicted uncertainty outside these conditions. In data the split rate can be measured on isolated tracks, where one
particle is most likely, and the merged rate from clusters with the charge of two particles. For calorimeters, overlay two
recorded single showers at a known distance, before zero suppression.

<!-- example: source citation -->
Pixel clusters in ATLAS, connected-component clusters followed by ten small networks (ATLAS Collaboration, JINST 9 (2014)
P09009, arXiv:1406.7690v1; pages are those of the PDF; read 2026-12-28):

- One network gives the number of particles (1, 2 or 3), three the positions, six the binned densities of the
  residuals; tracking uses the square root of the second moment as σ (pp. 11-12). The authors tie the reading as a
  probability to the composition of the training sample (p. 11).
- In simulation the chosen working point splits about 71% of the two-particle clusters correctly and wrongly splits 7.5%
  of the one-particle clusters. With angles from the track the wrong splits fall by about a factor of two at 71%
  (p. 14, fig. 6).
- Delta rays are not in the training labels and contribute to the non-Gaussian tails of the residuals (p. 15).
- In data, isolated muons from Z decays show a resolution of the impact parameter better by 7% along the beam and 3%
  across it than with the former clustering. The residuals in data and simulation differ in the longitudinal direction,
  most likely because of the model of charge sharing (pp. 16-17).

The loss of tracks in the core of jets was measured in data from the ionization of the clusters: 0.061 ± 0.006 (stat.)
± 0.014 (syst.) at a jet pT of 200 GeV, rising to 0.093 ± 0.017 ± 0.021 at 1600 GeV (ATLAS Collaboration, Eur. Phys. J. C
77 (2017) 673, arXiv:1704.07983v2, p. 24, read 2026-12-28).
<!-- /example -->

## Learned particle identification

### The likelihood ratio as the baseline

The baseline is the sum of the log likelihood ratios of the subdetectors
([combining measurements](../../hep-detector/references/particle-identification.md#combining-measurements)), with
templates in bins of momentum and angle. It is the best statistic if the templates are right and the subdetectors are
independent for a given species and momentum. A network can gain from correlations, from quality variables and from
shapes that the templates miss.

Two Gaussian variables of unit width that separate two species by 2 and by 1 (exact; separation = distance of the means of
the combined statistic over its width):

| Correlation | Claimed by the sum | Reached by the sum | Best possible |
| --- | --- | --- | --- |
| −0.3 | 2.24 | 2.56 | 2.61 |
| 0.0 | 2.24 | 2.24 | 2.24 |
| 0.3 | 2.24 | 2.01 | 2.04 |
| 0.5 | 2.24 | 1.89 | 2.00 |

In this case the sum orders particles almost as well as the best statistic, but its probabilities are wrong. So compare
misidentification at equal efficiency, not probabilities, and give the baseline the same input variables.

### Missing subdetectors

A particle outside the acceptance of a subdetector must not get a value that looks measured. Fill a constant and add an
indicator per subdetector, or use a set of measured entries. Three cases need three codes, because they mean different
things:

- **outside the acceptance**, or absent in this period: says nothing about the species at given momentum and angle;
- **crossed without a signal**, for example below the Cherenkov threshold: this is a measurement, and it separates species;
- **dead or masked**: a condition of the detector, to be the same in training and in use.

A network also learns how often each pattern occurs per species in the simulation. Compare these frequencies between data
and simulation, and give efficiency and misidentification for each pattern, not only for complete particles. Dropping
subdetectors at random in training covers rare patterns, but it is wrong for the second case.

### Training on tagged samples without a circle

- A sample tagged with subdetector A teaches a network what A selects. Do not give the network A, or a variable that depends
  on A at given species and momentum. This holds for trigger and preselection too. The same tag cannot measure the
  efficiency of a classifier that uses A.
- Prefer tags from kinematics (decays with a known daughter). If only a subdetector tag exists, train on the others and
  combine A afterwards through its likelihood ratio, once independence at fixed momentum is checked.
- Tagged species have different spectra of momentum, angle and occupancy. Weight them to a common spectrum in training;
  otherwise the network identifies the source of the sample, not the particle.
- Contamination of the tag: [training labels from data](ml-analysis-decorrelation-and-systematics.md#training-labels-from-data).
  Selection and purity of the samples:
  [control samples by environment](../../hep-detector/references/multisample-pid-and-reference-pdfs.md#control-samples-by-environment).

### Efficiency and misidentification in data

Measure both in data, on tagged particles that were not used for training, in bins of momentum, angle and occupancy and per
period: do not expect a fixed cut on the output to give a constant efficiency, or that of the simulation. Methods:
[efficiency](../../hep-detector/references/reconstruction-performance-and-truth-matching.md#efficiency-fake-rate-and-purity),
[control samples](../../hep-detector/references/data-mc-validation-and-detector-systematics.md#control-samples-and-data-driven-methods),
[eras](robustness-and-distribution-shift.md#detector-configuration-change-eras). Below the lowest or above the highest
momentum of the tagged samples nothing is measured; say so instead of extrapolating the network. A probability for a
species also needs its abundance.

<!-- example: source citation -->
All read 2026-12-28; pages are those of the PDF.

- LHCb, first data period: the summed log likelihoods were followed by a multivariate combination that uses correlations
  and more information; for muons and protons it gives less misidentification at equal efficiency, with background from data
  sidebands and signal from simulation (LHCb Collaboration, Int. J. Mod. Phys. A 30 (2015) 1530022, arXiv:1412.6352v2,
  sec. 4.4, fig. 43).
- LHCb, second period: the network combines likelihood ratios, tracking and further variables, and is trained on
  simulated decays. Its response depends on the arrangement, quality and number of the simulated events, so several tunings
  exist (EPJ Tech. Instrum. 6 (2019) 1, arXiv:1803.00824v1, p. 6). Calibration decays are selected without any
  information from the identification detectors (p. 5), and efficiencies are taken in subsets of variables such as momentum
  and multiplicity (p. 10). Replacing simulated outputs by draws from the measured distributions loses the correlations
  between the variables of a track (p. 11).
- ALICE, missing detectors: dropping incomplete tracks leaves out what can be most of the data, filling in values adds a
  bias, and one network per combination grows in number. The authors embed each measured value with its index and
  combine them by attention. On simulation its scores are comparable with those of the other networks (M. Karwowska et al.,
  JINST 19 (2024) C07013, arXiv:2403.17436v3, sec. 3).
<!-- /example -->

## Learned digitization

A network that turns simulated deposits into samples, hits or charges is a conditional generative model. Choice of
model, conditions and metrics: [fast-simulation-validation.md](fast-simulation-validation.md), with the report in its
section [Validation report](fast-simulation-validation.md#validation-report). Specific to signals:

- Decide whether the noise comes from the network or from recorded traces, never from both.
- The conditions (thresholds, gains, dead channels, radiation damage) are inputs, or there is one model per period; do not
  use a network trained on one period for the next without a new test.
- Test what reconstruction uses: autocorrelation of the samples, threshold scans, cluster size and charge against angle, and
  the tail near the threshold. The tests with data are hep-detector's
  ([validating the digitization](../../hep-detector/references/readout-digitization-and-overlay.md#validating-the-digitization)).
- A learned digitizer that was trained on simulated digitization inherits the errors of that simulation.

## Deployment

- Start with the smallest network that reaches the reference: the optimal filter costs one multiplication per sample.
  Count operations, memory and latency before training, and keep the filter as fallback for flagged pulses.
- Export: [export-and-deployment.md](export-and-deployment.md). Pedestal, scale and flags belong to the exported model.
- Bit widths are part of the model. Test the quantized network in bins of amplitude: rounding matters most for small pulses,
  the largest can overflow the number format, and the predicted σ needs its own pull test. Comparison with the original:
  [Comparing a quantized model](ml-analysis-validation-and-deployment.md#comparing-a-quantized-model).
- Monitor pedestal, noise autocorrelation, pulse shape and the fraction of flagged pulses per channel and period.

<!-- example: source citation -->
Dense and convolutional networks for the calorimeter cell above need fewer than 500 multiply-accumulate units; adding the
predicted uncertainty to the dense one left its resolution at 82 MeV over the full range (arXiv:2510.11469v3, secs. 4.2
and 5, read 2026-12-28).
<!-- /example -->

## Deliverables

- The reference, its samples, its covariance and its free parameters.
- Source of the labels and what they cannot teach; "simulation only" where no recorded signal confirmed the result.
- Splits by run and by channel (or sensor), both results, and the number of groups held out.
- Bias, response-corrected resolution, pull width and coverage in bins; for overlaps both error rates against separation.
- The training domain, the fraction of flagged objects, and what happens to them.
- An `ml-artifact` (`write_ml_artifact.py`), then hep-detector for the validation of the reconstructed object.
