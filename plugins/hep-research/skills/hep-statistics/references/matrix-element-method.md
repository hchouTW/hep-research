# Matrix element method

Purpose: estimate a parameter from the full per-event likelihood built from squared matrix elements, a transfer
function from the parton level to the reconstructed level and the acceptance, with the three statistical failure modes
of the method kept visible: a wrong acceptance normalization (biased estimates), a transfer function treated as exact
(intervals too narrow), and per-event integrals too noisy for the likelihood (a biased -ln L). Tool:
`matrix_element_likelihood.py` (skill script; needs NumPy and SciPy) over `core/stats/matrix_element.py`.

## Contents

1. [The likelihood](#the-likelihood)
2. [Acceptance normalization and closure](#acceptance-normalization-and-closure)
3. [Transfer functions and their uncertainty](#transfer-functions-and-their-uncertainty)
4. [Per-event integration precision](#per-event-integration-precision)
5. [Relation to neural simulation-based inference](#relation-to-neural-simulation-based-inference)
6. [Scope and handoffs](#scope-and-handoffs)

## The likelihood

For events x_i at the reconstructed level, parton-level variables y and processes k with observed fractions f_k:

    P(x | theta) = sum_k f_k * integral |M_k|^2(y; theta) eps(y) W(x | y) dy / sigma_k(theta)
    sigma_k(theta) = integral |M_k|^2(y; theta) eps(y) A(y) dy,   A(y) = integral over the selected x of W(x | y)

|M_k|^2 is the squared matrix element (its overall constant cancels), eps the parton-level efficiency, W the transfer
function and A the probability that an event at y is reconstructed inside the selection. -ln L = -sum ln P(x_i |
theta) plus the constraint terms of the nuisance parameters. The likelihood is shape-only: a fit of the event count
needs an extended term with the luminosity and the cross section, which this tool does not add.

## Acceptance normalization and closure

sigma_k must be the integral over what the selection keeps, not the total cross section. When the acceptance depends
on y, normalizing by the total integral (ignoring the acceptance correction) biases the estimate. In the tool's tests
(synthetic): a forward-backward asymmetry of 0.2 with the window [-0.6, 0.9] in cos theta, an efficiency slope of 0.3
and 3000 events is biased by more than 8 standard errors. A mass of 172.5 with a width of 1.4, the window [168, 190]
and 2000 events is biased by more than 5; that benchmark treats the transfer function (width 3) as exact and fixes the
signal fraction, because with them free the acceptance-ignored fit runs to a parameter bound. The bias of the
acceptance normalization is measured with closure: generate samples at known parameters through the same matrix
element, transfer function and selection, fit each, and report the toy-mean bias with its standard error.
`fit --closure-toys N --seed S` does this at the fitted point (`acceptance-closure` calibrates; without it the run is
incomplete) and `closure` at a declared truth. The decision is the R1 approximation rule with tau =
`--closure-tolerance` toy standard deviations (0.1, `[Proposal]`): the closure holds when |bias| <= tau + 1.96
sigma_comb and the toys resolve tau, (1.96 + 0.84) sigma_comb <= tau, which needs about 800 toys; it fails when
|bias| > tau + 1.96 sigma_comb; otherwise it is undecided and the run is incomplete (exit 3). Every toy counts: more
than 1% failed toys fails the run. A closure on the generator of the fit itself tests the normalization, the
integration and the fit; it does not test whether the matrix element or the transfer function describes the data.

The closure toys keep the constraint centres of the transfer-function nuisances at nominal (the global observables are
not randomized). Their toy spread therefore leaves out the transfer-function uncertainty that the Wald and profile
errors include, so the pull width and the Wald coverage they report are conditional on nominal transfer-function
constraints. When the transfer-function uncertainties are comparable to the statistical error (in a mass fit with a
shift uncertainty of 0.5 and a statistical error of 0.3, the pulls have a width of about 0.5), they are not a
coverage check of the interval; that needs toys that also draw the constraint centres.

## Transfer functions and their uncertainty

The transfer function is a parametrized response (here a Gaussian with width s sqrt(a^2 + (b y)^2) and mean y +
delta). Its scale s and shift delta are nuisance parameters with Gaussian constraints of the declared widths
(`scale_uncertainty`, `shift_uncertainty`, both required); they are profiled in the fit, so the POI interval includes
the transfer-function uncertainty (a shift of width u adds u in quadrature to the error of a mass, a test of the tool).
A width of 0 fixes that part; when both are 0 the tool warns (`tf-exact`) unless the exact transfer function is
declared with a justification. A transfer-function parameter fixed although its uncertainty is declared is rejected
(`tf-nuisances-profiled`). Deriving the transfer function and its uncertainty from simulation and control samples is
detector work: [response and forward folding](../../hep-detector/references/response-and-forward-folding.md).

## Per-event integration precision

The per-event integrals are Monte Carlo estimates. Noise of relative size sigma_i / L_i in each event's integral biases
-ln L by about (1/2) sum_i (sigma_i / L_i)^2, because E[-ln(L + e)] = -ln L + var / 2 L^2; this must be << 0.5.
The tool estimates sigma_i from independent integration replicas (randomized quasi Monte Carlo: scrambled Sobol points
rotated per event and replica), checks the bias against 0.05 (`integration-precision`, `[Proposal]`), and repeats the
fit with independent integration points: the POI may move by at most 0.1 of its standard deviation
(`integration-seed-stability`). The same points are used at every parameter value, so -ln L is smooth for the
minimizer. The bias grows with the number of events: raise `--points` or `--replicas` for large samples. Narrow
resonances need a sampling channel of their own (the tool adds a Breit-Wigner channel next to the transfer-function
channel, combined with the balance heuristic); a single channel matched to the transfer function misses the peak.

## Relation to neural simulation-based inference

Both estimate the per-event likelihood or a likelihood ratio. The matrix element method computes it from an explicit
matrix element and a parametrized transfer function, so it is exact given the (fixed-order) matrix element and approximate where the
transfer function is (showering, hadronization and detector effects folded into W). Neural simulation-based inference
learns the ratio from full simulation, so it includes those effects but carries the network's calibration error. The
statistical requirements after the per-event likelihood are the same: the normalization (here explicit, in NSBI the
calibration of the ratio), closure on known parameters, nuisances for the response, and coverage of the final
interval. NSBI training is hep-ml's ([SBI training](../../hep-ml/references/sbi-training.md)); its validity checks are
in [ML-assisted inference](ml-assisted-inference.md).

## Scope and handoffs

- Families: one parton-level variable; `breit-wigner` (relativistic, mass and width), `angular-afb` (1 + y^2 + (8/3)
  A_FB y in y = cos theta), `exponential`, `flat`; up to 3 processes; a Gaussian transfer function; a linear
  parton-level efficiency; a reconstruction window as the selection. These are synthetic closed forms for tests and
  simple analyses. Matrix elements of real processes come from hep-theory
  ([event generation](../../hep-theory/references/event-generation.md)); several parton-level variables, other
  transfer-function shapes or expensive integrals need a new family or the simulator-inference engine (`core/simcal/
  engine.py`), whose Sobol design the tool already uses for its integration points.
- The profile-likelihood interval relies on Wilks' theorem (`asymptotic-events` warns below 100 events). The closure
  toys check the bias, not the coverage of the interval (they keep the transfer-function constraints nominal, above);
  a coverage check needs toys that also vary the constraint centres, which this tool does not generate.
- Commands, options, caps and conditions: [command reference](core-stats-commands.md#matrix-element-method-matrix_element_likelihoodpy).
