# Flavour and angular analyses

Purpose: the statistical side of amplitude (Dalitz) fits, angular analyses, flavour tagging and time-dependent CP
fits, and the tool `amplitude_and_angular.py` that runs them on supplied events. The amplitude model itself (resonance
line shapes, spin factors, phase-space boundaries) belongs to hep-theory (`amplitudes-and-widths.md`, the kinematics
script); detector resolution and acceptance shapes come from hep-detector or from the shape library
(`core/stats/shapes.py`, [command reference](core-stats-commands.md#shapespy-signal-and-resolution-shapes)).

## Normalization integrals of amplitude fits

An amplitude fit maximizes `sum_i ln |A(x_i; c)|^2 - N ln I(c)`. The efficiency and phase-space density at the data
events do not depend on the parameters and drop out; the normalization `I(c) = int |A|^2 eps dPhi` carries them. With
coherent components `A = sum_k c_k A_k`, `I(c) = c^H M c` with the integral matrix `M_jk = <conj(A_j) A_k>` over
simulated events that follow the selected phase-space density (generated flat in phase space, passed through the
detector simulation and the selection). A sample generated from another density g needs the weights
`w = phase space / g`.

`M` is a Monte Carlo estimate, so the fitted coefficients inherit its error. The size is the ratio-estimator variance
of `grad ln I` mapped through the inverse Hessian: roughly `N / N_MC,eff` of the statistical variance when the data
and the simulation have similar shapes, and it does not shrink with more data. Report it as a separate term and
include it in the total; a total that leaves it out is too small. When it is more than a quarter of the statistical
variance (`[Proposal]`), generate more simulation instead of quoting a result limited by it. Fix the phase convention
(one reference component with `c = 1`) and look for several minima: amplitude fits are often multimodal
(`multistart`). Fit fractions `|c_k|^2 M_kk / I` need not sum to one (interference); their errors include the MC term
through both the coefficients and `M`.

The coefficients are ratios to the reference amplitude, and their maximum-likelihood estimates carry an O(1/N)
bias from the curvature of the likelihood and an O(1/N_MC) bias from the ratio of sums in `M`. In units of the
error the bias falls only as 1/sqrt(N), so it shows in pulls at any sample size: about -2.2/sqrt(N) for one
coefficient in a three-component test model, and between -5/sqrt(N) and +4/sqrt(N) as the true values change.
`amplitude-fit` subtracts the first-order bias by default (Cox and Snell's expansion, extended to the
simulation sample; the covariance follows the correction) and also reports the MLE. If `max |b| / sigma` is above
about 0.3, the sample is too small for this expansion, so measure the bias with toys. The Wald pull
`(estimate - truth) / error` of a ratio coefficient also has an O(1/sqrt(N)) offset, because the error correlates
with the estimate. A bias correction does not remove that offset; a likelihood interval avoids it.

## Angular analyses: moments and folding

The method of moments estimates the coefficients of an orthogonal expansion `f = sum_j c_j g_j` directly: `c_j = <g_j>
/ int g_j^2`, with Legendre polynomials of cosine variables and `cos(m phi)`, `sin(m phi)` of angles. It needs no fit
and no starting values; without weights it is unbiased at any sample size (with weights, a ratio of sums,
asymptotically). Its covariance is that of weighted means. Acceptance enters through per-event weights `1 /
eps(Omega)` (a sandwich covariance), and the expansion must be truncated where the density is described: report the
orders used.

Folding maps half of the angular space onto the other (for example `phi -> phi + pi` for `phi < 0`, or a joint sign
flip of several variables) so that a reduced set of terms remains. A term that is odd under the folding has no
measurable moment in the folded events; the terms that are even keep their moments exactly. Decide the folding
before looking at the data, and state which observables it gives up.

## Flavour tagging

A tagger gives a decision `q` and a predicted mistag `eta`, calibrated on a control sample as
`omega = p0 + p1 (eta - eta_ref)` with the covariance of `(p0, p1)`. The dilution `D = 1 - 2 omega` multiplies every
flavour-odd term; the statistical power of a tagged sample is the effective tagging power `sum D_i^2 / N`.

- Use per-event dilutions in the likelihood rather than an average: the average loses power.
- Propagate the calibration covariance into every result: the result scales as `1 / D`, so a calibration error is a
  multiplicative systematic that does not average down with more signal.
- A calibrated mistag outside `[0, 1]` is an input error, never clipped.
- The normalization over the two tags cancels the flavour-odd term only without production asymmetry and with equal
  tagging efficiencies and mistags for both flavours; state that assumption or model the asymmetries.

## Time-dependent fits

The tagged decay rate `e^(-Gamma t) [cosh(dGamma t / 2) + A_dGamma sinh(dGamma t / 2) + q D (C cos(dm t) -
S sin(dm t))]` is convolved with the decay-time resolution and multiplied by the acceptance. For a Gaussian
resolution every term has a closed form through the Faddeeva function; the acceptance of the measured time enters
the normalization, which is checked against a Gauss-Legendre quadrature (independent of the closed forms; for a
power acceptance a refinement of the same quadrature). The sign conventions of `S`, `C` and
`A_dGamma` differ between papers: state the formula. Fix the oscillation frequency and lifetime from external
input only when their uncertainty is propagated or negligible; the mistag calibration is propagated here through
the Jacobian of the estimates.

## sWeights in these fits

sWeights from a fit to a discriminating variable (usually the mass) may weight an amplitude, angular or decay-time
fit only when the control variables are independent of the discriminating variable within each component and the
discriminating shapes are right ([likelihood fitting](likelihood-fitting.md#weighted-unbinned-fits-and-sweights)).
The covariance must be the asymptotically correct one of the stacked estimating equations (Langenbruch), not the
inverse weighted Hessian or a `sum w / sum w^2` scaling; the shapes of the sWeight fit are fixed (declared) or their
uncertainty is propagated separately.

## Tool

`amplitude_and_angular.py` (NumPy and SciPy, imported when used;
[command reference](core-stats-commands.md#flavour-and-angular-analyses-amplitude_and_angularpy)):
`amplitude-fit`, `moments`, `tagging`, `time-fit`, each with an applicability declaration and an assumption ledger.
Not covered: building amplitude models (supply the per-event component amplitudes), per-event decay-time
resolution, an acceptance of the true decay time in a tagged fit (the untagged lifetime fit with it is
`shapes.py fit` with family `decay`), combinations of several taggers, and production or detection asymmetries.

Boundaries: the tool imposes none on the estimates. An asymmetry with |A| > 1 or S^2 + C^2 > 1 is reported with
the `physical-boundary` warning; near or beyond the boundary the symmetric error is only a local approximation, so
use a likelihood scan or a Neyman construction for the interval. The asymmetry fit exists only for
|A| < 1 / max |D|; it fails beyond. A tagger with D = 0 for every event (mistag 0.5) is rejected
(`dilution-nonzero`). The phase of a component whose magnitude is near zero has no meaningful error.
