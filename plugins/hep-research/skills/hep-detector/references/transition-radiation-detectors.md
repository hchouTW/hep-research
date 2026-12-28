# Transition Radiation Detectors

Transition radiation detectors (TRD): time profile, tracklets, estimators, calibration, rejection versus `gamma`.
TR emission, radiators, absorption, architectures, hadron separation, the Lorentz factor of nuclei and silicon TR
are in [TR physics and detector design](transition-radiation-physics-and-design.md).
Elsewhere: TR in [signal formation](signal-formation-and-readout.md#light-scintillation-wavelength-shifting-attenuation),
technique comparison in
[particle identification](particle-identification.md#transition-radiation-detectors-trd); per-layer PDFs
and `multisample_pid.py` in [multisample PID](multisample-pid-and-reference-pdfs.md);
gas-gain equalization in [in-situ calibration](in-situ-calibration-methods.md#gas-gain-equalization); straws in
[gaseous tracking](gaseous-and-specialized-tracking-technologies.md#mwpcs-straw-tubes-and-rpcs);
simulator tuning is simcal ([TRD simcal](simulation-calibration/trd.md), hep-statistics);
training networks is hep-ml's ([learned particle identification](../../hep-ml/references/detector-signal-ml.md#learned-particle-identification),
[space ML](../../hep-ml/references/space-and-astroparticle-ml.md)).

Environment codes: COL collider; FXT fixed-target and test beam; SPC space and balloon; UGD underground, neutrino
and rare-event; GND ground-based arrays; NUC nuclear and low-energy. Radiator, gas, layers, field, rate and track
source are parameters throughout. Source IDs: `arxiv_<id>` (`/` as `_`), `pdg_2026_<review>` (PDG RPP 2026; `<review>` the title slug: `passage-of-particles-through-matter` for the PDG passage
review, `particle-detectors-at-accelerators` for the PDG detectors review);
entries in [the TR bibliography](detector-principles-bibliography-transition-radiation.md); pages are PDF pages.

## Relations

Emission, hardening, formation length, emission angle, foil stacks, threshold, saturation and absorption are in
[TR physics and detector design](transition-radiation-physics-and-design.md#relations); the relations of identification follow.

- **Layer likelihood** (exact as a definition; assumes independent layers; arXiv:1111.4188 sec. 3.2, eqs. 12-13, p. 8):
  `L_e = P_e / (P_e + P_pi)`, `P_k = prod_i P(E_i | k)`, with `P(E_i|k)` the
  measured per-layer spectra of identified particles.
- **Rejection versus length** (approximate, empirical; PDG detectors review p. 47 and Fig. 35.18, p. 47, sec. 35.6.5):
  at a fixed electron efficiency, the pion rejection grows exponentially with the overall detector length, with
  scatter from beam energy, use of the space and analysis (the fitted form and its range: example below).
- **Onset curve** (approximate, a fit form; arXiv:1709.02743 sec. 11, eq. 2, p. 48): the TR part of the most
  probable signal as a logistic function of `ln gamma`, added to a `dE/dx` parameterisation (eq. 1).

## Methods

| Situation | Method | Preconditions | Failure modes | Environments |
|---|---|---|---|---|
| Drift chamber with time sampling | Slice the signal in drift time; TR arrives at the radiator-side entrance (long drift) | Calibrated drift velocity and `t0`; ion-tail cancellation | Slices treated as independent | COL (arXiv:1709.02743 secs. 2.1, 11.2); FXT (arXiv:physics/0402131 secs. 3-4) |
| Hits on a track | Pad clusters per time bin into tracklets on a propagated seed; straw hits on a track; an extrapolated or stand-alone track in space | External tracker or enough TRD layers | Hits of a secondary or neighbour; wrong path length | COL (arXiv:1709.02743 secs. 8-8.2; arXiv:1109.5925 sec. 2); SPC (extrapolated or stand-alone: arXiv:1706.10182 sec. 2); FXT (arXiv:astro-ph/0608641 sec. 4.2.5) |
| Thick gas, full charge | Total charge or truncated mean | Many layers | Landau tail of the background | FXT (PDG detectors review sec. 35.6.5, p. 46; arXiv:1111.4188 sec. 3.2) |
| Thin gas | Cluster counting: hits above an optimal threshold (PDG detectors review sec. 35.6.5, p. 46; values of named detectors in the examples below); high-threshold fraction | Threshold stable in energy | Threshold drift with gain | COL (arXiv:1109.5925 secs. 2, 4); FXT (arXiv:astro-ph/0608641 sec. 5.1) |
| Best separation | Layer likelihood (charge; charge and largest-cluster position; per-slice charges), neural network | References from clean samples | Correlations ignored; bins that must be non-empty cost efficiency | COL (arXiv:1709.02743 sec. 11.2); FXT (arXiv:astro-ph/0608641 sec. 5; arXiv:physics/0402131 sec. 4, pp. 3-4, charge and position); SPC (arXiv:1706.10182 sec. 3) |
| TR plus `dE/dx` in one estimator | One likelihood per species from TR hits and a `dE/dx` measure | One reference set for both | Multiplying them as independent | COL only (arXiv:1109.5925 sec. 1); SPC correlates a separate `dE/dx` array with the TRD signal instead (arXiv:1108.4838 sec. 3.3, pp. 7-8) |
| Simulation of the response | PAI ionization in thin gas, tuned TR generator, delta-electron escape, empirical non-linearity | Flight or beam data per species | Tails wrong without delta escape; one non-linearity for point-like conversions and spread ionization | FXT (arXiv:1111.4188 sec. 4.3.1; arXiv:astro-ph/0608641 sec. 4.3); SPC (arXiv:1706.10182 sec. 2) |
| Response calibration | Gain per channel, then per chamber in time; then references in momentum or `gamma` bins; environment corrections | Clean samples; conditions record | References before the gain calibration; drifting Xe pressure | COL (arXiv:1709.02743 sec. 11.2); FXT ([gas gain](in-situ-calibration-methods.md#gas-gain-equalization)); SPC (arXiv:1706.10182 sec. 2; arXiv:1111.4188 sec. 4.5) |

Choosing a radiator, setting the `gamma` window, detecting the photons, the architecture, and the single-environment
techniques (hadron separation, the Lorentz factor of nuclei, TR energy and angle in silicon) are in
[TR physics and detector design](transition-radiation-physics-and-design.md#methods).

Rules that hold across the rows:

- **TR depends on `gamma` and `z^2`, not on mass** (`z^2`: PDG passage review sec. 34.7.3, p. 35). Electrons and muons at equal `beta gamma` give consistent signals, so muons
  calibrate the onset (arXiv:1709.02743 sec. 11, p. 47; arXiv:1702.06473 sec. 1, p. 4).
- **Rejection is not monotonic in momentum.** It improves through the onset and falls once TR saturates and the
  background's `dE/dx` rises (arXiv:1111.4188 sec. 3.2, Fig. 8, p. 10; arXiv:1709.02743 sec. 11.2,
  p. 51); against protons it also falls at high momentum (space example below), plausibly as their `gamma` nears the onset:
  an inference from two numbers of unstated signal efficiency, perhaps not comparable (arXiv:1706.10182 sec.
  1 states no mechanism).
- **The working point is an analysis choice.** Background efficiency depends strongly on it; 90% is the convention
  (arXiv:1111.4188 sec. 3.2, pp. 9-10). A momentum-dependent cut keeps it constant (arXiv:1709.02743 sec. 11.2, p. 51).
- **Time bins are correlated** in readouts that sample drift time. Ion tails carry charge into later bins; per-bin amplitudes cannot enter a likelihood
  as independent factors (arXiv:physics/0402131 sec. 4, p. 4; arXiv:1709.02743 sec. 8.2, p. 35): use joint
  references over slice groups (sec. 11.2, p. 51), cluster position with charge, or a network; tail cancellation
  helps (arXiv:1709.02743 sec. 8.2, p. 35).
- **TR builds up with depth in thin-layer detectors.** TR below about 4 keV is mostly lost in the radiator; harder
  photons are registered over several consecutive layers (PDG detectors review sec. 35.6.5, p. 46): electron deposits
  grow with depth, hadron ones stay flat (arXiv:1706.10182 sec. 3, p. 4), so references are per layer
  ([layer correlations](multisample-pid-and-reference-pdfs.md#layer-correlations)).

<!-- example: named apparatus and their numbers (collider, test-beam and space instances of the rows above) -->
- ALICE TRD: 6 layers, foam/fibre radiator, Xe-CO2 chamber with 3 cm drift (arXiv:1709.02743 sec. 1, p. 2); clusters
  from up to 3 adjacent pads per 100 ns time bin, straight-line tracklets (secs. 8.1-8.2, p. 35);
  7 slices of about 5 mm each; LQ7D's non-empty bins cost about 40% of
  electrons (sec. 11.2, pp. 50-51). Onset fit `TR/TR_mip = 0.706 / (1 + exp(-1.85 (ln gamma - 7.80)))`, half-maximum
  at `beta gamma = 2.4e3`, onset visible above `beta gamma ~ 800` (sec. 11, eq. 2, pp. 47-48). Pion rejection at
  1 GeV/c, p-Pb, 6 layers, 90% electron efficiency: about 70 (LQ1D), up to 410 with the time evolution (method not named, nor whether that 90%
  counts electrons lost to LQ7D's non-empty bins, sec. 13,
  p. 65; Fig. 42 right, p. 52), beside a design goal of 100 at 90% (sec. 11.2, p. 51); references
  centrality-dependent in Pb-Pb (about 15% shift, p. 51).
- ALICE TRD prototypes, CERN PS, 1-6 GeV/c: a likelihood on charge gives pion rejection about 100 at 90% electron
  efficiency, six layers extrapolated from four measured (Figs. 4-5); charge plus
  largest-cluster position about 1.6 times better (arXiv:physics/0402131 sec. 4, pp. 3-4); tuned regular-radiator
  parameters `l1 = 10 um`, `l2 = 80 um`, `N_f = 270` describe 2 GeV/c but not the momentum dependence (sec. 3, p. 3).
- ATLAS TRT: 4 mm straws (arXiv:1702.06473 sec. 3.1, p. 6); 70% Xe, 27% CO2, 3% O2 for TR photons of 6-15 keV;
  argon in leaking modules in Run 2 (p. 7); emission probability steps from about zero to its maximum between `gamma` 500
  and 2000 (sec. 1, p. 4). High threshold 6-7 keV; HT probability
  rises from 0.05 to a plateau of 0.2-0.3 by region; onset mapped with pions, conversion electrons and Z electrons
  (arXiv:1109.5925 secs. 2, 4.1, pp. 1-3).
- AMS-02 TRD: 20 straw layers, 20 mm fleece radiator, Xe/CO2 (91.5/8.5%); Geant4 fibre
  thickness tuned to 12 um against 10 um nominal; per-module gain versus time from protons (arXiv:1706.10182 sec. 2,
  pp. 1-2); flight data selected within +-30 mbar of the simulated 850 mbar xenon pressure (sec. 3, p. 4). Proton
  rejection above 1e4 at 10 GeV/c and 10 at 1 TeV/c, signal efficiency not stated in the source (sec. 1, p. 1, from its ref. [3]).
- AMS-02 TRD 20-layer prototype, CERN SPS X7: single-track roads of 1.5 and 5 tube diameters (arXiv:astro-ph/0608641
  sec. 4.2.5, p. 5); simulated (Geant3) TR photon detection efficiency about 30% above 5 keV, Xe L-escape line at 4.2 keV (sec. 4.3,
  pp. 5-6); cluster counting at 6.5 keV with `N_cut = 6`: proton rejection 360 +- 60 for 100 GeV protons at 89% electron
  efficiency (sec. 5.1, p. 6).
- TRDs of PDG detectors review Fig. 35.18 (among them NA34/HELIOS, R806, UA2, ZEUS, D0, NOMAD, ATLAS, ALICE, AMS,
  PAMELA): at 90% electron efficiency, with data of 1-40 GeV rescaled to 10 GeV when possible, the pion rejection
  grows as `5 x 10^(L/38)` for overall length `L = 20-100 cm` (sec. 35.6.5 and Fig. 35.18, p. 47).
<!-- /example -->

## Distinctive but generalizable features (TRDs)

- **Topology**: radiator-detector layers along the track; a deposit per layer, in drift chambers with a time profile.
- **Inverse problem**: species (or `gamma`) from per-layer deposits mixing ionization and absorbed TR.
- **Natural objects**: hit or cluster (a pad charge cluster, or a hit above threshold in cluster counting, arXiv:1709.02743
  sec. 8.1, arXiv:astro-ph/0608641 sec. 5.1: state which), tracklet, per-layer deposit and path length.
- **Informative residual**: most probable deposit or high-threshold probability versus `gamma`, against the onset; per-layer electron/hadron ratio versus depth or time slice.
- **Scaling**: threshold and saturation with `l1`, `l2`, `omega1`; yield `z^2`; rejection exponential in length.
- **Conventions**: working-point signal efficiency; rejection as inverse efficiency; reference binning.
- **Tails**: Landau and delta-electron tails, saturated channels, secondary tracks.
- **Dependence**: gas gain, xenon content and pressure, temperature, occupancy, incidence angle.
- **Data sample**: tagged beams (FXT); conversions, decays, tag-and-probe (COL); species from other subdetectors (SPC).
- **Transfers**: the `gamma` dependence, estimators, reporting. **Does not transfer**: references and thresholds
  across radiators, gases or gains.

## Common misconceptions and failure modes

- **A rejection without its momentum, efficiency, layer count, species pair and conditions.** One number at one
  momentum, without its efficiency, layer count, species pair and run conditions, can be neither compared nor
  extrapolated.

## Deliverables

- Radiator type and material; for regular foils `l1`, `l2` and count; for fibre or foam the density, nominal
  fibre diameter and radiator thickness; any tuned radiator parameter (equivalent `l1`, `l2`, `N_f`, fibre diameter, density) wherever used, with the momenta compared
  with data, agreement measure, its pass criterion fixed before the comparison and value at each, and validity ranges in `gamma`, one per compared species over the momenta that passed, used as their union, never their hull (outside it: an onset curve measured with the same radiator and gas within the references' conditions range, else `out-of-range`);
  `gamma_thr`, `gamma_sat` and their formula set; gas, its xenon fraction and
  pressure; layer count and gas thickness per layer; field, rate (occupancy) and track source.
- Estimator, its inputs (charge, threshold, slices, path length) and any requirement it imposes.
- Rejection with its interval at a stated confidence level and signal efficiency, for a stated species pair, versus
  momentum or `gamma`, with layers on track, samples and purity, and the closure and negative-control statuses.
- The onset curve from data (observable, fit form), with its samples and `gamma` ranges and the `gamma` values taken
  as the start of its rise and the start of its plateau.
- Calibration order, conditions ranges (gain, xenon pressure, temperature) and the reference version used.

## Tool hooks

- **Tool**: `transition_radiation.py` (`window`, `spectrum`, `score`, `efficiency`, `closure`, `negative-control`;
  `spectrum --compare-csv` is the independent reference for a simulated XTR column); outputs `unvalidated`, plus
  the sticky labels its inputs carry (`synthetic`, `asimov`, `failed`), which `--status` never upgrades.
- **Inputs**: per hit, layer, deposit (keV, gain-calibrated), path length (cm), optional slice charges; per track,
  momentum or rigidity and charge, and run conditions (gain, xenon pressure, temperature); references per species, layer and momentum or `gamma` bin, with conditions range;
  per radiator `gamma_thr` and `gamma_sat` with their formula set (analytic or practical, one for both), and, where
  available, the measured onset curve with its `gamma` range and the `gamma` values taken as the start of its rise and of its plateau, which then governs the statuses; for a tuned
  radiator, its tuned parameters and validity ranges in `gamma`, one per compared species (from the momenta whose agreement passed
  the criterion and that species' mass), each hypothesis `gamma` tested against their union, not their hull, whatever the reference binning.
- **Outputs**: per track, log-likelihood ratio per hypothesis pair and layers used; per sample, signal and background
  efficiency with binomial intervals at a stated confidence level, and rejection versus momentum or `gamma`.
- **Conventions**: signal efficiency fixed before the background is counted; rejection = 1 / background efficiency.
- **Closure test**: references built on one half of the control samples; in every momentum or `gamma` bin, at confidence level
  `(1 - alpha)^(1 / n_bins)` (Sidak; this page's convention, no source; `alpha` and `n_bins` fixed before the test and
  recorded), the interval on the disjoint half's signal efficiency minus the reference half's (the target) must hold 0, with half-width at most a stated tolerance (for
  example `0.25 (1 - eps_target)`; fixed before the test, at most this unless the record justifies more, and
  reported), and so must the interval on the two halves' background-efficiency difference, the reference half's interval half-width at most a stated
  fraction of the reference efficiency (for example 0.5, same rules), with at
  least a stated count of passing reference-half background events (for example 10); a bin short of either is `inconclusive`, and the check
  passes only if no bin fails, at most a stated share (fixed in advance, 0.3 the cap; at most this unless the record justifies more, and
  reported) is inconclusive and at
  least one bin is conclusive; it fails if any bin fails and is inconclusive otherwise.
- **Negative control**: two species in one `gamma` bin, scored with `gamma`-binned references (rebin a copy of
  momentum-binned ones, else report `inapplicable`; electrons and muons at equal `beta gamma`,
  muons radiator-first (cosmic ones selected by flight direction, arXiv:1709.02743 p. 46), matched in angle and conditions, most probable signals agreeing, p.
  47, sec. 11): at the electron working point of that copy (version recorded), the matched muons' efficiency
  (rejection `1 / eps_s`, not 1) minus that of disjoint electrons of the bin must have an interval holding 0, at the
  closure test's per-bin level (a simulated bremsstrahlung difference is only reported beside a failure: a momentum-using estimator
  reproduces it), half-widths within the closure tolerance (else `inconclusive`), bins combined as in the closure
  test; an inconclusive or `inapplicable` control is reported as not done, claiming no momentum independence; a pass covers only the copy tested;
  a separation means the estimator uses momentum or mismatched references, not TR.
- **Statuses**: per track and hypothesis `below-onset` (`gamma < gamma_thr` of the recorded set, or below the onset curve's rise),
  `TR-saturated` (`gamma > gamma_sat`, or on its plateau); `gamma` from momentum, or rigidity and charge, and the
  hypothesis mass; per track `ok`, `insufficient-layers`, `conditions-mismatch` (run conditions outside the
  references' range); per track, and per hypothesis for `gamma`-binned references, `out-of-range` (outside the
  references, or outside the tuned radiator's validity range with no measured onset curve covering the track's `gamma`); per check `passed`, `failed`, `inconclusive` (too few events or too wide an interval),
  `inapplicable`.

## Environment coverage

Rows for emission, radiators, absorption, architectures and the single-environment techniques:
[TR physics and detector design](transition-radiation-physics-and-design.md#environment-coverage).

| Technique | COL | FXT | SPC | UGD | GND | NUC |
|---|---|---|---|---|---|---|
| Time profile | arxiv_1709.02743 | arxiv_physics_0402131 | gap | gap | gap | gap |
| Clusters, tracklets, hits on track | arxiv_1709.02743, arxiv_1109.5925 | arxiv_astro-ph_0608641 | arxiv_1706.10182 | gap | gap | gap |
| Estimators | arxiv_1709.02743, arxiv_1109.5925 | arxiv_astro-ph_0608641, arxiv_1111.4188, arxiv_physics_0402131, pdg_2026_particle-detectors-at-accelerators | arxiv_1706.10182 | gap | gap | gap |
| Ionization under TR, simulation | gap | arxiv_1111.4188, arxiv_astro-ph_0608641 | arxiv_1706.10182 | gap | gap | gap |
| Response calibration | arxiv_1709.02743 | [gas gain](in-situ-calibration-methods.md#gas-gain-equalization) | arxiv_1706.10182, arxiv_1111.4188 | gap | gap | gap |
| Reporting rejection versus `gamma` | arxiv_1709.02743 (Fig. 43) | arxiv_astro-ph_0608641 (Figs. 15, 20) | gap: arxiv_1706.10182 gives no efficiency | gap | gap | gap |

`gap`: not found in the sources read. GND and NUC: no TRD surveyed. UGD and the filing of arxiv_1111.4188 Table 1 (p. 14) TRDs: as its sec. 1 (p. 1)
groups them: accelerator-based as COL (collider, secs. 4.1-4.3, p. 17) or FXT (fixed target, sec. 4.4, p. 30)
where the source says which, astro-particle as SPC only where sec. 4.5 (pp. 31-32) puts it on a balloon or in space; none is called underground or
neutrino there (so a UGD gap means no source read places a TRD underground), the sec. 1 list names four astro-particle TRDs outside Table 1, two on balloons
(sec. 4.5, p. 32) and one proposed in space (sec. 3.4.1, p. 15), SPC where cited, and one whose setting no source read states, filed in no cell, as is a Table 1
astro-particle TRD that sec. 4.5 places neither on a balloon nor in space (examples below), and a
row whose beam no source read states is filed in no cell (example below), as is arxiv_2201.07901's TeV hadron need
('a future accelerator experiment', abstract: collider or fixed target not stated).

<!-- example: a listed TRD and how this page files it -->
- NOMAD TRD: foils, Xe-CO2, 9 layers, 150 cm, pion rejection 1000 (arXiv:1111.4188 Table 1, p. 14); accelerator-based
  in sec. 1 (p. 1); no source read states its beam or environment, so no UGD cell cites it.
- MACRO TRD: in the sec. 1 (p. 1) list of astro-particle and cosmic-ray TRDs, not in Table 1; no source read states
  its setting, so no SPC or UGD cell cites it.
- WIZARD/TS93 and HEAT TRDs: short balloon flights (sec. 4.5, p. 32); ACCESS: a proposed space-borne concept (sec. 3.4.1,
  p. 15); PAMELA: in Table 1, but sec. 4.5 (p. 32) states no balloon or space placement, so no cell cites it.
<!-- /example -->

## Citations

Each source was read in its arXiv e-print on 2026-11-21/22 (PDG: the 2026 review PDFs, read 2026-11-29), except arXiv:2201.07901, read
in its abstract only; cells that link another reference rest on that reference's sources.
