# Rare-Signal Efficiency

How to obtain the efficiency of a signal that nobody has selected in data, for example a heavy antinucleus or a
hypothetical particle, and how its uncertainty enters the limit. Detector inputs for a rare species that does have
neighbours in data are in hep-detector ([identification of a rare
species](../../hep-detector/references/detector-inputs-to-absolute-measurements.md#identification-of-a-rare-species));
backgrounds are in [backgrounds](backgrounds.md#antiparticles-and-charge-sign-confusion).

## Signal efficiency without a control sample

The efficiency comes from simulation. What data can still do is test the simulation factor by factor, on species that
do have control samples.

1. Split the efficiency into conditional factors ([factorized efficiency](correction-chain.md#factorized-efficiency)):
   survival in the material, trigger, track finding, velocity, charge, charge sign, mass or identification cut.
2. For each factor write down the properties it depends on: absolute charge, rigidity, velocity, sign of the charge,
   interactions in the material.
3. Choose for each factor a neighbouring species, the **proxy**, that has a control sample and the same values of
   those properties.
4. Measure the factor for the proxy in data and in simulation, in bins of the property and not of the energy. Apply
   the ratio to the simulated factor of the signal ([efficiency
   correction](../../hep-detector/references/detector-inputs-to-absolute-measurements.md#corrections-as-a-function-of-the-binning-variable)).
5. Give each transfer an uncertainty: that of the ratio, and the difference between the ratios of two proxies that
   bracket the signal. A bin that no proxy reaches is an
   [extrapolation](correction-chain.md#extrapolating-a-correction-factor).
6. List what no proxy tests. Each item is a separate systematic uncertainty (next section).

### Which neighbour supports which factor

A neighbour supports a factor when the factor depends only on properties that the two share at the same values. For a
search for antideuterons in a magnetic spectrometer:

| Factor | Deuteron | Antiproton | Not tested by either |
|---|---|---|---|
| Track finding, matching of hits | Yes, at equal rigidity | At equal rigidity: same curvature and same direction of bending; its scattering and energy loss are smaller there | - |
| Energy loss, trigger thresholds | Yes, at equal rigidity: same charge, same velocity | At equal velocity, so at half the rigidity | - |
| Velocity resolution | Yes, at equal rigidity | At equal velocity | - |
| Mass resolution | Yes, at equal rigidity | No: another mass | - |
| Correct charge sign | Resolution and scattering part, by mirror symmetry | The same part, for its own rigidity and velocity; its sample contains protons of wrong sign | Wrong sign after a nuclear interaction of the antideuteron, for example a charged annihilation product taken for its track |
| Survival without inelastic interaction | No: a deuteron does not annihilate, and its cross section is smaller | Tests the simulation of annihilation and the material budget, for one antinucleon | The antideuteron cross section |
| Vetoes and limits on extra activity | Only for noise and delta electrons | Response to annihilation products | Number of products for two antinucleons; break-up into an antiproton and an antineutron |

- Equal rigidity and equal mass give equal velocity. For another mass the match in rigidity and the match in velocity
  are at different energies: say which one was used.
- The proxy sample has backgrounds and a spectrum of its own. Deuterons knocked out of the material are not incident
  deuterons: remove them, or restrict the test to momenta where they are negligible.
- A proxy that agrees with the simulation supports the factor that was tested. It says nothing about the total
  efficiency.

### Physics that only the signal has

- Treat it as its own entry in `systematics[]`, apart from the transfer uncertainties, with a range from a measurement
  at an accelerator, or from profile evidence, for this species, process, momentum and target. Name the source in the
  entry. The range is not a round number chosen by the analyst, and not the spread of generators that share one
  parametrization.
- Where no measurement exists for the momentum or the target, enter the range as `unknown` and list it in
  `unresolved_inputs`. Scaling from another target mass is a model with its own uncertainty.
- Check at which place the momentum is defined. At low momentum a slow nucleus loses much of it before it interacts,
  so the momentum at the interaction is lower than the one that is reported.
- If the signal is hypothetical, its charge, mass, lifetime and interaction are assumptions and not uncertainties:
  give the limit as a function of them.

### Absorption

The method and the double-counting rule are in [survival in the
material](correction-chain.md#survival-in-the-material). For a species without a control sample:

- Run `<plugin root>/skills/hep-detector/scripts/survival_feeddown.py compute --points POINTS` twice, with the
  simulation's cross sections and with the measured ones, or with each end of the measured range. Antinucleus cross
  sections rise steeply at low momentum, so one number for all bins is wrong.
- If the simulated acceptance already contains the loss, correct it with the ratio of the two survival probabilities
  only.
- **Compare the grammage with the range first.** A slow antinucleus stops: the range is the integral of dE over dE/dx.
  If the grammage is not small against it, the particle does not cross, or crosses with another momentum, and
  exp(-x/lambda) is not its survival probability.
- The tool takes the cross section as constant along the stack. If the energy loss changes it appreciably, vary the
  cross section in the detector simulation instead.

### Worked example: antideuterons in thin and thick material

Synthetic: the two layers, 0.2 g/cm2 of a material with Z = 8.5 and A = 17.4, and 5 g/cm2 of one with Z = 14.8 and A =
31.8. **The cross sections are approximate readings, made for this page, of the published figure** (source below), in
barn and rounded to 0.1 b: the parametrization of the simulation, and the lower and upper end of the measured band of
one standard deviation. The two targets and their momentum intervals are those of the measurement. For an analysis
take the values from the authors. Momenta are those at the entrance of the layer, in GeV/c; the range (g/cm2) and the
momentum behind the layer come from the Bethe formula with a mean excitation energy of 10 eV times Z.

| Momentum | Layer | Range | Momentum behind | sigma simulated | sigma measured | P simulated | P measured |
|---|---|---|---|---|---|---|---|
| 0.38 | 0.2 | 0.90 | 0.35 | 1.5 | 2.2 to 4.4 | 0.990 | 0.970 to 0.985 |
| 0.56 | 0.2 | 3.6 | 0.55 | 1.3 | 1.3 to 2.4 | 0.991 | 0.984 to 0.991 |
| 0.83 | 0.2 | 14 | 0.83 | 1.1 | 0.5 to 1.1 | 0.992 | 0.992 to 0.997 |
| 1.55 | 5 | 120 | 1.53 | 1.3 | 1.0 to 1.3 | 0.884 | 0.884 to 0.910 |
| 2.30 | 5 | 350 | 2.29 | 1.2 | 0.9 to 1.2 | 0.893 | 0.893 to 0.918 |
| 3.25 | 5 | 770 | 3.24 | 1.1 | 0.5 to 1.0 | 0.901 | 0.910 to 0.954 |

- An antideuteron of 0.38 GeV/c would stop in the 5 g/cm2 layer. Its range allows only thin material, in which few are
  lost by interactions, although the cross section is far from the simulated one.
- The measured band runs from 1.5 to 2.9 times the simulated cross section at 0.38 GeV/c and from 0.5 to 0.9 times at
  3.25 GeV/c. One common scale error (`--scale-nuisance`) cannot stand for it: give each momentum interval its own
  range. The band is also asymmetric: at 0.38 GeV/c it lies around about 3.1 b (read from the same figure).
- The published factor 2.1 applied to the simulated 1.5 b at 0.38 GeV/c on A = 17.4 gives 3.15 b and P = 0.978. This
  factor is the ratio of the central values between 0.3 and 0.47 GeV/c, not the range.
- If the signal behind the thick layer is expected in equal numbers at its three momenta and all other factors are
  equal, the mean survival is 0.893 in the simulation and 0.895 to 0.927 with the measured band. The upper limit on
  the flux, for the same limit on the number of events, is 1.04 times higher at the lower end of the survival than at
  the upper end. This moves the three intervals to the same end together, as if their errors were fully correlated,
  which is the largest effect on the mean. How such a band enters the limit is [below](#into-the-limit).

<!-- example: antideuteron inelastic cross section -->
Source: ALICE, Phys. Rev. Lett. 125 (2020) 162001, [arXiv:2005.11122v3](https://arxiv.org/abs/2005.11122), read in
full; readings of Fig. 3 (c) for A = 17.4 and Fig. 3 (d) for A = 31.8, from the vector figures of the arXiv source.
- The detector material is the absorber: mean A of 17.4 up to the middle of the TPC and of 31.8 up to the
  time-of-flight detector (p. 4). The result is given on A = 17.4 for 0.3 to 0.9 GeV/c and on A = 31.8 for 0.9 to 4.0
  GeV/c (p. 7). The momentum is that at the interaction: an antideuteron with 0.5 GeV/c at the vertex has about 0.3
  GeV/c there (p. 5).
- Antiprotons, whose cross section is known, were the benchmark for the procedure (p. 5).
- The cross section agrees with Geant4 for 0.9 to 4.0 GeV/c. Below, it rises faster: between 0.3 and 0.47 GeV/c the
  discrepancy reaches a factor of 2.1 (p. 6). This is the ratio of the central values, not an upper bound: the band
  reaches further.
<!-- /example -->

## In the spec

- `corrections[]`: one entry per factor. `proxy_species` names the species that support it, `evidence_ids` the studies
  that compared data and simulation for them. A proxy without evidence is reported by `review_measurement_spec.py`
  (`signal.efficiency_unvalidated`, warning).
- `systematics[]`: the transfer of each factor, and separately the physics that only the signal has.

## Into the limit

- Give hep-statistics the efficiency per bin, the independent sources and the shift of every bin under each source.
  Ask how the errors of a source are correlated between its intervals: a common normalization is shared, the
  statistical errors of a cross section measured per interval are independent. If the signal shape is unknown, a mean
  efficiency needs an assumed spectrum: state it.
- A measured band has a confidence level: enter it as a nuisance parameter with that width (two widths if the band is
  asymmetric), or state which end was used. A limit at the end of a band of one standard deviation does not cover the
  values beyond it.
- A source with a cited range and no distribution, for example two parametrizations, is not a Gaussian width. Give the
  limit for both ends and quote the weaker one, or state the distribution that was assumed.
- An efficiency with a statistical or Gaussian error can enter the limit as a nuisance parameter. The tools are listed
  in [presenting the result](rare-event-and-neutrino-measurements.md#presenting-the-result).
- Fix the efficiency and its range before the signal region is opened. A cross section chosen after the events are
  seen changes the limit.
