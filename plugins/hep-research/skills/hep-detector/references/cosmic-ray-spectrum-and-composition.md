# Cosmic-Ray Spectrum, Composition, and Propagation

Orients the astroparticle-physics references that follow
([extensive air showers](extensive-air-showers.md),
[ground-based arrays](ground-based-detection-arrays.md),
[imaging Cherenkov](imaging-atmospheric-cherenkov.md),
[neutrino astronomy](neutrino-astronomy.md),
[space-based direct detection](space-based-direct-detection.md)). Covers the
observable this whole domain measures - the differential flux of cosmic rays as a
function of energy, species, arrival direction, and time - and the astrophysical
processes (acceleration, propagation) that shape it. Detector-level material
(rigidity, material budget, PID) is in
[detector-systems-overview.md](detector-systems-overview.md) through
[particle-identification.md](particle-identification.md) and applies
unchanged to space-based spectrometers; this file is about the physics of the flux
itself, not how any one instrument measures it.

## The all-particle spectrum and its features

The cosmic-ray flux falls as a power law spanning more than ten decades in energy,
`dN/dE ~ E^-gamma`, with `gamma` around 2.7 below the knee and steepening above it. Below the knee the spectrum is
not one power law: direct measurements find a hardening of proton, helium and heavier spectra at a few hundred GV
and a softening at a few tens of TeV, and ground arrays now resolve a proton knee below the all-particle knee
(<!-- example: named apparatus -->LHAASO (GND) reports it at about 3 PeV, arXiv:2505.14447, read 2026-10-14<!-- /example -->). Take break positions and indices from the
primary papers or the experiment profile, not from this file.
Three named features mark changes in the underlying physics and are the primary
targets of composition and origin measurements:

Feature energies and indices below were checked 2026-09-25 against the PDG 2026
cosmic-ray review (revised March 2026; indices sec. 30.1, p. 1, feature energies sec. 30.2.2, p. 14, re-read
2026-11-29); see the latest-results policy in
[sources](../../hep-citations/references/primary-sources-and-version-checks.md).

- **The knee** (a few PeV): the spectrum steepens from `gamma ~ 2.7` to `gamma ~ 3`.
  The leading interpretation is a rigidity-dependent maximum energy of Galactic
  accelerators - light nuclei (proton, helium) cutting off first, heavier nuclei
  cutting off at proportionally higher energy per nucleus since acceleration and
  confinement scale with rigidity, `R = pc/(Ze)` (about `E/(Ze)` at these energies), not raw energy. This predicts a
  "knee" for each species in sequence, sometimes called the composition unfolding into
  a "second knee" (~100 PeV, steepening to `gamma ~ 3.3`) as iron's cutoff is reached.
<!-- example: experiment-specific illustration -->
- **The ankle** (~5 EeV): the spectrum flattens back toward `gamma ~ 2.5`. A further
  feature, the "instep", sits between the ankle and the suppression. In the Auger
  surface-detector fit (four power laws with smooth breaks) the index rises, i.e. the
  spectrum steepens, from `gamma_2 = 2.51 +- 0.03 (stat) +- 0.05 (sys)` to
  `gamma_3 = 3.05 +- 0.05 +- 0.10` at `E_23 = (13 +- 1 +- 2) EeV`, before the suppression
  at `E_34 = (46 +- 3 +- 6) EeV` (Phys. Rev. Lett. 125 (2020) 121106, arXiv:2008.06488v2,
  p. 6; Phys. Rev. D 102 (2020) 062005, arXiv:2008.06486v2, Table III, p. 14). A later
  data set rejects a model without the instep at 5.5 sigma and finds `gamma_3 = 2.99 +- 0.03`
  (stat) at `E_23 = 13 +- 1 EeV` (Phys. Rev. Lett. 135 (2025) 241002, arXiv:2506.11688v2,
  Table I, p. 6, reference declination band; full-range fit Fig. 3, p. 7; sec. IV, p. 7).
  PDG 2026 (sec. 30.2.2, p. 14) cites that paper and
  words the instep as "a further flattening beginning at 10 EeV"; take the direction of
  the index change from the Auger fits, not from that phrase. The
  standard interpretation is a transition from a steep Galactic component to a
  harder, extragalactic component that has overtaken it - though a purely propagation-
  driven "dip" scenario (pair-production energy losses of extragalactic protons on the
  CMB) predicts a similar flattening without invoking a new source population, and
  distinguishing the two requires composition, not just spectral shape.
<!-- /example -->
- **The GZK suppression** (starting around 5*10^19 eV = 50 EeV; whether it is a
  propagation (GZK) cutoff or the sources' maximum energy is still open): a cutoff from photopion production,
  `p + gamma_CMB -> Delta -> p/n + pi`, once a proton's energy exceeds the pion-
  production threshold in the CMB rest frame; for nuclei, photodisintegration on the CMB and the extragalactic background light shapes the spectrum in a similar way (PDG RPP 2026, Cosmic rays, sec. 30.1, p. 4, and sec. 30.2.2, p. 18), which matters because the composition becomes heavier above the ankle. This limits the horizon from which the
  highest-energy cosmic rays can reach Earth to roughly 100 Mpc (the "GZK horizon"),
  making UHECR arrival directions a probe of the local (not cosmological) source
  distribution - and making source identification a matter of nearby-source
  catalogs and magnetic-deflection modeling, not redshift.

Because the spectrum falls so steeply, small systematic shifts in the reconstructed
energy scale move a large number of events across any fixed threshold. For a flux
`dN/dE ~ E^-gamma` and an energy-scale error `delta` (measured energy `(1 + delta)`
times the true one), the flux at fixed measured energy shifts by
`(1 + delta)^(gamma - 1) - 1`, roughly `(gamma - 1) * delta` (one power of `1 + delta`
is returned by the stretched bin width): about 5% for `gamma = 2.7` and `delta = 3%`.
Report the absolute energy-scale uncertainty explicitly
whenever a spectral index or a feature location (knee, ankle, cutoff energy) is
quoted, and prefer forward-folding the assumed spectrum through the resolution rather
than unfolding a steeply falling flux bin-by-bin (see
[measurements-and-unfolding.md](../../hep-measurement/references/measurements-and-unfolding.md), which this
domain inherits unchanged).

## Composition and its observables

"Composition" means the mix of primary nuclear species (protons through iron and
beyond) as a function of energy, and every ground-based technique infers it
indirectly through the depth of shower maximum, `X_max` (see
[extensive air showers](extensive-air-showers.md)) or through the ratio of muon
to electromagnetic shower content - never through direct nuclear charge measurement,
which only direct measurements above most of the atmosphere provide (space-based
detectors and long-duration balloon-borne instruments). Two composition observables recur:

- **`<X_max>` and its energy dependence**, summarized by the elongation rate
  `D_10 = d<X_max>/d log10(E)` (the slope, not `<X_max>(E)` itself): a proton-dominated
  composition produces showers that penetrate deeper on average (larger `X_max`) with
  larger shower-to-shower fluctuations than an iron-dominated one, because a heavier
  nucleus behaves approximately as `A` independent nucleon-energy sub-showers
  (superposition model) that average out fluctuations and start higher in the
  atmosphere.
- **Muon content relative to a proton-shower reference**: heavier primaries produce
  more muons per unit energy than protons do. In the superposition model a nucleus of
  mass number `A` acts as `A` showers of energy `E0/A`, and since muon number grows
  sublinearly with shower energy (`N_mu ~ E0^beta`, `beta` about 0.9), the sum
  `A * (E0/A)^beta = A^(1-beta) * E0^beta` exceeds the proton value (see
  [extensive air showers](extensive-air-showers.md)). Every hadronic-interaction model used to
  predict this ratio is extrapolated far beyond its accelerator-calibrated energy
  range, and current models predict fewer muons than most experiments observe for the composition
  inferred from `X_max` (the "muon puzzle"; not all experiments see it, [extensive air
  showers](extensive-air-showers.md)) - treat any composition conclusion drawn from muon content as model-
  dependent until the interaction-model systematic is quoted alongside it.

Composition inferences are always relative to a chosen hadronic interaction model
(e.g. QGSJet, EPOS, SIBYLL); state which model and which version, since model choice
routinely shifts the inferred mean composition by more than the reported statistical
uncertainty.

## Acceleration

**Diffusive shock acceleration** (first-order Fermi acceleration) is the standard
mechanism: a particle gains energy by repeatedly crossing a shock front, scattering
off magnetic turbulence on each side, with a fractional energy gain per crossing
cycle. Two results follow directly and recur throughout the literature:

- It naturally produces a power-law spectrum in momentum/energy, with an index set by
  the shock compression ratio - the reason a `~E^-2` injection spectrum is the
  standard theoretical starting point before Galactic propagation steepens it to the
  observed `~E^-2.7`.
- The maximum achievable energy is set by how long the particle stays confined to the
  shock region, which scales with **rigidity**, not energy - the same rigidity
  dependence that produces species-ordered knee features.

Second-order Fermi acceleration (stochastic scattering off moving magnetic
inhomogeneities, without a shock) is far less efficient per encounter and is
generally treated as a subdominant or reacceleration process rather than the primary
mechanism for the bulk of the spectrum.

**Hillas criterion**: a source can confine (and hence accelerate) a particle only up
to the rigidity at which its Larmor radius no longer fits inside the source region,
`E_max ~ Z e beta_s B L` for magnetic field `B`, source size `L` and shock speed `beta_s c`, about `0.9 EeV * Z * beta_s * (B / 1 muG) * (L / 1 kpc)`. Plotting candidate
sources on a size-vs-field ("Hillas") plot is the standard first check of whether a
proposed source class can plausibly reach a given energy at all, independent of any
detailed acceleration model.

## Propagation

Owner: hep-theory. The transport equation and its terms (diffusion, convection, reacceleration, losses,
fragmentation and decay), the halo geometry, the diffusion coefficient, and what secondary-to-primary ratios such as
B/C constrain (the path length, separating a propagation effect from a source-spectrum effect) are in
[cosmic-ray propagation](../../hep-theory/references/cosmic-ray-propagation.md#the-model-families). What matters for
interpreting a measured spectrum on the detector side:

- **Anisotropy** is expected to grow with energy in a diffusive picture (fewer
  scatterings before escape, so the arrival direction retains more memory of the
  source), and a measured anisotropy amplitude and phase is one of the few
  observables that constrains the diffusion coefficient and the degree of large-scale
  regularity in the Galactic field independently of the spectrum shape.
- **Solar modulation** distorts the *low-energy* (below ~10s of GeV) part of the
  measured spectrum: the heliospheric magnetic field, carried by the solar wind,
  suppresses the flux reaching the inner heliosphere in a way that varies with the
  solar cycle. Any low-rigidity spectrum measurement must state the solar-activity
  epoch (and ideally the force-field modulation potential) it was taken under - see
  [space-based direct detection](space-based-direct-detection.md#solar-modulation) for what to state, and
  hep-theory's [force-field section](../../hep-theory/references/cosmic-ray-propagation.md#force-field-solar-modulation)
  for the formula used to compare measurements taken at different times.

## Deliverables

- The energy range and species (all-particle, or a specific nucleus/element)
  the reported flux refers to, and the hadronic interaction model assumed wherever a
  composition or muon-content statement depends on one.
- The absolute energy-scale uncertainty and its propagated effect on any quoted
  spectral index or feature location (knee, ankle, cutoff), given the flux's steep
  fall.
- Whether unfolding was done bin-by-bin or by forward-folding an assumed spectral
  shape through the response, given the steep-spectrum migration bias described
  above.
- For a composition claim: which observable (`<X_max>`, muon content, direct nuclear
  charge) was used, and the interaction-model dependence quoted alongside it.
- For a low-energy flux measurement: the solar-activity epoch/modulation potential and
  the geomagnetic cutoff applied (if ground- or near-Earth-based).
- For a propagation or anisotropy conclusion: which independent observable
  (secondary/primary ratio, anisotropy amplitude/phase) was used to separate a
  propagation effect from a source-spectrum effect.
