# FUP4-REUSE Domain scripts reuse L0-L4 (gate-4 G4 findings)

- Spec: Part B §2.1 G4 (thin domain packages) and §3.1-3.2 (layers L0-L4); source of the items:
  `.hepstats/tmp/gate4-eval/gate4-conditions-0f4aa6111.md`, sections "G4 findings" and "Notes for the orchestrator"
  (user 2026-12-19: "fix Open items recorded at gate 4").
- Branch / FORK: hepstats/fup4-reuse / cb5eef14fbe6e877205a038f02656956565a0c34 (hepstats/integration = main 0.82.0).
- Status: done-ready-for-review (steps 2-7; step 8 is the orchestrator's).

## Current state check
- Ownership: `core/OWNERS.json` `modules.stats` (steward hep-statistics) lists `intervals`, `tail_estimation` and
  `matrix_element`; the three scripts are under `skills/hep-statistics/scripts/` (SKILL.md Owns line: inference,
  intervals, toys; stewardship of `core/stats`). No cross-owner change (A4 #2 not triggered).
- Search: `grep -rn "_solve_segments\|_clopper_pearson\|_cp_large\|_profile_crossing\|profile_interval"` over the
  plugin, and `grep -rln "rare_event_limits\|matrix_element\|point_source\|sky_anisotropy"` over tests, docs/dev,
  examples, skills, core, tools and adapters.
- Found at FORK (line numbers as in the gate-4 file, all confirmed):
  - G4-1 `rare_event_limits.py:651-686` `_profile_crossing`: bracket x1.6, 100-step bisection on `iv.Problem.profile`,
    returning the outer bracket end; `rolke` computed the lower end only when s-hat > 0. `intervals.profile_interval`
    (`core/stats/intervals.py:489`) has the same definition (rise of the profiled NLL by z^2/2, z of `z_level(cl,
    "unified")`), brackets by doubling and bisects to 1e-7 of the step, and treats the POI bound as an end.
  - G4-3 `core/stats/matrix_element.py:541-576`: Brent (`scipy.optimize.brentq`) to `PROFILE_XTOL` = 1e-3 sigma on
    `Problem.profile`; `tests/core/test_matrix_element.py` `test_brent_interval_equals_the_shared_engine` already
    compares it with `intervals.profile_interval` at 68.27 % (one model).
  - G4-5 `point_source.py:599-638` `_solve_segments`: the gate-4 file says no cross-check was verified, but
    `test_point_source.py` already had `test_closed_form_mle` and `test_fit_and_map_agree` (8 positions in total). The
    DOM-7 study `studies/DOM-7/ps_studies.py:170,177` uses `ts_map` (released verdicts).
  - G4-6 `sky_anisotropy.py:667-724`: own continued fraction (400 terms, 1e-14) and 100-step bisection; duplicates
    `tail_estimation.clopper_pearson` (`tail_estimation.py:100`), which `resonance_search.py` and hep-detector's
    `tag_and_probe_efficiency.py` already use. Only caller: `multipole` `interval_fraction_exceed` (sky_anisotropy.py:840).
- Released numbers: no VALIDATION, CHANGELOG, reference or example states a Rolke end, a MEM profile end or a
  sky-anisotropy Clopper-Pearson end; no study script calls `rolke`, `_clopper_pearson` or `profile_interval`
  (`grep` over `docs/dev/hep-statistics-plan/studies/{DOM-1,DOM-5,DOM-7,MOD-8}`). The MOD-8 closure study uses
  `fit(interval=False)`, so it never reaches `profile_interval`.

## Scope
Narrowed per item (A3 step 4 (b)):
- G4-1: change (route through `intervals.profile_interval`).
- G4-6: change (route through `tail_estimation.clopper_pearson`).
- G4-5: no code change; the speed path is needed (measured below); added grid equivalence tests against `fit_ns`.
- G4-3: no code change in `matrix_element.py` (so the FUP4-LAYER import change merges cleanly); fewer fits shown to
  matter (measured below); added an equivalence test over confidence levels. Making it a wrapper that calls the core
  routine needs a tolerance argument in `intervals.profile_interval`, a core API addition (Open issues, O1).
- G4-2, G4-4, G4-7 to G4-12: rulings only (below); no code change.

### Rulings for the other items
| # | Ruling | Why |
|---|---|---|
| G4-2 Yellin max gap / optimum interval and their C_max MC | keep; accepted G4 exception | DOM-5 Deliverables; no L0-L4 routine computes them; seeds via `te.toy_seed`; the registered table is reproduced at run time (TABLE_TOL) |
| G4-4 `matrix_element.closure` toy loop | keep; note | validation helper; each toy needs its own integration points (`Likelihood(seed=...)`), which `te.run` does not provide; seeds follow R2 (`toy_seed(seed, i)`); the MOD-8 closure verdict depends on these streams, so a rewrite would change released toys |
| G4-7 `sky_anisotropy` closed-form a_lm fit and chi2 sf for k = 1, 2, 3 | keep; note | model-specific linear estimator (DOM-1 Deliverable); the chi2 tails are exact closed forms; toys already go through `te.run_model` |
| G4-8 `resonance_search._toy_counts` | keep; note | background-only Poisson draws for BumpHunter and scans, seeded `toy_seed(seed, i)`; the interference intervals use the engine; routing through `te.run` would change released toy streams |
| G4-9 `state_space.toy_pvalue` | keep; note | the loop uses the engine's `toy_seed` and the model-spec generator; fits via `fit_diagnostics.newton_fit`; only the loop is local; moving to `te.run` is not shown number-neutral |
| G4-10 `amplitude_and_angular._hessian` | keep; note | the minimizer and convergence judge are `fit_diagnostics`; the covariance is a plain central difference; DOM-9 stays experimental (bias study open) |
| G4-11 private `intervals._bounded_fit`, `_hessian`, `_Verdict` in oscillation_stats, resonance_search, multi_era_fit | keep; note (O2) | no own minimizer; the risk is coupling to private names; a public name is a core API addition (A4 #3) |
| G4-12 `eft_scan.py` toy loop | keep; note | pre-existing, not a phase-4 addition; DOM-11 acceptance forbids rewriting methods |

## Design
- `rare_event_limits.py`: `_profile_crossing` removed; new `_StrictProfile` (the Problem as `profile_interval` sees
  it: `p`, `poi_bounds`, `profile`; a non-converged conditional fit raises `RareFailed("a profile fit failed at s =
  ...")` as before, where the engine alone would only mark the end unbracketed) and `_rolke_ends` (calls
  `iv.profile_interval(..., "unified", scale)` with the old first step `max(0.5, sqrt(n))`; an unbracketed end raises
  `RareFailed("the Rolke interval end was not bracketed")` as before). `z` from `iv.z_level`; the unused
  `statistics.NormalDist` import and `_ND` are removed. Output fields unchanged (`rolke.threshold` is still z^2).
- `sky_anisotropy.py`: `_clopper_pearson(k, n, cl=0.95)` keeps its name and list return (a test patches it) and calls
  `core.stats.tail_estimation.clopper_pearson`; `_cp_large` removed.
- No applicability condition, ledger item, label, contract, schema, vocabulary or version change. No new file.
- Tests (four-part set where behaviour changed):
  - oracle: the existing closed-form Rolke tests (known, OFF and Gaussian backgrounds, efficiency scaling) unchanged
    and passing; new `test_ends_come_from_the_engine_profile_interval` (one call, unified, ends equal);
    `test_clopper_pearson_is_the_core_interval`; the existing SciPy CP test;
  - coverage: the existing FC-with-toys switch test (`test_toys_switch_to_the_engine_construction`);
  - negative: `test_failed_profile_fit_fails_the_run`, `test_unbracketed_end_fails_the_run` (exit 1, failed); the
    existing fit-failure and rejection tests;
  - label and ledger: unchanged paths, covered by the existing ledger tests (`test_rolke_fit_failure_fails_with_the_ledger`,
    `test_arithmetic_error_is_reported_as_json`);
  - G4-5: `test_map_equals_the_engine_fit_on_a_sky_grid` (192 positions, per-event PSF widths, injected source) and
    `test_map_equals_the_engine_fit_with_energy_rows` (uniform map, energy PDF, free gamma, `best_over_gamma`);
  - G4-3: `test_brent_interval_equals_the_shared_engine_over_levels` (68.27/90/95 %, with and without the profiled
    nuisance; Brent needs at most a third of the engine's conditional fits).

## Verification
- Baseline:
  - static: FORK static campaign reused from FUP4-LAYER (same commit cb5eef14f, same config hash a26641e4f700):
    `$HUB/.hepstats/jobs/FUP4-LAYER/static-fork/` (request FUP4-LAYER-static-fork-2), on the orchestrator's
    instruction (2026-12-19). This package's own request FUP4-REUSE-static-fork-2 was withdrawn before submission
    (FUP4-REUSE-static-fork-1 superseded by it); see `$HUB/.hepstats/jobs/FUP4-REUSE/resume.json`.
  - units (login node, lrun) `$HUB/.hepstats/FUP4-REUSE/baseline/units.txt`: test_rare_event_limits 45 OK,
    test_sky_anisotropy 34 OK, test_point_source 38 OK, tests.core.test_matrix_element 16 OK,
    test_matrix_element_likelihood 13 OK, tests.core.test_asimov_shared 6 OK, hep_measurement.test_anisotropy_ledger 6 OK.
- Equivalence evidence (scripts and outputs in `$HUB/.hepstats/tmp/FUP4-REUSE/`: `grid_evidence.py`, `before.json`
  at FORK, `after.json` at HEAD, `compare.py`, `ps_equiv.py`/`ps_equiv.txt`, `mem_cost*.py`):
  - G4-1 Rolke, 672 inputs (n in {0, 1, 3, 10, 30, 100, 1000}; backgrounds known 0.5, 3, 10, Gaussian 3 +- 1 and
    10 +- 3, OFF 4/tau 2, 40/tau 2, 0/tau 1; efficiencies none, 0.8, 0.8 +- 0.08, 40 of 50; CL 0.6827, 0.9, 0.95):
    7 identical, 665 numeric changes, 0 structural (no interval appears or disappears, no error changes). Max
    absolute 1.19e-4 at an end of 1536.07 (7.7e-8 relative); max relative 1.86e-6 at an end of 0.0725 (absolute
    1.3e-7); 16 of 1344 ends above 1e-7 relative. Against the exact root of the 108 known-background upper ends the
    max relative error is 9.6e-8 before and 4.0e-8 after. Bisection-tolerance level: not an A4 #8 change.
  - G4-6 CP, 188 points (n 1 to 100000; CL 0.6827 to 0.99): 24 identical, max change 9.8e-15 absolute
    (1.4e-11 relative at 4.6e-5); both versions within 2.1e-13 of `scipy.stats.beta.ppf`.
  - G4-5 TS map vs `fit_ns` (HEALPix nside 8 and 16, 768 and 3072 positions, 3030 events with PSF widths 1.5-4 deg and
    a 30-event source): TS within 5.3e-13, n_s within 1.3e-6 (relative above 1); map 0.05 s and 0.25 s against 3.2 s
    and 11.8 s for one engine fit per position (47-61x). The DOM-7 studies evaluate maps per scramble, so the fast
    path stays.
  - G4-3 MEM at the CLI default integration (32 points, 8 replicas; models AFB with and without the profiled
    transfer function, TOP): Brent 7-10 conditional fits, 3.0-3.2 s; `intervals.profile_interval` 52 fits, 15.9-21.4 s;
    ends agree within 1.9e-4 sigma (Brent's xtol is 1e-3 sigma). A `fit` run would take about 5-7 times longer.
  - No released number or verdict changes (Current state check); no sci-fix entry (no wrong behaviour fixed); no
    advisory.
- Tests (login node, lrun; `$HUB/.hepstats/FUP4-REUSE/after/units.txt`): test_rare_event_limits 49 OK (45 + 4),
  test_sky_anisotropy 35 OK (34 + 1), test_point_source 40 OK (38 + 2), tests.core.test_matrix_element 17 OK (16 + 1),
  test_matrix_element_likelihood 13 OK, test_asimov_shared 6 OK, test_anisotropy_ledger 6 OK,
  tests.contracts.test_reconstruction_old_recipes 4 OK, test_core_stats_guide 15 OK, test_cli_input_fuzz 5 OK,
  test_documented_output_claims 5 OK, tests.tools.test_shipped_links 5 OK, test_doc_consistency 10 OK,
  test_reference_links 6 OK. Same results as the FORK baseline for the seven baseline modules; no new failure.
- Full checks (step 7, HEAD before commit = FORK + this diff): `check_naming.py --base BASE_COMMIT` rc 0;
  `ruff check core contracts` and ruff on the six changed Python files clean; mypy (lintenv) "no issues found in 226
  source files"; `check_wiring.py --since FORK`, `skill_scripts.py --check`, `reference_inventory.py --check`,
  `capability_map.py --check`, `check_layering.py`, `check_routing_static.py`, `insert_interpreter_guard.py --check`
  rc 0; append-only CHANGELOG/VALIDATION ok; signed-off sci-fix entries changed since FORK: none; no path join into a
  left-out folder. The static part at HEAD runs as campaign static-head (block 5; Batch runs).
- Targeted-module rule: class 1 = modules naming a changed file (grep for the four script/module names: the ten
  modules above, plus tests.skills.test_cli_robustness); docs readers of CHANGELOG/VALIDATION (the four doc tests
  above). Not run here: tests.skills.test_cli_robustness (176 s; reads the scripts' file names only, the changed
  functions are not on its path) and the whole-tree scanners (test_batch_privacy 506 s and the rest of the brief's
  list); the static-head campaign covers the static checks. If the reviewer wants them, they go into a small units
  campaign.

## Independent review

## Step 0 default tools

## Test timings and optional modules
No new test module. Modules changed: test_rare_event_limits (+4 tests), test_sky_anisotropy (+1), test_point_source
(+2, about 2.4 s), tests.core.test_matrix_element (+1, about 7 s). None needs pyhf or ROOT.

## Deferred metamorphic tests
None (T1 is integrated; no P1 item).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FUP4-REUSE-static-fork-1 | full | cb5eef14f | static-fork | superseded by -2 | - | - | 0 | - | - |
| FUP4-REUSE-static-fork-2 | full | cb5eef14f | static-fork | withdrawn (reuse FUP4-LAYER-static-fork-2) | - | - | 0 | - | - |
| FUP4-REUSE-static-head-3 | full | 3f6347fa5 | static-head | superseded by -4 | - | - | 0 | - | - |
| FUP4-REUSE-static-head-4 | full | 3f6347fa5 | static-head | waiting approval (config 31c115de, bundle 55549728, max 48 core-h) | | | | | |

## Open issues
- O1 (G4-3, recommendation, not blocking): to make `matrix_element.profile_interval` a thin wrapper of the shared
  routine without 5x the fits, add an optional absolute tolerance (for example `xtol=None`, default unchanged and
  byte-identical) to `intervals.profile_interval` / `_crossing`. That is a core API addition (CORE_VERSION minor,
  A4 #3), so it is left for the user. Options: (a) keep Brent as now (recommended until a core change is planned);
  (b) add the argument in a later package (about 25 fits instead of 52, ends within 1e-3 sigma).
- O2 (G4-11, note): domain scripts use private `intervals._bounded_fit`, `_hessian` and `_Verdict`; public names
  would also be a core API addition (A4 #3).
- O3 (2026-12-19, review r1 B1; A4 #8 STOP, waiting for a decision). The G4-1 claims above ("0 structural", "no
  status changes", "same failure messages", "no released number or verdict changes") do not hold outside the
  record's grid. On the reviewer's grid (3465 inputs: n to 1e5, b to 5000, sigma_eff/eff to 0.6, binomial 1/1 and
  1/100, CL 0.5 to 0.9999999; scripts `.hepstats/tmp/review-fup4-reuse/scripts/`), commit 3f6347fa5 gives 29 status
  flips against FORK, 7 of them FORK-printed results that now crash. Root cause, present at FORK:
  `rare_event_limits.py` binomial term `math.log1p(-e)` at e = 1 (the e bound) raises; the engine's other probe
  points change which inputs reach it. Work done, NOT committed (in the worktree; evidence in
  `.hepstats/tmp/FUP4-REUSE/r2/`):
  - sci-fix candidate: NLL = +inf at e >= 1 when m > k; the e upper bound 1 - 1e-9 when m > k (1 when k = m);
    a ModelEvaluationError in the fit on the data or in a profile fit becomes RareFailed (failed JSON, exit 1);
    a conditional fit that fails is refitted once from the nearest converged conditional fit
    (`Problem.profile(start=...)`), fits that converge at once are untouched; 3 new tests (e = 1 oracle, large n with
    binomial efficiency and CL 0.9999, ModelEvaluationError negative), module 52 tests OK.
  - with the engine route (G4-1 as committed) plus that fix: crashes 0; still 4 ok -> failed flips, all binomial
    1/1 (e on its bound, the e*s direction flat): [n 5, OFF 0/tau 1, CL 0.95] (profile at s = 0 starts at b = 0:
    invalid_domain), [n 20 and 100, OFF 0/tau 1, CL 0.999], [n 1e5, OFF 200/tau 0.5, CL 0.9999999]
    (boundary_not_a_minimum at the engine's probe points); 125 failed -> ok (not yet verified against a profile scan).
  - option B evaluated (scratch copy only): FORK's own bracketing (`_profile_crossing`) plus the same fix: 0 ok ->
    failed flips, all 2975 FORK-ok results byte-identical, 120 failed -> ok, 5 crash -> ok; failure messages change
    in 228 failing cases (the retry).
  - Options: (A) engine route plus fix, accept the 4 degenerate flips (A4 #8, needs the user), verify the 125
    recoveries; (B) recommended: keep the own bracketing for G4-1 (record G4-1 as a kept exception like G4-3: the
    engine's probe sequence has no growth or tolerance argument, adding one is A4 #3), commit only the sci-fix, verify
    the 120 recoveries against a fine profile scan, register the sci-fix (maintenance.md; advisory only if a released
    printed result changes: FORK-ok outputs are byte-identical under B); (C) add a probe-growth/tolerance argument to
    `intervals.profile_interval` (core API, CORE_VERSION minor, A4 #3).
