# Background Estimation and Control Data

## Simultaneous control-region models

Use shared process normalization parameters to link CRs and SRs. Model detector, theory, and MC-statistical uncertainties in transfer factors by source. A CR is not exact truth: retain its observation model, other backgrounds, and possible signal contamination. If its observations already enter the joint likelihood, do not add an independent Gaussian estimate derived from the same data.

## ABCD

Fix region definitions first. For example, A=(x pass,y pass), B=(pass,fail), C=(fail,pass), and D=(fail,fail), with A the target. Under background independence and appropriate contamination treatment, `A≈BC/D`. Test correlation in independent validation data or simulation; introduce `kappa=AD/(BC)` and its uncertainty/correlations when justified.

A small or zero D invalidates simple ratio propagation. Use a joint four-region likelihood or another justified model; do not replace D by one. Background-subtracted estimates can be negative and are not Poisson counts. Prefer explicit component modeling where possible. Do not tune closure uncertainties to force agreement with the observed SR.

## Fake factors and matrix methods

Define loose/tight, prompt/fake, measurement/application regions, sample purity, and parameterization. If f is the probability for a loose fake object to pass tight selection, the corresponding failing sample often receives `f/(1-f)`. Multiple-object cases require correct inclusion–exclusion, not arbitrary products that double count events.

Validate prompt subtraction, composition, kinematic dependence, and extrapolation. Extreme weights near f=1 require investigation of method stability rather than an unexplained cap. Nearly equal efficiencies can make matrix-method inversion unstable; report conditioning and identifiability limitations.

## Sidebands and data-driven shapes

Exclude or model signal leakage and specify fit ranges and extrapolation to the SR. Assess bias and spurious signal with independent samples and alternative models. Selecting the best chi-square alone is insufficient. Discrete functional-form uncertainty needs a coherent treatment, not an arbitrary extra rate error.

Propagate covariance and finite control-sample statistics after subtraction, smoothing, or reweighting. If the same control data train a reweighter and test closure, split samples or use cross-fitting.

## Antiparticles and charge-sign confusion

In a measurement of a rare antiparticle against an abundant particle (antiprotons against protons, positrons against
electrons in a proton-dominated flux), the main background is the abundant species reconstructed with the wrong
charge sign or the wrong identity.

- **Charge confusion as a migration matrix.** Write the observed counts as `(N+_obs, N-_obs) = M (N+, N-)` with
  `M = [[1 - c+, c-], [c+, 1 - c-]]`, where `c+` is the probability that a positive particle is reconstructed negative.
  Measure `c` from the tails of the tracker (curvature significance, track-quality variables) in data, validated on
  simulation; it rises with rigidity as the curvature resolution degrades, so measure it per bin. Then invert `M` (or
  fit the charge-sign templates); quote `c` and its uncertainty as a systematic.
- **Species-specific effects do not cancel.** In a ratio of an antiparticle to a particle, effects common to both
  (exposure, live time, a charge-independent efficiency) cancel to the extent they are equal; charge confusion,
  charge-dependent interaction cross sections in the detector material and charge-sign-dependent acceptance belong to
  one species and must be corrected separately (record them as `independent` in the spec's ratio cancellations).
- **Misidentified protons in lepton selections.** Build the proton template from a data sample enriched in protons
  (for example inverting the electron-identification requirement) and fit it with the lepton template in the
  identification variable; the template shape and its rigidity dependence are a systematic, and the template must
  come from events not used to define the signal selection.

Worked example (synthetic): a true antiproton-to-proton ratio of 1.0e-4 with confusion `c+ = 1.0e-5` (and negligible
`c-` contribution) is observed as `r(1 - c-) + c+` = 1.1e-4, a 10% bias that inverting `M` removes.

## Coupled species

Some backgrounds are another species measured in the same data: the feed-down of a heavier nucleus that fragments
above the detector, the confused-sign partner of an antiparticle, the neighbouring charge in a charge ladder. Their
size depends on a quantity the analysis measures at the same time, so a subtraction with a fixed number freezes a
value that is itself uncertain and correlated with the result.
- Fit the species together: a joint likelihood of the coupled samples with the migration between them
  (`<plugin root>/skills/hep-detector/scripts/species_response.py` builds the blocks), or iterate the measurement of
  the background species and the subtraction until both are stable, propagating the background species' uncertainty.
- Declare the coupling in the spec: `coupled_backgrounds: [{background, species, treatment, source}]`, treatment
  `joint-fit`, `iterative` or `fixed-subtraction`. `review_measurement_spec.py` warns with
  `coupled.fixed_subtraction` on the last.
- A fixed subtraction is acceptable only when the coupling is weak and the background species is measured
  elsewhere with its uncertainty propagated; say so in the spec's notes.

## Deliverables

Provide region definitions, contamination estimates, transfer factors/kappa, closure plots and uncertainties, the correlation evidence with a proposed scheme (hep-statistics encodes it), and an inventory of how each dataset enters the joint likelihood. Distinguish validation of normalization, shape, and extrapolation.

## Statistical treatment of data-driven estimates

The executable forms are `<plugin root>/skills/hep-statistics/scripts/data_driven_background.py` (hep-statistics;
[command reference](../../hep-statistics/references/core-stats-commands.md#data-driven-backgrounds-data_driven_backgroundpy)).
The practice they implement:

- **ABCD as one likelihood.** Fit the four regions together, `lambda_X = mu s_X + b_X` with `b_A = kappa b_B b_C / b_D`,
  so that signal leaking into B, C and D is fitted rather than subtracted as background. Region-by-region subtraction
  `n_A - kappa n_B n_C / n_D` ignores that leakage and biases `mu`: low when the leakage into B and C dominates
  (`s_B/b_B + s_C/b_C > s_D/b_D`, the usual case), high when the leakage into D dominates (`abcd` reports it beside
  the joint fit only for comparison). When the control regions are signal-free, say so as a declaration with its reason.
- **kappa is always in the model.** Estimate the non-independence factor `kappa = (A D)/(B C)` and its uncertainty in
  simulation, validation regions or sidebands (`kappa`), never in the blinded region A, and give it to the fit as a
  constrained parameter. `kappa = 1` with no uncertainty is the independence assumption, not an estimate.
- **Independence tests decide only the extra systematic.** A test of `kappa = 1` (or of factorization of the two
  selections, `cutflow_factorization.py factorization`) says whether an extra uncertainty is needed. Not rejecting
  does not show independence: at low statistics the test detects only large deviations (`kappa` reports the deviation
  it detects with 80% power).
- **Empty or small control regions.** An empty B, C or D leaves `b_A` unidentified; no ratio formula or substitution
  (D = 1) repairs it. With small counts (also an empty A, whose expectation may reach 0 at negative `mu`) the joint
  likelihood still propagates the Poisson errors correctly, but its interval is asymptotic: check its coverage with
  toys. At very small control counts (a control region with one event, with contamination) or extreme downward
  fluctuations the fit can end `failed`: a result the tool does not report, never a wrong one.
- **Sideband subtraction.** `b_SR = alpha n_SB` with `alpha = w_SR / w_SB` for a flat background (the Li-Ma `alpha`;
  Cousins-Linnemann-Tucker `tau = 1 / alpha`), `Var = alpha^2 n_SB`, plus the term from the shape assumed in `alpha`
  (with two sidebands, the difference between the linear and flat estimates) and any transfer-factor systematics. At
  low counts use the joint ON/OFF likelihood of `n_SR` and `n_SB`, not `n_SR - b_SR` with Gaussian errors
  (`transfer` routes there; `on-off` directly). With two sidebands extrapolated linearly (coefficients of opposite
  signs) that route is approximate and conservative: its interval can be much wider than the linear Gaussian one.
- **Matrix method and fake factors.** The inversion `f ((r - 1) N_T + r N_L) / (r - f)` gives negative estimates and a
  variance that grows as `1 / (r - f)^2` when the real and fake efficiencies approach each other. The likelihood form
  (Poisson terms for the tight and loose-not-tight counts with non-negative real and fake yields, and the efficiency
  or fake-factor measurements as constraints) stays defined and non-negative; report the inversion beside it, never
  truncated.
- **Negative estimates stay negative.** A subtracted estimate below zero is a valid measurement outcome. Never set it to
  0 and continue as if it were a count; limits come from the full likelihood.
