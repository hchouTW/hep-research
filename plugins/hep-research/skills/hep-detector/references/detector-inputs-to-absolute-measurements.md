# Detector Inputs to Absolute Measurements

A flux, a rate or a cross section needs corrections that describe the detector: efficiencies taken from data without a
convenient resonance, their ratio to the simulation as a function of the measured variable, their change with time, and
the losses and backgrounds made by the material of the instrument. This page supplies those inputs with their
covariance. The correction chain, where each factor is used once, is hep-measurement's ([correction
chain](../../hep-measurement/references/correction-chain.md)), and so are the background estimates
([backgrounds](../../hep-measurement/references/backgrounds.md)) and flux measurements ([cosmic
rays](../../hep-measurement/references/cosmic-ray-measurements.md)). Fits, template fits, the use of a covariance and
unfolding belong to hep-statistics.

`x` is the variable in which the result is binned: energy, momentum, rigidity, depth, angle. Environment codes: COL
collider; FXT fixed target and test beam; SPC space and balloon; UGD underground, neutrino and rare-event; GND
ground-based arrays; NUC nuclear and low-energy.

## Relations

| # | Relation | Status and validity | Source |
|---|---|---|---|
| D1 | correction factor `c = eff_data/eff_mc`; `var(c)/c^2 = var(eff_data)/eff_data^2 + var(eff_mc)/eff_mc^2` | first order; independent samples; fails near efficiency 0 | standard |
| D2 | bias of a reference sample: `eff_ref - eff = cov(e, r)/<r>`, with `e` and `r` the efficiencies of the tested element and of the reference selection for given hidden variables (position, angle, energy, time), averaged over the particles | exact if element and reference fluctuate independently at fixed hidden variables | derived here |
| D3 | contaminated reference sample: `eff_ref = (1 - f) eff_s + f eff_b`, `f` the fraction of other species | exact | derived here |
| D4 | covariance of a fitted correction `c(x; a)`: `V_ij = J_i C J_j^T`, `J = dc/da`, `C` the covariance of the parameters `a` | first order; a constant gives one value everywhere, correlation 1 | standard |
| D5 | flux in a wide bin: divide by `P_bin = int F P dx / int F dx`, with `F` the flux above the material | exact; not `P` at the middle, not the mean of `1/P` | derived here |
| D6 | average correction used for period `t`: the result of the period is wrong by the factor `c_t/c_avg` | exact | derived here |
| D7 | thin material of grammage `g`: background from secondaries relative to a rare signal is `g N_A s_prod/(A R)`, with `s_prod` the production cross section per nucleus and `R` the abundance of the rare species relative to its parents | first order in `g`, equal acceptance and efficiency; for the yield integrated over energy, with `s_prod` averaged over the parent flux, or in a bin of `x` if the secondary keeps the `x` of its parent, as a fragment keeps its energy per nucleon. Otherwise secondaries at `x` come from parents at higher energy: replace `s_prod` by `int F(x') (ds/dx)(x' -> x) dx' / F(x)`, with `F` the parent flux | derived here |

<!-- example: synthetic numbers -->
D2: half of the particles cross a region with `e = 0.99` and `r = 0.9`, half a region with `e = 0.89` and `r = 0.6`. The
true efficiency is 0.94, the reference sample gives 0.95. D5: `P` falls linearly from 0.9 to 0.7 over the bin 1 to 3 and
the flux as `x^-3`: `P_bin = 0.85`, while `P` in the middle is 0.80. D7: parents
falling as `E^-2.7` and secondaries spread evenly from 0 to the energy of the parent give 0.37 of the value for equal `x`.
<!-- /example -->

## Efficiency from independent reference samples

A resonance gives a probe that is known to exist ([tag and
probe](triggers-luminosity-pileup.md)). Without one, the particle is established by the rest of the instrument.

| Method | The reference sample is selected by | Watch |
|---|---|---|
| `subsystem-orthogonal` | other subdetectors: a tracker tested with timing and calorimeter, a layer with the other layers, a surface array with a fluorescence telescope; cosmic or beam-halo tracks selected by timing and calorimetry | common acceptance edges, common dead regions; cosmic and halo tracks differ from the signal in angle, arrival time and momentum |
| `orthogonal-reference` | a trigger that does not use the tested quantity | the reference trigger changes the mix of events |
| `unbiased-stream` | a prescaled or minimum-bias trigger | few events at high `x`; its own requirements |
| `bootstrap` | a looser version of the same selection | gives only the step; the looser efficiency is needed too |
| `tag-and-probe` | the partner of a decay | background under the probe |
| `calibration-source` | a source of known type, energy or time | position, rate and species differ from the signal |

1. **The reference is independent of the tested element** in the trigger, in the preselection and in the
   reconstruction. A track fit that contains the hits of the tested layer, or an alignment made only with tracks that have
   such a hit, breaks this. Refit without the element.
2. **Independence of the hardware is not enough.** D2 is not zero when both efficiencies fall in the same place: edges,
   steep angles, high occupancy, the same bad period. Measure in bins of these variables, then average with the weights
   of the signal.
3. **The bias check is a measurement with a result, never a declaration.** Compare two reference samples that share no
   detector; apply the method to simulation and compare with the truth there; vary the purity. Quote the difference with
   its uncertainty, and keep what cannot be excluded as a systematic uncertainty.
4. **Same species and spectrum, or a correction.** The reference sample contains the species that the reference
   detectors select, with their angles and momenta. A method based on muons does not see the losses of hadrons in the
   material. Use D3 for the purity.
5. **Data and simulation with identical definitions**: same reference selection, denominator, matching and background
   subtraction. The method bias then cancels in D1 to first order, as far as the simulation reproduces it.
6. **Cuts overlap.** Measure each step alone and after all others; a product of separately measured efficiencies is right
   only for conditional efficiencies ([factorized
   efficiency](../../hep-measurement/references/correction-chain.md#factorized-efficiency)).

Size of a prescaled reference sample for a target precision: `reference_sizing.py` ([trigger system
design](trigger-system-design.md#reference-samples-and-their-size)). Intervals of an efficiency and of D1 come from hep-statistics' `efficiency.py`; which one to quote is explained in
[histograms and efficiencies](../../hep-measurement/references/histograms-efficiencies.md).

<!-- example: reference samples -->
- A layer of the charge detector of DAMPE is tested with the charge from the other layer and from the first tracker
  layer, the tracker with tracks from the calorimeter, and the trigger with a prescaled unbiased one; differences between
  data and simulation become systematic uncertainties (arXiv:1909.12860, pp. 8-10).
- The Pierre Auger Observatory measures the trigger efficiency of its surface array with showers seen by the
  fluorescence telescopes, which have a lower threshold. The estimate from array events alone may be biased at low energy;
  the two agree near full efficiency (arXiv:1111.6764, pp. 19-20).
- NA62 measures parts of its trigger with decays from a minimum-bias trigger. A test of the assumed independence of two
  trigger levels showed differences of up to 5 %, which were propagated (arXiv:2103.15389, p. 12).
- LHCb measures tracking with muons and adds an uncertainty of up to 1.4 % for hadrons: about 11 % of the kaons and 14 %
  of the pions in a simulated decay are lost by hadronic interactions (arXiv:1408.1251, pp. 1, 23).
- Fermi-LAT measures each cut both alone and after all the others, because cuts reject many of the same events
  (arXiv:1206.1896, p. 85).
<!-- /example -->

## Corrections as a function of the binning variable

- **Study `c(x)` in the variable of the result.** A constant that agrees with an average can hide a slope, and a slope in
  `c` becomes a slope of the spectrum.
- **The control sample ends before the measurement does.** Before the result is seen, declare the model of `c(x)`, the
  `x` at which the extrapolation starts, and the largest `x` for which it is used. Every bin beyond the control sample is
  marked as extrapolated range in the table of the result.
- **The uncertainty grows beyond that of the fit.** The covariance of a fit describes the chosen model only. Add a term
  that increases with the distance from the control sample, from simulation with changed detector parameters or from the
  spread of models, and state its form. It enters the chain through [hep-measurement](../../hep-measurement/references/correction-chain.md).
- **A model chosen after seeing the data is a systematic uncertainty.** Report the spread over all reasonable models,
  not only over those that fit best. A constant that fits is not a proof that `c` is constant: give the largest slope that the
  data allow.

<!-- example: extrapolation -->
ATLAS finds no significant dependence of its muon scale factors on momentum in the range of the Z sample. Above 200 GeV
it adds an uncertainty of 2-3 % per TeV, taken from simulation (arXiv:1603.05598, p. 11). CALET takes trigger corrections of
7.7 % and 11.2 % from beam tests with protons of 30, 100 and 400 GeV and uses them at all energies up to 10 TeV
(arXiv:1905.04229, p. 3).
<!-- /example -->

## Correlations between bins

- **One use of the same events.** A correction applied bin by bin has the statistical uncertainty of each bin,
  uncorrelated. A correction applied through a fitted model has the covariance D4, correlated between all bins. Use one form or
  the other, never both: the bin errors added to the errors of a fit to the same bins count the statistics twice.
- **A fitted model does not remove the statistical limit.** It turns independent errors into a common one, which does not
  average out over the bins. A constant correction with 1 % uncertainty is a 1 % normalization of the whole spectrum.
- **Other components are added separately**, each with a declared correlation: choice of the model, bias of the reference
  sample, purity, material. "Fully correlated" and "uncorrelated" are statements about a cause. Neither is a safe default:
  the first hides a slope, the second averages the effect away.
- **Correlation length.** When a systematic effect is seen in many bins, measure how far it is correlated, from the
  differences between bins.
- **Check, then hand over.** The sum of the components is positive semi-definite; a fully correlated component alone has
  rank 1, which is right and not an error. hep-statistics receives the counts, the factors, the matrix and its components, not
  only the diagonal ([covariance](../../hep-statistics/references/core-stats-commands.md)).

<!-- example: correlation between energies -->
For the effective area of Fermi-LAT, a consistency check compared data and simulation in energy bins. Neighbouring bins
were strongly correlated, bins half a decade apart hardly: an error of the effective area is then unlikely to create a
feature much narrower than that (arXiv:1206.1896, pp. 96-97).
<!-- /example -->

## Corrections that change with time

For a result given per period, each correction is classified:

| Class | Typical members | Uncertainty between periods |
|---|---|---|
| per-period | dead channels, gas, thresholds, trigger configuration, occupancy or intensity; geometry when the alignment moves | statistical part independent |
| time-averaged | material budget, cross sections, fixed geometry | fully correlated; cancels in ratios of periods |

- **The test decides, not the expectation.** Measure the factor per period and test the series (`stability_monitor.py`,
  see [monitoring](calibration-and-alignment.md#monitoring-stability-over-time)). State the smallest change the test could have
  found: a flat series with 3 % errors does not justify a time-averaged factor in a result with 1 % errors.
- **A wrong class makes a signal.** By D6, an average in place of a changing correction puts the change of the detector
  into the result. In the opposite case the fluctuations of the correction are added to every period.
- **Periods follow the detector**: cut at interventions and changes of configuration, not only at calendar dates.
- **Simulation has periods too.** A ratio to one simulation of a perfect detector contains the dead channels of each period.

<!-- example: time dependence -->
PAMELA followed the efficiency with proton samples of two months each (arXiv:1007.0821, p. 5). LHCb gives the tracking
efficiency for each year; it changed with the reconstruction and the track multiplicity (arXiv:1408.1251, p. 17). XENON1T
showed with a krypton source that its two signal yields were stable within 0.77 % and 1.2 % (arXiv:1705.06655, p. 3). In NA62 the loss by accidental activity depends on the beam intensity (arXiv:2103.15389, p. 12).
<!-- /example -->

## Identification of a rare species

- **Reference PDFs depend on `x` and on time.** How they are made and which control samples exist is described in
  [reference PDFs](multisample-pid-and-reference-pdfs.md); wrong charge sign in [charge confusion](charge-confusion.md).
- **A rare species often has no clean sample of its own.** The PDFs then come from the abundant species with the same
  response (the opposite charge, the same charge at another mass), or from simulation corrected to data in a neighbouring
  range of `x`. State what is assumed to be equal, and propagate the uncertainty of the correction, including its
  extrapolation.
- **Purity is judged against the abundance.** A misidentification of 1e-4 is negligible for an equal mixture, and as
  large as the signal for a species of relative abundance 1e-4.
- **Secondaries produced in instrument or upstream material are part of the background model.** They are real particles
  of the wanted species or look like it; no identification removes them. D7 gives the size, for antiparticles only with
  the parent spectrum folded in: the abundance `R` is small, so a thin layer is enough. Fragments knocked out of the material are matter: they disturb protons and light nuclei at low
  energy, while antiparticles must be produced and need parents of high energy.
- **Handles**: distance to the primary vertex, activity in the layer where the interaction happened, dependence on the
  grammage or on the position. The production cross section has its own uncertainty, often larger than the statistical one.
- **Who does what**: this page gives PDFs, corrections and yields per grammage. The background estimate is
  hep-measurement's, the template fit hep-statistics'.

<!-- example: rare species -->
- DAMPE shifts and narrows the simulated charge distributions to match flight data, as a function of the deposited energy
  (arXiv:1909.12860, p. 9).
- PAMELA found a contamination of its antiprotons by locally produced pions of about 10 % between 1 and 3 GV
  (arXiv:1007.0821, p. 4).
- For BESS-Polar II, antiprotons made in the residual atmosphere were 17.6 ± 3.2 % of those detected at 0.2 GeV and
  27.6 ± 5.0 % at 2 GeV (arXiv:1107.6000, p. 2).
- In ALICE, about 75 % of the helium-3 candidates in the lowest momentum interval were fragments from the detector
  material, separated by their distance to the vertex; antihelium-3 had none (arXiv:2202.01549, p. 17).
<!-- /example -->

## Survival in the material

The probability to cross the material without an inelastic interaction multiplies the efficiency, and data-driven
methods often miss it because the reference requires that the particle arrives. The method, for any species and with
cross sections that depend on energy, is in [nuclear interactions](nuclear-interactions-in-detector-material.md#survival);
D5 gives the average in a wide bin. Count the loss once: here or in the simulated acceptance.

## Common misconceptions and failure modes

- **"Different detectors, so independent."** Both can be blind at the same edge (D2).
- **Efficiency measured on events that already passed the tested trigger.**
- **Scale factor close to 1 taken as proof** that the simulation is right for another species or a higher energy.
- **Number per bin given beyond the last bin of the control sample,** without a mark.
- **Smooth curve through the factors, with the errors of the points kept.**
- **Diagonal errors handed over** when a fit made them correlated.
- **Time structure in the flux that follows the number of dead channels.**
- **Survival cancels in a ratio.** Only for equal cross sections; a particle and its antiparticle differ, most at low
  energy.

## Deliverables

- For each efficiency: method name, reference selection, population, denominator; result of the bias check.
- Counts per bin in data and simulation; factors; mode (`binned` or `model`), model and fitted range.
- Covariance with its components and the cause of each correlation; result of the check of the matrix.
- Start, model, largest `x` and added uncertainty of every extrapolation, declared before the result.
- Class per correction (per-period or time-averaged) with the test and its sensitivity.
- For a rare species: origin of each PDF, what was assumed equal, yields of secondaries with their uncertainty.

## Tool hooks

`efficiency_correction_factors.py --input DATA` turns counts in data and simulation into D1 per bin with a covariance:
mode `binned` (diagonal) or mode `model` (`constant`, `linear`, `log-linear`, `log-quadratic`; binomial likelihood, D4, with a
goodness of fit), not both. Systematic components are added with a declared correlation and the sum is checked. A bin with no or
only passing events gets a stated surrogate variance, never zero. Points beyond the bins used are listed without a
number: extrapolation is your step. Broad weights in simulation leave few effective failing events: the tool then warns, and
marks intervals that can be too short `approximate`. With fewer than 200 effective passing or failing events it takes the
larger of two variances and warns if that may be much too large. Rare heavy weights (samples mixed with very different weights) can make
intervals too short even with many events: look at the weights. For intervals of efficiencies it names the commands. Synthetic example:
`assets/efficiency-correction-factors.example.json`. `survival_feeddown.py compute --points POINTS` gives survival at each
point from tables of cross sections; `stability_monitor.py` tests a series of factors.

## Environment coverage

| Technique | COL | FXT | SPC | UGD | GND | NUC |
|---|---|---|---|---|---|---|
| Efficiency from reference samples | arxiv_1408.1251; arxiv_1611.09661 (triggers) | arxiv_2103.15389 | arxiv_1909.12860; arxiv_1206.1896 | gap | arxiv_1111.6764 | gap |
| Corrections beyond the control sample | arxiv_1603.05598 | gap | arxiv_1905.04229 | gap | gap | gap |
| Correlation between bins | gap | gap | arxiv_1206.1896 | gap | gap | gap |
| Change with time or conditions | arxiv_1408.1251 | arxiv_2103.15389 | arxiv_1007.0821 | arxiv_1705.06655 | gap | gap |
| Simulated PDFs corrected to data | gap | gap | arxiv_1909.12860 | gap | gap | gap |
| Background from the material | arxiv_2202.01549 | gap | arxiv_1007.0821; arxiv_1107.6000 | gap | gap | gap |
| Losses in the material | arxiv_1408.1251; arxiv_2005.11122 | arxiv_2103.15389 | arxiv_1107.6000 | gap | gap | gap |

Sourced cells lie in five environments. No source was found for NUC practice.

## Citations

Source IDs: `arxiv_<id>`; pages are PDF page indices of the arXiv file. All read 2026-12-23.

<!-- example: apparatus sources -->
- LHCb Collaboration, "Measurement of the track reconstruction efficiency at LHCb", JINST 10 (2015) P02007,
  arXiv:1408.1251.
- ATLAS Collaboration, "Performance of the ATLAS trigger system in 2015", Eur. Phys. J. C 77 (2017) 317,
  arXiv:1611.09661.
- ATLAS Collaboration, "Muon reconstruction performance of the ATLAS detector in proton-proton collision data at
  sqrt(s) = 13 TeV", Eur. Phys. J. C 76 (2016) 292, arXiv:1603.05598.
- NA62 Collaboration, "Measurement of the very rare K+ -> pi+ nu nubar decay", JHEP 06 (2021) 093, arXiv:2103.15389.
- DAMPE Collaboration, "Measurement of the cosmic-ray proton spectrum from 40 GeV to 100 TeV with the DAMPE satellite",
  Sci. Adv. 5 (2019) eaax3793, arXiv:1909.12860.
- Fermi-LAT Collaboration, "The Fermi Large Area Telescope on orbit: event classification, instrument response
  functions, and calibration", Astrophys. J. Suppl. 203 (2012) 4, arXiv:1206.1896.
- CALET Collaboration, "Direct measurement of the cosmic-ray proton spectrum from 50 GeV to 10 TeV with the
  Calorimetric Electron Telescope on the International Space Station", Phys. Rev. Lett. 122 (2019) 181102,
  arXiv:1905.04229.
- PAMELA Collaboration, "PAMELA results on the cosmic-ray antiproton flux from 60 MeV to 180 GeV in kinetic energy",
  Phys. Rev. Lett. 105 (2010) 121101, arXiv:1007.0821.
- K. Abe et al. (BESS-Polar II), "Measurement of the cosmic-ray antiproton spectrum at solar minimum with a long-duration
  balloon flight over Antarctica", Phys. Rev. Lett. 108 (2012) 051102, arXiv:1107.6000.
- Pierre Auger Collaboration, "Trigger and aperture of the surface detector array of the Pierre Auger Observatory",
  Nucl. Instrum. Methods A 613 (2010) 29, arXiv:1111.6764.
- XENON Collaboration, "First dark matter search results from the XENON1T experiment", Phys. Rev. Lett. 119 (2017)
  181301, arXiv:1705.06655.
- ALICE Collaboration, "Measurement of the low-energy antideuteron inelastic cross section", Phys. Rev. Lett. 125 (2020)
  162001, arXiv:2005.11122.
- ALICE Collaboration, "Measurement of anti-3He nuclei absorption in matter and impact on their propagation in the
  Galaxy", Nature Phys. 19 (2023) 61, arXiv:2202.01549.
<!-- /example -->
