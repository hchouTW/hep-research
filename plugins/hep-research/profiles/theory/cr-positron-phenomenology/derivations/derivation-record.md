# Derivation record: diffuse-plus-source positron parametrization (theory:cr-positron-phenomenology)

**Status: `empirical-observation`.** The parametrization is phenomenological [eplus:C01]; nothing is derived from
propagation physics. This record lists what the code computes and the checks run on it.

**Machine-readable header:** `derivations/theory-spec.json` (artifact type `theory-spec`, model family
`cr-positron-phenomenology`), written by `scripts/make_artifacts.py`.

**References.** The review of the first seven years [eplus:S01] and the positron flux paper of 2019 [eplus:S02], read
at full text for the experiment profile's ledger (claims restated in `evidence/claims.json`); not re-opened here.

## What is computed

1. Point value Phi(E) of the formula in `models/positron-diffuse-source.md`.
2. Bin average (1 / (E_hi - E_lo)) int Phi dE = (1 / (E_hi - E_lo)) int Phi(e^u) e^u du over u = ln E, by 16-node
   Gauss-Legendre quadrature per bin (the integrand is smooth in ln E; no cusp inside a bin).

## Checks

| Check | Result | Tolerance | Where |
|---|---|---|---|
| 16-node Gauss-Legendre against `scipy.integrate.quad` on every published bin, at the published point and at 1/E_s = 0 | pass | relative 1e-10 | `tests/test_model.py` |
| node convergence: 16 against 32 nodes | pass | relative 1e-12 | `tests/test_model.py` |
| 1/E_s = 0: the source term is a pure power law | pass | exact | `tests/test_model.py` |
| zero shift: Phi = C_d (E / E1)^gamma_d + C_s (E / E2)^gamma_s exp(-E / E_s) | pass | relative 1e-14 | `tests/test_model.py` |
| units: normalizations in the flux unit; Ehat / E1, Ehat / E2, Ehat / E_s dimensionless | pass | exact | by construction |
| start point (published parameters) within 15% of the published table, or two statistical errors where larger, in every bin | pass | relative max(0.15, 2 sigma_stat / value) | `tests/test_artifacts.py` |

Not run: a derivation from propagation physics (none exists); a reproduction of the authors' own fit (their
likelihood and covariance treatment are not reproduced here; that comparison is the reproduction track R3 of the
cr-flux-fits plan).
