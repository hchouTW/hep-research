# Hardware Qualification and Stress Screening

How detector hardware is shown to be fit for use before it is installed: which environmental test looks for which
defect, how a functional test before and after a stress is compared, what a yield means, which records make a result
usable, and what a cosmic-ray or source test stand adds. Not repeated here: how pedestal, noise, gain and thresholds
are measured ([front-end calibration](front-end-calibration.md#calibration-of-the-electronics)) and what they mean
([front-end electronics](front-end-electronics-and-signal-processing.md#noise)); damage by dose and ageing in operation
([radiation and ageing](radiation-and-aging-effects.md)); performance in a particle beam ([beam-test
measurements](beam-test-measurements.md)). The choice of a binomial interval for a published efficiency belongs to
hep-measurement, and reliability models with their fits to hep-statistics.

A unit is the item that passes or fails: a chip, a hybrid, a module, a board. Environment codes: COL collider; FXT
fixed target and test beam; SPC space and balloon; UGD underground, neutrino and rare-event; GND ground-based arrays;
NUC nuclear and low-energy.

## Relations

| # | Relation | Status and validity | Source |
|---|---|---|---|
| H1 | change of a channel: `d = after - (before_1 + before_2)/2`; without a change its variance is `1.5 s^2`, with `s` the repeatability of one run | independent runs, equal `s` before and after | derived here |
| H2 | repeatability from the repeat difference `r = before_2 - before_1`: `s^2 = mean(r^2)/2` over `m` comparable channels, `m` degrees of freedom | Gaussian, no common shift between the runs; `r` and `d` are independent | derived here |
| H3 | significance of a change: `t = d/(s sqrt(1.5))`, Student-t with the degrees of freedom of `s` | as H1 and H2; one repeat of one channel has 1 degree of freedom | derived here |
| H4 | false alarms: `N` comparisons per unit at a family-wise rate `alpha` need a level of about `alpha/N` each (Bonferroni) | any correlation between the channels | standard |
| H5 | zero failures in `n` units: one-sided upper limit `1 - alpha^(1/n)` on the failure probability at confidence `1 - alpha` | exact binomial, units exchangeable | derived here |
| H6 | zero failures in `n` units: upper end `1 - (alpha/2)^(1/n)` of the central Clopper-Pearson interval at level `1 - alpha` | exact binomial; not the limit H5 | derived here |

At 95 % and `n = 100`, H5 gives 0.030 and H6 gives 0.036. Both are correct; each is labelled with its sidedness.

## Environmental tests and the failure mechanism each one targets

A test is chosen for a named failure mechanism. A test without one cannot be judged, because nobody can say what a pass
excludes.

| Test | Failure mechanism it targets | What it does not show |
|---|---|---|
| thermal cycling | solder joints, bonds, glue layers and parts with different expansion | failures that need vacuum or vibration |
| burn-in: powered operation for a declared time, often at raised temperature | early failures of components | wear-out; the failure rate late in life |
| thermal vacuum | overheating where only conduction cools; outgassing; defects of design and workmanship | mechanical fixation |
| pump-down with high voltage on | corona and arc discharge at intermediate pressure, near the minimum of the Paschen curve | insulation at full vacuum or at atmosphere |
| vibration and shock | bad solder joints, loose or missing fasteners, badly mounted parts | slow thermal fatigue |

- **Parameters come from the governing standard or the project specification**: range, rate of change, dwell, number of
  cycles, powered or unpowered. This page gives no default. The European space standard, for example, leaves the time and
  temperature of the burn-in to an agreement with the customer (ECSS-E-ST-10-03C Rev.1, 5.5.1.4, p. 73).
- **Pressure range of discharges.** A device that works in air and in high vacuum can still break down in between. The
  same standard asks for a sweep from 10 hPa to 0.1 hPa at the largest operating voltage (table 5-2, item 20, p. 53).
  High voltage that is off during ascent or pump-down is a documented operating rule, not a reason to skip the question.
- **Local temperature counts, not that of the chamber.** Powered parts can be tens of degrees above the plate.
- **A screening can damage good units.** Check that the profile stays inside the limits of every material as processed,
  not as listed in the data sheet, and measure the shape or another sensitive quantity before and after.

<!-- example: a screening that caused damage -->
Strip modules of the ATLAS ITk that had passed quality control failed current-voltage tests on their support structure
when cold. The investigation found that thermal cycling to +40 °C had permanently deformed the modules: the glue, cured at
room temperature, had its glass transition near +55 °C instead of about +100 °C, and powered modules exceeded it. With a
ceiling of +20 °C the shapes stayed within specification (arXiv:2503.03133, pp. 3, 10, 12-13, 15-16).
<!-- /example -->

## Qualification, acceptance and screening

- **Qualification** verifies a design, with a margin beyond the expected environment, on representative units that are
  normally not used afterwards.
- **Acceptance** verifies each production or flight unit at acceptance levels, after the design has been qualified. It
  looks for defects of workmanship and material.
- **Screening** stresses production units to make latent defects show. It is a use of the tests above, not another
  level of proof.

Usage varies between standards. ECSS defines qualification and acceptance by their margins (4.5.2 and 4.5.3, pp. 36-37).
GSFC-STD-7000B (1.8, pp. 1-4 and 1-5) says that acceptance tests also serve as a quality-control screen, and has a
protoflight category: qualification levels with acceptance durations on hardware that will fly. Name the standard and
its revision next to each of these words. Collider and underground projects often use "quality control" for acceptance
and screening together.

## Functional tests before and after

1. **Same test.** The same functional test, with the same software version and configuration, runs before and after each
   stress at a recorded temperature. Per channel it gives pedestal, noise, gain from calibrated injection, threshold and
   S-curve width (`frontend_response.py s-curve`), and dead or noisy flags. Take data during the stress too: some defects
   appear only when cold or hot and are gone afterwards.
2. **Tolerances are fixed before the screening**, per quantity, absolute or relative, and stored with a date and a
   checksum. A tolerance chosen after seeing the changes is a description of the data.
3. **Two questions, two answers.** Is the unit within its limits? Has it changed? A significant change is a finding even
   when the absolute limits still pass: it can be the start of a failure.
4. **Repeatability is measured, not assumed.** Repeat the test before the screening, including the steps that differ
   later: reconnecting, reseating, another day. A single repeat is not a known sigma: it gives one degree of freedom, and
   H3 must use Student-t with it. Judge each channel by its own spread, from as many repeats as the smallest change of
   interest needs; this still assumes Gaussian noise, and long tails give false findings the more, the more runs are used.
   Pooling the repeat differences (H2) needs fewer repeats, but only for channels that are equally
   stable; check that first. A robust spread, for example from the median absolute deviation, keeps unstable channels
   from hiding changes of the others. It does not protect against false findings among the unstable channels themselves.
5. **Many channels.** A unit with 1,000 channels and a rule of "three sigma" gives about three false findings per
   quantity. Declare a false-alarm rate per unit and correct for the number of comparisons (H4).
6. **Common shifts.** A shift shared by all channels of a unit (temperature, supply voltage, reference) is reported once
   for the unit. It breaks H2 when it occurs between the repeats, and it hides or imitates changes of single channels.
7. **A channel missing after the screening is a failure,** never a dropped row. The same holds for a channel that no
   longer converges in the fit.

<!-- example: tests before and after in space hardware -->
The hard X-ray spectrometer of ASO-S was tested with a barium-133 source before and after vibration and thermal tests:
the energy resolution was almost the same, 23 % at 32 keV and 16 % at 81 keV (arXiv:2005.07483, p. 8).
<!-- /example -->

## Failure criteria, screening yield and what it proves

- **Failure criteria are fixed in advance**: which quantity, which limit, how many bad channels make a bad unit, and
  what happens to a unit that is repaired and tested again.
- **Screening yield** is the number of units passing over the number tested, with a binomial interval of stated level
  and sidedness. Clopper-Pearson is a conservative choice and is named as such; the method follows
  [hep-measurement](../../hep-measurement/references/histograms-efficiencies.md). Count each unit once. State whether
  units that failed for reasons outside the test, such as handling, are included, and give both numbers.
- **Zero failures** among `n` units bound the probability of failing *that screening* (H5). This does not bound the
  failure rate in operation, which needs a life test or a reliability model with its own data.
- **Units are not independent draws** when they share a batch, a glue mix or a shift. One bad batch makes the binomial
  interval too narrow: give the yield per batch.
- **Claims about early failures need failure times,** not only counts. A burn-in shows that the rate falls only when the
  time of each failure is recorded.
- **An equivalent operating time depends on a model.** A burn-in at a higher temperature is converted to operating time
  with an activation energy for one mechanism. State the energy, its source and its uncertainty; other mechanisms are
  not covered by it.

<!-- example: yields and equivalent time -->
JUNO tested 6,950 readout units and rejected 64, a yield of 99.1 %. Only 8 of the rejections came from the electrical
tests, 56 from problems in assembly (arXiv:2301.04379, p. 22). For the SiPMs of JUNO-TAO, two weeks at 24 °C were
converted to 6.7 years at -50 °C with an energy of 0.366 eV (arXiv:2406.12912, p. 14). ATLAS ITk hybrids run for about
100 hours to catch early failures, and fail when more than 1 % of the channels fail (arXiv:2401.17054, p. 4).
<!-- /example -->

## Records and traceability

Per unit and per test, record: serial number and revision; parts, glue and batch; configuration; version and checksum of
the test software and of the tolerance file; environment log of temperature, pressure and humidity, time-aligned with
the test data; operator and date; each deviation from the procedure, with repairs and repeated tests. Raw data are kept,
so that a criterion can be applied again.

A missing record leaves the result of the unit `unvalidated`. It is not reconstructed from the plan. The environment log
decides how an outlier is read: in the burn-in of JUNO-TAO about 350 tiles failed a fit criterion, and most belonged to
one session with a sudden rise of the room temperature (arXiv:2406.12912, p. 12). <!-- example: source citation -->

## Cosmic-ray and source test stands

A test stand with cosmic-ray muons or a radioactive source checks the full chain, from the sensor to the recorded data,
with real signals at low rate. It finds what charge injection cannot: a bad bond to the sensor, a poor optical contact, a
wrong mapping.

- **The result is conditional.** Spectrum, angles and rate differ from operation, so an efficiency measured on the stand
  holds for the angles, the energies and the threshold of the stand.
- **Efficiency needs an external reference.** Select tracks with other detectors, never with the unit under test
  ([beam-test measurements](beam-test-measurements.md#reference-tracks-and-the-device-under-test)).
- **Low rate limits the precision per channel.** Plan the time from the counts per channel, not per unit.
- **A source is local and has its own spectrum.** Compare units in the same geometry, correct for its decay, and do not
  use its peak as an energy scale for other particles without a correction.

<!-- example: a cosmic-ray stand -->
For the cosmic-ray veto of Mu2e, three modules of a stack selected muons and the fourth was measured, with the natural
angular distribution: 3.4 million events in about two months (arXiv:2510.13798, pp. 10-11).
<!-- /example -->

## Common misconceptions and failure modes

- **"It passed, so it is reliable."** It passed one stress; H5 is about that stress only.
- **More stress is always safer.** Stress uses up life and can create the defect.
- **Limits checked, change ignored.** A channel that moved from one edge of the band to the other passes.
- **Significance against a sigma from one repeat,** or from other hardware.
- **Dead channels dropped before the comparison,** which makes the yield look better.
- **Tolerances widened after a bad batch,** without a new version and a reason.
- **Test at room temperature only,** when the detector will run cold.
- **Chamber temperature quoted as the temperature of the unit.**

## Deliverables

- The test plan: failure mechanism per test, standard and revision, profile, criteria and tolerances with their date.
- Results per channel before, during and after; changes with significance; missing channels.
- The verdict per unit, with the reason; units repaired or waived.
- Yield per batch and in total, with interval, level and sidedness; what it does not prove.
- Records as listed above, with `unvalidated` where one is missing.

## Tool hooks

`stress_screening.py compare --input DATA --tolerances FILE` compares each channel before and after a stress with the
limits of FILE (its checksum goes to the output) and tests the changes with a repeat run, H1 to H4: the shift common to
a unit is tested once and removed, and Holm's correction holds the false-alarm rate per unit for Gaussian noise. By
default each channel and each common shift is judged by the runs of its own unit, and `smallest_significant_change` and
`smallest_significant_common_shift` show what these can resolve: with two runs almost nothing, with ten about six
repeatabilities for one of 128 channels. `spread` `pooled` or `robust` needs fewer runs, but declares equally stable
channels and units. `noise_model` says for each unit whether the assumptions were `rejected` (findings are candidates
only), `not rejected`, or `not checked`; moderate departures, occasional outliers, long tails with few channels and less
stable single units can escape it. Give the `resolution` of rounded values such as ADC counts, times the gain of each
channel after a calibration: a quantity that looks rounded without one is not tested for significance, and
`significant_change` is then null unless another quantity changed. Rounding is not noticed when the calibration differs
between runs. A channel without a result after the stress fails; one without a result before it leaves the unit
incomplete, not passed. `yield` gives H6 and H5 with level and sidedness, in total and per batch. Synthetic examples:
`assets/stress-screening.example.json`, `assets/stress-screening-tolerances.example.json`.

## Environment coverage

| Technique | COL | FXT | SPC | UGD | GND | NUC |
|---|---|---|---|---|---|---|
| Thermal cycling | arxiv_2503.03133; arxiv_2401.17054 | gap | arxiv_2005.07483; standards | gap | gap | gap |
| Burn-in | arxiv_2401.17054 | gap | standards | arxiv_2406.12912 | gap | gap |
| Vibration, thermal vacuum, discharge | gap | gap | arxiv_2005.07483 (no discharge test); standards | gap | gap | gap |
| Functional test before and after | arxiv_2401.17054 | gap | arxiv_2005.07483 | gap | gap | gap |
| Yield and records | arxiv_2401.17054 (criteria) | gap | standards (records) | arxiv_2301.04379 | gap | gap |
| Cosmic-ray or source stand | gap | arxiv_2510.13798 | arxiv_2005.07483 (source) | gap | gap | gap |

Sourced cells lie in four environments. No source was found for GND and NUC practice.

## Citations

Source IDs: `arxiv_<id>`; pages are PDF page indices of the arXiv file; standards by their printed page. All read
2026-12-23.

<!-- example: apparatus sources -->
- ECSS-E-ST-10-03C Rev.1, "Space engineering: Testing", ECSS Secretariat, 31 May 2022.
- GSFC-STD-7000B, "General Environmental Verification Standard (GEVS) for GSFC Flight Programs and Projects", NASA
  Goddard Space Flight Center, 28 April 2021.
- R. Salami et al., "Quality concerns caused by quality control: deformation of silicon strip detector modules in thermal
  cycling tests", JINST 20 (2025) P03004, arXiv:2503.03133; erratum JINST 20 (2025) E12001, not read.
- A. Tishelman-Charny for ATLAS ITk, "The quality control programme for ITk strip tracker module assembly", JINST 19
  (2024) C03015, arXiv:2401.17054.
- X. Chen et al., "Burn-in test and thermal performance evaluation of silicon photomultipliers for the JUNO-TAO
  experiment", JINST 19 (2024) P07028, arXiv:2406.12912.
- A. Coppi et al., "Mass testing of the JUNO experiment 20-inch PMT readout electronics", Nucl. Instrum. Methods A 1052
  (2023) 168255, arXiv:2301.04379.
- D.-Y. Chen et al., "Environmental tests of the HXI spectrometer for the ASO-S mission", JINST 15 (2020) T10008,
  arXiv:2005.07483.
- S. Corrodi et al., "Performance studies of the Mu2e cosmic ray veto detector", Nucl. Instrum. Methods A 1083 (2026)
  171083, arXiv:2510.13798.
<!-- /example -->
