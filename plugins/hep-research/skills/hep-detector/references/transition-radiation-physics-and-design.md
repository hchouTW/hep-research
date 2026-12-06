# Transition Radiation Physics and Detector Design

Transition radiation (TR) emission, radiators, X-ray absorption and detector architecture, and the single-environment
techniques: hadron separation, the Lorentz factor of nuclei and silicon TR. Time profile, tracklets, estimators,
calibration, rejection versus `gamma`, deliverables and the Tool hooks of `transition_radiation.py` are in
[transition radiation detectors](transition-radiation-detectors.md).

Environment codes: COL collider; FXT fixed-target and test beam; SPC space and balloon; UGD underground, neutrino
and rare-event; GND ground-based arrays; NUC nuclear and low-energy. Radiator, gas, layers, field, rate and track
source are parameters throughout. Source IDs: `arxiv_<id>` (`/` as `_`), `pdg_2026_<review>` (PDG RPP 2026; `<review>` the title slug: `passage-of-particles-through-matter` for the PDG passage
review, `particle-detectors-at-accelerators` for the PDG detectors review);
entries in [the TR bibliography](detector-principles-bibliography-transition-radiation.md); pages are PDF pages.

## Relations

- **Single interface** (exact for a vacuum-medium boundary and `gamma >> 1`; PDG passage review sec. 34.7.3,
  eqs. 34.45-34.46, p. 35): `I = alpha z^2 gamma hbar omega_p / 3`, `hbar omega_p = 28.81 eV sqrt(rho <Z/A>)`
  (`rho` in g/cm3); about 20 eV for styrene-like plastics, 0.7 eV for air.
- **Hardening, not yield** (exact to `(hbar omega_0 / gamma hbar omega_p)^2`; same sec., eq. 34.47, p. 36): the
  number of photons above a fixed fraction of `gamma hbar omega_p` is constant; above a fixed energy it grows as `(ln gamma)^2`.
- **Formation length** (exact, a definition; same sec., p. 36):
  `d(omega) = (2c/omega) (1/gamma^2 + theta^2 + omega_p^2/omega^2)^-1`, for `theta = 1/gamma` largest,
  `gamma c / (sqrt(2) omega_p)`, at `omega = gamma omega_p / sqrt(2)`; tens of micrometres. As the formation zone `Z_i`
  per medium: yield suppressed for a foil or gap much thinner than `Z_i` (arXiv:1111.4188 sec. 2.2, eq. 6, p. 4).
- **Emission angle** (approximate): about `1/gamma` for a single interface (PDG passage review sec. 34.7.3, p. 36);
  in a stack the radiator sets it, `theta ~ 1.2 / (omega1 sqrt(l1 l2))` (mrad; `omega1` in eV, lengths in mm) at the
  last interference maximum, near its limit from `gamma_sat` on, within a few mrad (PDG detectors review pp. 44-45, sec.
  35.6.5): photon and track deposits share a cell unless the cells are fine and far from the radiator (about 1 m
  gives separations near 100 um), or a magnetic field deflects the track to silicon strips at modest distances
  (arXiv:1901.11265 sec. 1, pp. 3-4).
- **Stack of `N_f` foils** (exact with absorption for regular spacing in the `gamma >> 1` small-angle limit of its
  phases; arXiv:1111.4188 sec. 2.2, eq. 5, p. 3): foil
  amplitudes interfere, times an absorption factor; soft photons are absorbed in the radiator. Without absorption the intensity
  grows as `N_f`, not `N_f^2` (PDG passage review sec. 34.7.3, p. 36); with it, the factor `1 - exp(-N_f sigma)` of a simpler,
  approximate form saturates it near `1/sigma` foils (an inference from arXiv:1111.4188 sec. 2.4, eq. 10, p. 5).
- **Threshold, saturation, spectrum peak** (approximate; PDG detectors review sec. 35.6.5, pp. 44-45):
  analytic forms `gamma_thr ~ l1 omega1 / c`, `gamma_sat = 0.6 omega1 sqrt(l1 l2) / c`,
  `omega_max = l1 omega1^2 / (2 pi c)`, `omega1` the foil plasma frequency, `l1` the foil thickness, `l2` the spacing;
  PDG's printed practical forms `gamma_thr ~ 3e3 omega1 l1`, `gamma_sat ~ 3e3 omega1 sqrt(l1 l2)`,
  `omega_max = 0.65 l1 omega1^2` (`omega1` in eV, lengths in mm, `omega_max` in keV) differ: converted with `hbar c`
  the analytic ones give 5.1e3, 3.0e3 and 0.81 keV, so only `gamma_sat` agrees and both sets are estimates
  (record which in the inputs and deliverables; practical ratio `sqrt(l2 / l1)`); use one set.
  Analytically `gamma_sat / gamma_thr = 0.6 sqrt(l2 / l1)`. It is 2-5
  for `l2 / l1` of 10-60, 10 near 280; arXiv:1901.11265 sec. 1 (p. 2) gives a factor of about ten above a threshold near
  5e2 and ties it to `l2 / l1`, which its typical foils and spacings allow. Most detectors choose
  `gamma_sat ~ 3000` (PDG detectors review, p. 46).
- **Absorption** (approximate; PDG detectors review sec. 35.6.5, p. 45): photoabsorption per atom goes as
  `Z^n / omega^3`, `n` between 4 and 5, so a low-`Z` radiator and a high-`Z` (xenon) gas. Of argon, krypton and xenon,
  xenon absorbs best below the krypton L edges (near 1.7 keV, about five times shorter at 1 keV) and from its own L edges (near 5 keV) to the krypton K
  edge (near 14 keV), krypton from there to the xenon K edge (near 35 keV), xenon again best above it (about four times
  shorter than krypton at 100 keV), the two close only between the krypton and the xenon L edges (about 1.7 to 5 keV); xenon's absorption length is about 2 mm at 3 keV and again just above the L edges near 5 keV, 10 mm at
  10 keV, 30 mm at 15 keV (read off the figure; gas density not stated), the text giving about 10 mm for
  TR of 3-15 keV (arXiv:1111.4188 sec. 3.1, Fig. 4, p. 7).

## Methods

| Situation | Method | Preconditions | Failure modes | Environments |
|---|---|---|---|---|
| Choosing a radiator | Regular foils, fibre or foam; irregular ones as a tuned regular radiator or an efficiency factor | Measured spectra to tune on | Foam gives less TR than foils at equal density; tuned parameters not unique, miss the momentum dependence | FXT (arXiv:1111.4188 secs. 2.3, 3.3.1; arXiv:physics/0402131 sec. 3); SPC (arXiv:1706.10182 sec. 2) |
| Setting the `gamma` window | Choose `l1`, `l2` and material for `gamma_thr`, `gamma_sat`, `omega_max` | Target species and momentum band | Saturation reached by the background species | FXT (PDG detectors review sec. 35.6.5, pp. 44-45; arXiv:1901.11265 sec. 1, pp. 2, 4); SPC (PDG detectors review p. 48; arXiv:2201.07901 abstract) |
| Detecting the photons | Xe-rich gas, thickness matched to the spectrum; build-up over thin layers | Gas purity; Xe content monitored | Argon fill loses TR; L-escape line; soft TR absorbed in the radiator | COL (arXiv:1702.06473 sec. 3.1); FXT (arXiv:astro-ph/0608641 sec. 4.3); SPC (arXiv:1706.10182 sec. 3) |
| Architecture | Thick radiator plus 2-4 cm Xe chamber per module, or thin straws through the radiator as part of a tracker | Space, material, rate | Few thick layers: fewer samples; thin layers: soft TR lost | COL (arXiv:1111.4188 secs. 4.1-4.3); FXT (arXiv:1111.4188 sec. 4.4; PDG detectors review p. 46); SPC (arXiv:1706.10182 sec. 2; arXiv:1111.4188 sec. 4.5) |
| Hadron separation | Long TRD; radiator sets with different thresholds; TR energy and angle | Fixed-target hadron or hyperon beam | All hadrons radiate at TeV momenta | FXT only (see below) |
| Lorentz factor of nuclei | `z^2`-scaled TR on top of the relativistic rise | Charge measured independently | Response gap at the onset | SPC only (see below) |
| TR energy and angle | Silicon strips or pixels behind the radiator; a field deflecting the track, or about 1 m of distance, separates the photons | Low occupancy | Photon-track association | FXT only, R&D (see below) |

**Single-environment techniques.** Hadron separation with TR exists only in fixed-target hadron and hyperon beams:
pions from protons and kaons in past detectors, pions identified in a hadron beam, and kaons
from pions stated feasible in a momentum window by one cited study, not shown (momenta: example below)
(PDG detectors review sec. 35.6.5, p. 48; arXiv:1111.4188 pp. 2, 5, secs. 1 and 2.4); a collider TRD separates hadrons
at low momentum by truncated-mean `dE/dx` instead (arXiv:1709.02743 sec. 11.1, Fig. 40, pp. 49-50). It needs longer
TRDs than electron identification and, at TeV where all hadrons radiate, several thresholds or the TR energy and angle
(arXiv:1901.11265 sec. 1, pp. 3-4); TeV hadron identification at modern or planned accelerators is a stated need (forward hadrons: sec. 1, p. 3;
a future accelerator experiment: arXiv:2201.07901 abstract). The Lorentz factor of nuclei is measured with TR only in balloons and space: no
accelerator gives heavy nuclei at the `gamma ~ 1e5` aimed at (arXiv:1111.4188 sec. 3.4.1, p. 15). Tuned radiators of
dense materials such as Al extend the rise to `gamma ~ 1e5` with photons up to 100 keV, with Compton-scatter detection
proposed (PDG detectors review sec. 35.6.5, p. 48); compound radiators of varied foils
are proposed to widen the range, their yield derived, not measured (arXiv:2201.07901 abstract). Composition by charge and mass, without TR:
[space-based direct detection](space-based-direct-detection.md#direct-detection-composition-and-the-local-antiparticle-excesses);
spectrum: [cosmic-ray spectrum](cosmic-ray-spectrum-and-composition.md#the-all-particle-spectrum-and-its-features)
and [composition](cosmic-ray-spectrum-and-composition.md#composition-and-its-observables). Silicon TR
detection (photons apart from the track, angle measured with energy) is test-beam R&D (PDG
detectors review p. 48; arXiv:1901.11265 sec. 1, p. 4; arXiv:1111.4188 sec. 3.4.2, pp. 15-16).

<!-- example: named apparatus and their numbers (balloon and fixed-target instances of the rows above) -->
- TRACER (balloon): `dE/dx` gives 10-400 GeV/amu; TR identifies particles above about 1000 GeV/amu, but
  400-1500 GeV/amu is excluded;
  more xenon moved the TR appearance threshold to `gamma = 785 +- 140` (arXiv:1108.4838 sec. 3.3, p. 7).
- CREAM-I TRD (balloon): `4 < gamma < 5e2` from the xenon relativistic rise, beam-test calibrated (arXiv:0808.1718
  sec. 2, p. 5); TR negligible below ~1 TeV/n, the tube signals essentially all ionization there (p. 11).
- Hadron separation, fixed-target beams: TRD prototypes with gaseous detectors separated pions from protons and kaons
  up to 200 GeV/c (PDG detectors review p. 48, its ref. [221]; arXiv:1901.11265 sec. 1, p. 3, its refs. [12-16]);
  pions identified in a 250 GeV hadron beam at Fermilab, and kaons from pions stated feasible roughly at
  200-700 GeV/c, by the same cited study (arXiv:1111.4188 sec. 1, p. 2, and sec. 2.4, p. 5, its ref. [44]).
- Silicon TR set-up, CERN SPS: double-sided strips (arXiv:1901.11265 sec. 1, p. 4) 2.2 m behind the radiator (sec. 2.2, p. 7).
<!-- /example -->

## Environment coverage

| Technique | COL | FXT | SPC | UGD | GND | NUC |
|---|---|---|---|---|---|---|
| Emission, `gamma` scaling, formation length | arxiv_1709.02743, arxiv_1702.06473 | pdg_2026_passage-of-particles-through-matter, arxiv_1111.4188 | arxiv_1108.4838 | gap | gap | gap |
| Radiators: threshold, saturation, irregular | arxiv_1709.02743, arxiv_1702.06473 (irregular radiators; threshold, saturation: gap) | pdg_2026_particle-detectors-at-accelerators, arxiv_1111.4188, arxiv_1901.11265, arxiv_physics_0402131 | arxiv_1706.10182, pdg_2026_particle-detectors-at-accelerators; arxiv_2201.07901 (proposal, abstract only) | gap | gap | gap |
| Self-absorption, Xe conversion, build-up | arxiv_1702.06473 | arxiv_1111.4188, arxiv_astro-ph_0608641, pdg_2026_particle-detectors-at-accelerators | arxiv_1706.10182 | gap | gap | gap |
| Architectures | arxiv_1111.4188 | arxiv_1111.4188 (sec. 4.4), pdg_2026_particle-detectors-at-accelerators | arxiv_1706.10182, arxiv_1111.4188 | gap | gap | gap |
| Hadron separation | gap with TR: a stated need at TeV (arxiv_1901.11265); `dE/dx`: arxiv_1709.02743 | pdg_2026_particle-detectors-at-accelerators, arxiv_1111.4188, arxiv_1901.11265 | gap | gap | gap | gap |
| Lorentz factor of nuclei | gap: no collider source read (arxiv_1111.4188 sec. 3.4.1, p. 15: no beams of heavy elements at `gamma ~ 1e5`) | gap for a measurement: beam tests calibrate (arxiv_0808.1718) or test radiators with `Z = 1` at `gamma ~ 1e5` and boron nuclei, setting not stated (arxiv_1111.4188 sec. 3.4.1, Figs. 12-13) | arxiv_1108.4838; arxiv_0808.1718 (relativistic rise; TR contribution: example above) | gap | gap | gap |
| Silicon TR energy and angle | gap | pdg_2026_particle-detectors-at-accelerators, arxiv_1901.11265, arxiv_1111.4188 | gap: proposed (arxiv_1111.4188) | gap | gap | gap |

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
