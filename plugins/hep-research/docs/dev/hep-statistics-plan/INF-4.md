# INF-4 Model comparison

- Spec: Part B §6.2 INF-4 (phase 2, order 2.5; depends on R1b, R2, INF-3, and R6b under A5.1; P1; layer L3; goals G,
  C); §4 R2 (the R1 approximation rule and its negative controls: "Boundary case without a scan (INF-4 with a single
  boundary parameter ...)" and "Davies case ... (the INF-4 Davies negative test ...)"); §7.1; Appendix B (extend the
  "Model comparison" section of `inference-recipes.md`), Appendix C (`model_comparison.py`, L3), Appendix D (row
  "Model comparison ...: Partial"); A9.6 (studies)
- Branch / FORK: hepstats/inf-4 / 640ed96b3b532cede5a04af213652226e6436c50 (integration with R1a, R1b, R2, R6b, R8,
  INF-2, INF-3, TST-1, TST-2, TST-3, UNC-1, UNC-4, SEL-1, R7b, T1; INF-1 not integrated and not used)
- Status: in progress (steps 1-5 written 2026-12-09; step 6 next)

## Current state check

- Search commands (worktree `plugins/hep-research`):
  - `grep -rn -i -E 'chibar|chi-bar|davies|vuong|\bcox\b|akaike|\bAIC\b|\bBIC\b|cross.valid|model.compar|break-toys|family-toys|calibrate_families' --include=*.py .`
  - `grep -rn -i -E 'chibar|davies|wilks|half.chi|mixture_weights|def .*boundary' --include=*.py core skills/hep-statistics/scripts contracts`
  - `grep -n '^## ' skills/hep-statistics/references/inference-recipes.md`; `sed -n 187,203p` (Model comparison)
  - `grep -n -i 'model comparison' skills/hep-statistics/SKILL.md`; capability map and matrix rows (`docs/capability-map.json`)
- Existing implementations found (at FORK):
  - `skills/hep-statistics/references/inference-recipes.md:187-201` "Model comparison": nested LRT with the
    half-chi-square boundary mixture, a parameter only under the alternative breaks Wilks (look-elsewhere), non-nested
    models by toys under each hypothesis reporting both tails, AIC/BIC as heuristics, Bayes factors with Bartlett and
    Lindley (Cousins 2017). As the spec says. The Jeffreys-Lindley paradox is there.
  - `skills/hep-statistics/scripts/propagation_fit.py`: `families` (line 145 docstring, `calibrate_families` line
    3542): Delta chi2 of each family against the best one, calibrated with toys from that family's best fit, no Wilks;
    `break-toys` (lines 222-235, `break_toys_core` 2746, `break_toys` 2822): Davies maximum over fixed break templates
    with amplitudes >= 0, linear-Gaussian toys, p = (1 + #{T_i >= T_obs}) / (n + 1), a `wilks_local_reference`
    (1/2 chi2_1 at the best template) shown as "NOT the test".
  - `core/simcal/fit.py:887 chibar_pvalue` and `g2` (line 910; CLI `simcal_fit.py g2`): chi-bar-square p with weights
    estimated as the fractions of locally linear toys with j active constraints (no closed-form Fisher weights).
  - `skills/hep-statistics/scripts/covariance_fit.py:955 break_scan`: profile chi2 over ln x_b, break interval and the
    no-break test calibrated by toys (x_b undefined under no break: Davies), Wilks values shown for comparison only.
  - `skills/hep-statistics/scripts/modulation_series_fit.py:2092 calibrate_families` (`families`, `family-toys`):
    toy-calibrated Delta chi2 under each family, both tails, the failed-toy rule, the bracket [k/n, (k + f)/n], and
    the Chernoff mixture beside a nested pair "as a reference only" (approximately nested, t_half not identifiable).
  - `core/stats/likelihood_limits.py` (`profile-significance`, q0 with half-chi2 and naive Wilks beside a toy p),
    `core/stats/statistical_toys.py:151 boundary` (half-chi2 vs Wilks vs toys at small counts): single-bin special
    cases of the boundary mixture.
  - `core/stats/applicability.py:373 Context.davies` and the shared condition `davies` (R6b), routed by
    `contracts/tool_contract.py` to an operation of the same contract (`tool.route_not_executable` otherwise).
  - `skills/hep-statistics/scripts/bayes_diagnostics.py bayes-factor` (INF-3, `cmd_bayes_factor` line 637): ln B with
    its error, the refuse rules (improper non-shared prior, same data and constant convention, shared priors) and the
    prior-range scan.
  - `core/stats/fit_diagnostics.py`: `newton_fit`, `boundary_minimum` (KKT first and second order), `multistart`.
  - `core/stats/model_spec.py` (R1b) and `core/stats/toy_ensemble.py` `run_model` (R2): the model interface and toys.
  - SKILL.md line 43, Step 0 row "Model comparison": "nested: likelihood ratio, Wilks only if its conditions hold
    (recipes) | non-nested: toys per model; break: `sc/covariance_fit.py break-scan`". No tool named for the general
    case. Routing cases `r4-modcmp-1..3` exist (`tests/routing/make_cases.py`; `test_step0_decision_tree`).
  - No AIC/BIC, Vuong, Cox or cross-validation code anywhere (only simcal's "cross-validation" validation mode, an
    unrelated bookkeeping term). No general nested-LRT tool, no Fisher-geometry chi-bar-square weights.
- Differences from the spec's "Current state": none that change the scope. Additional existing pieces the spec does
  not name: `modulation_series_fit.py calibrate_families` names the Chernoff mixture only as a reference (consistent
  with the spec), `core/simcal/fit.py g2` estimates the chi-bar weights by toys rather than from the Fisher geometry,
  and Bayes factors already exist as a tool (INF-3), so INF-4 reuses them instead of a second implementation.
- Environment: S3 Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1 (`env.lock`); no new package is needed (A4 #10 not
  triggered): scipy.optimize (L-BFGS-B), scipy.stats (chi2, multivariate_normal for orthant probabilities above
  three dimensions).

## Scope

(a)/(b) implement as specified, narrowed where the repository already has the piece:
- new skill script `skills/hep-statistics/scripts/model_comparison.py` (Appendix C, L3) on model-spec models (R1b) and
  toy ensembles (R2): nested LRT with the Wilks, half-mixture and Fisher-geometry chi-bar-square references and their
  applicability conditions; toy calibration (nested, Davies scan, non-nested under each hypothesis); AIC, AICc, BIC;
  K-fold cross-validation; Bayes factors through the INF-3 implementation (`bayes_diagnostics.py bayes-factor`, called
  in-process; no second evidence code). Non-nested comparison is by toy calibration (the spec allows "Cox, Vuong or
  toy calibration"); Cox and Vuong are not implemented (they need per-observation log-likelihoods that model-spec/1
  does not expose); recorded as a limit in the docs.
- the domain tools keep their code and outputs (`propagation_fit.py families`/`break-toys`, `covariance_fit.py
  break-scan`, `modulation_series_fit.py families`, `simcal_fit.py g2`): switching them would change seeded outputs
  (A4 #8) for no gain; the general tool is extracted from their common pattern (toy p rule (1 + k) / (n + 1), both
  tails, failed toys bracketed, Davies maximum over a declared grid, Wilks shown only as a labelled reference).
- docs: extend "Model comparison" of `inference-recipes.md` (append), `core-stats-commands.md` (new section),
  `skill-scripts.md` line, SKILL.md Step 0 row "Model comparison" (name the tool; append inside the row),
  README counts and script line, capability map/matrix, CHANGELOG, VALIDATION.
- acceptance by pre-registered studies (A9.6): boundary mixture vs toys (R1 approximation rule with the Wilks negative
  control), the Davies negative test (chi-bar-square used for the global p must be rejected), and the size of the
  toy-calibrated non-nested test (§7.1 coverage part).

## Design

Files and interfaces:
- `skills/hep-statistics/scripts/model_comparison.py` (new; needs NumPy and SciPy, imported lazily so `--help` works
  without them; JSON on stdout; exit 0 ok, 1 failed or refused, 2 rejected, 3 incomplete). Subcommands, each with
  `--input FILE` and `--applicability FILE` (`--allow-plugin` for plugin NLLs):
  - `lrt`: nested likelihood ratio. Input `{"model", "data"?, "null": {"fixed": {param: value}}, "start"?,
    "unidentified_under_null"?: [param], "scan"?: {param: [values]}, "toys"?: {"n", "seed", "ensemble"}}`.
    q = 2 (NLL_0 - NLL_1) at the two fits (H1 also started from the H0 fit, so q >= -tolerance; a larger negative q
    is a fit failure). Reference: Wilks chi2_k when no tested parameter is on a bound; the half mixture
    1/2 chi2_{k-1} + 1/2 chi2_k when exactly one tested parameter is on a bound under H0 (Chernoff; Self-Liang) and the
    others are interior and identified; with b >= 2 boundary parameters the chi-bar-square sum_j w_j chi2_{k-b+j},
    weights from the Fisher geometry: V = (I^-1)_BB at the H0 point (observed information over every free parameter,
    one-sided differences on the bounded coordinates), w_j = sum over |S| = j of P(N(0, (V_S'S')^-1) >= 0)
    P(N(0, V_SS.S') >= 0) (Kudo 1963; Shapiro 1985; Silvapulle and Sen 2005 prop. 3.6.1), orthant probabilities in
    closed form up to 3 dimensions and by scipy's Genz integration above (b <= 10). Davies: a free parameter whose NLL
    does not change at the null point (probed over its scan grid or bounds) or that the input declares is not
    identified under H0; then no chi-bar-square holds for the global p: route to `lrt-toys` (a declared scan grid is
    required; the local p at the best grid point keeps the fixed-position reference, labelled local).
  - `lrt-toys`: the same statistic calibrated by toys generated under H0 at the H0 fit (model generator, declared
    ensemble kind, `toy_ensemble.run_model` seeds): p = (1 + k + f) / (n + 1) with the f failed toys counted in the
    tail (conservative), p over the usable toys and the bracket beside it; with a Davies scan each toy maximizes over
    the same grid. The asymptotic p is reported beside it as a labelled reference.
  - `non-nested`: two models on the same data, T = 2 (NLL_A - NLL_B) at the two fits; toys under each hypothesis
    (generated at its fit, refitted by both): p_A = P(T >= T_obs | A), p_B = P(T <= T_obs | B), both reported, same
    toy rule; never a chi-square reference.
  - `information-criteria`: AIC = 2k + 2 NLL, AICc (with a declared n_obs > k + 1), BIC = k ln n + 2 NLL (declared
    n_obs), Delta values and Akaike weights; labelled heuristics (no p-value, no model probability).
  - `cross-validation`: K-fold (deterministic folds from a seed) predictive NLL of held-out data units at the
    training fit; units must be independent (gaussian-chi2 builtin: diagonal covariance, split x and y, cov rows and
    columns; plugin NLLs: declared split blocks and a declared independence); per-fold differences and their standard
    error; labelled a score, not a test.
  - `bayes-factor`: `bayes_diagnostics.py bayes-factor` run in-process on the same input (its contract, conditions and
    ledger; documented as the route for Bayes factors).
- Same-data rule for `non-nested`, `information-criteria` and `cross-validation` (as INF-3's
  `bayes-factor-same-data`): the models' data hashes (blocks, or a declared 64-hex `nll.data_sha256`) are equal, and so
  are `nll.constants`, `dropped_terms` and (unless constants is `full`) the family; else `refuse`.
- Contract `contracts/tool_contracts/model_comparison.json` (1.2.0, applicability per operation; `bayes-factor` is
  governed by the `bayes_diagnostics.json` contract and is not repeated); regenerated
  `core/stats/applicability_table.json` (`tools/build_applicability_table.py`); `LATER_CONTRACTS` in
  `tests/contracts/test_reconstruction_old_recipes.py` (INF-2/INF-3 pattern; INF-3 step-8 r4 B5).

Applicability conditions (method names: `nested-likelihood-ratio`, `nested-likelihood-ratio-toys`,
`non-nested-toys`, `information-criteria`, `cross-validation`):

| Operation | Condition | Check | on_fail |
|---|---|---|---|
| lrt, lrt-toys | `fits-converged` | H0 and H1 fits converged (interior verdict of `newton_fit`, KKT `boundary_minimum` on bounds) | fail |
| lrt, lrt-toys | `nesting-holds` | NLL_1 <= NLL_0 + `DNLL_TOL` after the refit from the H0 point | fail |
| lrt | `nested-null` | the null is the alternative with parameters fixed (a two-model input is not) | route to `non-nested` |
| lrt | `boundary-count` | tested parameters on a bound <= 1 | route to the Fisher chi-bar-square (same operation, recorded as the reference switch) |
| lrt | `nuisance-interior` | no untested free parameter on a bound at the H0 fit (Self-Liang with a nuisance on the boundary: neither Wilks nor these weights) | route to `lrt-toys` |
| lrt | `fisher-positive-definite` | the information over the free parameters at the H0 point is positive definite | route to `lrt-toys` |
| lrt | `chibar-dimension` | boundary parameters <= 10 (exact weights) | route to `lrt-toys` |
| lrt | `toys-for-route` | a route to `lrt-toys` or `non-nested` has its toys (`toys.n`, `seed`, `ensemble`) | calibrate (incomplete without) |
| lrt | shared `davies` | parameter not identified under H0 | route to `lrt-toys` |
| lrt-toys, non-nested | shared `ensemble-consistency` | toys generated as declared | fail |
| lrt-toys, non-nested | `toy-failures-max` | failed toys <= 2% `[Proposal]` (as `propagation_fit.py`'s toy rule) | fail |
| non-nested, IC, CV | `same-data` | the rule above | refuse |
| IC | `ic-interior` | no fitted parameter on a bound (the penalty assumes interior estimates) | warn |
| IC | `ic-sample-size` | n_obs declared (else BIC and AICc are not computed) | warn |
| CV | `independent-units` | diagonal covariance (builtin) or declared independence (plugin) | refuse |
| CV | `folds-min` | 2 <= K <= number of units | reject |

The exact rows are fixed in the contract at step 6; the record lists the final table there. Ledger items follow
§3.6; model-spec `ledger_items()` (data hash, constants, generator) are added for every model used.

Test plan (§7.1; `tests/skills/hep_statistics/test_model_comparison.py`, fast tier):
- Oracle: chi-bar-square weights against closed forms (b = 1: 1/2, 1/2; b = 2: w0 = 1/4 - asin(rho)/2pi, w2 = 1/4 +
  asin(rho)/2pi; b = 3 orthant formula; Genz path for b = 4 against Monte Carlo of the projection, and the identities
  sum w = 1, sum of even = sum of odd = 1/2); half-mixture p in closed form; AIC/BIC by hand on a gaussian-chi2 model;
  LRT q for a linear Gaussian model against the analytic least-squares value; CV for a constant model against the
  closed-form leave-one-out residuals.
- Coverage: studies (below); fast-tier smoke versions at small N (schema, determinism, two partial runs merging to
  the one-run result).
- Negative benchmarks: non-nested pair given to `lrt` routes to `non-nested` and never reports a Wilks p (spec: "written
  as a test"); Davies parameter (bump position) detected and routed, no chi-bar global p; nuisance on a bound routes;
  different data or constant convention refused; correlated units refused for CV; missing toys for a route gives
  incomplete (exit 3); malformed input exit 2 with JSON; failed-toy fraction above 2% gives failed.
- Label and ledger propagation: the ledger of every operation (conditions, model-spec items, ensemble-consistency) in
  stdout and through `result_artifact.py` (extension.assumption_ledger).
- P1 property/metamorphic test (T1 is integrated, so the package adds it): the LRT q is invariant under an affine
  reparametrization of a nuisance; AIC differences are invariant under adding a theta-free constant to both NLLs;
  chi-bar weights are invariant under a positive diagonal rescaling of V (Hypothesis where available).

Studies (A9.6; `docs/dev/hep-statistics-plan/studies/INF-4/`; preregistrations committed before the first request;
toy counts from the rules, tiers from a login-node micro-benchmark at step 6):
1. `boundary_mixture`: acceptance 1. Models with one tested parameter on its bound under H0 and an interior identified
   nuisance: a gaussian-chi2 line (intercept >= 0 tested, slope free; linear Gaussian, the mixture is exact) and a
   binned-poisson card (signal strength >= 0, background normalization with a Gaussian constraint, large counts).
   Tail probabilities P(q >= u) at pre-registered u, toy versus the half mixture by the R1 approximation rule
   |Delta| <= tau_approx + z_{1-alpha/(2m)} sigma_comb (relative to the toy value), toy count from
   (z_{1-alpha/(2m)} + z_{1-beta}) sigma_comb <= tau_approx, with the spec's negative control (Wilks chi2_1, error +1
   at any threshold) evaluated at the same toys and required to be rejected.
2. `davies_negative`: acceptance 2. A bump of fixed width with amplitude >= 0 at an unknown position on a flat
   background (position not identified under H0); toys under H0 maximize q over the declared grid; the fixed-position
   half mixture used for the global p is the control (error 1/TF - 1) and must be rejected by the R1 rule at a
   threshold with TF >= 3; the tool's `lrt` must route to `lrt-toys`.
3. `nonnested_size`: §7.1 coverage of `non-nested`: two non-nested linear models; under each hypothesis outer
   datasets, each calibrated by inner toys; the rejection rate at alpha = 0.05 meets the §7.1 rule (size <= alpha +
   delta, delta = 0.015, N from N >= z^2_{1-alpha/m} C(1 - C) / delta^2).

Seeds: new 9-digit bases 202614xxx, checked against every `studies/**/*.prereg.json` on the integration branch and
all package branches through their `toy_seed` streams and in-study offsets before the first request.

## Verification

- Baseline: FORK-side static (`static-fork`) and targeted-modules (`units-fork`) campaigns, prepared together with the
  HEAD-side campaigns after step 6 (brief-common "Parallelism"); the module list rule and its result are recorded
  here at that point.

## Independent review

## Step 0 default tools

## Test timings and optional modules

## Deferred metamorphic tests

None planned (T1 is integrated; the package adds its own).

## Batch runs

## Open issues
