# Hadronic Calorimeter Timing and Model Validation

How the time of a hadronic shower is reconstructed, and which observables validate the hadronic physics lists of a
calorimeter simulation. Energy reconstruction, compensation, the calibration chain and leakage are in
[hadronic calorimeter reconstruction](hadronic-calorimeter-reconstruction.md), whose relation numbers (HC1-HC9) this
page shares; physics-list choice is in [detector simulation](detector-simulation.md#physics-lists-and-their-validity)
and the [Geant4 study protocol](geant4-study-protocol.md) (secs. 3, 5 and 6; sec. 6 defines a variation by the model at the primary
particle and energy and counts none where that model is shared, which this page follows for response-type observables and extends for the time structure and late energy, where the neutron transport below 20 MeV, acting on secondaries, is the model producing the observable, see Methods). Fitting simulator parameters to data is simcal, owned by hep-statistics
([simulation-calibration/hcal](simulation-calibration/hcal.md)).

Environment codes (as in [comparison tables](detector-comparison-tables.md), column conventions): COL collider; FXT
fixed-target and test beam; SPC space and high-altitude balloon; UGD underground, neutrino and rare-event; GND
ground-based cosmic-ray and gamma-ray arrays; NUC nuclear and low-energy physics. Content for one environment carries its
code. Named apparatus and every performance number sit in example blocks.

## Relations

| # | Relation | Status and validity | Source |
|---|---|---|---|
| HC8 | first-order pulse time `t ~= C [(p-1) A_(p-1) + p A_p + (p+1) A_(p+1)] / (A_(p-1) + A_p + A_(p+1))` from the three samples around the peak `p` (the largest sample, the earliest on ties), then a pulse-asymmetry correction and an amplitude-dependent slewing term | approximate; for a pulse spread over three or four samples, not when two pulses overlap in the sampled window of the same cell (in COL: consecutive bunch crossings with similar amplitudes; flagged by the anomalous pulse shape) | arXiv:0911.4877, sec. 3, eqs. 1-2, PDF pp. 5-6 |

The time structure has a prompt component (relativistic hadrons, electromagnetic subshowers from `pi0` and `eta`) and
a delayed one reaching microsecond scales, mainly from neutrons; the absorber sets the neutron yield and the hydrogen
content of the active medium the sensitivity to MeV neutrons (arXiv:1404.6454, sec. 1, PDF p. 5). The hadronic
response therefore depends on the electronics integration time (PDG RPP 2025 sec. 35.10.3, PDF p. 101).

## Methods

| Situation | Method | Preconditions | Failure modes | Environments |
|---|---|---|---|---|
| Time per cell or cluster | sample-centroid time (HC8), pulse-shape and slewing corrections, per-channel offsets, out-of-time windows; simulation smeared to the measured time resolution | known pulse shape spread over three or four samples (HC8); offsets from beam, cosmic or calibration data; a measured time resolution for the smearing | late neutron energy outside the window changes the response; overlapping pulses | COL, FXT |
| Validating the hadronic model | compare data with at least two lists, or a list and another transport code such as FLUKA (its model assignment stated by hand), that differ in the model producing the observable: for response-type observables the inelastic model at the primary particle and energy (the variation rule of [Geant4 study protocol](geant4-study-protocol.md) sec. 6); for the time structure and late energy this page extends sec. 6, the model being the neutron transport below 20 MeV, which acts on the shower's secondaries (ParticleHP, data included, in the `_HP` lists and the Shielding family, protocol sec. 3, or a list's own slow-neutron treatment such as QBBC's, arXiv:1404.6454, sec. 5.1, PDF p. 12). State each list's model assignment at its Geant4 version. A pair standing for a model envelope must differ in that model at each energy the envelope covers, per particle family: for the inelastic model from `check_geant4_study.py variations` with `observable.domain` `hadronic`, run at each energy, never from `check_geant4_study.py confirm-models` (protocol sec. 5), which compares only the EM physics each run read back (`effective-em.json`), with no hadronic model and no energy, and serves EM differences only. A separate stated check, not a variation: the inelastic models each list uses over the energy range the shower's secondaries populate, since lists that share the primary's model can differ below it (the Binary cascade for nucleons below 1.5 GeV in QGSP_BIC against Bertini in FTFP_BERT, protocol secs. 3 and 6; QBBC against QGSP_BERT below 25 GeV, arXiv:1404.6454, sec. 5.1, PDF p. 12): a comparison says which ranges each pair varies, a tool row giving the same model shows only that the primary's model is shared, and an envelope from pairs that vary only part of the range covers only that part. `variations` states the inelastic model only when the study spec sets `observable.domain` to `hadronic`; the default `em` compares EM constructors, lists an EM-only pair such as FTFP_BERT against FTFP_BERT_EMZ as a change and gives QGSP_BIC and FTFP_BERT as the same model. With `hadronic`, the model comes from the run's probe (`--effective-config`: any list's inelastic model at the run's version, so a pair whose probed models differ is listed and an `_HP` variant against its base list is the same model) or, without a probe, from its table for QGSP_BIC and FTFP_BERT, their EM-suffix variants included, at Geant4 11.4.3 (any other list, an `_HP` variant included, or any primary other than p, n and pi+-, such as kaons, antiprotons, ions or pi0, as model unknown and not listed), so an assignment is stated by hand only without a probe. Rule `G4R-HP-NEUTRON` of protocol sec. 3 names the lists that carry ParticleHP but fires only for neutron observables (neutron flux, dose, capture or activation) with a primary below 20 MeV, never for a hadron time-structure study, so a clean `spec` report does not show the neutron transport was checked: state it by hand from the list's constructors at that version. With `hadronic` such a neutron-transport variation is never listed and not in the tool's `envelope_relative`; with the default `em`, QGSP_BIC_HP against QGSP_BIC is listed as an EM change, since QGSP_BIC_HP builds option 4. Check which rows the tool listed before adding one by hand, and add the neutron-transport variation once, from a pair with the same EM constructor (QGSP_BERT_HP against QGSP_BERT, or FTFP_BERT_HP against FTFP_BERT). Observables and their tool status (Tool hooks): the longitudinal profile from the front face (`longitudinal-profile`) and the mean response (`hadronic-response`), both setup-matched; resolution and radial width (published-data, interface only); the profile from the shower start (HC9 in the [main page](hadronic-calorimeter-reconstruction.md#relations)) and the time structure (no benchmark yet) | a model-independent observable and stated configuration; data not used in any tuning of the simulation | data or observables used to tune the simulation reused as validation; for response-type observables, lists that differ only in EM, elastic or cross-section data, and lists that share the inelastic model at the primary particle and energy, which protocol sec. 6 counts as no variation (for the time structure and late energy the low-energy neutron treatment, its data included, is the model producing the observable) | FXT only (COL: one list compared with data; SPC: list selection and a Geant4-against-FLUKA systematic; UGD: tuning data; none a validation point; GND, NUC: gap; coverage table) |

## Distinctive but generalizable features (timing and model validation)

- **Topology**: a prompt signal followed by sparse late hits from neutron scattering and capture.
- **Inverse problem**: the shower time from a few sampled amplitudes whose shape and size vary; for validation, which
  model component causes a data/simulation difference.
- **Natural objects**: pulse samples, cell times, cluster times, per-layer and radial profiles from the shower start.
- **Informative residual**: cell time minus a reference time against energy (slewing); data minus simulation per
  observable and energy.
- **Scaling**: the slewing correction grows as the pulse energy falls, up to the cap the source sets (HC8;
  arXiv:0911.4877, eq. 2 and the text after it); the delayed
  fraction grows with the absorber's neutron yield.
- **Conventions**: the time zero (bunch crossing in COL, beam counter in FXT, a cosmic or calibration reference) and
  the window; a physics list is named with its Geant4 version.
- **Tails**: late neutron hits, out-of-time overlaps; lists can agree on means and differ on widths and late energy (examples below).
- **Dependence**: integration time, absorber, active-medium hydrogen content, neutron transport precision.
- **Data sample**: tagged test beams (FXT); cosmic muons and beam data for synchronization (COL); data not used to
  tune the simulation for validation.
- **Transfers**: the estimator, the slewing form and the validation observables transfer; constants and list
  rankings do not.

## Common misconceptions and failure modes

- **One physics list called "validated".** Lists that agree on the mean response can differ on radial width, time
  structure or shower start; state which observable was tested.
- **Timing windows set from the electromagnetic pulse.** The delayed neutron component carries part of the
  hadronic signal; the window changes the response.
- **A tuned comparison read as validation.** Agreement on the data that tuned the simulation is not a validation
  point (the SPC and UGD entries of the coverage table below).

## Deliverables

- Time reconstruction: estimator, slewing and offset constants, window, and the simulation smearing that matches data.
- Validation: the observables, data sets and lists compared, and the model spread carried as a systematic.

## Tool hooks

**Hadronic benchmarks in `geant4_benchmarks.py`** (`run`, `plan-controls`; [protocol](geant4-study-protocol.md) secs. 5, 9):

- **`hadronic-response`** (setup-matched), the mean response to `pi+-` or protons. Inputs: the per-event CSV and run
  record (effective-config tree) of a Geant4 run of a stated configuration; `target_slabs`, each classified in
  `absorber_volumes` or `active_volumes` (an unclassified slab is a configuration gap); `sections`, each with its
  active deposit columns and a MIP calibration (a muon run of the same target, its target hash equal to the run's and
  its summary tied to that run record by `run.run_record.sha256`, the most probable deposit in one active layer by
  the A1.7 block-mode estimator); the per-block `estimator` the publication used
  (`mean`, or `gauss-2rms/1`, a Gaussian fitted within +-2 RMS of the mean; no default); a stated `systematic_relative`;
  a published fit of the same apparatus with its uncertainties, `linear/1` (`<E_vis>` in MIP `= u + v E`, one
  section) or `power-law/1` (`E_reco / E = 1 - a E^(m-1)`, `E_reco` summed over sections, each with its GeV per MIP
  and uncertainty), its `energy_scale` (`available-energy`: total energy for mesons, kinetic for baryons; or
  `beam-momentum`), `range_GeV` in the quantity the source states (`range_quantity`, default the `energy_scale`)
  and source with table and page; and a measured configuration hash computed from a
  geometry built from the apparatus description. Outputs: the batch mean over event blocks, `reference_value` and
  `reference_se` (parameters propagated without their correlation), tolerance parts (published, systematic, EM scale,
  `k_sigma` times the MC and MIP-unit SE; sections sharing one MIP unit, the same summary file by content under any path, add its SE linearly), verdict, scope (particle, energy, target hash) and
  `conventions_unchecked`: the cell threshold and event selection are recorded, not applied (the CSV holds section
  sums), so check them against the run by hand. Outside the fit range: not applicable (exit 3). Inputs are strict
  JSON with finite numbers (NaN or infinities in a CSV or run record, a negative `k_sigma` or GeV per MIP, a boolean
  energy or thickness, in the config or in an `absorber_volumes` or `active_volumes` entry with or without controls, are refused, exit 2) and `--out` is written atomically, so a failed write leaves no file.
- **`longitudinal-profile`** (setup-matched): `t_max`, the batch mean of Gamma-plus-`Q0` fits to the per-layer mean
  deposits at fixed depths from the front. `published.depth_origin` must be `front-face` for evidence (unstated is a
  convention gap); `shower-start` is refused, as a start-referenced fit needs per-event start alignment (HC9), which no
  benchmark makes. Version, validity, depth unit, fit range and function are echoed or unchecked: check them by hand,
  copy the alpha and beta uncertainties from the source page, and justify `systematic_relative` and any `k_sigma`
  other than 3 (neither is capped).
- Not benchmarked: resolution, mean shower radius, the profile from the shower start and the time structure (no
  tabulated qualifying data set, or no per-hit times): `published-data` comparisons (interface, handed to
  hep-statistics, never validation evidence).
- Negative control: Geant4 runs with the absorber areal density changed by a declared +-delta, in both directions.
  For `hadronic-response`, `control_rule` `declared-size/1`: `plan-controls --benchmark hadronic-response` gives, from
  the nominal alone, the +-delta for an expected shift of 1.25 x the planned detection limit through the MIP sampling
  fraction `A / (A + (1 + delta) P)` (`A`, `P`: copies x density x thickness x Bethe minimum of `active_volumes` and
  `absorber_volumes` per layer; approximate, as hadron and MIP sampling differ); a control counts when its run record
  shows the same change on every absorber volume and none on the active or unclassified ones (to 1e-6), its verdict fails and its
  expected shift is within 1.5 x the planned limit; only then is the benchmark evidence. A control whose run does not
  show its injection (an active or unclassified volume changed, absorbers changed by different amounts, a volume
  missing, a change other than `injected_relative`) is not counted, and `injection_not_realized` and the gap say which. For `longitudinal-profile`
  controls stay `shift-window/1` (record the expected shift by hand; caught and `|shift| <= 1.1 DL`, DL = tolerance +
  `|relative difference|` + t SE of the shift). State before the runs the largest DL that keeps the validation useful
  and treat a larger one as a gap; controls in one direction narrow the claim to that sign (`detection_limit_sign`).
  A physics-list swap is a model variation when the two lists differ in a model producing the observable: the
  inelastic model at the primary particle and energy, or, as the one exception for the time structure and late
  energy, the neutron transport below 20 MeV, which acts on secondaries, any other difference only in the
  secondaries' inelastic models being a stated check, not a variation, and a pair that differs in part of the range
  varying only that component (Methods row; protocol sec. 6; neutron transport: protocol sec. 3 for which lists carry
  ParticleHP, other lists, such as QBBC, carrying their own slow-neutron treatment, arXiv:1404.6454 secs. 5.1 and 7
  for its effect on the time structure); it is not a negative control. Controls run only for reference and
  setup-matched benchmarks.
- Statuses: labels from the script's `STATUSES`; every output carries the sticky labels of its inputs (`synthetic`
  for generated ones) in `status_label` and `status_labels` (one exception: a `check_geant4_study.py` convergence or
  variations file whose only label is `unvalidated` has no label fields, which `label` reads as `unvalidated`;
  stdout and the benchmarks file always have them), a failed run adds `failed`, `--status` adds a label and
  never upgrades a sticky one, and with `synthetic`, `asimov` or `failed` no benchmark is `validation_evidence`;
  `validated-in-scope` only from `check_geant4_study.py label --upgrade` (protocol sec. 7), which refuses (exit 2)
  inputs carrying a sticky label other than `unvalidated` and reads the benchmark and convergence files as given (keep them as the scripts wrote them): a setup-matched benchmark with
  `validation_evidence` (a pass on an isolated target whose hash matches the measured one, which the script only
  compares, so a hash copied from the run proves nothing; every control caught), a passed convergence gate, the
  declared scope inside the benchmark's (its particle and energy copied from the config: check them against the
  run's gun), a variation table with at least one change of the model producing the observable (listed by
  `variations` with `observable.domain` `hadronic` for the inelastic model at the primary energy; stated by hand
  without a probe and for a neutron-transport change), material inputs declared independent for every absorber
  (`reference_origin`, not verified) and no remaining gap; `failed` when a verdict fails or a control is not caught;
  otherwise `unvalidated`. Tested on synthetic inputs only: no Geant4 run has yet been compared with a qualifying data
  set (example below).

<!-- example: hadronic-response inputs from the CALICE Fe-AHCAL and W-AHCAL (arXiv:1412.2653, arXiv:1311.3505) -->
CALICE Fe-AHCAL (38 layers, 21 mm steel and 5 mm scintillator; sec. 2.1, PDF p. 6): `power-law/1` on available
energy, pi+ `m = 0.94 +- 0.04`, `a = 0.19 +- 0.03`, protons `m = 0.88 +- 0.04`, `a = 0.28 +- 0.05` (Table 2, PDF
p. 15), `E_reco` the Gaussian mean within +-2 RMS (`gauss-2rms/1`) and 0.0236 +- 0.0002 GeV/MIP for the AHCAL (sec.
3.2, PDF p. 12). CALICE W-AHCAL, pi+ 3-10 GeV/c (sec. 7, PDF p. 15; `range_quantity` `beam-momentum`): `linear/1` on available energy, `u = 3.95 +- 3.16` MIP,
`v = 25.56 +- 0.61` MIP/GeV (Table 4, PDF p. 26), hadron means from histogram statistics (`mean`; sec. 7, PDF p. 17),
cells above 0.5 MIP (sec. 3, PDF p. 8).
<!-- /example -->

## Environment coverage

| Technique | COL | FXT | SPC | UGD | GND | NUC |
|---|---|---|---|---|---|---|
| Shower timing | arxiv_0911.4877 | arxiv_1404.6454; pdg_2025_particle-detectors-at-accelerators | gap | gap | gap | gap |
| Physics-list validation points | gap (arxiv_1203.1302: a single-list data/MC comparison, QGSP_BERT, other lists only as MC-to-MC ratios for neutral hadrons, not a list validation) | arxiv_1412.2653; arxiv_1404.6454 | list selection (FTFP_BERT by beam-test and on-orbit data) and a hadronic-model systematic from data against FTFP_BERT below 400 GeV and FTFP_BERT against FLUKA above (arxiv_1909.12860), not a list-swap envelope or an independent validation | tuning data (arxiv_1501.06431), not an independent validation | gap for Geant4 physics-list validation (air-shower hadronic interaction models, such as those behind the muon puzzle, are a different model family with no validation data set here: [extensive air showers](extensive-air-showers.md#the-muon-puzzle)) | gap |

Shower timing has two environments; physics-list validation points have one (FXT), the COL cell being a gap.

## Worked examples

<!-- example: shower timing (arXiv:0911.4877, arXiv:1404.6454, PDG RPP 2025) -->
CMS HCAL: time resolution about 1.2 ns for showers above 100 GeV in test beams; optical summing of layers limits
hadron timing to about 1 ns; the slewing correction, for pulse energies E below 1 TeV only (none above), is `(3.59 ns) log10(1 TeV / E)`,
at most 10 ns; channels
synchronized within ±2 ns, derived and verified with beam-splash data; simulation smeared to match the measured time resolution
(abstract and secs. 2.1, 3, 4.1, 4.2, PDF pp. 1, 5-6, 8-9).
CALICE T3B (15 SiPM tiles, 2.4 µs window): late energy is more
pronounced in tungsten than in steel; QGSP_BERT (Geant4 9.4p03, section 5, PDF page 12) overestimates late deposits
in tungsten for 60 GeV hadrons (section 4, PDF page 10), with the mean time of first hit too large by 2.0 ns at
9.2 cm and 7.8 ns at 40.2 cm, while QGSP_BERT_HP (high-precision neutrons below 20 MeV, otherwise identical to
QGSP_BERT) and QBBC (another slow-neutron treatment, and FTF between 4 and 25 GeV, Bertini below 5 GeV and the Binary
cascade for nucleons below 1.5 GeV, where QGSP_BERT uses LEP between 9.5 and 25 GeV and Bertini below 10 GeV;
section 5.1, PDF page 12) agree,
overestimating it by only 1-2 ns beyond 10 cm (sec. 6.4
and sec. 7, PDF pp. 21-22). PDG RPP 2025 sec. 35.10.3 (PDF p. 102): in HGCAL prototype beam tests (its ref. [491]),
timing reached 60 ps per channel and better than 20 ps for full showers at the highest energies.
<!-- /example -->

<!-- example: physics-list validation points (CALICE Fe-AHCAL, MINERvA, DAMPE) -->
CALICE Fe-AHCAL, 10-80 GeV: FTFP_BERT (Geant4 9.6.p01, section 2.2, PDF page 6) predicts the proton mean radius within
uncertainties and underestimates the pion radius by about 5-7%; QGSP_BERT (Geant4 9.6.p01) underestimates the width by
about 10% above 10 GeV (sec. 3, PDF p. 20). MINERvA test-beam replica: Geant4 simulation, tuned with these data
(arXiv:1501.06431 sec. 4, PDF p. 14; not an independent check), agrees better than 4% for the calorimetric response,
though some features are not precisely modelled (abstract, PDF p. 2). DAMPE (Geant4 10.3): FTFP_BERT was chosen over
QGSP_FTFP_BERT by comparing longitudinal and transverse shower development with beam-test and on-orbit data
(arXiv:1909.12860, PDF p. 7); the hadronic-model systematic on the proton flux is about 7% below 400 GeV, from the
400 GeV test beam against FTFP_BERT (the one test-beam point used: 5 and 10 GeV lie below the range, 150 GeV is
statistics-limited), and 7-10% above, from FTFP_BERT against FLUKA (PDF p. 13).
<!-- /example -->

## Citations

The full entries are in this list, each with its DOI or arXiv id (the source IDs above are `arxiv_<id>` and
`pdg_2025_particle-detectors-at-accelerators`). Entries that name an apparatus sit in the example block.

- S. Navas et al. (Particle Data Group), "Particle detectors at accelerators", sec. 35.10.3 "Hadronic calorimeters" (revised August 2025 by F. Sefkow and F. Simon), in Review of Particle Physics, Phys. Rev. D 110 (2024) 030001 and 2025 update, DOI 10.1103/PhysRevD.110.030001, <https://pdg.lbl.gov/2025/reviews/rpp2025-rev-particle-detectors-accel.pdf> (read 2026-11-20).

<!-- example: apparatus sources -->
- S. Chatrchyan et al. (CMS Collaboration), "Performance of CMS hadron calorimeter timing and synchronization using test beam, cosmic ray, and LHC beam data", JINST 5 (2010) T03013, DOI 10.1088/1748-0221/5/03/T03013, arXiv:0911.4877 (read 2026-11-20).
- ATLAS Collaboration, "Single hadron response measurement and calorimeter jet energy scale uncertainty with the ATLAS detector at the LHC", Eur. Phys. J. C 73 (2013) 2305, DOI 10.1140/epjc/s10052-013-2305-1, arXiv:1203.1302 (read 2026-11-20).
- C. Adloff et al. (CALICE Collaboration), "The time structure of hadronic showers in highly granular calorimeters with tungsten and steel absorbers", JINST 9 (2014) P07022, DOI 10.1088/1748-0221/9/07/P07022, arXiv:1404.6454 (read 2026-11-20).
- B. Bilki et al. (CALICE Collaboration), "Pion and proton showers in the CALICE scintillator-steel analogue hadron calorimeter", JINST 10 (2015) P04014, DOI 10.1088/1748-0221/10/04/P04014, arXiv:1412.2653 (read 2026-11-20).
- L. Aliaga et al. (MINERvA Collaboration), "MINERvA neutrino detector response measured with test beam data", Nucl. Instrum. Methods A 789 (2015) 28, DOI 10.1016/j.nima.2015.04.003, arXiv:1501.06431 (read 2026-11-20).
- Q. An et al. (DAMPE Collaboration), "Measurement of the cosmic-ray proton spectrum from 40 GeV to 100 TeV with the DAMPE satellite", Sci. Adv. 5 (2019) eaax3793, DOI 10.1126/sciadv.aax3793, arXiv:1909.12860 (read 2026-11-20).
<!-- /example -->
