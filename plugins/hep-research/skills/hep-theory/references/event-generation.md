# Event Generation

Covers the layer upstream of the detector: producing the particle-level events that
detector simulation then propagates. Deliberately complements rather than repeats
[weights-normalization.md](../../hep-measurement/references/weights-normalization.md), which owns
luminosity, cross-section normalization, and the sum-of-weights convention, and
[systematics.md](../../hep-measurement/references/systematics.md), which owns how theory variations
enter the likelihood. What is added here is the structure of the generation chain and
the failure modes specific to it. The downstream stage is
[detector simulation](../../hep-detector/references/detector-simulation.md).

## The generation chain

Simulated events are built in stages, each with its own approximation and its own
uncertainty:

1. **Parton distributions** describe the momentum fractions of the incoming partons in
   the colliding hadrons (or, for a non-collider experiment, the incident flux model
   plays the analogous role of specifying the initial state).
2. **Matrix element** - the fixed-order calculation of the hard process, at leading or
   next-to-leading order, for a chosen final-state multiplicity.
3. **Parton shower** - resummation of soft and collinear emissions, evolving the hard
   process down to a low scale.
4. **Hadronization** - conversion of partons into hadrons, described by a
   phenomenological model with parameters tuned to data.
5. **Decays** of unstable hadrons and taus, often handled by a dedicated package.
6. **Underlying event and multiple parton interactions**, plus, where relevant,
   overlaid pileup interactions.

Each stage is a separate source of uncertainty and each is tuned separately. The output
is a particle-level event record - typically interchanged as LHE for the matrix-element
stage and HepMC for the showered, hadronized event.

## Matching and merging: the double-counting problem

A matrix element with an extra explicit parton and a parton shower emitting that same
parton describe the *same* configuration. Combining them naively double counts it. The
standard remedies - merging schemes for combining multiplicities at leading order,
matching schemes for avoiding double counting at next-to-leading order - all work by
introducing a separation scale and vetoing shower emissions that the matrix element
already covers.

Three consequences matter in practice:

- **The merging scale is not physical.** Results must be insensitive to it within
  uncertainty. A visible dependence means the merging is not working, and the standard
  check is to vary the scale and confirm stability of the distributions actually used
  in the analysis - not just of the inclusive cross section, which is much less
  sensitive.
- **A discontinuity at the merging scale** in a jet-multiplicity or jet-pT
  distribution is the characteristic symptom of a misconfigured merge, and it is
  usually visible only in the specific variable where the transition occurs.
- **Samples generated with different multiplicities must be combined with the
  scheme's own weights**, not stacked by cross section as if they were independent
  processes. Doing the latter is the most common way to silently double count.

## Negative weights

Next-to-leading-order generators produce events with negative weights, which are not a
defect but a necessary part of the cancellation between real and virtual contributions.
Handling them correctly is a hard requirement:

- **Never discard negative-weight events**, and never take absolute values. Both bias
  the prediction.
- **The effective statistical power is reduced.** A sample with a fraction `f` of
  negative-weight events has an effective size smaller than its entry count by roughly
  `(1 - 2f)^2`, so a sample with 25% negative weights carries only about a quarter of
  the statistical power its entry count suggests. Quote effective sample size, not
  entries.
- **Bins can go negative** from statistical fluctuation. As stated in the analysis
  invariants, do not silently clip - investigate whether it is statistics, binning, or
  a genuine modeling problem, and treat the bin properly in the likelihood.
- **Normalization uses the sum of weights of the full production**, not the selected
  entry count. This is the rule in
  [weights-normalization.md](../../hep-measurement/references/weights-normalization.md) and it is
  violated most often when a sample is split across production batches or partially
  reprocessed.
- **Selected-event statistics** (`<plugin root>/skills/hep-theory/scripts/event_weights.py`
  with `selected`): the output gives `selected_sum_w`, `selected_sum_w2`,
  `selected_effective_sample_size` = (sum w)^2 / sum w^2 and
  `selected_relative_stat_uncertainty` = sqrt(sum w^2) / |sum w| over the selected events,
  besides the selected cross section normalized to the full sum. A selected sum <= 0 is
  refused, not flagged (`selected_non_positive_sum: "refused"`). Indices must be distinct
  integers in 0..N-1; non-finite weights, sigma_pb <= 0 and a negative luminosity are refused.

## Systematic variations from generation

Generator-level uncertainties are usually delivered as per-event weight vectors, which
is efficient but easy to misuse:

- **Scale variations** (renormalization and factorization) are conventionally taken as
  an envelope over a set of discrete variations, excluding the combinations where the
  two scales move in opposite directions. State which envelope convention was used;
  they differ and are not interchangeable.
- **PDF uncertainties** must be combined according to the set's own prescription -
  Hessian sets and replica-based sets require different formulas, and applying the
  wrong one gives an uncertainty that can be wrong by a large factor.
- **Parton-shower and hadronization variations** generally require alternative samples
  or dedicated weights, not scale weights, and their statistical uncertainty is often
  comparable to the effect being measured - smoothing or a shape-only treatment may be
  needed, and must be documented.
- **A weight-based variation only captures rate and shape at the same particle-level
  configuration.** Where a variation changes the kinematics enough to alter object
  reconstruction or category assignment, it must be propagated through reconstruction,
  not applied as a final histogram weight - the analysis invariant on kinematic
  variations applies here too.

Do not treat a generator's central prediction as data. A tuned generator reproduces the
data it was tuned on, which makes agreement in those observables uninformative; the
meaningful comparisons are in observables outside the tuning set.

## Perturbative order, matching and merging in practice

- **State the order of each piece:** the matrix element (LO, NLO, with how many extra partons), the shower's
  logarithmic accuracy as the authors claim it, and whether the sample is matched (NLO + shower) or merged
  (several multiplicities). Orders and accuracies are those of the generator's documentation for that version.
- **Matching at NLO** subtracts the shower's own first emission from the real correction (MC@NLO-type, with negative
  weights) or generates the hardest emission first and vetoes harder shower emissions (POWHEG-type, mostly positive
  weights). The two treat the hardest emission differently; comparing them is a matching uncertainty, not a scale
  variation. The shower starting scale in a matched sample is part of the configuration.
- **Merging** (CKKW-L, MLM, FxFx-type and the like) has a merging scale and, for NLO merging, a shower scale per
  multiplicity. Record both; check stability in the distributions the analysis uses.
- **Weights in the event record:** generators write the nominal and the variation weights (scales, PDF members,
  alpha_s) into the LHE or HepMC weight list. Record the index or name of the nominal weight; the first weight is
  not always the nominal one. Variation weights are ratios to the same events and inherit their statistics.
- **Weight bookkeeping is executable:** `<plugin root>/skills/hep-theory/scripts/event_weights.py` computes the sum
  of weights of the full production, the negative-weight fraction, the effective sample size (sum w)^2 / sum w^2
  (N (1 - 2f)^2 for unit weights) and the bias that dropping or absolute-valuing negative weights would cause.

## QED radiation in lepton scattering

What a generator contains here decides what a "radiative correction" means. The place of the correction in a measurement
and the `radiative_level` of its result are in
[DIS measurements](../../hep-measurement/references/dis-measurements.md#the-radiative-correction-in-the-chain).

**Record for each sample** which of these are on, and to which order in alpha:

- photon emission from the initial and the final lepton, and their interference;
- the photonic vertex correction and the lepton self-energy. They belong to the emission: the infrared divergences
  cancel only in the sum of real and virtual parts;
- vacuum polarization, that is, a running or a fixed coupling, and its hadronic input;
- emission from the quarks or the hadron, its interference with the lepton side, and two-photon exchange. The
  interference and two-photon terms change sign with the lepton charge; many generators leave them out;
- weak corrections;
- elastic and quasi-elastic radiative events, with their form factors.

**Two ways to use the calculation.**

- *Correction from a generator.* The ratio of the cross sections with the radiation off and on, in the same bins and
  cuts, with the same PDFs and coupling. The cuts are part of the result, because a real photon changes the measured
  kinematics.
- *Factorized lepton distributions.* Collinear radiation goes into universal lepton distribution and fragmentation
  functions, and the prediction is computed at the level with radiation, without a Born-level cross section extracted
  from the data. It neglects powers of m_e/Q, and it needs data published with radiation, or with a correction that can
  be undone. In SIDIS it also covers the change of the photon-hadron frame.

**Range of the hard scale.** Here Q^2, x and y are computed from the beam energy and the scattered lepton; other
reconstruction methods react differently. Collinear radiation changes the momentum transfer at the hadron
from Q^2 to (xi/zeta) Q^2, with xi and zeta the momentum fractions kept by the incoming and the scattered lepton.
Initial-state radiation (xi < 1) lowers it; final-state radiation that is not merged with the lepton (zeta < 1) raises it. The limits are
`Q2_min = Q^2 (1 - y) / (1 - x y)` and `Q2_max = Q^2 / (1 - y + x y)` (the maximum is derived here). At large y and
small x the lower one can leave the perturbative region although Q^2 is large: the correction then needs structure
functions at low Q^2, and elastic events enter.

**Uncertainty of the correction.** Estimate each part that applies and keep them separate:

| Part | Estimate |
|---|---|
| Higher orders in alpha | Next order, or fixed order against a resummation (exponentiation, shower, evolution) |
| Input structure functions and form factors | Other parametrizations, also outside the measured range; iteration with the data |
| Terms left out (quark emission, two-photon exchange) | A program that has them, or data with both lepton charges |
| Cuts on photons and on the energy balance | Variation of the cut in the simulation |
| Statistics of the two samples | Their weights |

- The size of the correction does not measure its uncertainty: a cut can make the correction small and leave a large
  dependence on neglected orders.
- Two generators that take their radiation from the same library agree by construction. Compare programs with
  independent QED parts, at the same order and with the same cuts.
- The error is common to neighbouring bins, and to experiments that use the same program. It does not average out.
- For an asymmetry compute both spin states. A correction common to both cancels; tails and spin-dependent parts do not.

<!-- example: sources read for this section (2026-12-24, arXiv versions) -->
- Yellow Report, arXiv:2103.05419, Section 7.6.2 (pp. 252-257): classes of diagrams, cancellation of the infrared
  divergences, dependence on the acceptance, size against uncertainty.
- T. Liu et al., arXiv:2008.02895, pp. 1-2: lepton distribution and fragmentation functions; the minimum of the momentum
  transfer; corrections in SIDIS from the frame.
- A. Afanasev et al., arXiv:2306.14578, Sections 4.1, 4.2.1 and 5 (introduction): requirements on generators, correlated
  errors between points and experiments, parton shower and exponentiation. Partial read; its Section 4 treats mostly
  elastic lepton-proton scattering.
- H1, arXiv:2403.10109, Section 5: Djangoh and Rapgap both take QED from Heracles, which has no two-photon exchange; the
  consistency with Hector and EPRC is quoted there from earlier studies.
- arXiv:2604.04765, Section 1.5 (p. 33) calls the HERACLES and DJANGO6 codes discontinued and asks for new
  implementations. Sources differ on the successor DJANGOH, which also uses HERACLES: the Yellow Report (p. 255) cites
  a recent update, and arXiv:2409.03691 (p. 11) names it as a dedicated tool. Check the state of a program before planning with it.
<!-- /example -->

## Reproducibility

Record the generator and version, the process and its order, the PDF set and its
version, the tune name, the merging scheme and scale, the decay package, and the random
seeds. Two samples produced from the same configuration with different seeds are
statistically independent; two produced with the same seed are not, and averaging them
as if independent understates the uncertainty. Where the analysis combines samples from
different generator configurations, state which regions each covers and confirm they do
not overlap.

## Deliverables

- Generator, version, process, perturbative order, PDF set, and tune, with the
  interchange format (LHE/HepMC) used between stages.
- Merging or matching scheme, its scale, and evidence of insensitivity to that scale in
  the distributions the analysis actually uses.
- Negative-weight fraction and the effective sample size, with confirmation that
  negative weights are neither dropped nor absolute-valued.
- Normalization based on the sum of generator weights for the full production, with the
  production boundary stated.
- Scale-variation envelope convention, PDF combination prescription matched to the set
  type, and the shower/hadronization variation method.
- Which variations were applied as weights and which required propagation through
  reconstruction, with the justification.
- Random seeds and the independence status of combined samples.
