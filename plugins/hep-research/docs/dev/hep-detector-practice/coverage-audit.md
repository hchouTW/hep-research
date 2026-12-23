# Coverage audit (T2)

Marks: C covered (method, assumptions and failure modes described); P partial (named or in principle only); M missing
(absent or one sentence). Each keyword hit was read in context before a row was marked. Links are relative to
`skills/hep-detector/references/`. `coverage_audit.py` recomputes the counts and resolves the anchors.

## WP-BT

Read at 8b28e583a (page text equal to BASE dd1a63f02).

| Row | Mark | Anchors read | What is there | What is missing |
|---|---|---|---|---|
| BT1 | P | `track-fit-extensions-and-material-mapping.md#relations`, `track-fit-extensions-and-material-mapping.md#track-resolution-measured-in-data`, `in-situ-calibration-methods.md#alignment-and-momentum-scale` | relation 10 (unbiased residual), beam-test decomposition, telescope alignment | pointing resolution predicted at a device under test, unstable subtraction read as an upper bound, momentum scan |
| BT2 | M | `event-time-and-timing-association.md#synchronisation-of-separated-stations-or-modules` | time offsets of stations and modules | event matching by trigger number, counter wrap-around, loss of synchronization, common live sample |
| BT3 | P | `multisample-pid-and-reference-pdfs.md#control-samples-by-environment` | beam particles tagged by Cherenkov counters as examples | tagging efficiency, contamination propagated to the result |
| BT4 | M | `track-fit-extensions-and-material-mapping.md#methods-decision-table`, `calorimetry-ecal-hcal.md` | beam-energy error named once as a failure mode | removal of the beam spread, energy-scale uncertainty and its correlation |
| BT5 | M | `signal-formation-and-readout.md#charge-drift-diffusion-gain-losses`, `silicon-hit-reconstruction.md#methods` | angle scans named in one line; angle as a variable of corrections | scan design, edges and gaps, results per region |
| BT6 | P | `detector-simulation.md#worked-walkthrough-setting-up-a-geant4-simulation-for-a-calorimeter-test-beam-comparison`, `geant4-study-protocol.md#5-the-validation-ladder-and-verified-pitfalls` | walkthrough of a calorimeter comparison | list of upstream material and beam properties to simulate |
| BT7 | P | `silicon-hit-reconstruction.md#methods`, `signal-formation-and-readout.md#light-scintillation-wavelength-shifting-attenuation` | charge corrections from known-Z samples; Birks quenching | response against Z with a declared model, range limit, fragmentation check |
| BT8 | P | `calibration-and-alignment.md#test-beam-versus-in-situ-calibration`, `in-situ-calibration-methods.md#hadronic-calorimeters` | the conditions differ; scale transfer by sources | list of differences with a transfer uncertainty each |
| BT9 | M | `radiation-and-aging-effects.md#relations`, `radiation-and-aging-effects.md#radiation-fields-by-environment` | damage, hardness factor and annealing models | what to record for an irradiated device measured in a beam |
| BT10 | M | `front-end-calibration.md` | pedestal runs named | tracks per scan point, trigger budget, run plan, record per run |
| BT11 | P | `event-time-and-timing-association.md#track-to-hit-and-hit-to-event-association`, `event-time-and-timing-association.md#tool-hooks` | matching window and efficiency; chance rate as a control | window choice on the corrected plateau, random-coincidence correction, masks |

Write list: all 11 rows. No row changed from its expected mark. Found, not written: none.

## WP-HQ

Read at 17f07c7f0. Zero hits in the reference pages: burn-in, vibration, stress screening, traceability, serial number,
quality assurance or control, wafer, repeatability. "Outgassing" occurs once (ageing of gas detectors); "acceptance"
means geometrical acceptance; "qualification" means the qualification of a simulation.

| Row | Mark | Anchors read | What is there | What is missing |
|---|---|---|---|---|
| HQ1 | M | `radiation-and-aging-effects.md`, `geant4-study-protocol.md` | outgassing as a cause of gas ageing | screening profiles, failure mechanisms, qualification, acceptance and screening |
| HQ2 | P | `front-end-calibration.md#calibration-of-the-electronics`, `front-end-electronics-and-signal-processing.md#thresholds-fake-hits-and-zero-suppression` | pedestal, noise, injection and S-curve per channel | comparison before and after a stress, tolerances, repeatability, many channels |
| HQ3 | M | `beam-test-measurements.md#planning-the-measurement` | zero-failure bound for tracks | screening yield, failure criteria, what zero failures show |
| HQ4 | M | `front-end-calibration.md#calibration-of-the-electronics` | constants stored with intervals of validity | unit records, software version, environment log |
| HQ5 | P | `non-collider-muon-detection.md`, `in-situ-calibration-methods.md#hadronic-calorimeters` | a cosmic-ray test stand for a muon veto; source scans for calibration | test stand as an acceptance test and its limits |

Write list: all 5 rows. No row changed from its expected mark. Found, not written: none.

## WP-FX

Read at 7ef9b0649 (page text of these rows equal to BASE).

| Row | Mark | Anchors read | What is there | What is missing |
|---|---|---|---|---|
| FX1 | P | `reconstruction-performance-and-truth-matching.md#simulation-derived-versus-data-derived-performance`, `data-mc-validation-and-detector-systematics.md#control-samples-and-data-driven-methods`, `data-mc-validation-and-detector-systematics.md#scale-factors-and-reweighting` | redundancy of subdetectors named in one line; identical measurement of both efficiencies; tag and probe | choice of a reference sample without a resonance, its independence, measured bias |
| FX2 | M | `data-mc-validation-and-detector-systematics.md#scale-factors-and-reweighting` | "extrapolation uncertainty" named in a list | range declared in advance, model choice, growth of the uncertainty beyond the range |
| FX3 | P | `data-mc-validation-and-detector-systematics.md#systematic-uncertainties-sources-and-mapping` | correlated or uncorrelated across bins as a distinction | covariance of a fitted correction, one use of the statistics, separate components, check of the matrix |
| FX4 | P | `calibration-and-alignment.md#time-dependence-and-conditions-data`, `calibration-and-alignment.md#monitoring-stability-over-time` | intervals of validity; test of a series for changes | classification of each correction for a time-resolved measurement |
| FX5 | P | `multisample-pid-and-reference-pdfs.md#contamination-and-selection-bias-of-the-control-sample`, `charge-confusion.md#how-hep-detector-measures-the-rate` | conditions of a reference PDF; contamination of control samples; charge confusion | ranges without a clean sample for a rare species; secondaries made in the instrument |
| FX6 | P | `nuclear-interactions-in-detector-material.md#survival` | correction per bin with sigma(E) for nuclei | any species, tables with variable, unit and basis, averaging in a bin, one scale over all energies |

Write list: all 6 rows. No row changed from its expected mark. Found, not written: none.
