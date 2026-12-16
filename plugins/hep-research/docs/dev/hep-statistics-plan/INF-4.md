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

Step 6: the planned `boundary-count` condition was dropped. A route must name another operation of the same
contract (contract rule), and Wilks and the half mixture are the b = 0 and b = 1 cases of the Fisher chi-bar-square,
so `lrt` chooses the reference from the number of tested parameters on a bound and reports it (`reference.kind`:
`wilks`, `half-mixture`, `chi-bar-square`); no condition fires for it. The final table is the contract
(`contracts/tool_contracts/model_comparison.json`, rows in `docs/capability-matrix.md`); it equals the table above
without that row. Ledger items follow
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

Seeds: the planned 202614xxx bases were taken by INF-1 (its preregistrations on `hepstats/inf-1` use 202614000 to
202615999), so INF-4 uses 202617000 to 202617999 (bases 202617001, 202617101, 202617201, 202617301 with offsets
+c <= 1), checked 2026-12-09 against every `studies/**/*.prereg.json` on the integration branch and all 29 other
`hepstats/*` branches (field `seed_disjointness` of each preregistration).

Studies as preregistered at step 6 (2026-12-09, before any study run; files in `studies/INF-4/`, plugin models in
`models.py`, one script `boundary_mixture.py` for the first two):

| Study | Configurations | Toys | Rule | Pilot (non-study seeds) |
|---|---|---|---|---|
| `boundary_mixture` | gaussian-chi2 line (intercept >= 0 tested, exact), a 10-bin Poisson peak plus background (yield >= 0 tested; a plugin model, since the card form's poi has no bound) | 30000 per configuration | R1 approximation rule, tau 0.2 `[Proposal]`, m = 4, z = 2.498, thresholds where the half mixture is 0.1 and 0.01; Wilks chi2_1 control (error +1) must be rejected | 0.012 s per toy |
| `davies_negative` | Gaussian bump, a >= 0 tested, position over 18 grid points | 5000 | the fixed-position half mixture as the global p must be rejected (m = 2, z = 2.241) and TF >= 3 at both thresholds (else inconclusive) | 0.12 s per toy; TF about 7.6 and 14 |
| `nonnested_size` | exponential against power law, data under each (tool run end to end, 199 inner toys) | 900 runs per configuration | section 7.1: non-rejection at alpha 0.05 >= 0.95 - 0.015, m = 2 (N >= 811) | about 9 s per run |

Deviation from the plan above: the property test is the metamorphic permutation test of the fast tier (a joint
permutation of the data points leaves q, the criteria and the reference unchanged; the same seed gives the same toy
p); the affine-reparametrization and Hypothesis variants were not written (no new rule; recorded here).

## Verification

- Baseline: FORK-side static (`static-fork`) and targeted-modules (`units-fork`) campaigns, prepared together with the
  HEAD-side campaigns after step 6 (brief-common "Parallelism"); the module list rule and its result are recorded
  here at that point.
- Step 6 local checks (login node, lrun, 2026-12-09, Python 3.13, NumPy 2.4.6, SciPy 1.17.1):
  `tests/skills/hep_statistics/test_model_comparison.py` 20 tests OK (62 s); `test_cli_robustness`,
  `test_cli_input_fuzz`, `test_core_stats_guide` (with the two new routed commands `lrt` and `non-nested`),
  `tests/contracts/test_applicability_contracts`, `test_reconstruction_old_recipes`, `tests/core/test_applicability_tools`
  88 tests OK; `contracts/tool_contract.py` pass (all contracts); `tools/build_applicability_table.py --check`,
  `skill_scripts.py --check`, `capability_map.py --check`, `reference_inventory.py --check`,
  `insert_interpreter_guard.py --check`, `check_instruction_text`, `check_routing_static`, `check_layering`,
  `check_wiring`, `check_ownership`, `check_host_neutral` and `check_naming` pass (the first `check_naming` run found 18
  new names, for example `data`, `test`, `op_lrt`, `wls`, `PX`; renamed before the commit).
- Smoke runs (SYNTHETIC): a line with intercept >= 0 tested at 0 gives the half mixture (q 3.40, p 0.0325) and with
  199 toys p 0.025; a constant against a line on the same points (two-model `lrt`) gives exit 3 without toys and runs
  `non-nested` with them; a Gaussian bump with its position scanned is detected as not identified under the null
  (local p 0.044 at the best position, toy global p 0.48 with 99 toys).

**Step-8 round 1 (REJECT, `$HUB/.hepstats/reviews/INF-4-step8-r1.md`) and the fixes (2026-12-09).**
- Correction (append; the step-6 bullet above stays as written): the step-6 claim "`test_core_stats_guide` ... 88
  tests OK" was false for the committed tree. `DependencyMarkers.test_markers_match_imports` failed on the
  "(needs NumPy and SciPy)" marker of `model_comparison.py` in `references/skill-scripts.md` (the marker means module
  level imports and exit 2; the script imports them when used and exits 3). The 88-test run was made before
  the `skill-scripts.md` line was written; after the docs edits only `RoutedCommandsRun` was rerun, so the marker
  failure was never seen (B2).
- B1: `asymptotic_reference` passed `(I^-1)_BB` to `chibar_weights` whatever the bound side; with one parameter tested
  at a lower bound and one at an upper bound the correlation must change sign (the cone is `F theta_B >= 0`, F = -1 on
  upper-bounded parameters). Now the weights come from `F Vb F` and `reference.boundary_sides` names each side. Docs:
  `core-stats-commands.md` and `inference-recipes.md` say so.
- B3: weights that fail their sum checks no longer give `ok` without a p-value. New contract condition `chibar-weights`
  (route to `lrt-toys`; without toys exit 3 incomplete); table and the `lrt` row of `docs/capability-matrix.md`
  regenerated.
- B2: marker removed; `skill-scripts.md` now says "NumPy and SciPy, imported when used (without them: exit 3,
  incomplete)".
- N2: a tested row of the `boundary_mixture`/`davies_negative` verdict with no toy in the tail is a fail (verdict code
  only; the rule is unchanged and no study had run). N4: stdout JSON writes null for NaN and infinities
  (`allow_nan=False`). N5: the flat-NLL probe uses interior points (0.05 to 0.95 of the range) and an NLL that fails
  at a probe point counts as a dependence. N6: docs ask to declare `unidentified_under_null` for parameters whose
  dependence is only numerical noise. N8: `ic-sample-size` also warns when a declared n_obs differs from the number of
  points of a gaussian-chi2 builtin (contract reason updated).
- Tests (`test_model_comparison.py`, class `StepEightFixes`, 9 tests): mixed-side weights against the closed form
  (reviewer's model a >= 0, c <= 0, 16 points, corr(a_hat, c_hat) < -0.9) and end to end against `lrt-toys` (999
  toys); rejected weights forced by patching `orthant_probability` (exit 3, `route_not_run` lrt-toys, then a run with
  toys); N1 lower tail of the second model (labels {line, const}, data from the line: p_const <= 0.02 and 0.05 <
  p_line < 1); N4 strict JSON parse (every CLI call of the module now parses with NaN refused); N5 width at a bound
  edge; N7 failed toys above 2% (flaky generator, failed counted in the tail, exit 1) and the override to 0.2 (exit
  0), and the bayes-factor delegation against INF-3's exact ln B; N8 n_obs. Against the fb9bb9c6d script
  (`$HUB/.hepstats/tmp/INF-4/r1_before.txt`): 5 failures and 1 error (B1 x2, B3, N4, N5, N8), the N1 and N7 tests
  pass there (they commit existing behaviour).
- Login-node runs at the fix commit (lrun): test_model_comparison, test_core_stats_guide, test_cli_robustness, test_applicability_contracts, test_reconstruction_old_recipes, test_applicability_tools, test_cli_input_fuzz and test_tool_contract, 151 tests OK in 673 s (`$HUB/.hepstats/INF-4/r1_login_tests.txt`). Generator and contract checks: skill_scripts, capability_map, reference_inventory, build_applicability_table and insert_interpreter_guard --check ok, tool_contract pass. Static checks
  (`run_all_checks.py --part static --no-cli --jobs 2`): exit 0, every check pass or skip (--no-cli) (`$HUB/.hepstats/INF-4/after-r1.log`). The full module list runs in the new HEAD campaigns,
  frozen after r2 accepts (orchestrator).
- Study item paths (`$HUB/.hepstats/INF-4/study_closure.py`, AST call-path closure of `model_comparison.py` names,
  attribute edges and local names excluded, `execute`'s RUNNERS table followed only to `op_non_nested`; output
  `$HUB/.hepstats/INF-4/r1_study_closure.txt`): changed top-level items `_json_safe`, `asymptotic_reference`,
  `detect_unidentified`, `main`, `op_information_criteria`, `op_likelihood_ratio`; none is in the closure of the
  `boundary_mixture`/`davies_negative` item path (14 items from `load_model`, `Nested`, `toy_dataset`, `FitFailed`,
  `mixture_sf`) or of the `nonnested_size` path (29 items from `execute`, `op_non_nested`); the `non-nested`
  declaration in the applicability table is unchanged (only `lrt` and `information-criteria` changed); `models.py`,
  `davies_negative.py` and `nonnested_size.py` are unchanged and `boundary_mixture.py` changed only in `verdict`. The
  three pilots at fb9bb9c6d stay valid; their full requests may be frozen at fb9bb9c6d.
- Module list for the later HEAD campaigns: the copied `modlist2.py` keyed its whole-folder rule on
  `contracts/tool_contracts/bayes_diagnostics.json` (INF-3's file), so the folder loaders (`Registry()`,
  `recipe_semantics`, `tool_contracts` globs) were not tied to `model_comparison.json`; key fixed in
  `$HUB/.hepstats/INF-4/modlist2.py`, list to be rebuilt at the fix commit before the new FORK/HEAD units campaigns.
  Rebuilt at 47bf0b245 with the fixed key (`$HUB/.hepstats/INF-4/modlist.r1.tsv`): the same 689 modules as
  `modlist.tsv` (no module added or removed), so the units chunk layout of the FORK pilot stays valid.
- Pilots collected (orchestrator, about 17:25Z): static-fork 8321890, units-fork c0000 8321956 (426 s, wn16),
  batch-privacy-fork 8322087, boundary-mixture c0000 8322218 (95 s), davies-negative c0000 8322314 (73 s),
  nonnested-size c0000 8322372 (301 s). Content scan (`$HUB/.hepstats/INF-4/scan.py`, output
  `scan_pilots_fork.txt`): every final attempt done, none on the excluded or drained nodes, no NUL, font, truncation,
  empty or invalid JSON. 2-h ceph rule: no suspect chunk; windows close between 19:02Z and 19:18Z, to be rechecked at
  collection of the full runs. nonnested-size CPU on the batch node: sacct TotalCPU 290.98 s for 301 s elapsed (ratio
  0.97, single-threaded; the 1.21 was the login pilot). units-fork sizing: worst estimated chunk c0002 about 808 s
  against the 1 h limit (4.5x), c0000 took 426 s on the node.
- Full requests frozen after the pilots (8-node exclusion, check-config, refreeze): INF-4-units-fork-19 (640ed96b3, c0001-c0024, 1 h, 51 core-h), INF-4-boundary-mixture-20 (fb9bb9c6d, c0001-c0005), INF-4-davies-negative-21 (fb9bb9c6d, c0001-c0004), INF-4-nonnested-size-22 (fb9bb9c6d, c0001-c0029, same config hash as the pilot request -14); the study verdicts are computed at collection with the verdict code of the fix commit (N2). Head requests are not
  frozen until r2 accepts (the stale -4/-8/-18 are not reused).

## Independent review

## Step 0 default tools

## Test timings and optional modules

## Deferred metamorphic tests

None planned (T1 is integrated; the package adds its own).

## Batch runs

**Step 6: campaigns frozen at the code commit fb9bb9c6d and FORK 640ed96b3 (2026-12-09).**
- Module list (brief-common "Module lists"; approver item 7): INF-3's builder `modlist2.py` run unchanged
  (`$HUB/.hepstats/INF-4/modlist2.py`; rule in its docstring: class 1 names a changed file, class 2 import closure
  reaches a changed .py or a reader of a changed data file or whole-folder loader, class 3 whole-tree scanners, globs,
  skill-folder iteration, `--help` runners and the fixed list) on `git diff --name-only 640ed96b3 fb9bb9c6d`, no extra
  files, fixed list = INF-3's step-10 `fixed.list` (brief-common class 3, step-10 readers, UNC-4 `valreaders.list`),
  no earlier INF-4 list. Result `$HUB/.hepstats/INF-4/modlist.tsv`: 689 modules (35 class 1, 597 class 2, 6 fixed,
  33 glob, 9 skill-folder iteration, 9 `--help` runners). The regenerated `core/stats/applicability_table.json` puts
  every module whose closure reaches `core/stats/applicability.py` in class 2 (brief-common 2026-12-08 (a)). 185
  candidates left out, each with its reason in `modlist2.excluded.tsv` (119 with no import or name edge to a changed
  file, the rest test modules of registered profiles covered by the static campaigns' profile-tests checks, ruling
  2026-12-07). Readers found: `modlist2.readers.tsv` (55).
- `tests.adapters.test_batch_privacy` (about 506 s) runs alone in single-chunk campaigns at FORK and HEAD; the other
  688 modules run in `units-fork`/`units-head`, 25 chunks of 28 (throttle 25), ordered with INF-3's `order.py` (slowest
  first to the lightest chunk; INF-3's `timing.summ` plus 120 s for the new `test_model_comparison`): estimated largest
  chunk 1215 s, total 29,847 s. Same list and order at FORK and HEAD (`$HUB/.hepstats/INF-4/units.list`);
  `test_model_comparison` does not exist at FORK (expected failure there).
- Studies: the three preregistrations of step 6 at fb9bb9c6d, chunks of 5000 (`boundary-mixture`, 6 chunks), 1000
  (`davies-negative`, 5 chunks) and 30 replicates (`nonnested-size`, 30 chunks, about 540 s each), pilots first.
- Static checks: `static-fork` and `static-head` (check mode, `--layout static --shards 1 --jobs 2`, full).
- Every config was frozen with block 5, then `slurm.exclude_nodes` set to the 8-node list by hand
  (`$HUB/.hepstats/tmp/INF-4/add_exclude.sh`: edit, `check-config`, block 5's freeze command, block 5's request
  code; user decision 2026-12-09 ~11:00Z); bundles unchanged by the edit; the first request of each campaign is
  withdrawn.

| request | kind | campaign | commit | resources | max core-hours | config hash | bundle | state |
|---|---|---|---|---|---|---|---|---|
| INF-4-static-fork-1 | full | static-fork (check) | 640ed96b3 | 8 CPU, 16000 MB, 02:00:00 | 48 | 1ce67ed61cea | 07b2c72b7e2a | withdrawn (frozen by block 5 without the 8-node exclusion; replaced by the next request) |
| INF-4-static-fork-2 | full | static-fork (check) | 640ed96b3 | 8 CPU, 16000 MB, 02:00:00 | 48 | ea8f7810182c | 07b2c72b7e2a | requested |
| INF-4-static-head-3 | full | static-head (check) | fb9bb9c6d | 8 CPU, 16000 MB, 02:00:00 | 48 | e59964e1bb46 | 332aff47fc53 | withdrawn (frozen by block 5 without the 8-node exclusion; replaced by the next request) |
| INF-4-static-head-4 | full | static-head (check) | fb9bb9c6d | 8 CPU, 16000 MB, 02:00:00 | 48 | 172160f2a3d1 | 332aff47fc53 | requested |
| INF-4-units-fork-5 | pilot | units-fork (modules) | 640ed96b3 | 1 CPU, 2000 MB, 01:00:00 | 51 | b67f9bbc0bb7 | 8dcaba7df774 | withdrawn (frozen by block 5 without the 8-node exclusion; replaced by the next request) |
| INF-4-units-fork-6 | pilot | units-fork (modules) | 640ed96b3 | 1 CPU, 2000 MB, 01:00:00 | 51 | 2f3f345f6e1b | 8dcaba7df774 | requested |
| INF-4-units-head-7 | pilot | units-head (modules) | fb9bb9c6d | 1 CPU, 2000 MB, 01:00:00 | 51 | d2caec98e389 | 43cc4e56f5cb | withdrawn (frozen by block 5 without the 8-node exclusion; replaced by the next request) |
| INF-4-units-head-8 | pilot | units-head (modules) | fb9bb9c6d | 1 CPU, 2000 MB, 01:00:00 | 51 | ed62efac6325 | 43cc4e56f5cb | requested |
| INF-4-boundary-mixture-9 | pilot | boundary-mixture (study) | fb9bb9c6d | 1 CPU, 2000 MB, 01:00:00 | 13 | 8560930d0704 | 6640b873f272 | withdrawn (frozen by block 5 without the 8-node exclusion; replaced by the next request) |
| INF-4-boundary-mixture-10 | pilot | boundary-mixture (study) | fb9bb9c6d | 1 CPU, 2000 MB, 01:00:00 | 13 | 6e5fde5ae1d1 | 6640b873f272 | requested |
| INF-4-davies-negative-11 | pilot | davies-negative (study) | fb9bb9c6d | 1 CPU, 2000 MB, 01:00:00 | 11 | 2c01b5cd19ef | 07f635ad5268 | withdrawn (frozen by block 5 without the 8-node exclusion; replaced by the next request) |
| INF-4-davies-negative-12 | pilot | davies-negative (study) | fb9bb9c6d | 1 CPU, 2000 MB, 01:00:00 | 11 | 2448f34c3dbf | 07f635ad5268 | requested |
| INF-4-nonnested-size-13 | pilot | nonnested-size (study) | fb9bb9c6d | 1 CPU, 2000 MB, 01:00:00 | 61 | 797f3e380ef2 | e2fdf65c34d5 | withdrawn (frozen by block 5 without the 8-node exclusion; replaced by the next request) |
| INF-4-nonnested-size-14 | pilot | nonnested-size (study) | fb9bb9c6d | 1 CPU, 2000 MB, 01:00:00 | 61 | c1d8f346df9c | e2fdf65c34d5 | requested |
| INF-4-batch-privacy-fork-15 | pilot | batch-privacy-fork (modules) | 640ed96b3 | 1 CPU, 2000 MB, 01:00:00 | 3 | f7d920f8d923 | c7bf9b95002e | withdrawn (frozen by block 5 without the 8-node exclusion; replaced by the next request) |
| INF-4-batch-privacy-fork-16 | pilot | batch-privacy-fork (modules) | 640ed96b3 | 1 CPU, 2000 MB, 01:00:00 | 3 | 1dde1cfcddc5 | c7bf9b95002e | requested |
| INF-4-batch-privacy-head-17 | pilot | batch-privacy-head (modules) | fb9bb9c6d | 1 CPU, 2000 MB, 01:00:00 | 3 | 403c18da0529 | b8e89027ac8b | withdrawn (frozen by block 5 without the 8-node exclusion; replaced by the next request) |
| INF-4-batch-privacy-head-18 | pilot | batch-privacy-head (modules) | fb9bb9c6d | 1 CPU, 2000 MB, 01:00:00 | 3 | c6bdd872cd5a | b8e89027ac8b | requested |

## Open issues

Follow-ups from step-8 r1 (not blocking, recorded 2026-12-09):
- N1: `nonnested_size` tests only the size; a preregistered power floor (non-vacuity) would be a new decision rule
  (A4 #5) and is not added. The fast test of the lower tail and of p < 1 is committed.
- N3: the studies hard-code the half-mixture weights instead of checking that `asymptotic_reference` chooses them for
  their configurations (a fast-tier check for the `poisson-peak` plugin configuration is a follow-up).
- N9: the chi-bar-square weights take about 70 s at b = 8 (minutes at b = 10) and are computed again in `lrt-toys`
  for the reference shown beside the toy p; caching or a lower `MAX_BOUNDARY` is a follow-up.

## Study results and FORK baseline (2026-12-09, appended)

Full campaigns collected 18:09Z (orchestrator): units-fork-19 (8323336), boundary-mixture-20 (8323411),
davies-negative-21 (8323474), nonnested-size-22 (8323519), 62/62 chunks.
- Scan (`$HUB/.hepstats/INF-4/scan.py`, output `scan_full_fork.txt`; `sinfo -R` saved as `sinfo-R-*.txt`, `sacctmgr
  show event` as `events-20261209b.txt`): every final attempt done; final hosts wn05, wn16, wn17, wn19, wn20, none
  excluded or drained (drained with ceph_write_problem now: wn15, wn22). One scanner TRUNC flag: the units-fork log
  of `skills.hep-computing.assets.event-display.test_page` ends "NO TESTS RAN" (108 bytes; the module defines no
  unittest test), not a truncation. 2-h rule (`rule2h.py`): no suspect chunk at 18:10Z; windows open until
  19:02Z-19:18Z (pilots) and 19:57Z-20:08Z (full runs): to recheck after 20:08Z.
- Merge (`$HUB/.hepstats/INF-4/merge_study.py`: last done attempt per chunk, item ranges tile [0, items), same keys in
  every chunk): `$HUB/.hepstats/INF-4/verdicts/<study>.merged.json`. Verdicts with the 47bf0b245 verdict code
  (`verdicts/<study>.verdict.json`) and the independent recomputation (`verdicts/recompute.py`, `recompute.txt`)
  agree: boundary_mixture **pass**, davies_negative **pass**, nonnested_size **pass** (numbers in VALIDATION.md,
  HEPSTATS-INF-4-MODEL-COMPARISON). No prereg point was undecided: the negative controls clear both the verdict-rule
  bound tau + z sigma_rel and the R2 control margin tau + (z + 3.1) sigma_rel; failed fractions are at most 0.08%.
- units-fork baseline (`$HUB/.hepstats/INF-4/units_fork_baseline.txt`): 688 modules, 683 OK, 5 failed or empty:
  `test_model_comparison` (absent at FORK), `test_run_all_checks` (95 modules without a timing > 79),
  `test_published_comparison` (files-read list), `test_t04_evaluation_tasks` (deadline message), and the no-test
  `event-display.test_page`. Max chunk elapsed 753 s (c0002), total 10072 s.
- Head requests are not frozen until the orchestrator reports that r2 accepted.

## Step-8 round 2 (ACCEPT conditional) and its non-blocking items (2026-12-09, appended)

Review `$HUB/.hepstats/reviews/INF-4-step8-r2.md`: ACCEPT conditional, no blocking item; fixed before the HEAD
campaigns because nothing has run at HEAD yet (orchestrator).
- R2-N1: the r1 change to `detect_unidentified` counted a probe point where the NLL raises as a dependence, so a
  parameter not identified under the null whose model refuses its bound value was reported identified (reviewer's
  case: width w >= 0 without an upper bound, start 1, the probe w = 0 raises) and the run ended `failed` instead of
  asking for a scan. Now a probe where the NLL raises or is NaN is skipped, an infinite NLL still counts as a
  dependence, and at least two evaluable probes are needed. Test `StepEightFixes.test_failed_probe_is_skipped`
  (rejected with the "not identified under the null" message; with a scan, routed to `lrt-toys`, exit 3): fails at
  47bf0b245, passes at f95095cd8 (`$HUB/.hepstats/INF-4/r2_tests_before_fix.txt`). CHANGELOG: a correction entry
  appended after the r1 entry (the r1 sentence stays as written).
- R2-N2: `inference-recipes.md` said "(needs NumPy and SciPy)"; now "NumPy and SciPy, imported when used".
- Step-7 checks at f95095cd8 (lrun): the 8 modules of r1, 152 tests OK in 690 s (`r2_login_tests.txt`); static
  `run_all_checks --part static --no-cli`: exit 0, no failed check (`after-r2.log`); generator checks ok and
  `tool_contract` pass (`r2_gens.txt`).
- Study closure fb9bb9c6d -> f95095cd8 (`r2_study_closure.txt`): `detect_unidentified` is among the changed items but
  in neither study closure (14 and 29 items, none changed); the study verdicts and pilots stay valid.
- 2-h rule rechecked at 18:37Z (`rule2h_r2.txt`): still no suspect chunk; last window closes 20:08Z.

## Step-8 round 3 (ACCEPT) and follow-ups (2026-12-09, appended)

Review `$HUB/.hepstats/reviews/INF-4-step8-r3.md`: ACCEPT; f95095cd8 is the final code commit (orchestrator). Two
non-blocking observations are recorded as follow-ups, with no code change (neither can give a wrong `ok`):
- R3-N1: a one-point scan of an undeclared Davies parameter (`scan: {w: [1.0]}`) leaves one evaluable probe, so the
  parameter is not flagged and the run is rejected with "scan: ['w'] are identified under the null" (exit 2); the
  message should say that one point cannot decide, or the scan grid itself should count. Declaring
  `unidentified_under_null` works today.
- R3-N2: the `detect_unidentified` docstring and the r2 CHANGELOG correction say "an infinite NLL is a dependence";
  `Model.nll` raises on -inf, so -inf is skipped like a raise and only +inf counts. Wording follow-up: "+inf is a
  dependence; a raise, NaN or -inf is skipped" (conservative either way).
- Step-10 HEAD campaigns at the final code commit f95095cd8 (fresh clean run worktrees `run-INF-4-<K>`, new campaign
  names because the `*-head` worktrees are at fb9bb9c6d; block 5, then the 8-node exclusion, check-config and
  refreeze): INF-4-static-head2-24 (check, 8 CPU, 16000 MB, 2 h, 48 core-h, the same command as static-fork),
  INF-4-units-head2-28 (pilot c0000; 1 CPU, 2000 MB, 1 h, throttle 25, 51 core-h; the same 688-module list and the
  same 25-chunk layout, starts, stops and seeds as units-fork), INF-4-batch-privacy-head2-26 (single chunk, 1 CPU,
  1 h). The block-5 requests -23, -25 and -27 (no exclusion) are withdrawn. Module list rebuilt at f95095cd8 with the
  fixed `modlist2.py` (`$HUB/.hepstats/INF-4/modlist.final.tsv`): the same 689 modules as at fb9bb9c6d; 689 = the 688
  of the units campaigns plus `tests.adapters.test_batch_privacy`, which runs in its own batch-privacy campaign on
  both sides, so the FORK baseline covers every module HEAD runs and no fork top-up is needed.
- HEAD jobs collected 19:17Z (orchestrator): static-head2 8323985 (7:45), batch-privacy-head2 8323986 (4:06),
  units-head2 pilot c0000 8323987 (5:25). Scan (`scan_head2.txt`): all done on wn05, no content finding, no suspect
  chunk under the 2-h rule at 19:18Z (windows open until 21:16Z). Comparison (`compare_head2.txt`): static-head2 and
  static-fork have the same 32 checks with the same status, counts and reason check by check (30 pass, 2 skip:
  claude-plugin-validate, codex-plugin-load, `--no-cli`); batch-privacy-head2 and batch-privacy-fork both 1/1 module
  OK, 4 tests OK. units-head2 c0000: 28/28 OK (fork c0000 28/28). Full request INF-4-units-head2-29 (c0001-c0024,
  same config hash as the pilot request -28, throttle 25, 1 h against the fork's worst chunk c0002 at 753 s, 51
  core-h, 8-node exclusion).

## Step-10 final campaigns and comparison with FORK (2026-12-09, appended)

units-head2 full (INF-4-units-head2-29, job 8323990, 24/24, wn05 and wn14) collected (orchestrator).
- Scan (`$HUB/.hepstats/INF-4/scan_final.txt`, all INF-4 campaigns): every final attempt done, none on an excluded or
  drained node (drained with ceph_write_problem: wn15, wn22); the only flag is the TRUNC false positive of
  `event-display.test_page` ("NO TESTS RAN"), on both sides. 2-h rule (checked at 19:33Z for every INF-4 chunk with sinfo -R, sacct and sacctmgr events: no suspect chunk; the FORK and study windows close by 20:08Z, the HEAD windows by 21:31Z (static-head2 21:16Z, batch-privacy-head2 21:12Z, units-head2 21:14Z to 21:31Z); a final recheck after 21:31Z is pending, `rule2h_final.txt`).
- units-head2 against units-fork, module by module (`compare_units_final.txt`): the same 688 modules in the same
  chunks. FORK 683 OK, 4 failed, 1 without tests; HEAD 684 OK, 3 failed, 1 without tests; 12114 against 12143 tests.
  - `test_model_comparison`: absent at FORK (import error), 30 tests OK at HEAD (38.2 s, chunk c0019).
  - `test_run_all_checks` (timing coverage) and `test_published_comparison` (files read): the same failing test at
    both commits (FORK failures, unrelated to INF-4).
  - `test_t04_evaluation_tasks` (deadline message): failed at FORK only, OK at HEAD; a timing-sensitive test whose
    files are not touched by INF-4.
  - `test_multiple_testing.Properties.test_adjusted_bounds_and_nesting`: failed at HEAD only, Hypothesis example
    p = [0.25], level 0.25, bonferroni against sidak at the rejection edge (the known Sidak flake, INF-1 step-8
    r2). The test and `multiple_testing.py` are identical at 640ed96b3 and f95095cd8 and do not use
    `model_comparison.py`; rerun three times at f95095cd8 on the login node (lrun): OK each time. Not a new failure.
  - No other module differs in status, failing tests or test count.
- static-head2 equals static-fork check by check; batch-privacy OK on both sides (above).
- Chunk time: units-fork max 753 s (c0002), total 10072 s; units-head2 max 507 s (c0002), total 7709 s.
- Status: done, ready for integration at the final code commit f95095cd8 (records after it only).

## Final 2-hour ceph recheck (2026-12-09, appended by FIX-INF1-LEDGER for the orchestrator)

The final recheck after 21:31Z, recorded as pending above, was run by the orchestrator at 21:33:00Z 2026-12-09
(`sinfo -R` and `sacctmgr show event` with reason ceph_write_problem since 08:00Z). It showed only hpa-wn15 (drained
15:45:40Z, event 19:34:47Z) and hpa-wn22 (2026-12-05). Neither ran an INF-4 chunk (INF-4's chunk nodes were hpa-wn05,
hpa-wn14, hpa-wn16 and hpa-wn17), so no INF-4 chunk is suspect under the 2-h rule. INF-4 was merged afterwards (merge
f4c6e9592, INTEGRATION 15e04cce0).
