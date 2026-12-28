# Machine Learning on Detector Signals

Learned estimators on waveforms, clusters of hits and combined particle identification: reference to beat, inputs, labels,
splits, and the uncertainty of the estimate. The front end, the classical estimators and the validation of the
reconstructed object are hep-detector's
([front-end electronics](../../hep-detector/references/front-end-electronics-and-signal-processing.md),
[waveform processing](../../hep-detector/references/front-end-waveform-processing.md)).

Label a gain that was not repeated on recorded signals of known truth as "simulation only". This applies to every number on
this page, unless its text says "data". Statements from publications stand in marked blocks with version, place and date.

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
| Pulse-shape class | Probability | Likelihood ratio of the samples (for Gaussian noise a linear filter from the two mean shapes); tail over total charge is only the simple one | Misidentification at fixed efficiency, in bins of energy |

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

Train with the noise of the data taking, not with white noise because it is simple. Add no simulated noise to a trace that
already has noise ([overlay rules](../../hep-detector/references/readout-digitization-and-overlay.md#overlay-and-premixing)),
and let no noise trace of the training return in the test sample.

**Pile-up is noise too**, and a pedestal run without beam does not contain it. Take traces with a random trigger, without
zero suppression, at the luminosity or rate of use, for the training and for every later control. A pedestal run measures the
electronic noise only. Example, exact by
[Campbell's theorem](../../hep-detector/references/front-end-waveform-processing.md#pileup-of-pulses-baseline-and-rate): white
electronic noise, plus on average 0.5 small deposits per sampling period with exponential amplitudes of mean 1 in units of
that noise per sample; pulse and samples as below, mean shift removed.

| Filter trained on | σ believed | True σ | Pull width | Autocorrelation at lag 1 in its noise data |
| --- | --- | --- | --- | --- |
| Pedestal run | 0.793 | 1.708 | 2.15 | 0.00 |
| Random triggers | 1.552 | 1.552 | 1.00 | 0.44 |

Synthetic pulses, `waveform_regressor.py --example noise`: a network trained on white noise and tested on noise with the
correlation 0.7 per sample. Pulse CR-(RC)⁴ with its peak at 1.8 sampling periods, 10 samples from 3 periods before the
peak, amplitudes in units of the noise per sample; mean and, in brackets, scatter of ten training seeds.

| Noise of the test pulses | σ of the matched filter | σ of the filter for white noise | Network: resolution / matched filter | Network: pull width |
| --- | --- | --- | --- | --- |
| White, as in training | 0.793 | 0.793 | 1.000 (0.001) | 1.00 (0.00) |
| Correlated | 0.825 | 1.232 | 1.51 (0.02) | 1.54 (0.01) |

The network behaves like a filter with stale weights: its resolution is 50% worse than the matched filter's, and its σ is
too small by a third. Trained on the correlated noise it reaches the matched filter again (ratio 1.000 (0.001), pull
width 1.00 (0.00)). The check of the training domain does not find this error: it flags 1.9% (0.4%) of the pulses,
against about 1% by construction. (It compares the distance of each waveform from the training waveforms with a threshold;
the asset stores it with the model.) So compare the autocorrelation of current random-trigger data, per level of pile-up and
gain, with that of training, and retrain when the weights of the filter would be renewed.

**Noise shared by channels.** Every channel can have a correct pull while the σ of a sum is far too small: for 25 cells with
the correlation 0.1 between each pair, the true σ is 1.84 times the sum in quadrature
([formula](../../hep-detector/references/front-end-electronics-and-signal-processing.md#noise)). Test the pull of sums too.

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

Pulses of one run share pedestal, noise and temperature; pulses of one channel share shape and gain. Make two separate
splits with `make_grouped_splits.py`:

- `--group-column run`: the known channels at another time.
- `--group-column channel`: channels not seen in training. Needed if the network will run on others than those of training.
- `--group-column run channel` answers neither: a group is then one pair, and the same channel is in training and test.
- Copies of one pulse (shifted, with new noise or new photon statistics) keep the group of the original.

Report both results side by side, next to a filter with the nominal shape and one with the constants of each channel.
Channels count as single trials: the uncertainty of the result on new channels, and of any result with few training
channels, comes from the number of channels, not of pulses. How much depends on the choice of the training channels
shows only when the training is repeated with other channels. Calibrate gain and shape per channel first.

Example `channels` (synthetic; 16 channels in training, gain spread 5%, shape spread 10%, amplitudes 0 to 50 in units of the
noise per sample; mean and scatter of ten trainings, each with other channels):

| | Channels of training | 200 other channels |
| --- | --- | --- |
| RMS error, network | 1.58 (0.17) | 1.85 (0.11) |
| RMS error, filter with the nominal shape | 2.23 (0.27) | 2.11 (0.06) |
| RMS error, filter with the constants of each channel | 0.96 (0.01) | 0.96 (0.00) |
| Pulls within one σ, network (68% wanted) | 68% (3%) | 62% (4%) |
| The same without pulses flagged as outside the training domain | 68% (3%) | 62% (4%) |

The network beats the nominal filter, also on other channels, but the calibrated filter beats both by a factor of 2. For one
training the choice of the 200 test channels gives an uncertainty of 0.06 on the RMS error; the choice of the 16 training
channels comes on top. Hold out whole channels for the validation too, or the network can learn the training channels by heart.
In the asset, a test sample contains channels seen in training only if it has the same `set`, `gain_spread` and
`stretch_spread` as the training.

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

The filter has bias 0, spread 1 and slope 1 in every bin. A trained network shows the same at the edge: bias
−0.65 (0.02) and spread 0.56 (0.01) in the last bin (synthetic, `--example single-pulse`, ten seeds). With a slope below
1, spread / slope is the resolution at equal bias; it does not fall below σ_F.

For a Gaussian spectrum of mean μ and width S everything is exact: slope `k = S²/(S² + σ_F²)`, bias `(k − 1)(A − μ)` at
the amplitude A, spread `k σ_F`, so spread / slope = σ_F at every amplitude. The RMS error over the whole spectrum is
`√k σ_F`, smaller than that of the filter, but only for this spectrum.

- Correct the response in bins of the true amplitude first, then compare resolutions, only at least 3 σ_F inside the
  training range. There, the network of the example has the resolution of the filter: ratio 1.000 (0.001).
- Train on a range wider than the range of use by at least 3 σ_F at each end, on a flat spectrum or with weights that
  make it flat. A steep spectrum gives a bias everywhere, not only at the edge.
- An RMS error over the training spectrum contains this effect; never call it a resolution. Nor does a good pull width
  exclude the bias: over the whole sample of the example the pull has the width 1.00 (0.00).
- The edges need the most training pulses: with 60,000 instead of 200,000, the spread of a dense network at the edge was up to
  0.15 σ_F above the ideal, while the resolution inside did not change.

<!-- example: source citation -->
A calibration by squared-error regression depends on the training spectrum and can be biased even if the test sample has
the same spectrum; resolutions are to be compared only after calibration (R. Gambhir, B. Nachman, J. Thaler, Phys. Rev.
D 106 (2022) 036011, arXiv:2205.05084v2, eqs. 2-8 and sec. III.A, read 2026-12-28).
<!-- /example -->

### Predicted uncertainty

Let the network give a mean and log σ and train with the Gaussian likelihood. Then test σ like any other result: width
of the pull (estimate − truth) / σ and coverage of ±1 σ and ±2 σ, in bins of amplitude and of the predicted σ, separately
for saturated and overlapping pulses. A width of 1 for the whole sample can hide opposite errors.

**This σ describes pulses like those of training.** Outside the training domain it can be far too small, and no single
check finds every case:

- **Other noise:** pull width 1.54 (0.01) in the example under [Noise](#noise). What shows it is the autocorrelation of
  random-trigger data at the present pile-up, not the domain check and not a pedestal run.
- **Channels not seen in training:** flagging pulses outside the training domain removes the extreme pulls but does not
  restore the coverage. In the [example](#splits-by-run-and-by-channel) 62% (4%) of the pulses lie within one σ instead of 68%,
  with or without the flagged ones, and between 55% and 73% in single trainings. Only held-out channels show this. Quote
  the coverage, not only the pull width, which a few pulses can drive.
- **Saturated pulses:** without any in training they have the bias −2.5 (0.0) in units of the noise and the pull width
  2.1 (0.0). With saturated pulses in training and one flag per sample the width is 1.00 (0.01) (synthetic, `saturation`).

The predicted σ holds the noise, not the ignorance of the network
([uncertainty and calibration](uncertainty-and-calibration.md)). If it cuts events or weights a fit, show that it orders
pulses by their true error.

<!-- example: source citation -->
One simulated calorimeter cell, a dense network that predicts an uncertainty (evidential regression): over all energies the
authors call it consistent on average, and a Gaussian fitted to the core of the pull has the width 0.75, so σ is too large
there. Its correlation with the actual error is weak: it cannot be used directly to reject badly reconstructed events
(G. Aad et al., Eur. Phys. J. C 86 (2026) 111, arXiv:2510.11469v3, sec. 4.2, read 2026-12-28).
<!-- /example -->

### Overlapping pulses

Here a network may win. The reference is a template fit with two pulses, whose amplitudes and times are free within the
ranges of training. Check that the fit finds its global minimum: a poor search makes any network look good. Show RMS
error and bias against the time difference, and state the training spectrum, because the network knows it and an
unconstrained fit does not. Next to it, show how often one pulse is called two: a network that always finds a second
pulse has a perfect separation curve.

Example `two-pulses` (synthetic, white noise, σ_F = 0.793; both amplitudes flat from 0 to 20 in units of the noise per
sample, delay flat from 0 to 6 sampling periods; the fit has the same ranges and is converged). RMS error of the first
amplitude, mean and scatter of ten seeds:

| Delay (periods) | Network | Template fit | Network, second amplitude > 5 σ_F | Template fit, same pulses |
| --- | --- | --- | --- | --- |
| 0-1 | 3.30 (0.06) | 4.93 (0.06) | 3.59 (0.05) | 4.90 (0.06) |
| 1-2 | 1.41 (0.01) | 1.83 (0.07) | 1.32 (0.02) | 1.39 (0.02) |
| 2-3 | 0.94 (0.01) | 1.29 (0.07) | 0.81 (0.01) | 0.83 (0.01) |
| 5-6 | 0.90 (0.01) | 1.26 (0.08) | 0.77 (0.01) | 0.78 (0.01) |

- The network wins below about 2 periods, partly because it knows the spectrum of training. These are RMS errors under that
  spectrum, not resolutions at equal bias.
- At a large delay the fit loses only where the second pulse is weak and does not fix the delay. With a clear second pulse
  both agree within 1 to 2%.
- **Pulses that can be absent.** Then the delay of the second pulse is not defined: the asset refuses the target `second_delay`
  if `second_pulse.probability` is below 1. `second_amplitude` is allowed (absent means 0), but its errors are not Gaussian:
  at the probability 0.5 about 82% of the pulses lie within one σ, without a fault of σ.

**Time of a single pulse: no advantage of the network.** With a converged fit as the reference (white noise, amplitudes 5 to
20, start free within half a period) the resolution of the network divided by that of the fit is 1.006 (0.002) at the noise
0.1 per sample and 1.020 (0.004) at 0.03. Against a scan in steps of 1/60 period without refinement the network seemed better by a
factor of 2 at the noise 0.03. So refine every scan, repeat it with half the step, and compare only if the RMS error stays.

<!-- example: source citation -->
Published comparisons, all on simulation, and what the reference was (all read 2026-12-28):

- One cell of a liquid-argon calorimeter, 200 collisions per crossing, deposits flat from 0 to 130 GeV of transverse energy:
  standard deviation of estimate − truth, in bins of the true energy, about 80 MeV for the dense and the convolutional network
  and about 90 MeV for the optimal filter. The comparison is not equal: the filter used five samples from the deposit on and
  none before, the networks four and up to 28 before it, which the authors find essential; and the truth includes the pile-up
  of the same crossing, which the filter is not designed to estimate (ATLAS liquid-argon readout: G. Aad et al.,
  arXiv:2510.11469v3, secs. 2, 3.2 and 5, fig. 8). A filter or a fit with the same earlier samples is not shown.
- Cherenkov (C) and scintillation (S) light in crystals: a dense network against a template fit. The value is the 68th
  percentile of the relative error of C/S per event, without events that have no C or no S photon. For the three crystals BGO,
  BSO and PWO the compressed networks have 3.1%, 4.2% and 7.4% at 312.5 MHz sampling and 5.8%, 8.1% and 11.5% at 10.4 MHz; the
  fit at 3.125 GHz has 6.1%, 6.9% and 11.4% (L. Wu et al., arXiv:2604.26090v1, preprint, eq. 5, table 2). The fit uses one
  constant uncertainty for all samples (sec. 3.1) although the signal is a sum of single photons; a fit with the photon
  statistics is not shown. Each simulated event enters five times with new photon statistics (sec. 2); the text does not say
  whether these copies stay in one split.
<!-- /example -->

### Training example

Synthetic pulses, a small network with a predicted uncertainty, and the comparison with the optimal filter or a template fit
(inputs and options: `--help`):

    python3 "<plugin root>/skills/hep-ml/assets/waveform_regressor.py" --example noise --out-dir ml-work/noise

Repeat it with your own pulse shape and covariance before you choose a network. Architectures:
[sequence models](sequence-models.md); training loop: [training-loop.md](training-loop.md).

## Cluster and hit splitting

Clusters, position estimators and splitting at local maxima are in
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

**Charge of a nucleus** (reasoning, no publication behind it). The reference is the likelihood of the measured charge
templates ([multisample identification](../../hep-detector/references/multisample-pid-and-reference-pdfs.md)). Neighbouring
charges can differ in abundance by orders of magnitude, so a network trained on the natural mixture pulls rare charges
towards the common neighbour: train with equal weight per charge. Measure the leakage from each neighbour in data, in bins
of signal and period, with a charge tag that shares no layer with the network. The contamination is this leakage times the
abundance ratio: a small leakage from a common neighbour can exceed a rare charge. A nucleus that changes its charge in the
material between tag and sensor, or before the sensor, looks like leakage; estimate this part apart
([feed-down](../../hep-detector/references/nuclear-interactions-in-detector-material.md#feed-down)).

**Limits.** The network learns the charge sharing of its simulation. Radiation damage, a new bias voltage or another
sensor type changes it: hold out sensors and periods as for channels above, and retrain with the conditions. Do not
trust the predicted uncertainty outside these conditions. In data the split rate can be measured on isolated tracks,
where one particle is most likely, and the merged rate by a fit of charge templates for one and two particles, not by a
cut on the charge: charge is an input of the network, so a cut picks the pairs that are easy to split and gives too low
a merged rate, and the Landau tail of one particle reaches the charge of two. For calorimeters, overlay two recorded
single showers at a known distance, before zero suppression.

<!-- example: source citation -->
Pixel clusters in ATLAS, connected-component clusters followed by ten small networks (ATLAS Collaboration, JINST 9 (2014)
P09009, arXiv:1406.7690v1; pages are those of the PDF; read 2026-12-28):

- One network gives the number of particles (1, 2 or 3), three the positions, six the binned densities of the
  residuals; tracking uses the square root of the second moment as σ (pp. 11-12). The authors tie the reading as a
  probability to the composition of the training sample (p. 11).
- At the chosen working point, in simulation and without track angles, about 71% of all clusters made by two particles are
  split correctly and 7.5% of all clusters made by one particle are split wrongly. With the angles of the track, the second
  fraction falls by about a factor of two at the same 71% (p. 14, fig. 6).
- Delta rays are not in the training labels and contribute to the non-Gaussian tails of the residuals (p. 15). Data and
  simulation differ in the longitudinal residuals, most likely because of the model of charge sharing (p. 16).

Lost tracks, measured in data at 13 TeV with a fit of ionization templates. Denominator: charged particles with pT > 10 GeV and
|η| < 1.2, within ΔR < 0.05 of the jet axis, whose cluster in one pixel layer (the B-layer) was made by exactly two charged
particles. Of these, the fraction without a reconstructed track rises from 0.061 ± 0.006 (stat.) ± 0.014 (syst.) to
0.093 ± 0.017 ± 0.021 as the jet pT rises from 200 to 1600 GeV. It is not the loss of all tracks in the core (ATLAS
Collaboration, Eur. Phys. J. C 77 (2017) 673, arXiv:1704.07983v2, pp. 18, 19, 23 and 24, read 2026-12-28).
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
indicator per subdetector, or use a set of measured entries. Four cases need separate codes, because they mean different
things:

- **outside the acceptance**, or absent in this period: says nothing about the species at given momentum and angle;
- **crossed without a signal**, for example below the Cherenkov threshold: this is a measurement, and it separates species;
- **expected but not reached**: the particle decayed, stopped or interacted before the subdetector. This depends on the species
  and on the material in the simulation; do not code it as outside the acceptance;
- **dead or masked**: a condition of the detector, to be the same in training and in use.

A network also learns how often each pattern occurs per species in the simulation. Compare these frequencies between data
and simulation, and give efficiency and misidentification for each pattern, not only for complete particles. Dropping
subdetectors at random in training covers rare patterns, but it is wrong for the second and third case.

### Training on tagged samples without a circle

- A sample tagged with subdetector A teaches a network what A selects. Do not give the network A, or a variable that depends
  on A at given species and momentum. This holds for trigger and preselection too. The same tag cannot measure the
  efficiency of a classifier that uses A.
- Prefer tags from kinematics (decays with a known daughter). If only a subdetector tag exists, train on the others and
  combine A afterwards through its likelihood ratio, once independence at fixed momentum is checked.
- Tagged species have different spectra of momentum, angle and occupancy. Weight them to a common spectrum in training;
  otherwise the network identifies the source of the sample, not the particle.
- Contamination of the tag is a label error. A constant admixture of the other species, equal in all inputs, keeps the
  ordering of the output but not its probabilities; an admixture that varies with momentum, or a third species, changes both.
  Measure the purity in the bins of training. The general subject is
  [training labels from data](ml-analysis-decorrelation-and-systematics.md#training-labels-from-data); selection of the samples:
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
  and more information. For muons of 5-10 GeV/c and protons of 5-50 GeV/c from one decay it gives less misidentification at
  equal efficiency, with background from data sidebands and signal from simulation (LHCb Collaboration, Int. J. Mod. Phys. A
  30 (2015) 1530022, arXiv:1412.6352v2, sec. 4.4, fig. 43, pp. 58-60).
- LHCb, second period: the network combines likelihood ratios, tracking and further variables, and is trained on
  simulated decays. Its response depends on the arrangement, quality and number of the simulated events, so several tunings
  exist; calibration decays are selected without any information from the identification detectors (R. Aaij et al., EPJ Tech.
  Instrum. 6 (2019) 1, arXiv:1803.00824v1, pp. 5 and 6).
- ALICE, missing detectors: dropping incomplete tracks leaves out what can be most of the data, filling in values adds a
  bias, and one network per combination grows in number. The authors embed each measured value with its index and
  combine them by attention. On simulation its scores are comparable with those of the other methods (M. Karwowska et al.,
  JINST 19 (2024) C07013, arXiv:2403.17436v3, sec. 3).
<!-- /example -->

## Learned digitization

A network that turns simulated deposits into samples, hits or charges is a conditional generative model: see
[fast-simulation-validation.md](fast-simulation-validation.md) and its
[Validation report](fast-simulation-validation.md#validation-report). Specific to signals:

- Take the noise from the network or from recorded traces, never from both.
- The conditions (thresholds, gains, dead channels, radiation damage) are inputs, or there is one model per period.
- Test what reconstruction uses: autocorrelation of the samples, threshold scans, cluster size and charge against angle, and
  the tail near the threshold. The tests with data are hep-detector's
  ([validating the digitization](../../hep-detector/references/readout-digitization-and-overlay.md#validating-the-digitization)).
- A learned digitizer that was trained on simulated digitization inherits the errors of that simulation.

## Deployment

- Start with the smallest network that reaches the reference: the optimal filter costs one multiplication per sample.
  Keep the filter as fallback for flagged pulses.
- Pedestal, scale and flags belong to the [exported model](export-and-deployment.md).
- Test the quantized network in bins of amplitude: rounding matters most for small pulses, the largest can overflow the
  number format, and the predicted σ needs its own pull test:
  [Comparing a quantized model](ml-analysis-validation-and-deployment.md#comparing-a-quantized-model).
- Monitor pedestal, gain, pulse shape, pile-up level, the autocorrelation in random triggers and the fraction of flagged
  pulses, per channel and period.

<!-- example: source citation -->
All networks for the calorimeter cell above need fewer than 500 multiply-accumulate units. The predicted uncertainty left the
resolution of the dense one at 82 MeV, over all energies (arXiv:2510.11469v3, secs. 3.2 and 4.2, read 2026-12-28).
<!-- /example -->

## Deliverables

The reference with its samples, noise data and free parameters; the source of the labels; both splits with the number of
groups held out; bias, response-corrected resolution, pull width and coverage in bins; the domain and what happens to flagged
objects; an `ml-artifact` (`write_ml_artifact.py`). Then hep-detector validates the reconstructed object.
