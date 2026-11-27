# Derivation record: the modulation model library (theory:heliospheric-modulation, cr-flux-fits M1)

**Status: `analytic-derivation`** of the stated forms. The algebra, the limits and the units are checked by SymPy
(`scripts/derive_models.py`, output `derivations/models-derivation.json`, SymPy 1.14.0 with Python 3.13.18 on the
env-slurm login node). This is not a formal proof. The two forms are empirical parametrizations from their sources;
this record checks how they are written, implemented and limited. It does not derive them from the transport equation.

**Implementation.** `<plugin root>/skills/hep-measurement/scripts/solar_modulation_models.py`, tool contract
`contracts/tool_contracts/solar_modulation_models.json`. Every model is the force field of
`derivation-record.md` with phi replaced by an effective potential phi_eff, evaluated at the top-of-atmosphere (TOA)
point. The force field itself is the hep-measurement force-field script's `force_field()`; it is called, not
rewritten.

**Sources read for this record (2026-11-26, full text, arXiv PDF; network read D4).**

- [helmod:S04] C. Corti, V. Bindi, C. Consolandi and K. Whitman, "Solar modulation of the proton local interstellar
  spectrum with AMS-02, Voyager 1 and PAMELA", ApJ 829 (2016) 8, doi 10.3847/0004-637X/829/1/8, arXiv:1511.08790.
  arXiv lists only v1, the draft of November 30, 2015. The journal version was not read.
- [helmod:S03] I. Cholis, D. Hooper and T. Linden, "A Predictive Analytic Model for the Solar Modulation of Cosmic
  Rays", PRD 93 (2016) 043016, doi 10.1103/PhysRevD.93.043016, arXiv:1511.01507v3 (25 Nov 2016).

## Notation

c = 1, e = 1. T is the kinetic energy of the nucleus (GeV), m its rest mass (GeV), Z = |Z| its charge number, p its
momentum (GeV), R = p / Z its rigidity (GV), beta = p / (T + m) its speed. phi is in GV, so Z phi is in GeV. Each
potential below is phi_eff in the force field J_TOA(T) = p(T)^2 / p(T')^2 J_LIS(T'), T' = T + Z phi_eff.

## 1. Energy-dependent force field (Corti et al. 2016, Sec. 3, Eq. (7))

Checked against the source:

| Item | Source location | Written in the code as |
|---|---|---|
| Force field with Phi = Z e phi; T the kinetic energy of a nucleus of charge Z and mass M | Eq. (1), Sec. 1 | `ff.force_field` at phi_eff; T = `kinetic_energy_toa_gev` |
| phi(T) = phi_L (T < T_L), f(T, phi_L, phi_H) (T_L <= T <= T_H), phi_H (T > T_H) | Eq. (7) | `corti_phi` |
| f has zero derivative at T_L and T_H; the simplest such function is a cubic; t = (T - T_L)/(T_H - T_L), f = phi_L + (phi_H - phi_L) t^2 (3 - 2t) | text after Eq. (7) | `corti_phi` |
| T_L and T_H fixed at 0.125 and 4.65 GeV | paragraph under Fig. 5 | `CORTI_T_LOW_GEV`, `CORTI_T_HIGH_GEV` |
| phi_L = 589 +- 8 MV, phi_H = 485 +- 22 MV (fit to Voyager 1 and AMS-02 protons) | Table 2 | not used as defaults; test inputs only |

Checks (SymPy, exact):

- f(T_L) = phi_L and f(T_H) = phi_H, so phi(T) is continuous.
- f'(T_L) = f'(T_H) = 0, the property the paper asks of f.
- f' = 6 (phi_H - phi_L) t (1 - t) / (T_H - T_L), so f is monotonic between phi_L and phi_H.
- The cubic with these four conditions is unique and equals the paper's f.
- Limit: phi_L = phi_H gives a constant phi, which is the force field.

The code checks the same properties numerically (the plugin test module `test_solar_modulation_models` of hep-measurement,
`EnergyDependentForceField`).

**Choices and limits.**

- The paper modulates protons only. Its Eq. (1) defines T as the kinetic energy of the nucleus, so for another species
  the library reads phi(T) at the nucleus's total kinetic energy (4 GeV for 4He at 1 GeV/n). That use is outside the
  paper's validation.
- At runtime, a species other than the proton (|Z| > 1 or another mass) carries the note `outside-validated-species`,
  in the tool's output and in the fit result's `modulation.validity` (review F3). Reading the thresholds per nucleon
  or at matched rigidity would be alternatives; they are not implemented.
- phi is read at the TOA energy, and Eq. (1) is applied with that phi, as the paper does ("replacing the solar
  modulation parameter in equation 1 with the one defined in equation 7"). The energy dependence of phi adds no term
  of its own to the flux Jacobian.

## 2. Charge-sign- and rigidity-dependent potential (Cholis et al. 2016, Eq. (12))

Checked against the source:

| Item | Source location | Written in the code as |
|---|---|---|
| Force field, E_kin the observed kinetic energy, Phi the modulation potential, abs(Z) e the charge | Eq. (1), Sec. I | `ff.force_field` at phi_eff |
| Phi(R, t) = phi0 g(abs(B_tot)) + phi1 H(-qA) g f(alpha) (1 + (R/R0)^2) / (beta (R/R0)^3) | Eq. (7), Sec. II | `effective_phi` |
| g = abs(B_tot) / 4 nT, f = (alpha / (pi/2))^4, phi0 = 0.35 GV, phi1 = 3.9 GV, R0 = 0.5 GV | Eq. (12) (the same as Eq. (2)), Sec. IV | `effective_phi`; the values are not defaults (every parameter is required) |
| R, beta and q are the CR's rigidity, velocity and charge; H is 0 or 1 by the sign of qA | text after Eq. (2) | `opposite_signs`; R and beta at TOA or at the LIS, `rigidity_side` (below) |
| applicable for R >~ R0; below it drift is suppressed | text after Eq. (7) | the note `below-R0` on such a point; the fit counts those nodes at each best point (`modulation.validity.below_R0`), reported, not refused |
| R0 > 0.4 GV was required in their fit | footnote 6 | none (the fit's bounds are the caller's) |
| B and alpha averaged over 3 months (qA > 0) or 3-12 months (qA < 0) before the data | Sec. IV | not implemented. The `inputs` operation gives a one-rotation average with one whole-day lag (`helio_lag_days`, through `bartels_rotation.py average`), and the fit shares one (B, alpha) per period between both charge signs: for a p-bar/p ratio this is an approximation to the paper's sign-dependent windows |
| about 20 % total systematic uncertainty on Phi; larger within about 18 months of a polarity reversal | Sec. IV, after Table II | not applied; to be stated with any use |

Checks (SymPy, exact):

- Limits to the force field: with H = 0 (qA > 0), with phi1 = 0 or with alpha = 0, Phi = phi0 abs(B) / 4 nT,
  independent of R.
- The drift shape (1 + x^2) / (beta x^3), with x = R / R0, depends on R and R0 only through x.
- At large R the drift term falls as phi1 g f R0 / R and vanishes as R goes to infinity. Below R0 it grows as
  phi1 g f R0^3 / (beta R^3).
- beta = Z R / sqrt((Z R)^2 + m^2) for the nucleus.
- The per-period form phi_gv + drift_gv H(-qA) shape (model `cholis2016-per-period`) equals Eq. (12) with
  phi_gv = phi0 g and drift_gv = phi1 g f. With drift_gv = 0 it is the force field. In that model the fit's
  `phi_<period>_gv` is the drift-free part phi0 g, not the force-field potential of every species (review F8).
- The drift shape falls with R (its derivative is negative for every R > 0), so the LIS-side reading below has
  exactly one root.

Benchmark against the source's Table II (p. 10): Phi from Eq. (12) for all 27 eras (1992-2016), both charge signs and
R = 1, 2 and 3 GV, which makes 162 values. It uses the tabulated abs(B) and alpha and beta of the proton mass.

- The table prints abs(B) to 0.1 nT, alpha to 0.1 degree and Phi to 0.01 GV. Each value is checked against its own
  bound: |dPhi/dB| x 0.05 nT + |dPhi/dalpha| x 0.05 degree + 0.005 GV. The flat 0.02 GV tolerance of the first round
  is replaced by these bounds (review F6).
- 161 values lie within their bounds; the largest difference over all 162 is 0.0185 GV.
- The one exception is era 01-06/14, q < 0, R = 2 GV: the code gives 0.9378 GV against the printed 0.92 GV.
  - That entry is inconsistent with the table's own printed inputs. Even their lower edges (5.25 nT, 67.25 degrees)
    give about 0.928 GV.
  - The same row's values at R = 1 and 3 GV agree within their bounds.
  - It is an apparent slip in the source, not a code error.
- Table II tests the formula, the H(-qA) assignment per era and beta of the proton mass. With beta = 1 the 01-06/14
  q < 0 value at 1 GV would be about 1.47 GV against the printed 1.83 GV.

The tests are `CholisModel.test_cholis_table`, `.test_cholis_table_exception_is_inconsistent_with_its_own_inputs` and
`.test_beta_of_the_proton_mass_is_what_the_cholis_table_supports`.

**Rigidity side, a model alternative (review F1).** The paper says only that R and beta are "the rigidity and
velocity of the CR". Table II tabulates Phi against its argument R, so it cannot distinguish the TOA from the LIS
reading; it does support beta of the proton mass. The library therefore offers both, through the required input
`rigidity_side`:

- `toa` reads R and beta at the TOA point.
- `lis` solves T_LIS = T + |Z| Phi(R(T_LIS)) by bisection; the root is unique because Phi falls with R.

They are modulation-model alternatives for P25. Every Cholis result carries its side: per point in the tool output,
in the fit's prediction process text and in the fit result's `modulation` block.

The size of the difference, for era 01-06/14 inputs, q < 0 and the best-fit parameters, with a LIS falling as
(T + m)^-2.7 (`CholisModel.test_rigidity_side_alternatives`):

| R_TOA (GV) | Phi, TOA side (GV) | Phi, LIS side (GV) | TOA-side flux / LIS-side flux |
|---|---|---|---|
| 1 | 1.848 | 0.914 | 0.18 |
| 2 | 0.938 | 0.774 | 0.77 |
| 5 | 0.630 | 0.611 | 0.98 |
| 10 | 0.545 | 0.541 | 1.00 |

They agree at high rigidity and differ by a factor of about 5 in flux at 1 GV for qA < 0: the regime of p-bar/p and
of the lepton work packages. With qA > 0, Phi does not depend on R and the two sides give the same value.

**Choices and limits.**

- *Rigidity and speed.* Table II tabulates Phi against its argument R and cannot distinguish the TOA from the LIS
  reading; it does support beta of the proton mass. Both readings are implemented as alternatives (above), and no
  default is set.
- *Parameters no datum constrains (review F2).* A period's `cholis_drift_<period>_<s>_gv` exists only when some term
  of that period has the drifting sign. Without any term with qA < 0, phi1_gv (cholis2016) and R0_mod_gv do not enter
  the prediction; a fit that frees them is refused (`modulation-parameter-unconstrained`).
- *Degeneracy.* Far above R0 the drift term depends on phi1 R0 / R. On data from about 2 GV up with R0 = 0.5 GV, a fit
  with both phi1_gv and R0_mod_gv free converges, and the Fisher screen reports the degenerate direction. With phi0_gv
  and phi1_gv free, both are constrained (`ReviewRework.test_fit_with_the_drift_parameters_free`).
- *Sign of A.* The sign of A, the field polarity, is an input; the code never infers it. Near a reversal the paper
  expects its model to be unreliable, and P18 makes the reversal interval a model alternative.
- *Charge sign.* A charge-dependent model needs `charge_sign` and `polarity` and refuses a call without them. The fit
  refuses a dataset without `charge_sign` for any of its terms (M1-6).

## Units and dimensions (M1-3)

| Quantity | Unit | Check |
|---|---|---|
| phi, phi_L, phi_H, phi0, phi1, drift_gv, R0 | GV | Z e phi is an energy: e x 0.5 GV x 3 = 1.5 GeV (sympy.physics.units) |
| t of Eq. (7) | 1 | (T - T_L) / (T_H - T_L), with every T in GeV, is dimensionless |
| R / R0 | 1 | GV / GV, dimensionless; a common rescale (GV to MV) leaves the shape unchanged (SymPy and test) |
| abs(B) / 4 nT | 1 | nT / nT, dimensionless; Phi is linear in it (test) |
| alpha / (pi/2) | 1 | rad / rad, dimensionless; the code uses tilt_deg / 90, equal to it (test) |
| beta | 1 | p / E |
| fluxes | per unit of the energy variable | as in the force-field script (flux_factor) |

## Checks run

| Check | Result |
|---|---|
| Corti: continuity, zero derivative at T_L and T_H, monotonic, unique cubic, phi_L = phi_H limit | pass (SymPy, exact; numerical in the tool test) |
| Cholis: H = 0, phi1 = 0 and alpha = 0 limits; R / R0 scaling; large-R and small-R behaviour; beta of the nucleus; per-period identity; the drift shape falls with R | pass (SymPy, exact) |
| rigidity side: the two readings at R = 1, 2, 5, 10 GV against the table above; the LIS reading self-consistent; qA > 0 side-independent | pass (tool test) |
| phi_eff = 0 returns the LIS in every model | pass (tool test) |
| units (table above) | pass (sympy.physics.units; tool tests) |
| every model's force-field limit against the force-field script, run as a process, over three species, three energy kinds and a power-law and a table LIS, both rigidity sides (M1-1, tolerance 1e-6 relative) | pass: largest deviation 2.9e-15 (the LIS side solves by bisection) |
| Cholis Table II, all 162 values, each against its own printed-precision bound | pass, with the one documented exception (above) |

## Checks not run

- A formal proof.
- A derivation of either form from the heliospheric transport equation (they are parametrizations).
- A comparison with a numerical drift model.
- A comparison with measured fluxes or with the papers' own fitted spectra.
- Which rigidity side is right: no source read settles it, so both are offered.
- The paper's sign-dependent averaging windows (Sec. IV); per-sign heliospheric inputs.
- Corti's thresholds read per nucleon or at matched rigidity for nuclei.
- Kuhlen and Mertsch 2019 (optional in the card, not implemented).
