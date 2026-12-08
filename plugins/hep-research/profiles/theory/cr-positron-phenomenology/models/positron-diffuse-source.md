# Diffuse-plus-source parametrization of the positron flux

Status: phenomenological closed form (derivation status `empirical-observation`). Source: the positron flux paper of
2019 and the review of the first seven years [eplus:C01, eplus:C03, eplus:C05], restated from the experiment profile's ledger.

## Formula

Phi(E) = (E^2 / Ehat^2) [C_d (Ehat / E1)^gamma_d + C_s (Ehat / E2)^gamma_s exp(-Ehat / E_s)],  Ehat = E + phi,

with E1 = 7.0 GeV and E2 = 60.0 GeV fixed [eplus:C01]. E is the positron energy at the top of the atmosphere in GeV.

| Index | Name (N13) | Meaning | Unit | Published |
|---|---|---|---|---|
| 0 | `C_d` | diffuse normalization at Ehat = E1 | m^-2 sr^-1 s^-1 GeV^-1 | (6.51 +- 0.14) x 10^-2 [eplus:C03] |
| 1 | `gamma_d` | diffuse index | 1 | -4.07 +- 0.06 [eplus:C03] |
| 2 | `C_s` | source normalization at Ehat = E2 | m^-2 sr^-1 s^-1 GeV^-1 | (6.80 +- 0.15) x 10^-5 [eplus:C03] |
| 3 | `gamma_s` | source index | 1 | -2.58 +- 0.05 [eplus:C03] |
| 4 | `ehat_shift_gev` | energy shift phi of Ehat | GeV | 1.10 +- 0.03 [eplus:C03] |
| 5 | `inv_E_s_per_gev` | 1 / E_s, the cutoff | GeV^-1 | (1.23 +- 0.34) x 10^-3 [eplus:C05] |

The normalizations carry the flux unit of the published table because E1, E2 and Ehat are in GeV and the factor
E^2 / Ehat^2 is dimensionless.

## The cutoff coordinate and the boundary

A fit uses `inv_E_s_per_gev` = 1/E_s, bounded below by 0: no cutoff (E_s -> infinity) is then the point 1/E_s = 0 on
the boundary of the parameter space, reachable by the fit, instead of a limit at infinity. The cutoff test (null
1/E_s = 0) is a test on a boundary (Chernoff): the likelihood-ratio statistic is not chi2(1); calibrate it with toys
generated under the null (P24 of the cr-flux-fits plan). Testing for the source term itself (C_s = 0) is a Davies
problem: E_s and gamma_s are not identifiable under that null. Negative 1/E_s is the analytic continuation (an
exponential rise); `positron_model.py` evaluates it so a fit may probe the boundary, but no result is quoted there.

## The energy shift

`ehat_shift_gev` has the force-field form (Ehat = E + phi for |Z| = 1) [eplus:C01], but here it is one of the six
parameters of the description: the model is at the top of the atmosphere by construction. It is fitted through
`covariance_fit.py`, never through fit-side modulation, and never passed to core/provider or `propagation_fit.py` as a
modulation parameter (P17). It is not comparable with a modulation potential fitted with a LIS (P16).

## Fits

On a binned table the fit uses bin averages, (1 / (E_hi - E_lo)) int Phi dE, never Phi at a representative abscissa
such as the spectrally weighted E~ of the tables (P19). `scripts/positron_model.py` `predict(theta, edges)` is the
plugin of `covariance_fit.py fit --allow-plugin` (model `plugin`, `n_params` 6, a dataset with `bins`; bounds
`[null, null, null, null, null, [0, null]]`). An energy-scale uncertainty of the table is a nuisance of the fit that
moves the bin edges (`scale_nuisance` with `shape`), not part of this model.

## Validity and limits

- Energy range 0.5-1000 GeV, where it was fitted [eplus:C01]; outside it, an extrapolation.
- One time-integrated period; no charge-sign dependent modulation, no time variation.
- No propagation, energy losses or source distribution: the source term with a cutoff is a parametrization, not an
  attribution to pulsars or dark matter (interpretation follows `skills/hep-theory/references/cosmic-ray-phenomenology.md`).
- Degenerate directions: E_s and gamma_s when C_s = 0; C_d, gamma_d and the shift at low energy.

## Extension registry

The plug-in of `covariance_fit.py fit --allow-plugin` is loaded through the hep-statistics extension registry
(`core/provider/extensions.py`; points and closure rules in `skills/hep-statistics/references/extension-points.md`).
Its fit output gains an `extension_components` record (the file hash of `scripts/positron_model.py`, closure
`not-assessed`) and is otherwise unchanged. It is not labeled `component-unclosed` in phase 2. The evidence for this
model is the reproduction in `VALIDATION.md` (CRFLUX-R3), not an injection-and-recovery closure.
