# INF-5 Hierarchical models and partial pooling

- Spec: Part B §6.2 INF-5 (phase 3, order 3.1; depends on R1b, INF-3, and R6b under A5.1; P2; layers L1, L2; goal G);
  §3.5-§3.7 (applicability, ledger, the boundary tau_hat = 0 per §3.7); §7.1 (four-part test set, coverage rule);
  Appendix C ("A general partial-pooling tool extracted from `simcal_fit.py pool`", L1, L2); Appendix D (row "Partial
  pooling: Partial (simcal only)"); A9.6 (study)
- Branch / FORK: hepstats/inf-5 / 3bb3e9403c071abc9083961d746c1cfc97897401 (integration after gate 2 at 42a3692ec plus
  FIX-PHASE2-ROWS; contains R1b, R6b, R8, INF-3, INF-4)
- Status: in progress (steps 1-6 done 2026-12-10; step 7 campaigns prepared, waiting for jobs)

## Current state check

- Search commands (worktree `plugins/hep-research`):
  - `grep -rn -i -E 'partial.pool|pooling|hierarch|REML|empirical.bayes|DerSimonian|random.effect' --include=*.py .`
  - `grep -rln -i 'birge|DerSimonian|random.effects|between-group' --include=*.py --include=*.md skills core`
  - `grep -n 'pool' skills/hep-statistics/scripts/simcal_fit.py`; `grep -n '^def \|^class ' core/simcal/pooling.py`
  - `docs/capability-map.json`, `docs/capability-matrix.md` (rows `fits-and-limits`, `bayesian`)
- Existing implementations found (at FORK):
  - `core/simcal/pooling.py` (886 lines; CLI `skills/hep-statistics/scripts/simcal_fit.py pool`, docstring lines
    12-27): the simulator-calibration pooled fit. Per segment and pooled parameter theta_s,j ~ N(theta_bar_j,
    tau_pool_j^2) in a link space; `reml` (line 577) estimates tau_pool by the REML likelihood of the linearized
    model with projected Fisher scoring (tau_pool = 0 exact at the boundary), its set {q <= chi2_1(0.90)}; the joint
    fit (`Segmented`, non-centred z_s,j pseudo-rows), grades and gates. Bound to simcal contracts (segments, links,
    Gaussian blocks only). As the spec says ("only in simcal").
  - `core/stats/mcmc.py` (INF-3): `posterior` (priors, R8 sampler, the convergence conditions chains-min, draws-min,
    rhat-max, ess-bulk-min, ess-tail-min, quantile-mcse through the caller's applicability Context),
    `prior_sensitivity` (importance reweighting), `summarize`/`diagnose_param` (quantiles with MCSE);
    `core/stats/extension_points.py` (R8): point `prior` (built-in `uniform`, `jeffreys-poisson`; user priors through
    an extension registry), point `sampler-optimizer` (built-in `core-metropolis`), `finish`, the prior-sensitivity
    obligation; `core/stats/evidence.py` (INF-3 nested sampling; not needed here, see Scope).
  - `skills/hep-statistics/scripts/model_comparison.py` (INF-4): `load_model`, `fit` (L-BFGS-B plus the
    fit_diagnostics verdict, KKT on bounds), `information` (observed information with one-sided differences on
    bounds) on model-spec/1 models (R1b `core/stats/model_spec.py`).
  - `core/stats/fit_diagnostics.py:701 boundary_ledger_item` (R7b): the `boundary-minimum` ledger item of §3.7;
    `core/stats/applicability.py Context.guard_item` records it.
  - No general hierarchical / random-effects / REML / empirical-Bayes code outside simcal; no Birge-ratio or
    DerSimonian-Laird code anywhere (the matches of the second search are unrelated prose in other skills).
- Differences from the spec's "Current state": none that change the scope. The spec says "only in simcal"; INF-3's
  general sampler and INF-4's model-spec fits now exist and are reused.
- Environment: S3 Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1 (`env.lock`). No new package (A4 #10 not triggered; no
  PyMC or Stan, as the user chose for INF-1 and INF-3).

## Scope

(a)/(b) implement as specified, narrowed to the normal-normal model:
- new skill script `skills/hep-statistics/scripts/partial_pooling.py` (Appendix C, L1/L2) with the spec's two routes,
  `reml` (REML / empirical Bayes) and `bayes` (full Bayesian, the INF-3 engine and R8 priors), on group estimates
  with standard errors (summary form) or on one model-spec/1 model per group (model form: each group fitted with
  INF-4's `model_comparison.fit`, the pooled parameter's estimate and error from the observed information over all
  free parameters, the normal summary checked against the group's profile likelihood).
- The model is y_g ~ N(theta_g, s_g^2), theta_g ~ N(mu, tau^2) (one pooled parameter, independent groups, known
  errors). Not in scope, recorded as limits in the docs: correlated group estimates (shared systematics; declared
  assumption `groups-independent`), several pooled parameters jointly, exact non-Gaussian group likelihoods (low
  counts: `stage1-gaussian` warns; the simcal joint fit stays the tool for simulator calibration).
- `simcal_fit.py pool` / `core/simcal/pooling.py` keep their code and outputs (switching them would change seeded
  outputs, A4 #8, for no gain; INF-3/INF-4 pattern). Its REML is used as an independent oracle in the tests.
- Evidence (nested sampling) is not used: the spec asks for no model comparison here; comparing pooled against
  unpooled models is `bayes_diagnostics.py bayes-factor` / `model_comparison.py`.
- No SKILL.md change (load budget; A2.1 append-only): the script is reached from `skill-scripts.md` and the new
  section of `inference-recipes.md` (both linked from the Resources table through the guide).
- Acceptance: the two limits by fast-tier oracle tests; coverage by the preregistered study `coverage` (§7.1 rule,
  CMB-2 pattern; an instance of the existing rule, no new rule).

## Design

Files and interfaces:
- `skills/hep-statistics/scripts/partial_pooling.py` (new; NumPy and SciPy imported lazily, `--help` without them;
  JSON on stdout; exit 0 ok, 1 failed or refused, 2 rejected, 3 incomplete). `--input`, `--allow-plugin`,
  `--extension-registry`, `--applicability`.
  - `reml`: tau^2 maximizes the REML log-likelihood l(tau^2) = -1/2 [sum ln(s^2 + tau^2) + ln sum w + sum w (y -
    mu_hat)^2] over tau^2 >= 0: a 400-point grid on [0, T_max] (T_max = 10 max(range y, max s); the multistart of
    §3.7) refined by a bounded scalar search; tau_hat = 0 only when the first-order KKT condition holds (dl/dtau^2 at 0
    <= tolerance 1e-8 sum(w^2)/2) and, when weakly active, the second-order one (curvature <= 0); then the
    `boundary-minimum` ledger item (source numerical-guard, summary) and no curvature error of tau. Intervals: mu by
    the modified Hartung-Knapp-Sidik-Jonkman t interval (variance max(1, q) / sum w, G - 1 dof), the declared
    correction for the uncertainty of tau_hat; the plug-in Wald interval beside it, labelled a reference that
    undercovers; tau by the Q-profile interval (Viechtbauer 2007; exact in this model, reaches 0 by itself, so the
    boundary needs no special interval). Cochran Q, its p-value and I^2. Groups: shrunken estimates mu_hat + (1 -
    B_g)(y_g - mu_hat), B_g = s_g^2 / (s_g^2 + tau_hat^2), with plug-in standard deviations labelled "no interval";
    `group_intervals: true` routes the group intervals to `bayes` (settings under `bayes`). `fixed_tau` (number or
    "inf") gives the conditional result: 0 is complete pooling, "inf" no pooling.
  - `bayes`: priors on mu and tau selected at the R8 point `prior` (tau's support must lie in [0, inf)); the
    log-likelihood of (mu, tau) with theta integrated out, sum ln N(y_g; mu, s_g^2 + tau^2); sampled by the R8 sampler
    (default `core-metropolis`) through `mcmc.posterior` with the INF-3 convergence conditions; theta_g drawn exactly
    from N(mu + (1 - B_g)(y_g - mu), (1 - B_g) s_g^2) for each draw (seed toy_seed(seed, 2^21 + g)); equal-tailed
    credible intervals of mu, tau and every theta_g with the MCSE of their ends; the R8 prior-sensitivity obligation
    fulfilled by `mcmc.prior_sensitivity` (as `bayes_diagnostics.py posterior`). Default 5000 draws x 4 chains.
- Contract `contracts/tool_contracts/partial_pooling.json` (1.2.0; applicability per operation); regenerated
  `core/stats/applicability_table.json` (`tools/build_applicability_table.py`); `LATER_CONTRACTS` in
  `tests/contracts/test_reconstruction_old_recipes.py`; `MISSING_FILE_ARGS` in `tests/skills/test_cli_robustness.py`.
- Docs: `inference-recipes.md` new section "Hierarchical models and partial pooling" (inserted before "Extrapolating a
  background tail"); `skill-scripts.md` line; README count (fifty-two) and script line; capability map
  (`fits-and-limits` items += INF-5; regenerated `capability-map.md`), capability-matrix row (names
  `partial_pooling.json`, the R6a §7 row rule) and the two "Applicability declarations" rows; CHANGELOG (Unreleased);
  regenerated `tools/skill_scripts.json`, `docs/reference-inventory.*`. VALIDATION after the study (step 9).

Applicability conditions (method names `partial-pooling-reml`, `partial-pooling-bayes`):

| Operation | Condition | Check | on_fail |
|---|---|---|---|
| reml | `groups-min` | G >= 5 `[Proposal]`, the spec's example, overridable | warn (recommends bayes) |
| reml | `groups-independent` | declared (`--applicability` declarations) | warn |
| reml | `tau-identified` | REML maximum below T_max | fail |
| reml | `tau-boundary-kkt` | tau_hat = 0 is a valid boundary maximum (first and second order) | fail |
| reml | `group-intervals-plugin` | group intervals not requested | route to bayes |
| reml, bayes | `stage1-converged` | model form: every group fit converged, positive variance | fail |
| reml, bayes | `stage1-interior` | model form: the pooled parameter is not on a bound in any group fit | refuse |
| reml, bayes | `stage1-gaussian` | model form: max over groups of abs(2 dNLL / k^2 - 1) at theta_hat +- k se, k = 1, 2, <= 0.1 `[Proposal]` | warn |
| bayes | `chains-min`, `draws-min` | >= 2 chains, >= 50 draws (INF-3) | reject |
| bayes | `rhat-max`, `ess-bulk-min`, `ess-tail-min`, `quantile-mcse` | INF-3 values (1.01, 400, 400) | fail |

Shared conditions: davies, ensemble-consistency and flip-flopping do not apply (reasons in the contract). Ledger
items: the conditions above, `boundary-minimum` (numerical guard) at tau_hat = 0, the R8 items of each prior
(`prior-normalized`, `prior-sensitivity`) and of the sampler, with sources retagged per parameter (mu, tau) as in
`bayes_diagnostics.py`.

Test plan (§7.1; `tests/skills/hep_statistics/test_partial_pooling.py`, fast tier):
- Oracle: equal-error closed forms (REML tau^2 = max(0, S^2 - s^2); Q-profile ends; the mHK interval equals the t
  interval of the mean when q = 1); REML against a dense grid, its gradient against a finite difference, and against
  the existing simcal REML (`core/simcal/pooling.reml` on the same linear mixed model); the two pooling limits
  (`fixed_tau` 0, "inf", 1e6; bayes with a tau prior near 0 or far above the spread; `conditional_draws` at tau = 0
  and 1e9); the bayes posterior of mu (mean, five quantiles) and the posterior means of theta_g against a 1601 x 1601
  quadrature, within five Monte Carlo standard errors; the model form against the summary form for constant models.
- Coverage: the study (below); fast-tier smoke of the study script (determinism, two partial runs merge to one).
- Negative benchmarks: rejected inputs (one group, se = 0, duplicate names, unknown keys, group_intervals without
  bayes, negative fixed_tau, bad cl, mixed forms, parameter in the summary form, non-object, duplicate JSON keys; bayes
  without a prior, a tau prior below 0, negative seed, one chain, ten draws; an override of a condition the run does
  not have); three groups warn (groups-min) and the declaration lifts groups-independent; tau not identified (a
  shrunken T_max) fails; a boundary without KKT fails and reports no tau interval; a group on its bound is refused;
  a group fit with a flat direction fails; a non-parabolic group profile warns; unconverged chains fail; no
  prior-sensitivity report is incomplete; group intervals route to bayes.
- Label and ledger propagation: boundary-minimum and the route through `result_artifact.py` into the artifact and the
  publication-gate summary; the contract equals the generated table and passes `tool_contract.check`.
- Metamorphic (P2, not required): a shift of every estimate by c and a permutation of the groups shift mu, the mu
  interval and the shrunken estimates by c and leave tau and its interval unchanged.

Study (A9.6; `docs/dev/hep-statistics-plan/studies/INF-5/coverage2.prereg.json`, `coverage.py`; committed before any
request. It supersedes `coverage.prereg.json`, which is never submitted: its pilot disclosure was incomplete and
softened, review r1 B1; see "Review r1 corrections"): the §7.1 coverage rule (CMB-2 pattern) as stated, no new rule. 30 tests: 6 REML configurations (G = 5, 10
groups with errors 0.5 to 2; tau = 0, 0.5, 2) x {mu mHK interval, tau Q-profile interval} x {68%, 95%}, and one
Bayesian configuration (G = 5, truth from the uniform priors mu in [-5, 5], tau in [0, 3]: prior-predictive coverage
of the equal-tailed credible intervals of mu, tau and theta_1) x 2 levels. m = 30, z_{1-0.05/30} = 2.9352; N = 2200
replicates (68%: N >= 2083 and the binomial-error rule N >= 2176; 95%: N >= 1819). Pass: every coverage >= level -
delta (0.03 at 68%, 0.015 at 95%); a run not ok counts as not covering; more than 2% not ok is inconclusive. The
plug-in Wald coverage is recorded (the "plug-in intervals undercover" statement), not tested. Seeds 202635201 + c
(c = 0..6) and tool seed 202635301 (coverage2; the superseded file had 202635001 + c and 202635101), checked disjoint
on 2026-12-10 from every studies/** file on main and the 46 hepstats/* branches (numbers in use at or above
202618000: 202630000, 202631xxx, 202633xxx, 202635xxx of INF-5 itself, 202636xxx, 202639999). Tier: study (2200 items at about
2 s each, 1.2 core-hours); chunks of 100 items (22 chunks, about 4 minutes each).

Micro-benchmarks and coverage pilots (login node, 2026-12-10, not study seeds; listed in full in the disclosure of
coverage2.prereg.json): REML 0.016-0.08 s per run; 200 replicates per REML configuration (numpy seeds 5000-5199,
all six configurations) gave mu mHK coverage 0.67-0.82 (68%) and 0.93-0.995 (95%; 0.930 at g10-tau2p0, below the
pass line 0.935), tau Q-profile 0.655-0.87 and 0.935-0.98, the plug-in Wald 0.62-0.74 at 68%; a second pilot of
3000 REML runs (1500 each at g10-tau2p0 and g10-tau0p5, numpy seeds 90000-91499) gave mu 0.674/0.940 and
0.697/0.961, tau 0.691/0.942 and 0.695/0.955; Bayesian prior-predictive pilot numpy seeds 1000-1059 (tool seeds
77-136); Bayesian 5000 x 4 draws 1.7 s per run, 60 of 60 prior-predictive runs ok (4000
draws: 20 of 20; 10000 draws: 10 of 10); the eight-group example with seed 11 and 4000 draws gave R-hat 1.011 (failed
as it should; the default became 5000 draws).

## Verification

- Baseline (step 2): Slurm campaigns static-fork (check, FORK) and units-fork (modules, FORK), prepared with the
  HEAD campaigns (brief "Parallelism"); see Batch runs.
- Tests (step 6, login node via lrun, at fc8a5da7b): tests.skills.hep_statistics.test_partial_pooling 21 tests OK
  (73.8 s wall in my run on a loaded login node; the review run gave 28.0 s test time, 44.5 s wall; the batch
  timing from units-head is the one for module_timings.json). A first run before the final edits had 3 failures, all test defects, fixed: the finite-difference
  check of the REML gradient used a one-sided 1e-6 step (now central 1e-5, one-sided second order at 0); the
  tau-not-identified case used groups whose REML maximum was interior with the mocked range (now widely spread
  groups with small errors; both conditions are guards, unreachable in practice: for G >= 2 the REML maximum is
  finite and below T_max, and the KKT failure needs a weakly active boundary with positive curvature, so their
  tests mock the estimator); the incomplete-without-sensitivity case ran 2000 draws and failed convergence
  first (ESS bulk 323 < 400, correctly), now 5000 draws with wider priors so the calibration-not-done path is
  reached. 18 registry and documentation reader modules (cli robustness, reconstruction recipes, applicability
  contracts and tools, capability map, wiring, doc consistency, documented output claims, shipped and reference
  links, skill resources, python compat, reference inventory, cli contract, core stats guide, skill scripts,
  routing tables, ownership): 180 tests OK (619.7 s).
- Light static checks at the working tree: build_applicability_table --check not stale; skill_scripts,
  capability_map, reference_inventory (pre-existing size warnings only), insert_interpreter_guard --check,
  check_wiring --since FORK, check_naming --base (no new findings after renaming mhk_interval to
  hartung_knapp_interval), check_layering, check_instruction_text, measure_entrypoints and tool_contract.py on
  partial_pooling.json all pass. Full static checks run as the campaigns below.
- Login-node verification after the review-r1 fixes (at 5d42ee0c8, review r2 N3): test_partial_pooling with 7 reader
  modules (applicability contracts and tools, doc consistency, documented output claims, reference inventory,
  capability map, reference links) 119 tests OK (154.5 s); the light static checks (as above) all rc 0.
- Full checks (step 7, Slurm): static FORK 3bb3e9403 (job 8337441) and HEAD 5d42ee0c8 (job 8337830) give the same
  status for all 32 checks (30 pass; claude-plugin-validate and codex-plugin-load skip). Modules, 809 in 21 chunks:
  FORK 807 OK, failed test_partial_pooling (absent at FORK, expected) and test_t04_evaluation_tasks
  TimedOutIsIncomplete (known flake, brief; untouched by INF-5; passes at HEAD); HEAD 809 OK. No new failure.
- Study coverage2 (Slurm, 22 chunks, merged counts; `coverage.py verdict --prereg coverage2.prereg.json`): verdict
  pass, 30 of 30 coverages at or above level - delta. Lowest margins: g5-tau2p0 tau 68% 0.656 (line 0.650),
  g10-tau2p0 mu 68% 0.665, g5-tau2p0 mu 95% and tau 95% 0.943 (line 0.935); g10-tau2p0 mu 95% 0.948. Bayesian
  runs failed 8 of 2200 (convergence conditions; counted as not covering). The plug-in Wald interval of mu
  undercovers (0.60-0.73 at 68%, 0.86-0.97 at 95%), as the spec states. Full table: VALIDATION
  HEPSTATS-INF-5-PARTIAL-POOLING; verdict file .hepstats/jobs/INF-5/coverage2.verdict.json.
- 2-h ceph rule, per node (last chunk end; window end): hpa-wn13 16:33:35Z (18:33:35Z), wn14 17:32:39Z (19:32:39Z),
  wn11 17:35:54Z (19:35:54Z), wn17 17:37:12Z (19:37:12Z). No drain event of these nodes on 2026-12-10 at 17:59Z
  (`sacctmgr show event`, `sinfo -R`); the latest window closes at 19:37:12Z.
- Post-verdict readers (18642835f, VALIDATION, matrix row, test wording): readers-final3, 95 modules in 4 chunks,
  95 OK on hpa-wn14 (see Batch runs).
- Content scan of every chunk of every campaign: no NUL bytes, every JSON parses, no truncated module log, no "Failed
  to find font".

## Independent review

- r1 (step 8, fresh context, 2026-12-10, at fc8a5da7b / 18826a512): ACCEPT-CONDITIONAL. Blocking B1: the pilot
  disclosure of coverage.prereg.json was incomplete and softened. Notes N1-N9. Fixed in 5d42ee0c8 (coverage2.prereg.json,
  N1, N2, N4, N5 in the record); see "Review r1 corrections".
- r2 (step 8, fresh context, 2026-12-10, at 8da652e5a): ACCEPT-CONDITIONAL, B1 resolved, no blocking finding.
  Conditions: no new failures FORK vs HEAD, the coverage2 verdict in the record and VALIDATION, the grade and the
  validated regimes after the study (all met above). Notes: N1 stale smoke-test wording (fixed in the post-verdict
  commit), N2 a 154-character docstring line in partial_pooling.py:27 (recorded here, not changed: a script edit
  would make the approved HEAD static check stale; for the next code change), N3 login-node verification (added to
  Verification), N4 throttle (refrozen at 12/12/10), N5 fast-tier time (11.5 s in the batch run, below 60 s), N6
  wording (accepted as written).

## Step 0 default tools

## Test timings and optional modules

| Module | Tests | Time (login node) | Tier |
|---|---|---|---|
| tests.skills.hep_statistics.test_partial_pooling | 21 | 73.8 s (loaded login node); 28.0 s (review r1), 55.3 s (review r2, loaded); 11.5 s in the units-head2 batch run | default (fast tier, below the 60 s budget; the coverage smoke test runs the study script on two items at seeds 7 and 8) |

No optional modules. The coverage study itself runs only as a batch campaign.

## Deferred metamorphic tests

None (T1 is integrated; INF-5 adds its own metamorphic test).

## Batch runs

Prepared with block 5 and add_exclude_wn10.sh (8-node exclude list), not submitted. Code commit fc8a5da7b,
FORK 3bb3e9403. resume.json at .hepstats/jobs/INF-5/resume.json.

| Request | Campaign | Mode | Commit | Kind | Items / chunk | Resources | Max core-h | State |
|---|---|---|---|---|---|---|---|---|
| INF-5-static-fork-2 | static-fork | check | 3bb3e9403 | full | 1 / 1 | 8 CPU, 16000 MB, 2 h | 48 | requested |
| INF-5-static-head-4 | static-head | check | fc8a5da7b | full | 1 / 1 | 8 CPU, 16000 MB, 2 h | 48 | requested |
| INF-5-units-fork-11 | units-fork | modules (809) | 3bb3e9403 | pilot c0000 | 809 / 40 | 1 CPU, 2000 MB, 1 h | 43 | requested |
| INF-5-units-head-12 | units-head | modules (809) | fc8a5da7b | pilot c0000 | 809 / 40 | 1 CPU, 2000 MB, 1 h | 43 | requested |
| INF-5-coverage-13 | coverage | study | fc8a5da7b | pilot c0000 | 2200 / 100 | 1 CPU, 2000 MB, 1 h | 45 | requested |

Superseded, never to be submitted: -1, -3, -5, -7, -9 (plain block-5 requests without the exclude list);
-6, -8, -10 (exclude-list requests that the helper labelled kind full because a request for the campaign
already existed; same config hash and bundle as -11, -12, -13, which carry kind pilot).
After review r1 (code commit 5d42ee0c8; the module list is unchanged):

| Request | Campaign | Mode | Commit | Kind | Items / chunk | Resources | Max core-h | State |
|---|---|---|---|---|---|---|---|---|
| INF-5-static-head2-15 | static-head2 | check | 5d42ee0c8 | full | 1 / 1 | 8 CPU, 16000 MB, 2 h | 48 | requested |
| INF-5-units-head2-17 | units-head2 | modules (809) | 5d42ee0c8 | pilot c0000 | 809 / 40 | 1 CPU, 2000 MB, 1 h | 43 | requested |
| INF-5-coverage2-19 | coverage2 | study (coverage2.prereg.json) | 5d42ee0c8 | pilot c0000 | 2200 / 100 | 1 CPU, 2000 MB, 1 h | 45 | requested |

Still valid: INF-5-static-fork-2 and INF-5-units-fork-11 (FORK unchanged). Superseded: INF-5-static-head-4 and
INF-5-units-head-12 (stale, code changed), INF-5-coverage-13 (withdrawn, review r1 B1), and the plain block-5
requests -14, -16, -18. None of the INF-5 jobs had run (hpa-wn12 drain does not affect them).

Approver decision (review r2 stage): static-fork-2 and static-head2-15 approved. units-fork-11, units-head2-17 and
coverage2-19 rejected on item 6 only (throttle 21/21/22 against the 2026-12-10 ruling: at most 12 for module
campaigns, 10 for studies); refrozen with block 5 and add_exclude_wn10.sh at throttle 12, 12 and 10, bundles
unchanged: INF-5-units-fork-21, INF-5-units-head2-23, INF-5-coverage2-25 (pilots, chunk c0000). Plain block-5
requests -20, -22, -24 superseded. The module list includes tests.core.test_intervals_studies (line 455).

Collected 2026-12-10 (block 7; content scan of records/ and outputs/: no NUL bytes, every JSON parses, no
truncated module log, no "Failed to find font"; `sacctmgr show event` and `sinfo -R` show no drain of wn11, wn13
or wn14 since 00:00Z at 15:06Z):

| Request | Job | Node | Ended (UTC) | Elapsed | Max RSS | Result |
|---|---|---|---|---|---|---|
| static-fork-2 | 8337441_0 | hpa-wn14 | 10:30:47 | 502 s | 1665 MB | checks 30 pass, 2 skip, 0 fail |
| static-head2-15 | 8337830_0 | hpa-wn11 | 10:43:29 | 504 s | 2013 MB | checks 30 pass, 2 skip, 0 fail |
| units-fork-21 c0000 | 8341601_0 | hpa-wn14 | 13:23:56 | 529 s | 266 MB | 40 modules OK |
| units-head2-23 c0000 | 8342155_0 | hpa-wn13 | 14:01:36 | 398 s | 262 MB | 40 modules OK |
| coverage2-25 c0000 | 8340461_0 | hpa-wn14 | 12:34:21 | 101 s | 85 MB | 100 items; runs 100 and failed 0 in each of the 7 configurations (only the run and failure counts were read) |

Static FORK vs HEAD (step 2 vs step 7): the 32 checks have the same status at both commits (30 pass; skip:
claude-plugin-validate, codex-plugin-load); static-fork and static-head2 are closed in the ledger (block 7). The
2-h window after the units pilots (to 15:24Z and 16:02Z) is checked again before their evidence is used.

Full requests for the remaining chunks (block 5 and add_exclude_wn10.sh, 1 CPU, 2000 MB, 1 h; bundles equal the
pilots'): INF-5-units-fork-27 (c0001-c0020, throttle 12), INF-5-units-head2-29 (c0001-c0020, throttle 12),
INF-5-coverage2-31 (c0001-c0021, throttle 10). Plain block-5 requests -26, -28, -30 superseded.

Full campaigns collected (block 7) and closed in the ledger with reasons (2026-12-10T18:03:39Z; block 7 had closed
them on completion):

| Campaign | Jobs | Nodes | Result |
|---|---|---|---|
| static-fork | 8337441 | wn14 | 30 pass, 2 skip |
| static-head2 | 8337830 | wn11 | 30 pass, 2 skip (same statuses) |
| units-fork | 8341601 (c0000), 8342455 (c0001-c0020) | wn11, wn13, wn14 | 807 OK, 2 failed (expected / known flake) |
| units-head2 | 8342155 (c0000), 8342652 (c0001-c0020) | wn11, wn13, wn14, wn17 | 809 OK |
| coverage2 | 8340461 (c0000), 8342290 (c0001-c0021) | wn13, wn14 | 2200 items, verdict pass |

All 64 array tasks COMPLETED, exit 0, one attempt each.

Post-verdict readers (docs and tests changed after the last code commit, at 18642835f): request
INF-5-readers-final-33 (block 5 and add_exclude_wn10.sh; 95 modules in one chunk, 1 CPU, 2000 MB, 1 h, throttle 1;
plain request -32 superseded). List .hepstats/INF-5/readers.list: R3a's readers-final2 list (whole-tree scanners,
VALIDATION path readers, test_batch_privacy, doc readers; tests.core.test_simcal_engine dropped, absent on this
branch) plus test_partial_pooling, test_cli_robustness, test_skill_scripts and test_cosmic_ray_flux; passed as one
`+`-joined token (argparse dry run: parsed, 9 tokens). Login node (lrun) before the freeze: test_partial_pooling,
test_capability_map, test_doc_consistency, test_documented_output_claims, test_reference_inventory,
test_reference_links, test_shipped_links, test_skill_scripts, test_cosmic_ray_flux and
docs.dev.cr-propagation.test_workflow_check: 94 tests OK (259 s).

INF-5-readers-final-33 rejected by the approver on timing only (one chunk of 95 modules, pessimistic sum of
per-module maxima 5531 s, 1.54 h). Refrozen as campaign readers-final2 at 18642835f: the same 95 modules as one
`+`-joined token (.hepstats/INF-5/readers2.list, reordered), 4 chunks of 24/24/24/23 modules balanced by the
per-module maxima of every collected modules log under jobs/ (95 observed; about 1347 s per chunk), throttle 4,
1 CPU, 2000 MB, 1 h, 8-node exclude list. Heavy modules spread: c0000 test_cli_robustness and test_cr_propagation,
c0001 test_tool_contract and test_model_comparison, c0002 test_no_bytecode, c0003 test_batch_privacy. Argparse dry
run per chunk range ([0,24), [24,48), [48,72), [72,95)): parsed, 95 modules, 9 tokens. Request
INF-5-readers-final2-35 (pilot c0000; plain request -34 superseded); the full request for c0001-c0003 follows the
pilot.

readers-final2 pilot c0000 (job 8346505) failed with exit 120 on hpa-wn13 at 22:34:20Z; wn13 was drained for
ceph_write_problem at 22:37:33Z (site cause). readers-final2 closed in the ledger with that reason (23:24:58Z), no
evidence used. Redone under the 2026-12-09 ruling as campaign readers-final3 at 18642835f: identical list, chunk
layout and config (only campaign_dir differs), 8-node exclude list, throttle 4; request INF-5-readers-final3-37
(pilot c0000; plain request -36 superseded), full request for c0001-c0003 after the pilot. The earlier INF-5 chunks
on wn13 ended by 16:33:35Z, more than 2 h before that drain, so they stay valid.

readers-final3 pilot c0000 collected: job 8348191_0 on hpa-wn14, 23:35:30-23:42:50Z (440 s, max RSS 280 MB),
24/24 modules OK; content scan clean (24 module logs complete, JSON parses, no NUL); no drain of wn14 (checked
23:57Z); 2-h window ends 2026-12-11 01:42:50Z. Full request INF-5-readers-final3-39 for c0001-c0003 with the same
configuration (config hash f3f1fbf16e003b27 as the pilot -37, throttle 4, 8-node exclude list, bundle unchanged);
plain request -38 superseded.

readers-final3 collected from the records and state (2026-12-11): all four chunks on hpa-wn14, exit 0, one attempt
each: c0000 job 8348191_0 ended 23:42:50Z (440 s), c0001-c0003 job 8349031_0-2 ended 00:24:51Z, 00:27:34Z,
00:26:34Z (236, 399, 339 s; max RSS 120-346 MB). 95 of 95 modules OK (24/24/24/23), 95 complete module logs, no NUL,
JSON parses, no "Failed to find font". 2-h rule: wn14 windows end 01:42:50Z (c0000) and 02:27:34Z (c0001-c0003); no
wn14 drain at 00:44:49Z (`sacctmgr show event`, `sinfo -R`); the drains of wn13 (22:37:33Z) and wn29 (00:12:36Z) do
not touch this campaign. readers-final3 closed in the ledger with that reason. The post-verdict docs/tests commit
18642835f is verified: no reader failure.

The module list (.hepstats/INF-5/units.list) is all test modules at HEAD; test_partial_pooling is absent at
FORK, so its failure there is expected.

## Open issues

- REML coverage pilots on the login node (corrected after review r1: 200 runs per configuration at numpy seeds
  5000-5199, then 3000 runs, 1500 each at g10-tau2p0 and g10-tau0p5, numpy seeds 90000-91499): the mHK mu interval
  at G = 10, tau = 2 gave 0.930 at 95% (200 runs), below the pass line 0.935, and 0.940 (1500 runs). The design was
  not changed; the verdict comes from the batch study (coverage2), and a fail is a result. The reviewer's estimate:
  P(coverage < 0.935) about 20%.
- r1 N3 resolved after the study: the validated regimes (reml G in {5, 10}, error ratio 4, tau in {0, 0.5, 2};
  bayes only at G = 5, convergence at G = 2-3 with wide tau priors untested) are in the matrix row and VALIDATION.
  The contract's `validated_range` stays empty: its entries are runtime caps (cap, limit, unit), not parameter
  regimes, and a contract edit would make the approved HEAD static check stale. Matrix grade: tested.
- r2 N2 (154-character line, partial_pooling.py:27) is left for the next code change.
- N7 (block 3): merged with CMB-1 the README helper count must read fifty-three.
- N6 (tau posterior quantiles against the quadrature oracle) not added in this round.

## Review r1 corrections

- B1: coverage.prereg.json is superseded by coverage2.prereg.json (same design, new seed base 202635201 / tool seed
  202635301, a complete disclosure of the bayes pilot, both REML coverage pilots with seeds, configurations, run counts
  and values 0.930 and 0.940, and the smoke test at the old study seeds). The old file is unedited and never
  submitted; request INF-5-coverage-13 is withdrawn. The smoke test now uses seeds 7 and 8. The micro-benchmark,
  study and open-issue paragraphs above were corrected (run counts, seeds, the tau = 0.5 configuration, the test
  time, 46 branches).
- N1: the mHK undercoverage regime is stated in the script docstring and the recipe. N2: a Q-profile interval [0, 0]
  carries "degenerate": true and a note; the recipe advises an upper limit near tau = 0. N4: the bayes
  flip-flopping reason now speaks of equal-tailed credible intervals. N5: tau-identified and tau-boundary-kkt are
  guards (Verification). N7 (README count with CMB-1 must become fifty-three) is for block 3.
