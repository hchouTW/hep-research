# Statistical Inference, Significance, and Limits

## Workflow for a new model

A quick question uses the Step 0 table of `SKILL.md` instead.

1. Resolve context (the `SKILL.md` stanza); collect inputs as artifacts (measurement spec, response, prediction, dataset records) and validate each file (`contracts/validate.py <file>`; a response also `response_adapter.py --validate`); stop on a contract error.
2. Inputs from different producers: run `<plugin root>/contracts/comparison/gate.py` (exit 1 lists each mismatch).
3. Build the model: observables, POIs, nuisances and constraints, correlations with their evidence.
4. Validate on Asimov and toys (bias, pulls, coverage); fit; write the `statistical-result` with `scripts/result_artifact.py`; validate `artifacts_dir`. A report: load hep-authoring.

Handoffs: missing systematic or correlation evidence: hep-measurement, hep-detector (`unresolved_inputs`); theory-uncertainty prescriptions: hep-theory; toy campaigns, batch jobs: hep-computing; reporting: hep-authoring; SBI, neural likelihoods: hep-ml.

## Define the question

State the POI, null and alternative hypotheses, one- or two-sided convention, confidence level, nuisance treatment, and data type. A p-value is a probability of results at least as incompatible under a hypothesis, not the probability that the hypothesis is true. For a one-sided Gaussian equivalent, use `Z=Phi_inverse(1-p)` without mixing two-sided conventions.

## Profile likelihood

Define `lambda(mu)=L(mu,theta_hat_hat_mu)/L(mu_hat,theta_hat)`. The usual two-sided statistic is `-2 log lambda`. For discovery q0, treatment of negative fitted strength must match the fitting convention. Upper-limit q_mu is commonly zero when the fitted strength exceeds the tested value. Physical lower bounds require the corresponding bounded statistic; do not mix q_mu and q-tilde formulas or reference distributions.

Wilks/Wald/Asimov approximations have regularity requirements. Sparse bins, weak identifiability, boundaries, discrete models, and strongly nonlinear nuisances may require toy calibration or other checks. A fixed rule such as five entries per bin does not guarantee validity. See the [original Cowan et al. paper](https://arxiv.org/abs/1007.1727).

Measured example (synthetic ratio of two Poisson yields with known leakage backgrounds, nuisance profiled; from a
synthetic-twin study outside the plugin, with no script, seed or test shipped here, so a note rather than a
reproducible result): the interval `-2 log lambda <= 1` covered 0.57 to 0.79 instead of 0.683 for a few to about 50
events per bin. A Neyman construction with the threshold calibrated by toys at each tested value (nuisance at its
profiled value, common random numbers across the scan) restored 0.67-0.71 (nested toys, about ±0.03). Measure
coverage before quoting a Wilks interval at such counts, and put every background that scales with a fitted yield (for
example a species leaking into the other selection of a ratio) inside the likelihood, not as a fixed subtraction.

**Wald approximation and the Asimov width.** For large samples `-2 ln lambda(mu) = (mu - mu_hat)^2 / sigma^2 + O(1/sqrt N)`
(Cowan et al., arXiv:1007.1727, eq. 17), and the width `sigma` is read off the Asimov data set generated at `mu'`:
`sigma_A^2 = (mu - mu')^2 / q_mu,A` with `q_mu,A = -2 ln lambda_A(mu)` (eq. 30). With nuisances the Asimov set uses
the nuisances at their values under `mu'` (profiled on the data for an observed-data Asimov set, or at the nominal
values for a pre-data expectation); state which, because the expected bands differ.

**Profile likelihood with nuisances at low counts.** Rolke, Lopez and Conrad (NIM A551 (2005) 493,
physics/0403059) give profile-likelihood intervals for a Poisson signal with a background (and efficiency) measured in
auxiliary samples and show their coverage is close to nominal over a wide range; it is still a property to check with
toys at the counts in hand (the measured example above shows how far Wilks can be off).

**Cousins-Highland.** Integrating a background or efficiency uncertainty over a prior inside an otherwise frequentist
limit (Cousins and Highland, NIM A320 (1992) 331) is a hybrid: its coverage is not guaranteed, it depends on the prior
chosen for the nuisance, and it is not the same as profiling. `poisson_diagnostics.py --sigma-b` implements it; label
it as such and compare with `likelihood_limits.py` (profiled) when the result matters.

## CLs and upper limits

Fix a convention in which larger q_mu is less compatible with the tested strength. Define `p_mu=P(q_mu>=q_obs | mu)` and `p_b_tail=P(q_mu>=q_obs | 0)`. A common convention is then `CLs=p_mu/p_b_tail`. Sources defining p_b through the opposite tail write the denominator as `1-p_b`. Verify a backend's definition instead of inferring it from the symbol alone.

For example, exclusion may use CLs<0.05. CLs is a modified exclusion criterion, not a posterior probability or a generic exact Neyman interval. Expected median and one-/two-standard-deviation bands describe background-only expected results or a specified asymptotic construction, not the standard error of an observed limit.

**Power-constrained limits.** PCL (Cowan, Cranmer, Gross and Vitells, arXiv:1105.3166) reports the unconstrained
(CLs+b-type) limit but never below a power threshold, the expected limit at a stated quantile (often the -1 sigma
expected) of the background-only distribution; it avoids excluding signals the experiment is not sensitive to without
the over-coverage of CLs. State the threshold; `pcl_efficiency_ratio.py pcl` computes it for a counting experiment.

The scan must bracket the threshold crossing. If it does not, report that the limit lies outside the scanned range rather than returning an endpoint. Investigate failed fits and model behavior for nonmonotonic curves; report multiple intervals when appropriate.

## Toys, coverage, and trials

Record seeds, toy counts, generating parameters, auxiliary-observation fluctuations, nuisance generation strategy, and refitting rules. Fixed truth values, plug-in nuisances, and nuisance draws define different procedures and are not interchangeable.

For a tail estimate k/N, report Monte Carlo uncertainty. Zero exceedances do not establish p=0; use a binomial bound. Small toy ensembles cannot directly calibrate five-sigma tails. Coverage studies repeat the full procedure at multiple POI/nuisance truth points and report coverage, failure rates, and failure handling. Dropping failed fits can bias results.

Searching across masses, channels, or cuts creates a look-elsewhere effect. Obtain a global p-value from the full search procedure or a validated approximation; a single-point local p-value is not global. `<plugin root>/skills/hep-statistics/scripts/global_significance.py` repeats the whole procedure (1D or 2D scan, refitted background normalization, choice among nested selections) in every toy. Toy studies record their ensemble, partition seeds and every failure (`core/stats/toy_ensemble.py`); coverage reports C/N, (C+F)/N and C/(N-F) under a failure policy fixed in advance.

## Look-elsewhere: global significance of a scan

A scan over a signal position reports its largest local excess; the probability of an excess at least that large
*anywhere* in the scan is the global p-value. Report both, with the method and the trials factor (global p over local
p). `<plugin root>/skills/hep-statistics/scripts/look_elsewhere.py` (needs NumPy) does this for a binned,
exactly known background and a 1D family of signal templates (one-sided `q0`, asymptotic local p):

- `local`: `q0`, local p and Z at every scan point and the maximum. Never the final answer for a scan.
- `brute --toys N --seed S`: background-only toys, maximize `q0` over the scan in each, count toys reaching the
  observed maximum. Exact for the model up to Monte Carlo error; cost grows as 1/p, so it cannot reach 5 sigma.
- `gross-vitells --toys N --seed S [--ref-level C0]`: count the mean number of upcrossings `<N(c0)>` of a low level
  `c0` in a few hundred toys and extrapolate,
  `p_global ~= p_local(c) + <N(c0)> exp(-(c - c0)/2)` for one degree of freedom
  ([Gross & Vitells 2010](https://doi.org/10.1140/epjc/s10052-010-1470-8), eq. 3, an upper bound at every `c`
  that they expect to become an equality for large `c`). The output gives `c0`, the toy count, the extrapolation
  distance `c - c0` and the highest level the same toys checked empirically; beyond that level it warns.
- One scan point: no correction, global = local. The global p is never reported below the local p; zero toy
  exceedances give a 95% binomial bound, not zero.
- Not modeled: a background uncertainty or a background fitted in the scan, several scan dimensions, or signal
  widths that vary with the position beyond the templates you supply; for those, toys of the full procedure.

Verified on a synthetic scan (2026-10-03; 50 bins of background 50, Gaussian signal of width 3 scanned over 46
positions; `tests/skills/hep_statistics/test_look_elsewhere.py`, `HEP_SLOW_TESTS=1`): with `c0 = 1` (1,000 toys,
`<N(c0)> = 1.96`) the Gross-Vitells global p is 0.110, 0.0337, 0.0111, 0.00289 and 0.00127 where 20,000 brute
toys give 0.1, 0.03, 0.01, 0.003 and 0.001: within 20% or three Monte Carlo standard errors at each level. The
agreement holds for this configuration; check a new one the same way at a level the brute toys can reach.

The astroparticle bound `1 - (1 - p_local)^N_eff` ([astroparticle statistics](astroparticle-statistics.md)) needs an
effective number of independent trials, which the upcrossing count replaces when the scan is correlated.

## Look-elsewhere in two dimensions

A scan over two parameters (position and width, two sky coordinates) needs the 2D form. The global p of the maximum
`u` is close to the mean Euler characteristic of the excursion set `{q > u}` (Vitells and Gross 2011):
`p_global ~= rho0(u) + N1 c1(u) + N2 c2(u)`. For a chi2 field with s free parameters per point, `rho0 = P(chi2_s > u)`,
`c1 = e^(-u/2) u^((s-1)/2)`, `c2 = e^(-u/2) u^((s-2)/2) (u - s + 1)` (s = 1: `P(chi2_1 > u) + e^(-u/2) (N1 + N2
sqrt(u))`); for the one-sided `q0`, `rho0 = P(chi2_1 > u) / 2`, `c1 = e^(-u/2)`, `c2 = e^(-u/2) sqrt(u)`. Never use the
s = 1 form for s >= 2: it underestimates the global p. One-sided fields with s >= 2 (chi-bar-square) have no such form:
use toys.

`<plugin root>/skills/hep-statistics/scripts/look_elsewhere_2d.py euler` takes the observed maximum (or field) and
background-only toy fields of the whole scan, fits N1 and N2 from their mean Euler characteristic at two or more low
levels (default 1 and 2) with their covariance, and reports the global p with its error, the trials factor and
`trials_method` `euler-characteristic` (contracts 3.35.0). It routes to `brute` (the toy fraction, `trials_method`
`toys`) when the grid is coarse for the field's correlation length, when the local statistic does not follow its
declared null at the fitting levels (low counts are never covered), when the global p is above 0.1 (the expansion
overestimates there), or when it disagrees with the toys at the observed maximum (when 10 or more toys reach it;
otherwise at the highest level they resolve) by the R1 approximation rule (fewer than 100 toys cannot decide:
incomplete). `global_significance.py` reports the same expansion for its 2D
scans with one selection variant, beside its toys and never instead of them.

Validation: the TST-5 study `ec_2d` (development record, source repository only) compares the expansion with
brute-force toys on stationary Gaussian chi2_1, chi2_2 and q0 fields for global p from 1e-3 to 0.1, with the s = 1
form on a chi2_2 field as the negative control (pass, 500,000 toys). In that geometry (kernel width 3 grid units,
50 x 50 grid) the expansion overestimates the toy global p by about +4% to +21%, +8% to +12% at p = 0.1: the
conservative direction; the cause is not established.

## Expected sensitivity

Quote the expected sensitivity with every observed result, computed before unblinding.

- **Discovery, counting:** the median significance under signal plus background is the Asimov value
  `Z_A = sqrt(2((s+b) ln(1 + s/b) - s))` ([Cowan et al. 2011](https://arxiv.org/abs/1007.1727), eq. 97 in the arXiv
  numbering; erratum EPJC 73 (2013) 2501). For `s = 5`, `b = 20`, `Z_A = 1.0757`.
- **With a background uncertainty:** when the background is constrained by a Poisson auxiliary measurement
  `m ~ Pois(tau b)` with `tau = b/sigma_b^2`, use
  `Z_A = sqrt(2[(s+b) ln((s+b)(b+sigma_b^2)/(b^2+(s+b)sigma_b^2)) - (b^2/sigma_b^2) ln(1 + sigma_b^2 s/(b(b+sigma_b^2)))])`
  (G. Cowan, "Discovery sensitivity for a counting experiment with background uncertainty", unpublished note,
  2012, eq. 20). For `s = 5`, `b = 20`, `sigma_b = 2` it gives 0.9755; a numerical profile of `q0` on the Asimov data
  of that model gives the same to 1e-6. It does not hold for a Gaussian constraint or a background from simulation
  with an unrelated uncertainty.
- `s/sqrt(b)` (and `s/sqrt(b + sigma_b^2)`) is the `s << b` limit of these formulas (expand ln(1 + s/b) for small
  s/b; Cowan et al., arXiv:1007.1727 eq. 98 for `s/sqrt(b)`; the `sigma_b` form is the same limit of the 2012 note's
  formula). Never quote it without saying so; at small `b` it overstates the sensitivity.
- **Limits:** the median expected limit and its 1- and 2-sigma bands under background only come from
  `core/stats/poisson_diagnostics.py cls-limit` (known background), `likelihood_limits.py profile-cls` or
  `multibin-limit` (asymptotic: median and 1- and 2-sigma bands), or pyhf with `return_expected_set=True` ([pyhf and Combine](statistical-tools.md)).

`<plugin root>/skills/hep-statistics/scripts/sensitivity_and_gof.py asimov-z --s S --b B [--sigma-b SB]`
computes both forms (checked in `tests/skills/hep_statistics/test_sensitivity_and_gof.py`).

**Sensitivity definitions** (one owner, `expected_bands.py`; `--help` per subcommand):
- *Median expected limit* and its bands: quantiles of the limit over background-only data. State the band
  definition: Asimov or toys, nuisances profiled or not, and at pre-fit or background-only post-fit values.
  `asymptotic-limit-bands` routes to `toy-limit-bands` below 10 expected background events per bin `[Proposal]`;
  `compare-bands` shows both. Toy bands of a discrete count use the lower quantile; at low b the lower bands sit on
  the n = 0 limit (b = 0.5: the -2 sigma, -1 sigma and median 95% CLs limits are all 2.996; the Asimov -2 sigma band is
  62% lower).
- *Feldman-Cousins average upper limit*: the mean of the FC upper end over n ~ Pois(b) (Feldman and Cousins 1998,
  sec. VI); a limit sensitivity that never uses the data.
- *Discovery potential*: the smallest s with P(Z >= z | s + b) at least a chosen probability (the exact Poisson
  threshold); the Asimov s with Z_A = z is its median version. `power-curve` gives P(Z >= z) against s, and
  `significance-bands` the median and 1/2-sigma bands of Z.
- *Punzi figure* `eps / (a/2 + sqrt(b))`: for choosing a selection when the signal rate is unknown; a ranking, not
  a significance.

`sensitivity` prints all four side by side.

**On/off and ratio-of-Poisson-means significance.** For a signal region count against a background measured in a
control region (ratio of exposures tau), the frequentist test conditional on the total count (a binomial test of the
ratio of Poisson means, the Z_Bi of the HEP literature) is recommended over the Bayesian-frequentist hybrid, which can
undercover severely at high Z (Cousins, Linnemann and Tucker, NIM A595 (2008) 480, physics/0702156); for very low
counts the conditional test can over-cover severely because of discreteness (same paper).
`li_ma_significance.py --exact-conditional` gives that conditional p-value; Li-Ma's formula is its large-count limit.

## Goodness of fit

- For Poisson bins use the saturated-model deviance `D = 2 sum(nu - n + n ln(n/nu))`, with each zero-count term
  replaced by its limit `2 nu`. Its chi-square reference with `bins - fitted parameters` degrees of freedom is
  asymptotic; with fitted parameters, boundaries and small counts calibrate it with toys drawn from the fitted model,
  **refitting each toy**.
- That deviance is the Poisson likelihood-ratio chi-square of Baker and Cousins (NIM 221 (1984) 437): for fits to
  unweighted histograms it is the statistic to minimize and to use for goodness of fit, at any count. It gives the
  maximum-likelihood estimates; with a free normalization the fitted total equals `N` exactly. Minimizing Pearson's or
  Neyman's chi-square biases the normalization, and the bias accumulates over the `k` bins: with one free normalization
  the fitted total tends to `N + (k - 1)/2` (Pearson) or `N - (k - 1)` (Neyman) at high counts (about `k/2` and `k`), so
  it matters whenever `k/N` is not negligible against `1/sqrt(N)`, not only at small counts. Maximum-likelihood
  estimates can still be biased when counts are small (Baker and Cousins say so too); the shape bias is O(1/N), far
  smaller. The Poisson likelihood does not apply to weighted histograms.
- Pearson `sum (n - nu)^2/nu` and Neyman `sum (n - nu)^2/n`: for display, or goodness of fit at high counts (state the
  condition, for example every `nu >= 5`); Neyman's is undefined at `n = 0`. At low counts calibrate with toys.
  `sensitivity_and_gof.py fit` is the Poisson fit; `chi2-fit --form pearson|neyman` refuses Neyman with a zero count
  and routes to `fit` at low counts or when the bias exceeds 0.1 `[Proposal]` of `sqrt(N)`.
- Two weighted histograms: `X2 = sum (W1 w2 - W2 w1)^2 / (W1^2 s2_2 + W2^2 s2_1)` (`s2` the sum of squared weights,
  as in hep-ml's `domain_shift_report.py`) is chi-square with `k - 1` degrees of freedom only for uniform weights and
  large effective counts; with weights that differ between bins it ignores each bin's covariance with the total.
  `compare-weighted --toys N --seed S` calibrates it with toys (scaled Poisson: exact for one weight per bin, validated
  at large counts).
- A good GoF p-value says the model is not rejected by this statistic; it says nothing about bias in the parameter of
  interest. Bias needs closure and injection tests.
- `sensitivity_and_gof.py gof --input FILE --toys N --seed S` fits nonnegative template yields, reports the deviance,
  its toy p-value with Monte Carlo error, the asymptotic reference labeled as such, and Pearson/Neyman only when the
  stated condition holds. Calibration check (synthetic, 20 bins, 200 background + 60 signal, 2026-10-03): over 300
  datasets from the true model, each calibrated with 200 refitted toys, the p-values pass a KS test for uniformity at
  alpha = 0.01 (`HEP_SLOW_TESTS=1`; KS p = 0.71); fitting the same data with the background shape alone gives a median
  p-value below 0.05 over 40 datasets (no toy reached the observed deviance in most of them).
- Unbinned and multivariate samples: compare two or more samples without binning (energy, MMD, kNN, and in one
  dimension Anderson-Darling and Kolmogorov-Smirnov) with `two_sample.py`, whose p-values come from permutations or a
  centered bootstrap (`(1 + #{T_b >= T_obs}) / (B + 1)`); weighted samples whose weights differ between the samples
  (data versus weighted simulation) need the bootstrap, not a permutation of (x, w) pairs. A KS or AD test against a
  model whose parameters were fitted to the same sample must not use the standard KS or AD distributions (the
  Lilliefors problem: the p-values come out far too large); use the parametric bootstrap that refits every
  replicate (`two_sample.py gof-parametric-bootstrap`). Choice of statistic, weights and validation:
  [two-sample tests](two-sample.md).

## Model comparison

- **Nested models** (the null is the alternative with parameters fixed): the likelihood ratio, with Wilks' chi-square
  reference only when its conditions hold. A parameter on the boundary under the null gives a half-chi-square mixture;
  a parameter that exists only under the alternative (a signal position when the yield is zero) breaks Wilks entirely
  and leads to the look-elsewhere treatment above.
- **Non-nested models** (two background functions, two generators): no chi-square reference. Use toys under each
  hypothesis for the distribution of the log-likelihood ratio, and report both tail probabilities.
- **AIC and BIC** are heuristics for ranking models by fit quality and complexity, not tests. AIC assumes the
  regularity conditions behind its asymptotic derivation; BIC approximates a Bayes factor under specific
  unit-information priors. Neither gives a p-value or a probability that a model is true.
- **Bayes factors** depend on the priors of the parameters that differ between the models, even when the posteriors
  do not: widening a prior on a parameter present only in the larger model drives the factor towards the smaller one
  (Bartlett's effect, [Bartlett 1957](https://doi.org/10.1093/biomet/44.3-4.533); see [Cousins 2017](https://arxiv.org/abs/1310.3791), Synthese 194 (2017) 395; Lindley's paradox, [Lindley 1957](https://doi.org/10.1093/biomet/44.1-2.187), is the related conflict between a small p-value and a Bayes factor favoring the null). Report the priors and a prior
  sensitivity study with any Bayes factor (Bayesian section below).
- **Which reference for a nested likelihood ratio.** Wilks' `chi2_k` needs every tested parameter interior and every
  other parameter interior and identified under the null. One tested parameter on its bound (a yield tested at 0 with
  `yield >= 0`), the others interior and identified: the half mixture `1/2 chi2_{k-1} + 1/2 chi2_k` (Chernoff 1954;
  Self and Liang 1987). Several tested parameters on bounds: the chi-bar-square whose weights follow from the Fisher
  information of those parameters (Kudo 1963; Shapiro 1985); with independent estimates they are binomial(b, j)/2^b,
  with correlated ones they move, so 1/2-1/2 per parameter is wrong; a parameter tested at an upper bound flips the
  sign of its correlations in the weights. A nuisance on its bound at the null fit, a
  singular information or a parameter not identified under the null (Davies 1987: a peak position when the yield is
  zero): no asymptotic reference; calibrate with toys that maximize over the same scan as the data. The local p at a
  fixed position may still use the half mixture, and is labelled local. Declare a parameter that is not identified
  under the null (`unidentified_under_null`) rather than relying on its detection.
- **Tool.** `scripts/model_comparison.py` (NumPy and SciPy, imported when used) on model-spec models: `lrt` chooses the reference
  above from the information at the null point and routes to `lrt-toys` or `non-nested` where none holds (the route
  runs when the input gives toys, otherwise the result is incomplete); `non-nested` calibrates T = 2 (NLL_A - NLL_B)
  by toys under each model and reports both tail probabilities; `information-criteria` gives AIC, AICc and BIC with
  their differences and Akaike weights; `cross-validation` gives the K-fold predictive NLL of independent data units;
  `bayes-factor` runs `bayes_diagnostics.py bayes-factor`. Every comparison of separate models first checks that the
  models use the same data and the same constant-term convention (refused otherwise). Commands and conditions:
  [command reference](core-stats-commands.md#model-comparison-model_comparisonpy).
- **Cross-validation** scores predictive fit on held-out data; it needs data units that are independent of each other
  (a correlated covariance leaks information between folds) and, like AIC and BIC, ranks models without a p-value.

## Bayesian inference

Specify priors and parameterization, and check posterior propriety. A flat prior in signal strength is not flat in its logarithm. For MCMC inspect multiple chains, R-hat, effective sample size, divergences, mixing, and tail sampling. State whether intervals are central or highest-posterior-density and assess prior sensitivity.

- **Priors.** Reference and Jeffreys priors are conventions (invariance or information arguments), not "no
  information"; they depend on the model (a reference prior also on which parameter is of interest), are invariant
  under reparametrization (of the parameter of interest, for a reference prior), can be improper, and a Jeffreys prior
  for a Poisson mean differs from a flat one. An improper prior needs a proof that the posterior is proper.
- **Reference priors in HEP.** Demortier, Jain and Prosper (PRD 82 (2010) 034002, arXiv:1002.1111) construct
  reference priors (parametrization-invariant, by reference analysis) for cross-section measurements with nuisance
  parameters; they are a defensible default when a prior must be stated, still a convention, and the posterior
  sensitivity to the prior is reported as for any other choice.
- **Marginalization vs profiling.** A Bayesian result integrates nuisances over their priors; a frequentist profile
  maximizes over them. They agree for near-Gaussian likelihoods and can differ at boundaries or with skewed
  constraints; do not mix them in one result, and label which one was done.
- **Wording.** A credible interval is a statement about the posterior; a confidence interval about the coverage of a
  procedure. Do not call one the other ([inference reasoning](statistical-inference-for-physics.md)).
- **Bayes factors** depend on the priors of the parameters not shared by the models (Bartlett's
  effect, [Bartlett 1957](https://doi.org/10.1093/biomet/44.3-4.533); see [Cousins 2017](https://arxiv.org/abs/1310.3791), Synthese 194 (2017) 395); report a prior-sensitivity study with any Bayes factor.

### Convergence and prior-sensitivity checks

`<plugin root>/skills/hep-statistics/scripts/bayes_diagnostics.py` (needs NumPy) works on chains you supply:

- `diagnose --input CHAINS`: rank-normalized split-R-hat (bulk and folded), bulk and tail ESS and the Monte Carlo
  standard error of quantiles ([Vehtari et al. 2021](https://doi.org/10.1214/20-BA1221)). `converged` needs R-hat
  below 1.01 and bulk and tail ESS of at least 100 per chain; fewer than 2 chains or 50 draws per chain is
  `incomplete` (exit 3), and fewer than 4 chains is flagged. Seeded checks
  (`tests/skills/hep_statistics/test_bayes_diagnostics.py`): four independent normal chains give R-hat below 1.01;
  two chains offset by one standard deviation from the other two give R-hat above 1.1; an AR(1) chain with
  `rho = 0.9` (4 x 5,000 draws) gives a bulk ESS within 15% of `N(1 - rho)/(1 + rho)`.
- `reweight --input DRAWS`: importance-reweight draws to another prior and report the quantile shifts and the
  weight ESS. Below 10% of the draws, or when the new prior has support the old one lacked, the answer is a rerun
  with the new prior, not a reweighting.
- `demo-sampler`: a seeded random-walk Metropolis sampler for `n ~ Pois(s + b)` with a flat prior, a demonstration
  and test oracle only. For `n = 0`, `b = 0` (4 x 20,000 draws, seed 11) its 95% upper bound is 2.957 +- 0.059
  against the exact `-ln 0.05 = 2.995732` of `counting_reference.py` (hep-measurement); with `--artifact` it writes a
  `statistical-result` that validates, and the validator refuses the same artifact if it claims `converged` with an
  R-hat above 1.01 (`stats.convergence_mismatch`).

No production sampler is shipped: run one (Stan, PyMC, emcee or a framework's own) and feed its chains to
`diagnose`.

Update (hep-statistics INF-3): the sentence above describes the state before INF-3. A general engine now exists in
`bayes_diagnostics.py`; an external sampler (Stan, PyMC, emcee, dynesty, UltraNest) remains a valid choice, and its
saved output can be read with `import`. Every subcommand reads one JSON input; the model is a
[model specification](core-stats-commands.md#model_specpy-model-specification) and every prior is a `prior` component of
the [extension points](extension-points.md):

- `posterior --input SPEC`: `core-metropolis` (adaptive random-walk Metropolis, adaptation only during burn-in, then a
  fixed kernel; 4 chains from dispersed starts, seeded per chain) or a declared `sampler` component. It reports the
  quantiles with their MCSE and checks the conditions of its tool contract: at least 2 chains and 50 draws (reject),
  R-hat <= 1.01 and bulk and tail ESS >= 400 `[Proposal]` (fail), and a defined MCSE for every reported quantile
  (fail when one is undefined; how small the MCSE must be is the user's judgement against the precision needed). The
  prior-sensitivity study is the `sensitivity` alternatives of the input, each reweighted from the same draws; an
  alternative with a weight ESS below 10% or support outside the base prior is not representable, and the run is
  `incomplete` until it is rerun with that prior.
- `evidence --input SPEC`: ln Z by core nested sampling (static, constrained random walk, error sqrt(H / n_live)),
  cross-checked by bridge sampling on the posterior draws; disagreement beyond 3 combined standard deviations
  `[Proposal]` is `failed`. Improper priors are refused. Accuracy on Gaussian models with analytic ln Z: the
  pre-registered study `evidence_gaussian` (VALIDATION.md).
- `bayes-factor --input SPEC`: ln B between models from their evidences. An improper prior on a parameter not shared
  by the models is refused (the Bayes factor is then arbitrary); so are two models on different data or with
  different constant-term conventions (model-spec data hash, `nll.constants`, `dropped_terms`: the ln Z of
  exp(-nll) is defined only up to the dropped terms, which then do not cancel), and a shared parameter with a
  different prior in each model. The scan over the non-shared priors' ranges is required, and its absence leaves the
  result `incomplete` (Bartlett's effect, above); the scan covers the non-shared parameters only (an alternative
  prior of a shared parameter is reported per model under `models.<label>.sensitivity`). A model whose NLL holds its
  data itself (a plugin with no `data` blocks) must declare `nll.data_sha256` (64 lower-case hex digits), or the data
  are not identified and the run is refused; with `constants` other than `full` the two models must also share the
  likelihood family (a builtin's comes from its `ref`; any other kind must declare `nll.family`, or the run is
  refused). `user-supplied` says nothing about the dropped terms: two models that both declare it with `constants`
  other than `full` pass this check, and the user then asserts that their dropped terms are equal. A card-form model
  (no `nll` block) has the convention model-spec builds for it: `binned-poisson`, `theta-free-dropped`, no
  `dropped_terms` named; compare it with another card, or write both models in the spec form. Each
  model's convergence and agreement items are in the ledger under `applicability:bayes-factor_model-<k>` (k = 1, 2 in
  input order; `models.<label>.ledger_source`). Compare an `evidence` ln Z with another (for example one read by
  `import`) only when their `ln_z_convention` agrees.
- `import --format emcee|arviz-npz|dynesty-npz|ultranest-dir --input PATH`: reads a saved emcee chain array, an
  ArviZ/PyMC posterior saved as `.npz` (with `diverging`), a dynesty results `.npz` or an UltraNest output folder,
  and reports the diagnostics (weighted quantiles and ln Z for the nested samplers). Divergences turn a converged
  run into `converged-with-warnings`.

**Bayesian limits vs CLs.** A credible upper limit with a flat prior in the signal strength and a CLs upper limit
coincide for a counting experiment with known background (the classic Helene result), and differ once nuisances are
marginalized rather than profiled, the prior is not flat in the quoted parameter, or the background is uncertain.
Report which one was computed; never quote a credible bound as a CLs limit or the reverse.

**Posterior predictive check.** Draw parameter sets from the posterior, simulate a replicated data set from each,
compute a test quantity chosen before seeing the comparison (for example the chi-square to the model, or a feature
the fit was not tuned to) for both replicated and observed data, and report the fraction of replicas at least as
extreme as the observation. It is evidence about model adequacy, not proof of it, and it is not calibrated as a
frequentist p-value (it uses the data twice); see [inference reasoning](statistical-inference-for-physics.md#bayesian-inference).
Commands, conditions and outputs: [core statistics commands](core-stats-commands.md#bayesian-engine-bayes_diagnosticspy).

## Hierarchical models and partial pooling

A parameter measured in several groups (periods, subdetectors, channels) is pooled partially by the normal-normal
model y_g ~ N(theta_g, s_g^2), theta_g ~ N(mu, tau^2): tau = 0 is complete pooling (every group at the
inverse-variance mean), tau -> infinity no pooling (each group on its own). `scripts/partial_pooling.py` runs it on
group estimates with standard errors, or on one model-spec model per group (the pooled parameter's estimate and
error from each group fit; the profile is checked against a parabola, `stage1-gaussian`).
- `reml` (empirical Bayes): tau by REML; tau_hat = 0 is a boundary maximum checked by the KKT conditions (ledger
  `boundary-minimum`, no curvature error); mu by the modified Hartung-Knapp-Sidik-Jonkman interval, the declared
  correction for the uncertainty of tau_hat (the plug-in Wald interval undercovers when tau_hat is uncertain or 0 and
  is shown only as a reference; mHK is conservative near tau_hat = 0, and with tau above the standard errors, few
  groups and unequal errors its coverage can be slightly below nominal, see the INF-5 coverage study); tau by the
  Q-profile interval (an interval [0, 0] is flagged `degenerate`: tau = 0 is not excluded, which is not tau = 0;
  near tau = 0 quote an upper limit, and note that a Bayesian equal-tailed tau interval never contains 0);
  shrunken group estimates without intervals.
  `group_intervals` routes the group intervals to `bayes`; fewer than 5 groups warns (`groups-min`): use `bayes`.
- `bayes` (full Bayesian): priors on mu and tau (R8 `prior`, tau's support in [0, inf)), the posterior of (mu, tau)
  with the groups integrated out, sampled under the INF-3 convergence conditions, every theta_g drawn exactly given
  (mu, tau); credible intervals with their MCSE and the prior-sensitivity report (with few groups the tau posterior
  follows its prior).
The group estimates must be independent (declare `groups-independent`; shared systematics correlate them).
Simulator calibration keeps its own pooled fit (`simcal_fit.py pool`).

## Extrapolating a background tail

A background that is only known in a control region (CR) and must be carried into a signal region (SR) further along
a falling tail (a mass, an energy, a score) is an extrapolation, not a measurement: the shape outside the CR is an
assumption, and the uncertainty has two parts that must stay apart.

1. **Fit the CR with more than one model family.** An exponential, a power law, their sum, or a declared model of
   your own. Fit binned Poisson likelihoods over the CR bins; the statistical uncertainty of each SR prediction comes
   from the fit covariance.
2. **Validate before you extrapolate.** Cut a validation region (VR) from the CR at the edge facing the SR, refit
   without it, predict the VR and compare with its observed count (a Poisson p-value with the prediction's
   uncertainty folded in). A model that fails is not used; if the nominal model fails, there is no background
   estimate. The VR test only has power against deviations the VR can show: a model that passes may still fail
   further out.
3. **Report the envelope between models separately.** The spread of the central SR predictions over the models that
   passed is a model uncertainty. With only one passing model the spread is zero by construction, not a measured
   model uncertainty; `tail_extrapolation.py` then reports `low = high` (and `gaussian_sigma = 0` under a
   prescription) with a warning that names the model: state that the model uncertainty was not assessed. The spread
   is not a Gaussian standard deviation; it becomes one only through a prescription the analysis declares and owns
   (half-range, or a uniform distribution over the range), and the choice is stated with the result.
4. **State the extrapolation distance.** Declare how far beyond the CR the prediction may reach; beyond it, the result
   carries a warning.
5. **Hand over.** The nominal SR prediction and its statistical sigma (and, with a declared prescription, the envelope
   sigma) go to `<plugin root>/core/stats/poisson_diagnostics.py cls-limit` or `likelihood_limits.py profile-cls`;
   these are not interchangeable (with `--sigma-b`, `cls-limit` is the Cousins-Highland hybrid above, `profile-cls`
   profiles the background), so name the one used. The envelope is stated next to the limit.

Run: `<plugin root>/skills/hep-statistics/scripts/tail_extrapolation.py --input tail.json` (input format in its
`--help`; a user model only with `--allow-plugin`). Its tests check that the envelope interval covers a known
exponential tail at least at the declared rate, and that a wrong model is rejected by the VR test with the power its
Asimov fit predicts.

**A correction factor instead of a background.** With `"target": "sf"` the same tool extrapolates a data/simulation
correction factor beyond its control sample: binomial fits of the counts, or a chi-square with a covariance, the same
validation and envelope, and a refusal beyond the declared `max_range`. When and how to use it is in hep-measurement's
[correction chain](../../hep-measurement/references/correction-chain.md#extrapolating-a-correction-factor).

## Minimal cross-check

`<plugin root>/skills/hep-measurement/scripts/counting_reference.py` assumes nonnegative signal, exactly known background, and a flat prior in signal yield. Its credible bound is not expected to match CLs with background uncertainty. With zero observations and zero background, its 95% upper bound is `-log(0.05)≈2.995732`; this is a reference for that specific model.
