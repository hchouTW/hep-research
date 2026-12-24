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
| Track finding, energy loss, trigger thresholds | Yes: same charge and, at equal rigidity, same velocity | At equal velocity, so at half the rigidity | Bending direction together with this velocity: compare field polarities, or protons with antiprotons |
| Velocity and mass resolution | Yes, at equal rigidity | No: another mass | - |
| Correct charge sign | Resolution and scattering part, by mirror symmetry | Yes for its own rigidity and velocity; its sample contains protons of wrong sign | - |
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
- The tool takes the cross section as constant along the stack. If the energy loss changes it appreciably, vary the
  cross section in the detector simulation instead.

### Worked example: antideuterons in 5 g/cm2

The factor 2.1 is measured (source below the table). **Everything else is synthetic**: the grammage, the simulated
cross sections and the 10% error. The target is the average material with A = 17.4 of that measurement. "High"
multiplies the simulated cross section by 2.1 below 0.9 GeV/c, which is an upper bound there, because 2.1 is the
largest discrepancy found; above 0.9 GeV/c it is left as it is.

| Momentum at the interaction (GeV/c) | sigma simulated (b) | sigma high (b) | P simulated | P high | High / simulated |
|---|---|---|---|---|---|
| 0.4 | 1.60 | 3.36 | 0.758 | 0.559 | 0.737 |
| 0.8 | 1.20 | 2.52 | 0.812 | 0.647 | 0.796 |
| 1.5 | 1.00 | 1.00 | 0.841 | 0.841 | 1.000 |
| 3.0 | 0.90 | 0.90 | 0.856 | 0.856 | 1.000 |

- A 10% error of all cross sections (`--scale-nuisance 0.1`) changes P at 0.4 GeV/c by about 2.8% in the simulated
  case, while the measured discrepancy changes it by 26%. A common scale error does not replace the energy-dependent
  range.
- If the signal is expected in equal numbers at the four momenta and all other factors are equal, the mean survival
  falls from 0.817 to 0.726. An upper limit on the flux, at the same limit on the number of events, is then 1.13 times
  higher. In a search confined to 0.4 GeV/c it is 1.36 times higher.

<!-- example: antideuteron inelastic cross section -->
Source: ALICE, Phys. Rev. Lett. 125 (2020) 162001, [arXiv:2005.11122v3](https://arxiv.org/abs/2005.11122), read in
full.
- The detector material is the absorber, for momenta of 0.3 to 4 GeV/c: mean A of 17.4 up to the middle of the TPC and
  of 31.8 up to the time-of-flight detector (p. 4). The momentum is that at the interaction: an antideuteron with 0.5
  GeV/c at the vertex has about 0.3 GeV/c there (p. 5).
- Antiprotons, whose cross section is known, were the benchmark for the procedure (p. 5).
- The cross section agrees with Geant4 for 0.9 to 4.0 GeV/c. Below, it rises faster, up to a factor of 2.1 between 0.3
  and 0.47 GeV/c (p. 6). The values with their errors are in Fig. 3 only and are not quoted here.
<!-- /example -->

## In the spec

- `corrections[]`: one entry per factor. `proxy_species` names the species that support it, `evidence_ids` the studies
  that compared data and simulation for them. A proxy without evidence is reported by `review_measurement_spec.py`
  (`signal.efficiency_unvalidated`, warning).
- `systematics[]`: the transfer of each factor, and separately the physics that only the signal has.

## Into the limit

- Give hep-statistics the efficiency per bin, the independent sources and the shift of every bin under each source.
  Shifts of one source are correlated between the bins. If the signal shape is unknown, a mean efficiency needs an
  assumed spectrum: state it.
- A source with a cited range and no distribution (the two cross-section sets above) is not a Gaussian width. Give the
  limit for both ends and quote the weaker one, or state the distribution that was assumed.
- An efficiency with a statistical or Gaussian error can enter the limit as a nuisance parameter. The tools are listed
  in [presenting the result](rare-event-and-neutrino-measurements.md#presenting-the-result).
- Fix the efficiency and its range before the signal region is opened. A cross section chosen after the events are
  seen changes the limit.
