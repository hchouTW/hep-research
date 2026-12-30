# Lepton-scattering measurements and polarization asymmetries

How to design a deep-inelastic scattering (DIS) measurement. The last part, on beam-polarization asymmetries, also
serves hadron colliders and polarized fixed targets. Owners of the neighbouring topics:

| Topic | Owner |
|---|---|
| Reconstruction of x, y, Q^2 and what radiation does to each method; purity and stability | hep-detector: [DIS kinematics](../../hep-detector/references/dis-kinematic-reconstruction.md) |
| Structure functions; polarized DIS; which QED radiation a generator contains and how uncertain it is | hep-theory: [structure functions](../../hep-theory/references/dis-structure-functions.md), [polarized DIS](../../hep-theory/references/polarized-dis.md), [QED radiation](../../hep-theory/references/event-generation.md#qed-radiation-in-lepton-scattering) |
| Unfolding; asymmetry fits and intervals | hep-statistics: [unfolding](../../hep-statistics/references/unfolding.md), [core guide](../../hep-statistics/references/core-stats-guide.md) |

"Derived" marks statements derived for this page and checked numerically in its test module.

## Radiative level

Charged leptons radiate photons. Declare in `observable.radiative_level` what the published number contains. It is not
`observable.level` (particle, detector, unfolded).

| Value | Content | State with it |
|---|---|---|
| `born` | No QED radiation and no QED vertex correction | Whether the electromagnetic coupling runs, and whether weak corrections and corrections to the boson propagator are left in |
| `non-radiative` | Photon emission from the lepton, the photonic vertex correction and the lepton self-energy removed; other electroweak effects left in | Which effects are left in, and whether emission from the quarks is |
| `with-radiation` | The QED radiation is still in | The phase space of the radiation: photon-lepton merging, the window on E - p_z, and how x, y and Q^2 are computed from the final state |

- The word alone does not fix the content: two experiments have used "Born" for different quantities (example below).
  Write the content into `observable.phase_space.definition` or `observable.conventions`.
- Declare the level before a comparison with hep-theory, whose predictions are at Born level by default.
  `contracts/comparison/gate.py` refuses two stated levels that differ, and only notes a level stated on one side. To
  bring the prediction to the level of the data, declare an `apply-correction` step with `effect` `radiative_correction`,
  `from` and `to`; a response that contains the radiation names them in its `forward-fold` step. Equal words do not show equal content: see the first item.
- The review reports any other value, and a blank one, as `dis.radiative_level_invalid` (error). No spec field marks a
  measurement as DIS, so the review cannot notice that the level is absent.

<!-- example: two meanings of Born, and a published reversible correction -->
ZEUS defines its QED Born level without photon radiation from the electron or the quark and without vertex
corrections, but with a running coupling (arXiv:2405.18136, footnote a). H1 reports a non-radiative level, with boson
self-energy and weak corrections left in; its "DIS Born level" also removes the photon and Z self-energies
(arXiv:2403.10109, Section 4). The ZEUS paper notes that QED corrections of previous measurements cannot be undone; it
publishes the factors, and a second set that keeps the radiation and the cut E - p_z > 38 GeV (Sections 1 to 3).
<!-- /example -->

## The radiative correction in the chain

There are two routes. Choose one: the effect enters exactly once.

**Route 1, a separate factor.** Correct the data for the detector first, with a simulation that includes radiation,
since the data do. This gives the cross section with radiation in a definition D. Then multiply by

`C_rad = sigma_Born / sigma_rad(D)`

or by the same ratio with the non-radiative cross section on top. Both cross sections come from one generator at
particle level, with the QED radiation off and on.

- D is the same in the detector correction and in `sigma_rad(D)`. It consists of the photon-lepton merging, the window
  on E - p_z, the cuts, and the way x, y and Q^2 are computed for an event with a photon. The simplest way is to take
  the reconstruction method, the cuts and the merging of the measurement.
- D may use another reconstruction method than the detector level; the unfolding then has to carry the difference.
- Keep the PDFs, the coupling, the cuts and the bins the same in the two runs.
- The spec gets one entry with `category` `radiative_correction`. Acceptance, bin-centre and hadronization corrections
  are entries of their own, never part of C_rad.
- Publish the result, C_rad per bin with its uncertainty, D, the generator version and the coupling. The result
  divided by C_rad is then the cross section at D.
- If D has no window on hard initial-state radiation but the selection has one, the detector correction extrapolates
  into a region without data. At Born level this model dependence cancels against C_rad if both use one generator, and
  undoing C_rad brings it back. Put the window into D, or publish a second factor for it.

Worked example (synthetic, one bin): 5300 events, 300 background, 100 pb^-1, 20000 radiative events generated in D and
16000 reconstructed. The detector correction 0.80 gives 62.5 pb at D. The generator gives 63 pb at Born level and 60
pb at D, so C_rad = 1.050 and the Born cross section is 65.6 pb. With sigma_rad = 66 pb from a run without the window
of D, the factor is 0.955 and the result 59.7 pb, 9.1% too low.

**Route 2, one unfolding.** The response matrix connects the kinematics at the hadronic vertex with the detector
level, and its truth is normalized to the Born cross section, so the unfolding removes detector effects and radiation
together. List `radiative_correction` in `observable.included_corrections` and give no chain entry. The result depends
on the QED model through the response matrix: vary it there, and still publish the ratio of the generator cross
sections at the two levels.

**Uncertainty.** Parts and estimates: the table on hep-theory's QED page (linked above). The structure functions are
needed outside the measured range too, in particular below it. Iterate with the measured cross section until the change
is below a tolerance fixed beforehand. Neighbouring bins share the error: propose a correlated
[model](systematics.md#a-correlation-model-for-each-source).

**Checks.** Compare the photon energy and E - p_z between data and simulation. Vary the window and the merging, and
compare two reconstruction methods that respond differently to radiation ([how to judge the
difference](analysis-validation.md#independent-analyses-and-consistency-checks)). Close the chain on a generator with
another radiation model.

**Beyond inclusive DIS.** For an inclusive cross section the QED correction can be written as one overall factor in
two variables, for example x and y. It depends on the cuts. For semi-inclusive DIS (SIDIS) a factor in x and y is not
enough: radiation changes the direction and the size of the exchanged momentum, and with them the transverse momentum
and the azimuthal angles of the hadron. Use a fully differential simulation with the acceptance, or compare data at
`with-radiation` with a calculation that contains the radiation.

```json
{"effect_id": "qed-radiation", "category": "radiative_correction", "applied_in": "estimator",
 "ref": "synthetic-c-rad-per-bin.json"}
```

<!-- example: sources for the place of the correction -->
- ZEUS, arXiv:1302.5058, Section 7: sigma = (N - N_b)/(A L B Delta Y) x C_rad with C_rad = sigma_Born/sigma_rad from
  RAPGAP, with a running coupling in both; typically 1.02, up to 1.10 at high Q^2.
- H1, arXiv:2403.10109, Section 4, Eqs. (7) and (8): regularized unfolding to a level with radiation, then a separate
  factor c_QED = sigma_norad/sigma_rad from Djangoh, tabulated per bin. sigma_rad is the luminosity-weighted mix of
  e+p and e-p, sigma_norad is e-p, and the factor corrects mainly for the cut (E - P_z)_gen > 45 GeV. Dividing by
  c_QED gives the radiative level of that mix, with the cut.
- ZEUS, arXiv:2405.18136, Section 2: double-angle method at detector level, electron method at hadron level; the
  unfolding corrects the difference. Eq. (1) shows how the model dependence of events outside the E - p_z cut cancels.
- Yellow Report, arXiv:2103.05419, Section 7.6.2 (pp. 252-257): a factor applied afterwards reaches its limits quickly
  with complicated acceptances; H1 and ZEUS used generators that radiate.
- Boer et al., arXiv:2409.03691, Section 2.3.2 (pp. 10-11): an overall factor differential in x and y for strictly
  inclusive DIS; for SIDIS "fully differential Monte-Carlo computations have to be performed", and the corrections
  limit the accuracy.
- arXiv:2604.04765, Section 1.5 (pp. 32-34): the inclusive factor 1 + delta(x, y), Eq. (5), depends strongly on the
  cuts.
<!-- /example -->

## Binning

Choose the bins with hep-detector's purity and stability ("Choosing and combining" on its page, linked above).

- Compute both with the simulation that includes radiation and with the generated variables of D. With variables at
  the hadronic vertex (route 2) they also contain the migration caused by radiation, which a better detector does not
  reduce.
- Evaluate them per bin and per reconstruction method; C_rad changes with the method too.
- Fix the limit before the result is seen and record it: as `validation` (`metric`, `threshold`, `action`) of the
  kinematic selection in `selections[]`. What has to be small is the dependence of the correction on the assumed
  spectrum.
- Mark the bins that the limit y <= 1 or a cut crosses. Correct the acceptance inside such a bin, or move its edge.

## Backgrounds

Each background gets a `backgrounds[]` entry with an estimator, a control region and a closure test ([background
estimation](backgrounds.md)). E - p_z, summed over the event, is hep-detector's `Sigma + Sigma_e`: 2 E_e (E_e: lepton
beam energy) for a fully contained event without radiation.

| Background | How it enters | Estimate | Closure |
|---|---|---|---|
| Photoproduction | The lepton leaves through the beam pipe at Q^2 near 0; a hadron, or a photon with a track, fakes it | Simulation normalized to events with the lepton seen in a small-angle tagger, or wrong-charge candidates (below) | The estimate, not tuned there, describes the events below the E - p_z window; the two estimates agree |
| Hadrons and secondary electrons in DIS events | A pion or a conversion electron is taken instead of the scattered lepton | Fit of the identification variable with control-sample templates; wrong-charge yield for charge-symmetric pairs | Purity against a second identification detector, in bins of momentum and angle |
| QED Compton | l N -> l gamma X with lepton and photon both in the detector, back to back in azimuth, little hadronic energy | Topological veto, and a dedicated simulation of what is left | With the veto inverted, the simulation describes the yield and the acoplanarity |
| Elastic (for nuclei also quasi-elastic) tail | Elastic scattering with a hard photon that is not detected; the lepton alone gives x < 1 | Radiating generator with elastic form factors, folded with the detector | Yield of events with little hadronic energy, against y |

- **E - p_z window.** If the beam lepton is lost in the beam pipe, the rest of the event has E - p_z = 2 y E_e
  (derived: collinear lepton, all else seen). A lower limit of a fraction c of 2 E_e then removes photoproduction with
  y < c, not that above. An undetected collinear initial-state photon of energy E_g gives 2 (E_e - E_g), so the same
  cut limits the radiation and belongs to D.
- **Wrong-charge estimate.** With N_R candidates of the beam charge, N_W of the opposite charge, the ratio k = (fakes
  of the beam charge)/(fakes of the opposite charge) and the probability w that a true lepton gets the wrong charge,
  the number of true leptons is (derived)

  `S = (N_R - k N_W) / (1 - w (1 + k))`

  It needs a charge measurement and a measured k: hadrons of the two charges interact differently, so k = 1 is an
  assumption. For N_R = 1000, N_W = 100, k = 1.03: S = 897.0 with w = 0, and 915.6 with w = 0.01. With both beam
  charges, k follows from the wrong-charge candidates of the two samples, scaled by luminosity, if the fakes do not
  depend on the beam charge. Otherwise take it from tagged fakes or simulation.
- **Exactly once.** QED Compton and the elastic tail are radiative processes. If sigma_rad(D) contains them, C_rad
  already corrects for them, and a subtraction removes them twice. Record for each whether it is in C_rad, vetoed
  (then also in D), or subtracted.

<!-- example: background estimates of one experiment -->
H1, arXiv:1206.7007: photoproduction dominates (Section 4). At moderate y it is subtracted with a simulation checked
on events in the electron tagger, with a 30% uncertainty (Sections 5.3.1 and 5.6). At high y it comes from
wrong-charge candidates, with a charge asymmetry of the fakes of 1.03 +- 0.05 measured in e+p and e-p data (Section
5.3.2). QED Compton events are a small background from a dedicated simulation (Section 4).
<!-- /example -->

## Normalization

**Reduced cross section.** For neutral-current scattering of an unpolarized nucleon, with massless kinematics,

`sigma_r = K d2sigma/dx dQ^2`, `K = x Q^4 / (2 pi alpha^2 Y_+)`, `Y_+ = 1 + (1 - y)^2`

and `sigma_r = F_2` when only photon exchange counts and F_L is neglected ([full form, signs and
units](../../hep-theory/references/dis-structure-functions.md#cross-sections)). K is for a cross section in GeV^-4:
divide one in pb/GeV^2 by (hbar c)^2 = 3.894e8 GeV^2 pb first.

- State the alpha used (fixed or running) and whether weak corrections are left in. The charged current has another
  prefactor.
- K removes the Y_+ of the cross section. What depends on the beam energies at fixed x and Q^2, through y = Q^2/(x s),
  is (y^2/Y_+) F_L and, with Z exchange, (Y_-/Y_+) x F_3. Correct for these terms before averaging points taken at
  different energies, or show that they are negligible.
- sigma_r is defined at a point. Bin average times K at the bin centre is not sigma_r there. For d sigma/dQ^2
  proportional to Q^-4 and a bin from 100 to 200 GeV^2, evaluated at 150 GeV^2, it is 12.5% too high. Use a bin-centre
  correction from a model that describes the data, as its own chain entry with its own model uncertainty. Or publish
  the bin-averaged cross section with `bin_semantics` `bin-averaged`.

**Luminosity.** It is the `normalization` of the spec, not also a correction. A QED process that measures it has
radiative corrections of its own.

**Nuclei.** State per nucleon or per nucleus for the cross section, for the luminosity and for x
(`target_normalization`), since no convention can be assumed. At the same per-nucleon x_N and Q^2 (derived):

- per nucleus = A times per nucleon for d2sigma/dx_N dQ^2, and the nucleon luminosity is A times the nucleus
  luminosity. Pair the cross section and the luminosity of the same convention.
- In x_A = x_N/A (nuclear mass taken as A nucleon masses), d2sigma/dx_A dQ^2 has one more factor A.

Conventions, isospin and isoscalar corrections: [nuclear
targets](../../hep-theory/references/nuclear-parton-effects.md#per-nucleon-conventions-and-the-bound-nucleon-combination).

## Beam-polarization asymmetries

For lepton-hadron and hadron-hadron colliders with polarized beams, and for polarized beams on fixed targets.

### Definition and signs

With the helicities of the two beams given by the signs, the longitudinal double-spin asymmetry is

`A_LL = (sigma_same - sigma_opposite) / (sigma_same + sigma_opposite)`

where "same" is the average of ++ and --, and "opposite" that of +- and -+. State in `polarization_convention`:

- whether the states are labelled by helicity or by spin direction. For head-on beams equal helicities mean
  antiparallel spins, so A_LL above is the "antiparallel minus parallel" asymmetry of DIS;
- the sign and direction of each polarization at the interaction point, not at the polarimeter;
- whether the result is the lepton-nucleon asymmetry or the virtual-photon asymmetry A_1. The depolarization factor
  between them is in [polarized DIS](../../hep-theory/references/polarized-dis.md#cross-sections-and-asymmetries).

With yields N, the relative luminosity r = L_same/L_opposite and the polarizations P_1, P_2 (magnitudes),

`A_LL = (1/(P_1 P_2)) (N_same - r N_opposite) / (N_same + r N_opposite)`

- When r or the polarizations change with time, do not insert averages over the whole period. Use short periods with
  constant values and combine them, each with weight (P_1 P_2)^2 times its yield, or fit all periods together.
- The formula averages over ++ and --, and over +- and -+. Single-spin asymmetries A_1L, A_2L cancel only if the two
  luminosities in each pair are equal. With d_s = (L++ - L--)/(L++ + L--) and d_o = (L+- - L-+)/(L+- + L-+) the bias
  is, to first order (derived),

  `Delta A_LL = [d_s (P_1 A_1L + P_2 A_2L) - d_o (P_1 A_1L - P_2 A_2L)] / (2 P_1 P_2)`

  Where single-spin asymmetries are not negligible, fit the four yields with their four luminosities.
- A single-spin asymmetry compares cross sections normalized to their own luminosities, sigma(P) = sigma_0 (1 + P A).
  For two polarizations P_a and P_b with their signs, `A = (sigma_a - sigma_b)/(P_a sigma_b - P_b sigma_a)`.

### Relative luminosity is an offset, polarization a scale

**Relative luminosity.** A relative error d = Delta r/r at fixed yields shifts the asymmetry by (derived)

`Delta A_LL = -(1 - e^2) d / (P_1 P_2 (2 + d (1 - e)))`, with the raw asymmetry `e = P_1 P_2 A_LL`

For small e and d its size is

`|Delta A_LL| = (1/(2 P_1 P_2)) |Delta r/r|`

The condition is that e^2 and |d| are both small against 1. A small A_LL is enough for the first, but not needed,
since |e| <= |A_LL|. The approximation is 1.0% too large at |e| = 0.1 and a factor 1.33 too large at |e| = 0.5. To
this order the shift does not depend on the asymmetry. All bins that use the same r share it: a fully correlated
offset.

**Polarization.** An error of P_1 P_2 changes A_LL by the relative amount -Delta(P_1 P_2)/(P_1 P_2): a scale common to
all bins, without effect on an asymmetry of zero. Scale errors of the two beams add linearly if they share a cause
(one polarimeter target), in quadrature if they are independent.

Record both in `systematics[]`, as two sources, with their own [correlation
models](systematics.md#a-correlation-model-for-each-source): a scale shift changes sign with A_LL. Give
`relative_luminosity` as category of a `corrections[]` entry when the yields are corrected by r.

**The monitor.** r is measured with a process of its own. If that process has the double-spin asymmetry a, the
measured r is wrong by the factor (1 + P_1 P_2 a)/(1 - P_1 P_2 a), and (derived)

`A_measured = (A_LL - a) / (1 - (P_1 P_2)^2 A_LL a)`

so a enters with full size. Compare monitors with different physics, or correct with a known a. Lepton-hadron
bremsstrahlung has such an asymmetry, which couples the luminosity to the polarization measurement.

### Asymmetries that should be zero

Null tests ([list and decision](analysis-validation.md#null-tests)), each sensitive to something else:

| Test | Zero when | A deviation points to |
|---|---|---|
| Single-spin asymmetry of each beam, the other averaged | Parity is conserved in the process | Relative luminosity of that combination, bunch-dependent efficiency |
| ++ against --, and +- against -+ | Parity is conserved in the process | The same, for pairs that the double-spin formula averages |
| Random spin labels per bunch | By construction | Wrong statistical errors |
| Asymmetry of empty or unpaired bunches | The background does not depend on the spin state | Non-collision background, activation |
| Parts of the data before and after a spin reversal | The conditions are the same | Drifts, acceptance changes |

- In lepton scattering at high Q^2 the interference of photon and Z exchange violates parity, so a longitudinal
  single-spin asymmetry is a signal there. Compare it with its prediction, not with zero.
- A pass does not test the polarization scale or an asymmetry of the luminosity monitor.
- A transverse component of the polarization brings in transverse asymmetries. Measure the component, and bound its
  contribution with the measured or predicted transverse asymmetry.

### Dilution and backgrounds

If a fraction f of the selected events comes from the polarized process and the rest has the asymmetry A_B in the same
normalization,

`A = (A_measured - (1 - f) A_B) / f`

- An error of f is a scale error if A_B = 0; an error of A_B gives an offset (1 - f)/f times that error. Measure A_B
  in sidebands or control samples.
- **Fixed target.** f is the dilution factor: the share of the rate on polarizable nucleons among all nuclei in the
  target, each weighted with its cross section. It depends on x and Q^2, and is not the mass fraction. The yield
  asymmetry is f P_b P_t D A_1 when A_2 is neglected and the other nuclei are unpolarized (D: depolarization factor).
- **Two target cells.** With cells u and d of opposite polarization, reversed between periods 1 and 2, flux, density
  and acceptance cancel in `R = (N_u1 N_d2)/(N_d1 N_u2)` if the same flux crosses both cells and their acceptance
  ratio stays the same. For equal polarization magnitudes the raw asymmetry is `(sqrt(R) - 1)/(sqrt(R) + 1)`
  (derived). Splitting one cell in two tests this.

### Radiative corrections of an asymmetry

Let sigma and Delta sigma be the Born-level sum and difference of the two states. With radiation the asymmetry is

`A_rad = (Delta sigma (1 + d_p) + T_p) / (sigma (1 + d_u) + T_u)`

with relative corrections d_u, d_p and tails T_u, T_p from other processes, such as the elastic tail.

- What is common to both states cancels: for d_p = d_u and no tails the asymmetry does not change. Synthetic example:
  with sigma = 100, Delta sigma = 5 and d_u = d_p = 0.2 it stays 5.0%.
- A tail does not cancel. T_u acts as a dilution, T_p as an offset. With T_u = 30 and T_p = 0 in the example the
  asymmetry falls to 4.0%.
- So C_rad of the cross section is not the correction of the asymmetry. Compute the correction for the two states and
  form the ratio. State whether the dilution factor already contains the radiative events on unpolarized nuclei: if it
  does, do not correct for them again.
- Radiation also shifts x and Q^2, and in SIDIS the azimuthal angles, so azimuthal asymmetries can mix.
- An asymmetry has a radiative level too: declare `observable.radiative_level` in a lepton-scattering spec.

<!-- example: published polarization measurements -->
- STAR, arXiv:1906.02740, Section V: Eqs. (1) and (2) for A_LL. The relative-luminosity contribution "can be
  approximated as" (1/(2 P_Y P_B)) Delta r/r; the paper gives no condition. With P_Y = 0.54, P_B = 0.55 and Delta r/r
  = 1.3e-4 it is 2.2e-4, "the possible offset of the A_LL = 0 axis", common to all points. The polarization product is
  a 6.6% scale uncertainty. The single-spin asymmetries are a consistency check.
- STAR proceedings, arXiv:1012.1173, Section 7 (preliminary): two single-spin and two wrong-sign asymmetries, all
  consistent with zero.
- PHENIX, arXiv:1209.3278, Section V and Table IV: a fit of the four helicity yields; polarization (8.8%) and signal
  purity as scaling uncertainties; relative luminosity and background asymmetry as offsets; Eq. (13) for the purity.
- COMPASS, arXiv:1503.08935, Eqs. (7) and (8) and Table 1: target cells of opposite polarization; a dilution factor of
  about 0.15, corrected for radiative events on unpolarized protons; an additive uncertainty of 1e-4 to 1e-3 from the
  radiative corrections; false asymmetries from splitting a cell.
- Yellow Report, arXiv:2103.05419, Section 10.5 (p. 427): the bremsstrahlung cross section contains a term a P_e P_h.
  Asymmetries of 1e-4 at low x need r to about 1e-5: with both polarizations at 0.70, a shift of 1.0e-5.
- Mantry, Qiu and Zhang, arXiv:2607.07811, Figs. 2 and 3: QED radiation changes the unpolarized cross section by order
  one, more at moderate to large x and low Q^2, and the parity-violating electron single-spin asymmetry by a few per
  cent. A tree-level calculation; double-spin and azimuthal asymmetries are not treated.
<!-- /example -->

## Sources

The papers in the example blocks were read on 2026-12-24 as arXiv versions, in the sections named there. They are
cited for methods; their numbers illustrate and are not inputs for another measurement.
