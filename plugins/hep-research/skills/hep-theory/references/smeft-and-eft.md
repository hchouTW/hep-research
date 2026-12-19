# SMEFT and other effective field theories: conventions and limits

What the plugin can check for an EFT prediction, the conventions that must travel with it, and what stays outside
v1. Global EFT fits are not supported: a request for one gets the "no validated domain profile" notice. The
truncation bookkeeping is executable in `<plugin root>/skills/hep-theory/scripts/eft_truncation.py`.

## Conventions every EFT prediction states

- **Basis** (for SMEFT, for example the Warsaw basis) and any field redefinitions or equations of motion used.
- **Operator normalization:** the coefficient multiplies O_i / Lambda^2 (C_i dimensionless) or O_i / v^2 or comes
  with an extra coupling factor; translating between them rescales the coefficient by (v/Lambda)^2 or by a coupling.
- **Input scheme** for the electroweak parameters ({alpha, m_Z, G_F} or {m_W, m_Z, G_F}): the same coefficient
  shifts different observables in different schemes.
- **Flavour assumption** (for example U(3)^5 universality, top-specific, or general).
- **Scale** at which the coefficients are defined and whether renormalization-group running between that scale and
  the process scale was included.
- **Truncation:** linear in 1/Lambda^2 (interference with the SM only), or linear plus the squared dimension-6
  amplitudes at 1/Lambda^4. The second is not "more accurate": dimension-8 interference enters at the same order.
- **Order** of the SM and EFT parts (QCD order of each term) and the generator or calculation that produced them.

## What the plugin can check

- That the convention block above is complete before a prediction is compared or combined (`eft_truncation.py`
  refuses a missing or blank basis, normalization or input scheme, an empty operator list, lambda_tev not finite
  and > 0, undeclared operators and non-finite numbers).
- That each quadratic coefficient is given once: keys are one `i*j` pair, `a*b` and `b*a` are the same B_ij and
  are refused when both appear. The script's convention is that an off-diagonal B_ij multiplies C_i C_j / Lambda^4
  once, with no implicit factor 2; generators and papers differ here, so an input with an off-diagonal key must
  state its `cross_term_convention`, which the output repeats.
- That only C/Lambda^2 enters: every point is re-evaluated at (4 C, 2 Lambda) and the linear and quadratic terms
  must agree within a relative 1e-12 (`rescaling_check: pass|fail`).
- The size of the quadratic part relative to the linear part at the points used, with a flag when it exceeds a
  stated fraction (default 0.3, reported with `source: default` or `input`): there the truncation, not the data,
  drives the conclusion.
- Unit and convention consistency when two EFT predictions are compared (the comparison gate in `contracts/`).

## What it cannot validate (outside v1)

Global fits and their likelihoods; RG evolution of Wilson coefficients (no anomalous-dimension implementation ships);
positivity or unitarity bounds; matching to a specific UV model; translations between bases. A result that needs one
of these names the tool used and its status, and the plugin does not upgrade that status.

## Reporting

Report linear and linear+quadratic predictions as two truncations, not as an uncertainty band. A limit on C_i
depends on Lambda only through C_i/Lambda^2; quote both or the ratio. Coefficients fitted one at a time and in a
joint fit are different results; say which.

Likelihood scans in one or two coefficients against binned counts are a hep-statistics task:
`skills/hep-statistics/scripts/eft_scan.py` reads the per-bin form that `from_truncation_bins` of
`core/stats/eft_quadratic.py` builds from one `eft_truncation.py` input per bin (c is then C_i itself; a cross term
B_ij counted once here becomes Q_ij = Q_ji = B_ij / 2 there, because that sum runs over ordered pairs).
