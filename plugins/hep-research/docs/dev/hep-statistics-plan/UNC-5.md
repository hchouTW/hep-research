# UNC-5 Fisher forecasts and experiment design

- Spec: Part B §6.5 UNC-5 (A5.2 row 3.1, depends on R1b, P2); rules: §4 R2 (R1 approximation rule), §3.5-§3.8
  (applicability, ledger), §7.1-§7.4, §8, A9.6 (tiers, pre-registration)
- Branch / FORK: hepstats/unc-5 / 28999792d (hepstats/integration after R10b)
- Status: in progress (steps 1-7 done; WAITING_JOBS for the study and the check campaigns)

## Current state check
- Search commands: `rg -n -i 'fisher|forecast|cramer|information matrix|asimov.*sigma|sigma_post'` over the plugin
  (docs/dev excluded), `grep -n 'def \|add_parser'` in `degeneracy.py`, `project_uncertainty.py`,
  `core/simcal/identify.py`, `propagation_fit.py`, `modulation_series_fit.py`; `rg -n 'expected-precision|precision-from-result'`
  for hep-detector's design evaluation; `rg -n 'fisher_screen|screen_objects|identify.measures|measures('` for callers.
- Existing implementations found:
  - `skills/hep-statistics/scripts/degeneracy.py:91` `fisher_screen` (eigen screen; flat when lambda <= 1e-10 lambda_max or
    the 1-sigma half-width exceeds half the box chord), called by `covariance_fit.py:1432` and `propagation_fit.py:2598,2696`.
  - `skills/hep-statistics/scripts/project_uncertainty.py` (S2): budget projection to k times the exposure by the M5
    scaling classes, Asimov Z, reach; label `projection`. No Fisher matrix.
  - `core/simcal/identify.py:27` `measures` (lambda_min of the correlation matrix of Sigma = F^-1, sigma_post / sigma_prior
    with sigma_prior = range / sqrt(12)), `information` (Asimov information through `core/simcal/likelihood.py`
    `score_fisher`), P3/G5 gates.
  - `modulation_series_fit.py:2713` `run_c90_predict` (pre-toy Fisher prediction of the C90 pull correlation) and
    `propagation_fit.py:1672` `_fisher_full` (provider Jacobian, multiplier priors): domain-bound.
  - hep-detector: `design_estimates.py precision-from-result` reads `extension.results.expected_relative_uncertainty` of a
    statistical-result with status `asimov`; `evaluate_design.py run --figure-of-merit expected-precision --fidelity F3`
    (`system-design-workflow.md`); the figure of merit has no producer in hep-statistics yet.
  - `result_artifact.py:189` already carries a CLI's `label: projection` into the artifact status; the publication gate
    fails it (`gate.projection`).
- Differences from the spec's "Current state": none in substance. The spec's "three existing implementations" are read as
  the first three it names (degeneracy.py, project_uncertainty.py, core/simcal/identify.py); `c90-predict` and
  `_fisher_full` are domain-bound (provider coupling, the CRFLUX reproductions) and stay where they are.

## Scope
As specified, with two narrowings (recorded):
- Consolidation [Proposal]: the Fisher algebra moves into a new helper `core/stats/fisher.py`; `degeneracy.fisher_screen`
  and `core/simcal/identify.measures` keep their names and signatures and call it (output equal to FORK: review r1 probe p4, 3000 random
  Fisher matrices through `fisher_screen` and 2111 covariances through `measures` against the FORK code from `git show`,
  0 mismatches in the exact JSON; the committed tests show the delegation, the probe the equality with FORK);
  `project_uncertainty.py` is unchanged (its statistical-like class is what a Fisher projection of statistical
  information gives; a test checks the two agree). T2-F1 (bias and closure test of project_uncertainty) is not touched:
  its behaviour and tests stay green. `c90-predict` and `_fisher_full` are not consolidated (domain-bound; moving them
  risks the CRFLUX-R3/R4 reproductions for no gain). `identify.information` (simcal's Asimov Fisher through
  `core/simcal/likelihood.score_fisher`) is not moved either: only `measures` moved; `information` is bound to the
  simcal likelihood (review r1 N3).
- "Connected to hep-detector's design evaluation" [Proposal]: through the existing F3 chain, no hep-detector code change:
  `fisher_forecast.py --poi` writes `expected_relative_uncertainty`; `result_artifact.py --paradigm likelihood-only
  --label asimov` keeps `projection`; `design_estimates.py precision-from-result` reads it (end-to-end test). One bullet
  appended to hep-detector `system-design-workflow.md` (Q4 pre-approval: appends and links in other skills' references).
  No new figure-of-merit id, no `design` block in the new tool contract.
No contract schema or version change (a new tool-contract instance and the regenerated table); no SKILL.md or
core-stats-guide.md edit (quick load unchanged).

## Design
Files:
- `core/stats/fisher.py` (helper, no CLI, NumPy): `fisher_gaussian` (J^T C^-1 J by Cholesky; C must be symmetric positive
  definite, never repaired), `fisher_poisson` (J^T diag(1/nu) J, nu > 0), `add_gaussian_priors`, `covariance` (None on a
  degenerate direction), `marginal_errors`, `conditional_errors`, `correlation`, `jacobian` (central differences, one-sided
  at a bound), `eigen_screen` (moved unchanged from degeneracy.py), `correlation_measures` (moved unchanged from
  identify.py), `moment_sums`, `spread_from_sums` (toy sd and its relative error sqrt((m4/m2^2 - 1)/(4N))),
  `approximation_rule` (R1 approximation rule; `fails` when |delta| > tau + z sigma_comb, else `undecided` when
  (z + z_0.8) sigma_comb > tau, else `holds`).
- `skills/hep-statistics/scripts/fisher_forecast.py` (NumPy, lazy for `--help`), operation `forecast`. Spec forms
  `linear-gaussian`, `jacobian-gaussian`, `jacobian-poisson`, `model-spec` (builtins binned-poisson card form and
  gaussian-chi2/<family>; the Asimov data at theta0 replace the document's data, nll.data_sha256 dropped; data
  information from the Jacobian of the expected counts or prediction; card constraints add 1 (Gaussian, log-normal) or
  tau/theta0 (Poisson)). Optional `priors`, `prior_ranges`, `covariance_fixed` (required with `--k` for Gaussian forms:
  no default for which covariance part shrinks with exposure). Outputs listed in the docstring; label `projection`.
- Toys (`--toys N --seed S`, model-spec form only): the model's generator at theta0 (binned-poisson
  conditional-fluctuated-aux on the Asimov data, gaussian-chi2 plug-in; priors fluctuate), damped Newton fits from theta0
  (`fit_diagnostics.newton_fit`), a failed fit on a lower bound accepted when the bound fit converges and KKT holds
  (§7.4 valid boundary minimum), stream `toy_ensemble.toy_seed(S, i)` through `rng_factory_for(model.rng)`.
- `contracts/tool_contracts/fisher_forecast.json` (1.2.0), method `fisher-forecast`; `core/stats/applicability_table.json`
  regenerated (`tools/build_applicability_table.py`).
- Applicability conditions (thresholds [Proposal], overridable):
  - `fisher-nondegenerate` (warn): a degenerate direction (eigenvalue <= 1e-10 of the largest, or sigma beyond half the
    prior box); marginal errors are then null, directions listed.
  - `asimov-quadratic` (calibrate, calibration input `toys`; threshold 0.1 relative): max over eigen-directions and signs of
    |Delta(-ln L)(theta0 +- 1 sigma) - 0.5| / 0.5 on the Asimov data; not checked for the jacobian forms (no model).
    Calibration outcome holds -> `calibrated`; fails -> `method-switched` to `toy-spread` (forecast_errors = toy sd);
    undecided -> `incomplete` (calibration-undecided).
  - `toy-fit-failures` (fail; threshold 0.01): more failed toy fits make the toy spread no calibration.
  - `expected-counts` (warn; threshold 10, jacobian-poisson only): no model to check linearity.
  - Shared: davies does not apply (no test statistic or extremum); ensemble-consistency applies (toys at theta0; checked
    from each toy's aux and generation point); flip-flopping does not apply (no interval).
  - `--tau-approx` default 0.1 [Proposal] (relative to the toy spread; the spec gives no UNC-5 value; the R2 examples are
    0.15-0.2 for tail probabilities, a spread at high information is expected within a few percent).
- Ledger: every run prints `assumption_ledger`; `result_artifact.py` copies it and adds `projection` (test).
- Registries and docs: `MISSING_FILE_ARGS` (test_cli_robustness), `HELPERS` (test_core_stats_guide), `NO_CLI`
  (test_cli_input_fuzz), `LATER_CONTRACTS` (test_reconstruction_old_recipes), `core/OWNERS.json` stats files,
  `core-stats-commands.md` section 25 "Fisher forecasts", `skill-scripts.md` line `(needs NumPy)`, `applicability.md`
  paragraph, skill README (script count 52 and a line), capability matrix row and applicability row, capability map
  `fits-and-limits` item UNC-5 (generated table regenerated), `tools/skill_scripts.json`, reference inventory, CHANGELOG,
  VALIDATION section HEPSTATS-UNC5, hep-detector `system-design-workflow.md` bullet.
- Test plan (four-part set, §7.1), `tests/skills/hep_statistics/test_fisher_forecast.py` (fast tier):
  - Oracle (acceptance: "agreement with the analytic result for a linear Gaussian model", tolerance 1e-10 relative,
    registered in the test docstring): weighted straight line (sigma_a, sigma_b, rho, conditional sigma_b), correlated
    mean ((1 + rho)/2), model-spec gaussian-chi2/line = linear form (1e-8, finite differences); Poisson counting with
    log-normal (nu + (b ln(1+w))^2)/s^2 and Poisson-constraint (nu + (b w)^2)/s^2 forms; jacobian-poisson = model-spec;
    the Asimov quadratic deviation of a single bin against its closed form; projections against `project_uncertainty.py`.
  - Coverage: the pre-registered study `studies/UNC-5/fisher_toys` (below; Slurm); fast-tier toy behaviour at small N
    (linear model holds; a boundary model switches to the toy spread; 20 toys undecided; failed fits fail the run).
  - Negative benchmarks: 12 malformed specs and 7 argument errors (exit 2), an override the declaration does not allow.
  - Labels and ledger: projection into the artifact and the gate (gate.projection), the hep-detector read-back chain, a
    threshold override, not-checked linearity and the low-count warning of the jacobian forms.
  - Consolidation: degeneracy.fisher_screen and identify.measures equal the core functions.
  - Metamorphic and fault injection: reparametrization b' = c b, parameter permutation, doubled exposure (sigma/sqrt 2),
    degenerate direction (warn, null marginals, a prior lifts it), prior-box screen, theta0 on a bound (calibrate),
    near-singular covariance used, not repaired.
- Study (A9.6 tier 3): `docs/dev/hep-statistics-plan/studies/UNC-5/fisher_toys.prereg.json` and `fisher_toys.py`,
  committed in a3d969eb1 before any run on study seeds. Rule: R1 approximation rule per free parameter, delta =
  sigma_F / sd_toys - 1, tau 0.1 [Proposal], alpha 0.05, m = 5 (h1 mu, eff, nb; h2 mu, nb), z = 2.576, beta 0.2.
  Settings: h1 (3-bin SR with log-normal-constrained signal efficiency, background normalization tied to a 60-count
  CR) and h2 (5-bin shape fit, correlation -0.82), binned-poisson builtin, conditional-fluctuated-aux at theta0.
  N = 10,000 toys per setting (sigma_comb about 0.0071; (z + z_0.8) sigma_comb = 0.024 <= 0.1), 4 chunks of 2,500.
  Seeds 202643001 (h1), 202643002 (h2): disjoint from every prereg number on hepstats/integration and the 49 other
  hepstats/* branches (scan 2026-12-10; nearest MOD-6 202642xxx, 202649999). Negative control: the conditional error
  of mu and nb (Fisher-only design: -0.27/-0.26 in h1, -0.43 in h2 against the requirement 0.140), which must be
  rejected. Pilot disclosed: timing only, on a development model (seed 5, 200 toys): 4.2 ms per toy, 0 failures.
  Smoke run of the script on a modified copy (seeds 11, 12, yields x 1.7, 40 toys) only exercised run, merge and
  verdict. Failure policy: more than 1% failed fits in a setting is inconclusive; no extension pre-registered.
- Superseding preregistration (review r1 B2, N5): `studies/UNC-5/fisher_toys2.prereg.json` replaces
  `fisher_toys.prereg.json` (kept unchanged as the record; never submitted or run on study seeds). It discloses in
  full both smoke runs (15:26Z run/merge/verdict on the modified copy, before the first prereg commit; later run-only
  checks of the rename and instrumentation), the B1 code change, the memory self-measure, and the verdict precedence:
  inconclusive over fail over pass. Seeds, N, chunk size, settings, rule and controls are unchanged. One field
  outside the list in its `changes_from_superseded` also changed: `seed_disjointness` gained the sentence that the
  superseded file uses the same bases and was never run on them (the file is not edited after its commit).
- Study instrumentation (approval REJECT of fisher-toys2-16, pilot rule): `fisher_toys.py run` prints
  `ru_maxrss` (RUSAGE_SELF and RUSAGE_CHILDREN, KiB) to stderr, so the job log carries the memory self-measure and
  the counts do not. Check: the modified copy (seeds 11, 12, items 0-30) gives byte-identical counts before and after
  (sha256 ed7a36f4...). The B1 change to run_toys moves the same counts by at most 6e-6 relative (fit tolerance).
- Study scope (review r1 N6): both settings pass asimov-quadratic (deviation 0.054, 0.059), so the study checks the
  Fisher marginal errors where the tool already trusts them, in these two binned-poisson settings only; the h1
  efficiency row is constraint-dominated. The capability grade stays demonstrated-on-synthetic-data until the verdict
  (pass: tested; fail or inconclusive: unchanged, recorded).
- Review r1 B3: `covariance_fixed` has one convention in every Gaussian form: the given covariance (`covariance`,
  `dataset.cov`) is the total at k = 1 and `covariance_fixed` the part that stays, (C - C_fixed) / k + C_fixed at k.
  The linear forms had added it to `covariance`; changed to match gaussian-chi2 (test `CovarianceFixedConvention`;
  docstring, command reference and contract say so).
- Review r1 B1: toy fits in error units (Fisher conditional errors at theta0), start one error inside a lower bound
  when theta0 is on or within one error of it, boundary minimum by `boundary_kkt` in error units (step 1e-4, tolerance
  1e-4), `FisherError` in the toy comparison or anywhere in the algebra is JSON exit 2. Tests `BoundaryToys` (bounded
  MLE closed form max(0, (n - b)/s) at sigma 1 to 1e5, KKT refusal of interior minima at -ln L offsets to 1e7, CLI
  JSON, FisherError refusal).
- N1 (review r1): the broken-power-law prediction has a kink at x_b; a central-difference stencil straddling the break
  within h of a data abscissa is not a derivative there. Edge case, left as is; the asimov-quadratic check does not
  catch it.
- N4 (review r1): `degeneracy.fisher_screen` inserts the plugin root into `sys.path` at call time if it is missing (for
  `core.stats.fisher`); its importers (covariance_fit, propagation_fit) already have it, so nothing changes for them.

## Verification
- Baseline: Slurm campaigns (brief: static checks not on the login node): static-fork (check) and units-fork
  (targeted modules) at FORK, batch-privacy-fork alone. See Batch runs.
- Tests (login node, lrun, single-thread BLAS): `test_fisher_forecast` 27 OK in about 18 s; with test_degeneracy,
  test_crprop_degeneracy, test_project_uncertainty and test_applicability_tools 103 OK (133 s; project_uncertainty
  unchanged and green, for T2-F1). test_core_stats_guide, test_applicability_contracts, test_reconstruction_old_recipes,
  test_cli_robustness, tests.core.test_intervals_studies (with the above: 102 OK, 1 skip); test_capability_map,
  test_check_wiring, test_reference_soft_budget, test_shipped_links, test_crprop_degeneracy: 55 OK. Contract check
  (`tool_contract.py`) pass.
- Full checks (login node): capability_map --check, build_applicability_table --check, check_routing_static,
  check_wiring --since FORK (no new gaps), insert_interpreter_guard --check, skill_scripts, reference_inventory,
  check_layering, measure_entrypoints --no-cli: ok. check_naming --base: the first run found 6 new names (data1, data,
  FF), renamed before the code commit; the second found the module alias `ff` of the study script, renamed
  (forecast_tool) after the preregistration commit (no change to the preregistration or to what the script computes);
  the third passes. Readers on the login node (lrun): test_cli_input_fuzz, test_documented_output_claims,
  test_reference_links, test_doc_consistency, test_reference_inventory, test_handoffs, test_check_packaging_size,
  test_pyproject, test_subprocess_timeouts, test_acts_tracking, test_calo_records, test_photon_likelihood_records,
  test_step0_decision_tree, test_cli_contract, test_metamorphic, test_check_layering, test_check_instruction_text,
  test_no_bytecode, test_constant_literals, test_routing_static, test_routing_tables: 353 tests, 35 skips, OK (one
  error was a mistyped module name, tests.core.test_project_uncertainty; the module ran OK above).
  Append-only: CHANGELOG +23/-0, VALIDATION +21/-0. sci-fixes.json unchanged (no wrong behaviour fixed). No path
  join into a left-out folder in shipped Python. Slurm static-head and units-head: see Batch runs.
- Study evidence (A9.6): the preregistered toy-comparison study fisher-toys5 (pass, 2026-12-11) is in VALIDATION
  HEPSTATS-UNC5, "Study result (2026-12-11, Slurm, campaign fisher-toys5)": jobs, nodes, partition, config hash,
  bundle digest, environment, merged counts, verdict and failures by outcome; details under Batch runs.

## Independent review
- r1 (fresh context, $HUB/.hepstats/tmp/review-UNC-5/review-r1.md, probes in probes/): REJECT with B1 (toys with
  theta0 on a bound: traceback; raw-unit KKT accepted interior minima of wide-unit parameters), B2 (smoke run not in
  the prereg), B3 (covariance_fixed meant opposite things in two forms); C1 (grade conditional on the study); N1-N6.
  Verified by the reviewer: the Fisher algebra against closed forms (<= 2e-10), the consolidation equal to FORK
  (0 mismatches), the prereg arithmetic and the seed disjointness.
- Fixes (Design section above): B1 code and tests, VALIDATION correction appended (dated), command-reference sentence;
  B2 superseding prereg fisher_toys2; B3 one convention and a test; C1 grade demonstrated-on-synthetic-data until the
  verdict; N2, N3, N6 recorded above; N1, N4 one line each; N5 in fisher_toys2.
- Probe reruns after the fix ($HUB/.hepstats/UNC-5/probes-r1/): reviewer p3 (real toys, 6 configurations x 300, sigma
  1 to 1e5): 0 failed fits, 0 estimates more than 0.01 sigma off the bounded MLE (largest 6.3e-6 sigma), fractions at
  the bound exact; p2 in error units as run_toys calls it (288 interior-minimum cases, offsets to 1e7, sigma 1e-3 to
  1e5): 0 accepted, 30 of 30 true bound minima accepted; the reviewer's raw-unit p2 still accepts (84), but raw units
  are no longer what `_boundary_minimum` receives. CLI spec_5.0, spec_0.01, spec_0.001 (200 toys, seed 4242): JSON,
  status ok, 0 failed fits, method-switched to the toy spread.
- Checks after the fixes (login node, lrun, at 8f3c0d0e0): test_fisher_forecast with its neighbours and every reader
  run before (37 modules, including test_cli_input_fuzz, test_covariance_fit, test_simcal_identify_shift_interval,
  test_intervals_studies, test_metamorphic): 603 tests OK, 37 skips, 1514 s. check_naming --base pass, check_layering,
  check_wiring --since FORK (no new gaps), check_routing_static, measure_entrypoints --no-cli, capability_map --check,
  build_applicability_table --check, skill_scripts --check, reference_inventory --check (both regenerated),
  insert_interpreter_guard --check, tool_contract.py: ok. The module list rebuilt at 8f3c0d0e0 is the same 697
  modules. No test module reads `studies/UNC-5` (grep: only a docstring mention in test_fisher_forecast; the study
  readers test_intervals_studies, test_model_spec_consistency and test_toy_ensemble_model read INF-1, R1b and R2).
  Append-only: CHANGELOG +27/-0, VALIDATION +43/-0 against FORK.
- r2 (fresh context, $HUB/.hepstats/tmp/review-UNC-5/review-r2.md, probes q1-q7 in review-UNC-5-r2/probes/): REJECT.
  Verified: B2 disclosure and the hash claim, B3 (closed form to 2e-16), C1, append-only, module-list coverage, and no
  crash or false acceptance in the round-1 regime. Blocker B1-r2: (1) the centred error-unit fits stalled at high
  statistics (46-106 of 200 failed at 2.5e7-1e10 counts; 0 before); (2) upper bounds not handled (160/200 failed with
  theta0 on an upper bound). Condition C2: test_fisher_forecast over the 60 s fast tier. Notes N7 (KKT step grew with
  the bound distance), N8 (Newton stalls next to a bound, about 1%), N9 (no spread is a calibration outcome), N10
  (stale wording), nit (boolean covariance_fixed).
- Fixes after r2:
  - B1-r2: fits in u = x / sigma (not centred), so newton_fit's stencil is 1e-4 max(sigma, |x|) in parameter units;
    when the fit fails and is not a valid boundary minimum (decided first, in error units), refit in
    parameter units from the same start and then from the stalled point; lower and upper
    bounds both get the inward start (`_inward_start`: one error inside, or the middle of an interval narrower than
    two errors) and the boundary acceptance.
  - N7: the KKT derivative is taken in coordinates shifted so that the bound is 0 (step and tolerance 1e-4 errors at
    any bound distance); the "every parameter unit" wording now says this.
  - N8: one refit from the inward point the KKT derivative names.
  - N9: no toy spread makes that parameter and the comparison undecided (exit 3).
  - Nit: a boolean covariance_fixed is refused in every form.
  - C2: BoundaryToys uses 40 toys per in-process case and 20 through the CLI.
  - Tests: high statistics (1e8 counts), upper bound (on it, 0.5 sigma below it, and lower bound with the upper 0.5
    sigma above), the shifted KKT at a bound 5000 errors away, no spread is undecided, boolean covariance_fixed.
- Probe reruns after r2 (`$HUB/.hepstats/UNC-5/probes-r2/`; q1 adapted to the (lo, hi) bounds and counting an accepted
  point as false only if it is not the interior minimum, because the inward retry may return that):
  - q3 (7 x 200, 1e2 to 1e10 counts): 0 failed everywhere, the same as pre-B1. q7: 0 of 60 failed.
  - q2 (19 cases x 200, including the three upper-bound cases): 0 failed, 0 off by more than 0.01 sigma.
  - q4 (6 x 150, correlated cards): 0 failed, 0 off; N8's 1-2 failures are gone.
  - q1: 0 false acceptances, 0 missed bound minima.
  - CLI: cli_upper exit 0 (0 failed, method-switched); cli_far exit 0 (0 failed; undecided at 100 toys); cli_novary
    exit 3 (undecided, no spread).
- Study after r2:
  - fisher-toys3's pilot: the r2 review file was last written at 18:24:35Z. The approved pilot was submitted at
    18:39:08Z (sacct and ledger), after that file existed but before the review reached this package and was acted
    on. c0000 (items 0-2499, study seeds) ran as job 8343342_0 on hpa-wn16: COMPLETED, 19 s, MaxRSS 56 MB,
    ru_maxrss 33148 KiB. Block 7 collected the output into `fisher-toys3/chunks/c0000.json` at 18:41Z. It was
    never merged, and its counts were not read. The campaign was closed in `jobs/ledger.jsonl` at 21:50:13Z and is
    kept as information only. (Corrected after review r3 N-r3.2; the earlier wording "ran before the r2 verdict"
    did not give this sequence.)
  - The superseding prereg `fisher_toys3.prereg.json` discloses that run (field `study_seed_runs`), the r2 code change
    with the smoke check (the modified copy, seeds 11 and 12, items 0-30: 0 failed, counts within 6.4e-6 relative of
    the 02433f6c2 code and 2.8e-6 of pre-B1), the extra smoke runs, the no-spread case of the verdict precedence and
    the corrected `ensemble` wording. It lists every changed field; seeds, N, rule and settings are unchanged.
- Checks after r2 (lrun, 37-module set): 606 tests, 37 skips, 605 passed. The one failure was the stale reference
  inventory; after regeneration, test_reference_inventory and test_reference_soft_budget give 6 OK.
  project_uncertainty is green. naming pass, layering ok, wiring ok, routing ok, capability_map ok, applicability
  table not stale, skill_scripts and reference_inventory regenerated (ok), interpreter guard no problems,
  tool_contract ok. CHANGELOG +28/-0 and VALIDATION +61/-0 against FORK.
- r3 (fresh context, `$HUB/.hepstats/tmp/review-UNC-5/review-r3.md`, probes p1-p6 in `review-UNC-5-r3/probes/`):
  REJECT. Verified: r2's high-statistics rows, upper bounds at exact round-trips, 1920 synthetic KKT cases, N7-N10,
  the nit, C2, the prereg fisher_toys3 (8 fields; the no-spread case was already in the study script at a3d969eb1,
  so it is not a new rule) and the fisher-toys4 freeze. Blockers, both introduced in f6b7f7a8f:
  - B1-r3.1: (bound / sigma) * sigma is one ulp outside about 5% of (bound, sigma) pairs. The model is +inf there,
    so every on-bound toy failed (lo = 1.313: 27/60; hi = 0.753: 33/60).
  - B1-r3.2: the parameter-unit refit accepted non-minima where its stencil is below the -ln L rounding (s = 1,
    b = 1e8, sigma 1e4: 18/60 up to 2 sigma off, 0 failed).
  Condition C3-r3: document the limit at 1e7-1e8 counts. Notes: N-r3.1 (the degenerate mu-eff stop, a known limit),
  N-r3.2 (the pilot sequence, corrected above), N-r3.3 (the contract's exit 3), N-r3.4 (the CLI bound test).
- Fixes after r3:
  - B1-r3.1: `_to_params` maps u to x with bounded coordinates exact. u on a bound gives the bound; a point inside
    never rounds outside; a point outside stays outside. It is used in `fu`, so it also covers `_boundary_minimum`
    and the shifted KKT, and for the reported estimate.
  - B1-r3.2: `_resolved`. A fit counts only if eps |f| / (smallest stencil step in errors) <= 0.01 (RESOLVED_SIGMA).
    This applies to the error-unit fit (step 1e-4 max(1, |u|)), the boundary point (KKT step 1e-4) and the
    parameter-unit refit (step 1e-4 max(1, |x|) / sigma).
    - That alone was not enough: one probe toy (s = 1, b = 1e8, lo = 0) had a resolved refit that stopped on its EDM
      test 0.035 sigma off. That point was higher than the failed error-unit fit's point. So a refit must also be
      no higher than that point (4 eps |f| slack).
    - Otherwise the toy fails.
  - C3-r3: the limit is stated in core-stats-commands, CHANGELOG and VALIDATION (third correction, appended).
  - N-r3.3: the exit-3 failure state of the contract lists toy estimates without spread.
  - N-r3.4: the CLI bound test again runs s = 5 and s = 0.001 and asserts the `fails` verdict and
    `forecast_errors_from == "toys"`.
  - Tests:
    - `test_bounds_whose_error_unit_round_trip_is_inexact`: lo 1.313 and hi 0.753, 20 toys each, 0 failed, 0 off.
    - `test_unresolved_minima_fail_and_are_never_accepted_off`: the p6 card and the bkg2 card, 8 toys each, 0 off;
      failures are allowed. On the f6b7f7a8f code the same toys give 2 and 1 off, so the test catches B1-r3.2.
- Probe reruns after r3 (`$HUB/.hepstats/UNC-5/probes-r3/`, reviewer scripts unchanged, seed 777; the r2 q-probes at
  4242):
  - p3: 0 failed for all 8 bounds, including 1.313, 1.583, 0.753 and 0.923.
  - p6: 15/60 failed, 0 off (was 0 failed, 18 off).
  - p1 scan, bkg, bkg2, wide, upper: 0 estimates more than 0.01 sigma off in every row. Failures where unresolved:
    1-2/60 at 1e7, 1-15/60 at 1e8, 60/60 at 1e9-1e10 with x ~ sigma, and 28/60 for theta0 on lo = 0 at 1e10.
  - p2: 1920 cases, 0 false acceptances, 0 missed.
  - p4: x1 0 failed, 0 wrong; x1e4 as in r3 (N-r3.1).
  - q2, q3 (including 1e10 counts with theta0 >> sigma) and q4: 0 failed, 0 off.
- Study rule after r3: both fixes are byte-identical on the study settings. Every study bound is 0, which round-trips
  exactly, and the study's -ln L is small, so every fit is resolved. The smoke copy (yields x 1.7, seeds 11/12, items
  0-30) gives sha256 17ed3386 at the r3 code, as at 424eb3a26. Smoke runs at 00:27-00:55Z and 01:28-01:31Z on
  2026-12-11, run only. So fisher-toys4 (never submitted) is withdrawn only because it pins 424eb3a26, and the study
  is refrozen at the fix commit under the same fisher_toys3.prereg.json. No new prereg.
- r4 (fresh context, `$HUB/.hepstats/tmp/review-UNC-5-r4/review-r4.md`): ACCEPT-CONDITIONAL, no B findings.
  - B1-r3.1 and B1-r3.2 are fixed. The reviewer could not make the guard accept a materially wrong estimate (worst
    0.0135 sigma).
  - Study invariance confirmed: q2, 24,000 toys bit-identical at 424eb3a26 and 62ec61558; smoke 17ed3386 at both.
  - C1-r4 (VALIDATION named fisher-toys4) is corrected by an appended dated line naming fisher-toys5.
  - N-r4.2 (the limit is in total -ln L, about 4e9, not per-bin counts) is restated in core-stats-commands, CHANGELOG
    and VALIDATION.
  - N-r4.1 (RESOLVED_SIGMA is a noise scale, estimates up to 0.0135 sigma) and N-r4.3 (|f| as the rounding scale)
    are documented as known limits. The code is not changed, so the campaigns pinned at 62ec61558 stay valid.
  - N-r4.4 (absolute 1e-9 slack in `_boundary_minimum`, pre-existing, fail-safe): left as it is.
  - N-r4.5, re-timed 2026-12-11 05:25Z under lrun (1 CPU) with OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1.
    Result: 38 OK, unittest 63.3 s, real 70.9 s, but user 27.2 s and sys 2.7 s. The load average was 5.4-9.8
    (15.6 over 15 min). The wall time is above the 60 s fast tier while the CPU time is about half of it.
    Reported to the orchestrator; no test was moved (instruction).

## Step 0 default tools
None changed (fisher_forecast.py is new and not a Step 0 default; degeneracy.py's output is unchanged).

## Test timings and optional modules
- `tests/skills/hep_statistics/test_fisher_forecast.py`: fast tier; needs NumPy (as the other hep-statistics fit
  tests). No slow tier, no optional module. 27 tests in about 18 s before review r1; 33 tests in about 115 s after it
  (the `BoundaryToys` class fits 3 x 150 toys in process and 2 x 100 through the CLI).
  After review r2 (C2): 36 tests in 49-56 s (32 s once under lrun); `BoundaryToys` fits 40 toys per in-process case
  and 20 through the CLI, and the 1e8-count case takes about 4 s. In units-head3 the module is at position 343 (chunk
  12). With the r1 timing (about 115 s) that chunk was estimated at about 592 s; with the r2 timing it is about
  60 s less.
  After review r3: 38 tests in 41 s under lrun (the two new per-toy tests take about 15 s).

## Deferred metamorphic tests
None (P2; metamorphic tests added in the module).

## Batch runs
- Targeted modules: `$HUB/.hepstats/UNC-5/modlist2.py` (copy of the MOD-6/T2 tool, FORK..670330c82): 697 modules
  (`$HUB/.hepstats/UNC-5/modlist2.tsv`; class1 51, class2 595, class3 51 (glob 36, iterates-skills 2, help runners 9,
  fixed 4)), including `tests.core.test_intervals_studies`, the closure of `core/stats/applicability.py` (the table is
  regenerated), of degeneracy.py (covariance_fit, propagation_fit), of `core/simcal/identify.py` (simcal tests) and of
  `core/stats/fisher.py`. Rule: the brief's union (named readers, import closure, whole-tree scanners, fixed list; no
  earlier list). Lists `units-fork.list` (695: without the new `test_fisher_forecast` and
  `tests.adapters.test_batch_privacy`, which runs alone) and `units-head.list` (696), ordered by `order.py` with
  `$HUB/.hepstats/T2/timing.summ` (25 chunks of 28, estimated max chunk about 511 s).
- Left out (185, `modlist2.excluded.tsv`): 66 test modules of registered profiles (covered by the static campaigns'
  profile-tests checks, ruling 2026-12-07) and 119 with no edge to a changed file. The 128 with a dynamic-loading or
  name hit were checked by hand (`excluded_dyn.txt`): hits are sys.path or glob of their own folders, `run_path` of
  their own provider, `uproot.writing.identify`, the hep-computing and hep-theory READMEs (unchanged), the word
  "capability" in test data and the record name `fisher_full` in test_pbar_dm_controls (no load); none reaches a
  changed file.
- Requests (block 5 then `add_exclude_wn10.sh`; the plain b5 requests 1, 3, 5, 9, 11, 13, 15 are superseded):
  - FORK 28999792d: UNC-5-static-fork-2 (check, full), UNC-5-units-fork-4 (pilot, throttle 12),
    UNC-5-batch-privacy-fork-6 (pilot).
  - HEAD 670330c82: UNC-5-static-head-10, UNC-5-units-head-12 (pilot, throttle 12), UNC-5-batch-privacy-head-14.
  - Study: UNC-5-fisher-toys2-16 (pilot, 4 chunks of 2,500, throttle 4 <= 10) at 670330c82. The campaign fisher-toys
    (requests 7, 8 at a3d969eb1) is superseded before any submission: the study script's alias was renamed for the
    naming gate after it was frozen.
- After review r1 (REJECT) and the approval REJECT of UNC-5-fisher-toys2-16 (no memory self-measure, pilot rule):
  - The FORK requests (static-fork-2, units-fork-4, batch-privacy-fork-6) were submitted and stay valid.
  - HEAD refrozen at 02433f6c2 as static-head2 (UNC-5-static-head2-18), units-head2 (UNC-5-units-head2-20, pilot,
    throttle 12, the same 696-module list) and batch-privacy-head2 (UNC-5-batch-privacy-head2-22). The approved
    static-head-10, units-head-12 and batch-privacy-head-14 were never submitted and are superseded.
  - Study fisher-toys3 (UNC-5-fisher-toys3-24) at 02433f6c2 with `--prereg=.../fisher_toys2.prereg.json`: a
    one-chunk pilot (2,500 items) with the ru_maxrss self-measure in the job log, throttle 4. fisher-toys2 is closed
    in `$HUB/.hepstats/jobs/ledger.jsonl` (never submitted).
  - Every config carries the 8-node exclude list (add_exclude_wn10.sh); the plain b5 requests 17, 19, 21 and 23
    are superseded.
- After review r2 (REJECT, B1-r2: run_toys changed in f6b7f7a8f):
  - fisher-toys3 is closed in the ledger. Its c0000 pilot ran (job 8343342_0, information only, counts not read).
    head2 (requests 18, 20, 22) was never submitted and is closed too. The FORK runs stay valid.
  - The superseding prereg fisher_toys3.prereg.json is committed in 424eb3a26.
  - HEAD is refrozen at 424eb3a26 as static-head3 (UNC-5-static-head3-26), units-head3 (UNC-5-units-head3-28, pilot,
    throttle 12, the same 696-module list) and batch-privacy-head3 (UNC-5-batch-privacy-head3-30).
  - Study fisher-toys4 (UNC-5-fisher-toys4-32) at 424eb3a26 with `--prereg=.../fisher_toys3.prereg.json`: pilot, 4
    chunks of 2,500 (throttle 4 <= 10), every item rerun, including 0-2499; ru_maxrss goes to the job log.
  - Every config carries the 8-node exclude list. The plain b5 requests 25, 27, 29 and 31 are superseded.
- After review r3 (REJECT; the fix 62ec61558 is byte-identical on the study settings):
  - Withdrawn (never submitted, closed in the ledger at 2026-12-11T00:33:33Z), because they pin 424eb3a26:
    static-head3-26, units-head3-28, batch-privacy-head3-30, fisher-toys4-32.
  - HEAD refrozen at 62ec61558: static-head4 (UNC-5-static-head4-34), units-head4 (UNC-5-units-head4-36, pilot,
    throttle 12, the same 696-module list) and batch-privacy-head4 (UNC-5-batch-privacy-head4-38).
  - Study fisher-toys5 (UNC-5-fisher-toys5-40) at 62ec61558, under the unchanged `fisher_toys3.prereg.json`: pilot, 4
    chunks of 2,500, throttle 4. The study will run the 62ec61558 code. The prereg text describes the 424eb3a26
    code, and the later fix does not change any study toy: all bounds are 0, every fit is resolved, and the smoke
    copy is byte-identical (sha256 17ed3386).
  - Every config carries the 8-node exclude list. The plain b5 requests 33, 35, 37 and 39 are superseded.
- Approver verdict on the r3 requests (2026-12-11):
  - APPROVED and SUBMITTED by the orchestrator: UNC-5-static-head4-34, UNC-5-batch-privacy-head4-38 and
    UNC-5-fisher-toys5-40 (pilot c0000).
  - REJECTED (item 5, first rejection): UNC-5-units-head4-36. By each module's MAX over both approver tmax.json files
    and all 20 .summ files, 29 listed modules run over 300 s, and several chunks of 28 held two or more of them.
    The FORK campaign units-fork (25 x 28) fails the same rule. Its pilot c0000 ran but cannot be reused, because the
    chunking differs.
  - Re-planned with `$HUB/.hepstats/UNC-5/order2.py`, using the same module sets: 696 at HEAD, 695 at FORK (HEAD minus
    test_fisher_forecast).
    - 29 chunks of 24. The 29 modules over 300 s go one per chunk; the rest are balanced greedily. The estimated
      largest chunk is about 1,470 s, under the 1 h limit.
    - Lists: `units-head.v2.list`, `units-fork.v2.list`.
  - Frozen as new pilots (c0000), with the 8-node exclude list and throttle 12:
    - units-head5 at 62ec61558 (UNC-5-units-head5-42);
    - units-fork2 at 28999792d (UNC-5-units-fork2-44).
    - The plain b5 requests 41 and 43 are superseded.
  - units-head4 and units-fork are closed in the ledger (05:29:59Z).
  - Argparse proof (`argparse_proof.units-v2.jsonl`): each spec.json command, parsed by its run worktree's own
    hepstats_job.py argparse (stopped at parse_args), gives mode modules and the planned list exactly. The modules are
    unique and all exist as files. There are 29 chunks, and each holds at most one module over 300 s.
  - The FORK/HEAD comparison is by module set, so the different chunk orders do not matter.
- Study note: fisher-toys5 runs under fisher_toys3.prereg.json. The earlier approved fisher-toys3-24 ran under
  fisher_toys2.prereg.json, and items 0-2499 on the study seeds already ran once in its closed pilot, never merged or
  read. fisher_toys3 discloses both (`study_seed_runs`). The record and VALIDATION must say so when the study is
  evaluated (open issue).
- Collected and scanned 2026-12-11 ~06:53Z (collection by the orchestrator; NUL bytes, JSON, "Failed to find
  font", empty or truncated logs):
  - static-head4 c0000: job 8356552_0 on hpa-wn11, COMPLETED, 451 s, ended 06:02:14Z. Merged complete: 30 checks
    pass, 2 skip (claude-plugin-validate, codex-plugin-load), 0 fail.
  - batch-privacy-head4 c0000: job 8357327_0 on hpa-wn14, COMPLETED, 232 s, ended 06:30:54Z. test_batch_privacy:
    4 tests OK; 1 module ok.
  - fisher-toys5 c0000 (pilot): job 8356139_0 on hpa-wn14, COMPLETED, 15 s in the runner (19 s sacct), ended
    05:38:04Z. ru_maxrss self 32052 KiB.
  - All clean: no NUL, valid JSON, no font message. The empty files are the jobs' empty stdout and stderr logs
    (normal), and the record and run logs end normally.
  - 2-h rule: wn11 and wn14 are not among the drained nodes (wn16 05:03:10Z, wn17 04:38:50Z, wn32 03:59:55Z, wn29,
    wn22, wn13 02:26:13Z). The windows close at 07:38:04Z (fisher-toys5), 08:02:14Z (static-head4) and 08:30:54Z
    (batch-privacy-head4). Re-check the drain list after then.
- fisher-toys5 pilot, evaluated only as far as a pilot allows. The prereg has no interim analysis, so I read the toy
  counts, failed fits, timing and memory only:
  - h1 and h2: 2,500 toys each, 0 failed fits; every free parameter has 2,500 converged estimates. No spread, rule or
    verdict was computed.
  - Disclosure: one inspection command printed the first ~300 bytes of the c0000 output. That showed the raw moment
    sums of h1 eff (s1-s4) before I restricted reading to the count keys. No spread, ratio or verdict was formed
    from them. Item 0-2499 counts are not merged or evaluated before the full run.
  - Full request UNC-5-fisher-toys5-46 (chunks c0001-c0003; the plain b5 request 45 is superseded): the same bundle
    (fd9fcbb49ba05211) and configuration as the pilot. Seeds come from the prereg. The pilot's job 8356139_0 is
    c0000 of this campaign. Resources from the pilot: 1 CPU, 1000 MB, 00:10:00 (the pilot took 19 s and 32 MB).
    Throttle 4; the 8-node exclude list.
- Readers (step 10): d4e8971f9 changed CHANGELOG, VALIDATION, core-stats-commands.md, the reference inventory and
  skill_scripts.json after 62ec61558. VALIDATION must also record the fisher-toys5 result, and a pass changes the
  capability-matrix grade. So the readers campaign is frozen at the final docs commit, after the study is evaluated
  and recorded.
- Study result 2026-12-11: fisher-toys5 is complete (block 7 merged and closed it at 07:15:54Z; 4/4 chunks).
  - c0001-c0003: jobs 8358046_0-2 on wn19, wn19 and wn20, COMPLETED, 17 s each, ended 07:15:52Z, ru_maxrss 32-33 MB.
  - Scans clean. At 07:22Z `sinfo -R` and sacctmgr show no drain of wn14, wn19 or wn20; windows close at 07:38:04Z
    and 09:15:52Z.
  - `fisher_toys.py verdict` from the run worktree (62ec61558, clean) on the merged counts (copy and output in
    `$HUB/.hepstats/UNC-5/study/`; merged sha256 2fb2ff5a): **pass**.
    - 10,000 toys per setting, 0 failed fits.
    - Tested rows (|delta| against bound ~0.118): h1 mu -0.022, h1 eff -0.003, h1 nb -0.009, h2 mu -0.002,
      h2 nb -0.002; all hold.
    - Negative controls: -0.288, -0.262, -0.427, -0.426, all rejected and all past the control requirement (~0.140);
      the design is valid.
  - Recorded in VALIDATION (study result entry, with the prereg history and the verbatim disclosure), the CHANGELOG
    entry and the capability-matrix grade. The grade changes from demonstrated-on-synthetic-data to tested, as §8
    allows: the four-part set passes, with the applicability declaration and ledger. Docs commit ee8ec3350
    (verified: skill_scripts, capability_map and applicability-table checks ok; inventory regenerated; lrun 10
    doc-reading modules, 105 tests OK).
- Step-10 readers (2026-12-11, at ee8ec3350): files changed since the campaign code 62ec61558 are CHANGELOG.md,
  VALIDATION.md, docs/capability-matrix.md, docs/dev/hep-statistics-plan/UNC-5.md, docs/reference-inventory.json and
  .md, skills/hep-statistics/references/core-stats-commands.md and tools/skill_scripts.json.
  - Readers by text search: .py files that name a changed file (basename, path, distinctive stem; quoted names for
    CHANGELOG/VALIDATION) or scan .md files (126 hits). Kept as runtime readers when the name or the .md glob sits
    in code, not in a docstring or comment (58), less 12 whose .md handling applies to a given input directory or
    whose name is text only (blinding, naming extract, review_lib, check_diagram_sources, extract_names,
    propagation_fit, bc-usine run.py, 4 cr_propagation fixtures); 46 remain.
  - Tool tracing: tests that are readers or reach one by strict import closure (closure.py), that run
    workflow_check.py by path, or that name a reader tool; plus whole-tree scanners (check_packaging and its tests,
    test_handoffs). 70 modules. Files in `$HUB/.hepstats/UNC-5/readers/`.
  - Layout (per-module MAX over approver SEL-3c, SEL-2b, SEL-3d, UNC-2-final tmax.json, multi-0611
    tmax_corrected.json and 20 .summ files; none unknown): readers-head-a 17 modules (est 1475 s), readers-head-b 52
    (est 1477 s), readers-bp-head test_batch_privacy alone (600 s). Each a single-chunk pilot, no other module over
    300 s, limit 01:00:00. Requests UNC-5-readers-head-a-48, -readers-head-b-50, -readers-bp-head-52 (b5 requests 47,
    49, 51 superseded by the exclude-list ones). Argparse proof: lists equal the plan, unique, files exist.
- Units and readers results (2026-12-11, collected 13:32Z):
  - units-head5 (62ec61558): pilot 8358530_0 plus full UNC-5-units-head5-60 (job 8360173_0-27, 11:43-12:01Z); 29
    chunks, 696 modules: 695 OK, 1 counted failed (skills.hep-computing.assets.event-display.test_page, "NO TESTS
    RAN"), 0 timed out; 12,330 tests.
  - units-fork2 (FORK 28999792d): pilot 8358546_0 plus full UNC-5-units-fork2-62 (job 8360177_0-27, 11:53-12:11Z);
    29 chunks, 695 modules: 694 OK, the same event-display test_page "NO TESTS RAN", 0 timed out; 12,292 tests.
  - FORK vs HEAD, module by module (tests run and final status, skips included): identical for all 695 common
    modules. The one HEAD-only module is test_fisher_forecast (new in this package): 38 tests OK. The event-display
    module runs no tests on both sides (pre-existing, not this package).
  - Readers at d0475cd87 (step 10): readers2-head-a-54 (job 8360099_0) 17/17 OK; readers2-head-b-56 (8360133_0)
    52/52 OK; readers2-bp-head-58 (8360083_0) test_batch_privacy 4 OK. Against FORK: every reader module that FORK
    ran (units-fork2, batch-privacy-fork 4 OK) has the same tests and status. The two ams-02 profile readers
    (test_docs_consistency 15 OK, test_evidence_ledger 42 OK) are not in the FORK lists.
  - Incident rule: all 59 jobs COMPLETED 0:0 on hpa-wn11 (39) and hpa-wn14 (20). None overlapped 07:20-07:50Z
    (earliest start 08:03:43Z). Content clean: no NUL, valid JSON, exit 0, no runner error or signal, no
    TimeoutExpired or font message, one attempt per chunk. At 13:32Z neither wn11 nor wn14 is drained (drains: wn01,
    12, 13, 16, 17, 21, 23, 24, 30, 32, wn22 hardware). The latest window closes 14:11:16Z (units-fork2 c0022 on
    wn11); the head5 windows close by 14:01:46Z and readers by 13:26:37Z. Not suspect unless a drain of wn11 or wn14
    appears by then.
- Checks after r3 (lrun, at the fix): the 37-module set has 608 tests, OK (37 skips); test_fisher_forecast has 38 OK
  in 41 s; naming pass, layering ok, wiring ok, routing ok, capability_map ok, applicability table not stale,
  skill_scripts and reference_inventory regenerated (ok), guard no problems, tool_contract pass; project_uncertainty
  green. CHANGELOG +29/-0 and VALIDATION +90/-0 against FORK.

## Open issues
- Approver condition (UNC-5-fisher-toys5-46): carry the raw-sum disclosure verbatim into VALIDATION (done, study
  result entry) and into the step-8 reviewer brief of the study evaluation (to do). The text, from Batch runs
  (93ef990f0): "Disclosure: one inspection command printed the first ~300 bytes of the c0000 output. That showed the
  raw moment sums of h1 eff (s1-s4) before I restricted reading to the count keys. No spread, ratio or verdict was
  formed from them. Item 0-2499 counts are not merged or evaluated before the full run."
- 2-h rule for fisher-toys5: the windows close at 07:38:04Z (c0000, wn14) and 09:15:52Z (c0001-c0003, wn19 and
  wn20). Re-check `sinfo -R` and sacctmgr events after 09:16Z. A ceph_write_problem drain there would make that chunk
  suspect and the study result provisional. c0000: window closed at 07:38:04Z, checked 07:38:13Z, wn14 not drained
  (clean). New ceph_write_problem drains 07:30-07:37Z: wn01, wn12, wn13, wn21, wn23, wn24, wn30 (not study nodes).
  c0001-c0003 still to recheck after 09:16Z.
- Done (2026-12-11): the study evaluation states that it ran the 62ec61558 code under the 424eb3a26 prereg
  (smoke 17ed3386, r4 q2), and that items 0-2499 ran once before in the closed fisher-toys3 pilot under
  fisher_toys2.prereg.json (VALIDATION study entry). The full request was frozen and run.
- N-r4.5: test_fisher_forecast took 63 s (unittest) on a loaded node; the orchestrator decides.
- Review r5 (focused step 8, ACCEPT-CONDITIONAL, no B; `$HUB/.hepstats/tmp/review-UNC-5-r5/review-r5.md`):
  - C1 done: 2-h rule closed. At 09:16:30Z (reviewer) and 09:17:21Z (mine) neither `sinfo -R` nor sacctmgr events
    show hpa-wn19 or hpa-wn20 drained; all four fisher-toys5 chunks clean; the result is final.
  - C2 done: VALIDATION study entry gets the A9.6 fields (partition edr1-al9_short_serial, config hash 64de562b
    full / 078f1bc6 pilot, bundle fd9fcbb4, Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1 from `env.lock`); the
    Verification section has a "Study evidence" pointer line.
  - N1: the coordinator brief's "verbatim" disclosure was a paraphrase; VALIDATION quotes the 93ef990f0 record text
    exactly.
  - N2: the seen sums determine the c0000 sd of h1 eff (about 1.008); caveat added next to the disclosure in
    VALIDATION.
  - N3: `fisher-toys5.run.json` and `state.json` still show c0001-c0003 RUNNING; sacct says COMPLETED 0:0.
    Orchestrator tooling, not the package.
  - N4: correction to the Batch runs line above: sacct elapsed for 8358046_0-2 is 16 s each, not 17 s.
  - N5 (optional) not done: the matrix environment string is left as is.
  - N6: ignored `contracts/__pycache__` and `core/__pycache__` (2026-12-10 17:11Z) exist in this worktree; untracked
    and left untouched; remove before any packaging run from this tree.
  - Readers re-frozen at the r5 docs commit (same lists and layout); requests -48, -50, -52 at ee8ec3350 superseded,
    never approved.
