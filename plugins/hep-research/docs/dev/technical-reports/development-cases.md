# Development cases

Contains the answer key of C1. Only the case authors, their key checkers and the lead read this file. No writer, reader or judge may see it.

The general rules for cases are in `evaluation.md`, section 6.

## C1. Derivation: force-field modulation with a general rigidity power

#### Material for the writer

With c = e = 1:

- the zero-streaming equation `kappa df/dr + (V p/3) df/dp = 0` with a solar-wind speed `V(r)`;
- `R = p/Z`, `beta = p/E`;
- `kappa = kappa_1(r) * beta * R0 * (R/R0)^delta`, where `kappa_1` carries the remaining units;
- `phi(r)`, the integral of `V/(3 kappa_1)` from `r` to the boundary, in GV and zero at the boundary;
- `J = p^2 f`, the flux per unit kinetic energy.

The task: derive the relation between the spectrum at the boundary and at 1 AU, state its range of validity, and compute the momentum at the boundary and the flux factor for the inputs of row 1 below.

#### For the case author and the lead only

Do not tell the writer the results, nor that row 2 exists. Row 2 gives the reader's two recomputations: the momentum at the boundary and the flux factor, each with a tolerance of 0.1 %. The standard case `delta = 1` is derived in the plugin's heliospheric-modulation profile and therefore cannot be the question.

#### Key

```latex
\psi(p)=\int^{p}\beta(p')\left(\frac{p'}{Z R_0}\right)^{\delta-1}dp' ,\qquad
\psi(p_\mathrm{b})=\psi(p)+Z\phi ,\qquad
J(p)=\frac{p^2}{p_\mathrm{b}^2}\,J_\mathrm{b}(p_\mathrm{b})
```

`psi` is in GeV, with an arbitrary constant. For `delta = 1` it is the kinetic energy up to a constant, and the standard result returns.

| Row | m (GeV) | Z | `R0` (GV) | `phi` (GV) | `delta` | p at 1 AU (GeV) | p at the boundary (GeV) | flux factor `p^2/p_b^2` |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.938272 | 1 | 1 | 0.5 | 0.5 | 2 | 2.832640 | 0.498514 |
| 2 | 3.727379 | 2 | 3 | 0.5 | 0.7 | 4 | 5.190488 | 0.593887 |

- **Why two rows.** Row 1 cannot reveal a misplaced `Z` or `R0`, nor the wrong exponent `-delta` instead of `delta - 1`. Row 2 can: the wrong exponent gives 5.064125, a missing `Z` in the shift gives 4.599067.
- **Range of validity.** Steady state, spherical symmetry, isotropic scattering without drifts, separable `kappa`, and negligible streaming, which fails at low energy. For `delta < 0`, `psi` is bounded, so a momentum at the boundary exists only while `Z phi` is below `psi(infinity) - psi(p)`. The author of the key marks which of these the material states and which the report must notice.
- **How it was checked.** The symbolic residual of the invariant is zero, and nonzero for the opposite sign. Both rows were recomputed by quadrature and by integrating the characteristic numerically. The key checker repeats this.

## C2. Analysis: a synthetic cosmic-ray proton flux per unit kinetic energy

The author builds counts per bin, exposure, efficiencies, one correction, a closure test and an uncertainty budget. The key contains at least two recomputations at inputs that the report does not print, for example the flux of two bins merged into one, and the uncertainty for a changed efficiency.

## C3. Whole work

A folder from a finished piece of work, with files, version history, run outputs and messages. It has three topics:

1. the derivation of C1;
2. the flux of C2 at 1 AU, carried to the boundary with the relation of C1;
3. a thermal-cycling test of a readout board.

**Seeded events**, each once and all in the key: a failed attempt; a design reversed for a stated reason; a pass criterion changed after the first units; a number replaced by a corrected one; excluded data; a check planned but not run; a disagreement between two methods; a user request not completed.

**Limitation to be carried (M4).** The material states the low-energy limit of the approximation once, in the derivation part only. The report must state it with the flux result that uses the relation.

**For the key.** Both fluxes are per unit kinetic energy. Per unit rigidity the factor would be `beta p^2/(beta_b p_b^2)`.
