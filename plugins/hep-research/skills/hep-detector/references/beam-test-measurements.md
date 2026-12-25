# Beam-Test Measurements

How a detector is measured in a particle beam, and what the result is worth afterwards: planning the scan points and
the tracks they need, pointing resolution of the reference tracks, matching events between independent readout
systems, beam composition and beam spread, efficiency with random coincidences, scans in angle and position, response
to ions, irradiated devices, and the transfer to operating conditions. Not repeated here: the place of a beam test in
the calibration chain ([calibration](calibration-and-alignment.md#test-beam-versus-in-situ-calibration)); alignment
solvers ([in-situ calibration](in-situ-calibration-methods.md#alignment-and-momentum-scale)); track resolution measured
in data and the residual relations ([track-fit
extensions](track-fit-extensions-and-material-mapping.md#track-resolution-measured-in-data)); a Geant4 walkthrough of a
beam test ([simulation](detector-simulation.md#worked-walkthrough-setting-up-a-geant4-simulation-for-a-calorimeter-test-beam-comparison));
matching windows inside one experiment ([timing
association](event-time-and-timing-association.md#track-to-hit-and-hit-to-event-association)); damage models
([radiation and ageing](radiation-and-aging-effects.md)). Tuning simulator parameters to beam-test data, and the choice
of an interval for a published efficiency, belong to hep-statistics.

DUT is the device under test. Environment codes name the environment an instrument is built for, so a beam test of a
space calorimeter counts as SPC: COL collider; FXT fixed target and test beam; SPC space and balloon; UGD underground,
neutrino and rare-event; GND ground-based arrays; NUC nuclear and low-energy.

## Relations

| # | Relation | Status and validity | Source |
|---|---|---|---|
| B1 | unbiased residuals (DUT not in the track fit): `sigma_res^2 = sigma_DUT^2 + sigma_point^2` | exact for independent terms | arXiv:1603.09669 eq. 4, p. 9 |
| B2 | biased residuals (DUT in a linear least-squares fit with correct weights): `sigma_res^2 = sigma_DUT^2 - sigma_point,incl^2` | exact for that fit | same, eq. 3, p. 9 |
| B3 | momentum scan at fixed geometry and material: `sigma_res^2 = A + B/(p beta)^2` | `beta ≈ 1`, intrinsic resolutions independent of momentum | derived here from B1 and the Highland form |
| B4 | beam spread removed in quadrature: `sigma_det^2 = sigma_meas^2 - sigma_beam^2` | independent terms; both near Gaussian if the widths are cores or fitted sigmas | derived here (variances of independent terms add) |
| B5 | any hit in the window counts: `eff_meas = eff + (1 - eff) p`, so `eff = (eff_meas - p)/(1 - p)` | random hits independent of the true one | derived here |
| B6 | tracks for a half-width `delta` on an efficiency: `n ≈ z^2 eff (1 - eff)/delta^2` | normal approximation; not used near 0 or 1 | derived here |
| B7 | zero-failure demonstration of `eff >= eff_0` at confidence `1 - alpha`: `n >= ln(alpha)/ln(eff_0)` | exact binomial, no inefficient track seen | derived here |
| B8 | relative error of a Gaussian width from `n` residuals: `1/sqrt(2n)` | Gaussian, large `n`; a fitted core or tails need toys | derived here |

## Planning the measurement

1. **Precision first.** The target precision and the scan points (energy, angle, position, bias, threshold) come from
   the use of the result, before any beam time is requested. The tracks per scan point follow from them, counted in the
   smallest region that is reported, not over the whole device.
2. **Efficiency near 1.** B6 goes to zero there and is not used. Take `n` from the exact binomial interval, required to
   reach `delta` with a stated probability. To show `eff >= eff_0` with no inefficient track, B7 gives 299 tracks for
   0.99 and 2,995 for 0.999 at `alpha = 0.05`. When random coincidences are subtracted, size the off-track counts too.
3. **From tracks to triggers.** Recorded triggers = tracks needed divided by the fractions that survive the region, the
   track quality and the common live time. Each fraction is declared or measured in a pilot run.
4. **Calibration runs.** Pedestal, noise and calibration runs are scheduled at every change of a condition they depend
   on. One reference point is repeated through the campaign, so that a drift is seen and not absorbed into a scan.
5. **Record per run**: temperature, bias, threshold, angle, position, beam energy and composition, collimator settings.
   A missing value is recorded as `unknown`, not filled in later from the plan.

## Reference tracks and the device under test

- **Pointing resolution.** The predicted position at the DUT has an uncertainty `sigma_point` set by the intrinsic
  resolution of the reference planes, their positions, and multiple scattering in all material, air and the DUT
  included. Scattering dominates at low momentum and long lever arms, so the track model must contain it: a
  straight-line fit that ignores scattering reports a `sigma_point` that is too small. `sigma_point` belongs to one
  track model: use the value of the fit that gave the residuals.
- **Unbiased residuals** (B1) are the default. The DUT resolution is taken by quadrature only when the two terms are
  independent, and the uncertainty of `sigma_point` is propagated. When `sigma_point` is not clearly smaller than
  `sigma_res`, the subtraction is unstable: quote `sigma_res` as an upper bound on `sigma_DUT`.
- **Biased residuals** (B2) are narrower than the resolution. State which kind was used; mixing them gives the
  wrong sign. The general relation is number 10 of [track-fit
  extensions](track-fit-extensions-and-material-mapping.md#relations).
- **Momentum scan** (B3). A fit of the residual width at three or more momenta separates the scattering part `B` from
  the constant `A`. It does not separate the DUT from the reference planes: `A` contains the intrinsic terms of both.
  A fitted `A` or `B` below zero by more than about two errors is a sign of a wrong model or underestimated errors;
  within them it is compatible with zero. It is reported, not set to zero.
- **Alignment.** Shifts and rotations of the DUT are fitted on residuals. Check their correlation with the pointing
  model: a rotation error widens the residual in proportion to the distance from the axis and looks like resolution.
  Fit the alignment on one sample and quote the resolution on another.

## Matching events between readout systems

Reference tracker, DUT and beam instruments often have independent readout. A silent offset by one event destroys
every correlation while each system alone still looks healthy.

- **Match by key.** Each system records a trigger number, a timestamp, or both, and events are matched by them, never
  by order alone. Matching by order is only as good as a proof that both counts are equal at every point of the run.
- **Counter width.** A trigger number has finite width and wraps around. Unwrap it before matching; a repeated number
  after a wrap-around is valid, a repeated number inside one period is an error. A timestamp resolves the ambiguity if
  its drift over one period is smaller than half the period.
- **Desynchronization** shows as a loss of correlation, from some event on, in an observable that both systems record
  (track residuals, a common time). Test it per segment of declared length, at a declared false-alarm rate corrected
  for the number of segments. Segment length and correlation set what can be seen: state the probability to flag an
  uncorrelated segment. A changing beam profile can also lower the correlation. Repair a constant offset only if the
  moved data favour it after counting all offsets tried; else exclude the segment and report the fraction.
- **Common live sample.** An event counts only if every system was live. The busy and dead time of each system define
  that sample; a reference tracker with a long integration window records tracks for which the DUT was not sensitive,
  and these look like inefficiency unless a device with the DUT's time resolution selects the tracks.

<!-- example: trigger distribution and matching at beam telescopes, sources of the rules above -->
- One trigger logic unit clocks out only the lowest 15 bits of its 32-bit trigger number in its handshake mode; if a
  device's busy line is ignored, devices receive different numbers of triggers and data are realigned offline
  (arXiv:2005.00310, p. 9).
- A time stamp attached to each hit allowed recovery of a lost synchronisation, if not too severe; the telescope
  integrated 112 µs after a trigger and the DUTs 400 ns (ATLAS planar pixels; arXiv:1204.1266, p. 5).
- Order matching of the n-th event to the n-th trigger, with a not-busy signal in the trigger, was justified by equal
  counts in both systems (LHCb strip sensors; arXiv:1506.00229, sec. 2.3, p. 7).
<!-- /example -->

## Beam composition and tagging

- A secondary beam is a mixture of species that changes with momentum, polarity, target and collimators. The requested
  species is a setting, not a measurement.
- **Tagging** uses threshold or differential Cherenkov counters, time of flight, or a calorimeter. Each tagger has a
  tagging efficiency and a misidentification probability; both are measured (one tagger against another) or bounded.
- **Contamination** `f` of the selected sample shifts a mean response by `f (R_other - R)` and widens or skews the
  distribution. Propagate it to the measured quantity; a purity alone is not a systematic uncertainty.
- Taggers separate species only over part of the momentum range. Time of flight loses power as `beta` approaches 1; a
  threshold counter gives nothing when all species, or none, are above threshold.
- **Accidentals**: a particle from another bunch gives a wrong flight time. In a bunched beam they
  form structures at the bunch spacing, if the timing resolves it; in a debunched beam they are flat (derived here).

<!-- example: tagged low-momentum hadron beams for liquid-argon and scintillator neutrino detectors -->
- ProtoDUNE-SP: time of flight over 28.575 m with a resolution of about 900 ps, and two Cherenkov counters at different
  pressures, tuned per momentum (arXiv:2007.06722, sec. 3.1, p. 27).
- NOvA test beam: mass from the wire-chamber momentum and the time of flight; wrong pairs from other bunches appear at
  multiples of 18.83 ns; a Cherenkov counter is needed to separate electrons from muons and pions (arXiv:2609.10804,
  sec. 7.3, pp. 37-39).
<!-- /example -->

## Beam spread and energy scale

- A measured resolution contains the beam's own momentum spread, and a measured linearity contains the uncertainty of
  the beam-energy scale. Neither is a detector property.
- **Removal** (B4) needs the beam spread at the settings of each run, with its uncertainty: the spread depends on the
  collimators and on the position in the beam. For independent terms the variances add whatever their shape. If the
  quoted width is a Gaussian core or a fitted sigma, both terms must also be close to Gaussian; otherwise the beam
  spectrum is folded with the response model and compared with the data.
- **Stability.** The uncertainty of the difference grows as the two terms approach each other. This page's convention:
  warn when `sigma_beam^2` exceeds half of `sigma_meas^2`. A one-sided upper limit on `sigma_det` is reported in every
  case next to the central value, so that its coverage does not depend on a choice made after seeing the data; when
  the spread is not smaller than the measured width, only the limit is quoted.
- **Scale.** The beam-energy scale uncertainty is common to all energy points, apart from a part stated as independent
  per setting. Treating it as independent makes the chi-square too small, which hides a real non-linearity, and makes
  the slope too precise.

<!-- example: measured momentum spread of an electron beam line -->
DESY II beam line 21: spread from the width of the deflection angle in a magnet, with the width of the undeflected beam
subtracted in quadrature; (158 ± 6) MeV/c, independent of momentum, for the collimator openings given there
(arXiv:1807.09328, secs. 7.3.1-7.3.2, p. 43). The relative spread therefore falls with momentum.
<!-- /example -->

## Efficiency of the device under test

- **Definition.** Selected reference tracks in the region of interest with an associated DUT hit, divided by all such
  tracks. The track selection does not use the DUT.
- **Region and masks** are fixed before the efficiency is computed: dead and noisy channels, and their neighbours within
  the pointing resolution, are masked, and the masked fraction is reported with the result.
- **Association window** (space and time). A narrow window loses true hits and biases the efficiency low. The raw
  efficiency has no true plateau against window size, because random hits keep entering. Choose the window on the
  plateau of the corrected efficiency, on data not used for the result, or take the choice as a systematic uncertainty.
- **Random coincidence.** `p` is the probability of at least one unrelated hit in a window of the same area, duration
  and masks, placed away from the track where the occupancy is the same (beam profile and rate included). State the
  counting rule. When any hit counts, B5 holds; plain subtraction `eff_meas - p` is biased by `-eff p`.
- **Interval.** `p` is measured, not known, and its uncertainty enters the interval. The interval does not shrink to
  zero width at full efficiency.
- **Track quality.** A wrongly reconstructed reference track points where no particle went and counts as DUT
  inefficiency. Vary the quality cuts (for example `chi2/ndof`, a required hit in a reference plane with good time
  resolution) and quote the change as a systematic uncertainty.

<!-- example: selections used in published efficiency measurements -->
- Monolithic pixel sensor for a collider vertex detector: association within 1.5 pixel pitches and the same readout
  frame; tracks through masked pixels or their direct neighbours rejected; one edge row and column excluded and the
  exclusion varied; `chi2/ndof <= 5` (arXiv:2102.04025, sec. 5.2, p. 5).
- Irradiated ATLAS pixel modules: tracks need a hit in a timing reference sensor and lie outside masked, edge and noisy
  regions; the DUT is not in the track fit (arXiv:1908.10652, sec. 4, p. 5).
- An analysis framework offers association by distance to the cluster centre or to the nearest pixel; the second keeps
  large clusters from delta rays (arXiv:2011.12730, sec. 3.4, p. 8).
<!-- /example -->

## Scans in angle and position

- Cover the operating range of incidence angles and positions, edges and gaps between strips, pads, cells or modules
  included. A scan of the centre measures the best case.
- Report results per region. An average over edges depends on the beam profile, which is not the profile in operation.
- Weight the per-region results with the illumination expected in operation when one number is needed, and state it.
- Near an edge the pointing resolution mixes regions: use bins wider than `sigma_point`, or unfold the mixing.

<!-- example: position scan of a space calorimeter prototype -->
CaloCube: signal uniform to about 2% over most of the scanned area, with larger differences close to the crystal
borders; the authors note that beam-test incidence parallel to the gaps is not representative of an isotropic exposure
(arXiv:2110.01561, sec. 5, pp. 20-21).
<!-- /example -->

## Simulation of the beam test

A comparison with simulation tests the detector model only if the beam line is in the simulation:

- material upstream of and inside the setup: windows, air, trigger counters, reference planes, cold box, support;
- the beam's momentum spread, transverse profile, divergence and species composition;
- the trigger condition and the event selection applied to data, and noise and thresholds from the same runs.

Material before the detector makes showers start early and adds low-energy secondaries, which otherwise is read as a
wrong shower model.

## Response to ions

- With ion or fragmentation beams, the charge `Z` of each event is identified by detectors independent of the DUT.
  Selecting `Z` with the DUT itself removes the tails that are to be measured.
- Fit the response against `Z` with a declared model that allows saturation or quenching, and report the residual for
  every `Z`. A straight line in `Z^2` that fits up to carbon says nothing about iron.
- Do not extrapolate the model beyond the measured `Z` range: saturation outside it was not tested.
- Fragmentation upstream of or inside the DUT moves events to lower charge. Check it with a charge measurement on both
  sides of the DUT, and keep it apart from the resolution tail.

<!-- example: quenching curve of a plastic-scintillator charge detector in space (flight data, not a beam) -->
DAMPE: the Birks form did not reproduce the measured curve of apparent against true charge; a linear term was added to
the denominator (arXiv:1810.10784, sec. 3.4, eqs. 9-10, p. 14). Fragments from interactions in the upper layers can leave
tracks of their own (sec. 3.1, p. 7).
<!-- /example -->

## Irradiated devices

Results on irradiated devices are comparable only if these are recorded: fluence with its uncertainty and the hardness
factor used; particle type and energy of the irradiation; temperature during irradiation, storage and test; and the
annealing history (every time above the storage temperature, handling and transport included). See [radiation and
ageing](radiation-and-aging-effects.md) for the models that use them.

<!-- example: same target fluence, different irradiation temperature -->
Two ATLAS-type pixel sensors irradiated with neutrons to the same target fluence gave different efficiencies; the
modules had reached about 45 °C at one facility and about 100 °C at the other, and controlled annealing at 80 °C
also changed the efficiency. The authors favour annealing and name the different neutron spectra as another possible
cause (arXiv:1908.10652, secs. 5-6, pp. 5-7).
<!-- /example -->

## Transfer to operating conditions

List every difference between the beam test and operation, and for each one how it is transferred or measured in situ:

| Difference | Typical effect | Transfer |
|---|---|---|
| magnetic field | drift angle, photosensor gain | measured with field, or in-situ calibration |
| temperature, pressure or vacuum | gain, noise, gas density, geometry | coefficient measured over the operating range |
| rate and duty cycle | pile-up, baseline, space charge | rate scan to the operating rate |
| ageing and irradiation | charge collection, light yield, noise | irradiated devices; monitoring in operation |
| readout configuration | shaping, threshold, timing | same electronics, or both measured on one device |
| incidence angles and illumination | path length, edges | angle and position scan, reweighted |

Each row carries a transfer uncertainty. It is never zero by default: an effect that was not studied gets a bound and a
reason, or is listed as open.

## Common misconceptions and failure modes

- **The residual width quoted as the resolution.** It contains `sigma_point` (B1), or is reduced by the fit (B2).
- **Quadrature subtraction of nearly equal numbers.** The result is noise; quote the limit.
- **Equal numbers of events taken as proof of synchronization.** One lost and one extra trigger give equal counts.
- **A window chosen where the raw efficiency is highest.** That adds random coincidences.
- **An efficiency of 100% with zero uncertainty.** The binomial interval has a finite lower end.
- **The nominal beam energy used as exact,** or its scale error treated as independent between points.
- **Resolution at the cell centre quoted for the detector.**
- **A species setting of the beam line used as the particle identity.**

## Deliverables

- The run plan: target precision, scan points, tracks and triggers per point, calibration runs, repeated point.
- The run record with conditions per run, `unknown` where missing.
- Pointing resolution at the DUT with its method, and the kind of residual used.
- Matching rule, detected desynchronizations, excluded fraction, common live sample.
- Beam composition, tagging efficiency and contamination, with their effect on the result.
- Beam spread and energy-scale uncertainty per setting; central value and upper limit after subtraction.
- Efficiency with region, masks, window, `p`, interval method and level.
- Results per region, per angle and per `Z`; irradiation record where it applies.
- The transfer table with an uncertainty in each row.

## Tool hooks

`beam_test_checks.py COMMAND --input FILE` (inputs: `--help`; example `assets/beam-test-checks.example.json`):
`pointing` (B1, B2), `momentum-scan` (B3), `dut-resolution`, `beam-spread` (B4), `sync` (matching, repair),
`charge-scale` (response against `Z`), `plan` (tracks) and `efficiency` (B5). It refuses extrapolation in `Z`,
clustered counts and synchronization checks with little power. For a median, `charge-scale` needs the `signal_step` of
digitized signals. Shared values without it are refused; ADC counts with a common-mode correction or many gains only
get a warning, and too short intervals. Efficiency without random coincidences belongs to hep-statistics.

## Environment coverage

| Technique | COL | FXT | SPC | UGD | GND | NUC |
|---|---|---|---|---|---|---|
| Pointing resolution and residuals | arxiv_2102.04025 | arxiv_1603.09669 | gap | gap | gap | gap |
| Event matching between systems | arxiv_1204.1266; arxiv_1506.00229 | arxiv_2005.00310 | gap | gap | gap | gap |
| Beam composition and tagging | gap | gap | gap | arxiv_2007.06722; arxiv_2609.10804 | gap | gap |
| Beam spread | gap | arxiv_1807.09328 | gap | gap | gap | gap |
| Efficiency of the device under test | arxiv_2102.04025; arxiv_1908.10652 | arxiv_2011.12730 (association) | gap | gap | gap | arxiv_2107.11276 (neutrons, reference spectrum; no tracks) |
| Position scan, edges and gaps | arxiv_2102.04025 (edge exclusion only) | gap | arxiv_2110.01561 | gap | gap | gap |
| Response against `Z` | gap | gap | arxiv_1810.10784 (flight data) | gap | gap | gap |
| Irradiated devices | arxiv_1908.10652 | gap | gap | gap | gap | gap |

Sourced cells lie in five environments. No source was found for GND practice.

## Citations

Source IDs: `arxiv_<id>`; pages are PDF page indices of the arXiv file; all read 2026-12-23.

<!-- example: apparatus sources -->
- H. Jansen et al., "Performance of the EUDET-type beam telescopes", EPJ Tech. Instrum. 3 (2016) 7, arXiv:1603.09669.
- P. Baesso, D. Cussans and J. Goldstein, "The AIDA-2020 TLU: a flexible trigger logic unit for test beam facilities",
  JINST 14 (2019) P09019, arXiv:2005.00310.
- J. Weingarten et al., "Planar Pixel Sensors for the ATLAS Upgrade: Beam Tests results", JINST 7 (2012) P10028,
  arXiv:1204.1266.
- A. Abba et al., "Testbeam studies of pre-prototype silicon strip sensors for the LHCb UT upgrade project", Nucl.
  Instrum. Methods A 806 (2016) 244, arXiv:1506.00229.
- R. Diener et al., "The DESY II Test Beam Facility", Nucl. Instrum. Methods A 922 (2019) 265, arXiv:1807.09328.
- D. Dannheim et al., "Corryvreckan: a modular 4D track reconstruction and analysis software for test beam data",
  JINST 16 (2021) P03008, arXiv:2011.12730.
- R. Ballabriga et al., "Test-beam characterisation of the CLICTD technology demonstrator - a small collection electrode
  High-Resistivity CMOS pixel sensor with simultaneous time and energy measurement", Nucl. Instrum. Methods A 1006
  (2021) 165396, arXiv:2102.04025.
- M. Wagner et al., "First Annealing Studies of Irradiated Silicon Sensors with Modified ATLAS Pixel Implantations",
  JINST 14 (2019) C11003, arXiv:1908.10652.
- DUNE Collaboration, "First results on ProtoDUNE-SP liquid argon time projection chamber performance from a beam test
  at the CERN Neutrino Platform", JINST 15 (2020) P12004, arXiv:2007.06722.
- S. Abubakar et al. (NOvA Collaboration), "The NOvA Test Beam Experiment", arXiv:2609.10804 (preprint).
- O. Adriani et al., "The CaloCube calorimeter for high-energy cosmic-ray measurements in space: performance of a
  large-scale prototype", JINST 16 (2021) P10024, arXiv:2110.01561.
- T. Dong et al., "Charge measurement of cosmic ray nuclei with the plastic scintillator detector of DAMPE", Astropart.
  Phys. 105 (2019) 31, arXiv:1810.10784.
- S. Neupane et al., "Neutron detection efficiency of the Neutron dEtector with Xn Tracking (NEXT)", Nucl. Instrum.
  Methods A 1020 (2021) 165881, arXiv:2107.11276.
<!-- /example -->
