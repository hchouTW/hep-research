# FUP4-REUSE Domain scripts reuse L0-L4 (gate-4 G4 findings)

- Spec: Part B §2.1 G4 (thin domain packages) and §3.1-3.2 (layers L0-L4); source of the items:
  `.hepstats/tmp/gate4-eval/gate4-conditions-0f4aa6111.md`, sections "G4 findings" and "Notes for the orchestrator"
  (user 2026-12-19: "fix Open items recorded at gate 4").
- Branch / FORK: hepstats/fup4-reuse / cb5eef14fbe6e877205a038f02656956565a0c34 (hepstats/integration = main 0.82.0).
- Status: done-ready-for-integration r6 (review r1 B1: option B, 2026-12-19; review r2 B1/S2-S4 handled and O5 fixed on
  the user's decision, 2026-12-20; review r3 B1 (toys path) and S1-S4 handled, 2026-12-20; step 8 is the
  orchestrator's; review r4 ACCEPT-COND, condition C1-r4 handled 2026-12-20; review r5 ACCEPT-COND, C1-r5 documentation handled 2026-12-20). ROLKE-UNBOUNDED-END is graded C2 D2,
  below the S1 minimum C3 D2: open item O8 for the maintainer.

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
- G4-1: kept exception (decision option B after review r1 B1): rolke keeps its own bracketing; routing the ends
  through `intervals.profile_interval` changed which conditional fits run and turned results into failures (O3).
  Three defects found on the way are fixed as ledger entries: robust-fix ROLKE-BINOMIAL-EDGE (S4), sci-fix
  ROLKE-PROFILE-REFIT (S2) and, on the user's decision of 2026-12-20, sci-fix ROLKE-UNBOUNDED-END (S1, advisory
  SFA-2026-088; O5).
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
- `rare_event_limits.py` (commits 71aaea907, 0e5a9b658, 8ecafc14c; r2: e6443bd54, 05a43881f, 6aa804626): `_profile_crossing` stays (x1.6 growth,
  bisection, the outer bracket end; FORK code). New `_Profile` wraps `Problem.profile` for both ends:
  - robust-fix ROLKE-BINOMIAL-EDGE: with a binomial efficiency and m > k the NLL is +inf at e >= 1 (its limit; FORK
    raised ValueError in `log1p(-1)`), the e bound is 1 - 1e-9 when m > k (1 when k = m; at 1 the fits reported
    invalid_domain), its start is min(k / m, bound) (r2 S3: k / m > 1 - 1e-9 was rejected, exit 2), and a
    `ModelEvaluationError` in the fit on the data or a profile fit is `RareFailed` (failed JSON, exit 1), never a
    traceback;
  - sci-fix ROLKE-PROFILE-REFIT: a conditional fit that fails from the global fit is refitted from the two converged
    conditional fits nearest in s; it is used only when both refits converge and agree in NLL to `REFIT_AGREE` =
    1e-10 relative to the refits' own NLL (r2 S2; it was the failed fit's NLL, +inf for invalid_domain), else the
    run fails as before ("a profile fit failed at s = ..."). A fit that converges at once is never refitted;
  - sci-fix ROLKE-UNBOUNDED-END (S1): `RolkeSetup.limit_at_infinite_s` gives, for a Gaussian efficiency, the limit
    of the profile NLL as s -> infinity (the fit with e fixed at its mean, s and b free, plus (mean / width)^2 / 2);
    when 2 (limit - NLL_min) < z^2 rolke raises `RareFailed` "the Rolke interval end was not bracketed: the
    interval is unbounded on the upper side" with `fields` {"unbounded": {side, parameter, limit_2_delta_nll,
    threshold}}, printed in the failed JSON. A second guard after the crossings (`RolkeSetup.internal_bound`,
    `ON_BOUND` = 1) fails an end where e is within 1e-9 of its lower bound 1e-9 (side, parameter, value, bound). The
    upper bound 1 - 1e-9 and b = 0 are not internal ends (the binomial NLL tends to +inf at e -> 1; b >= 0 is the
    likelihood's own bound; flagging e at 1 - 1e-9 failed 45 finite probe intervals). The contract's failure state
    "an interval end was not bracketed" (exit 1) covers it; no contract change.
  `z` and `_ND = NormalDist()` as at FORK. Output fields unchanged.
- `sky_anisotropy.py`: `_clopper_pearson(k, n, cl=0.95)` keeps its name and list return (a test patches it) and calls
  `core.stats.tail_estimation.clopper_pearson`; `_cp_large` removed.
- No applicability condition, label, contract, schema, vocabulary or version change. New file: advisory
  `docs/evidence/advisories/SFA-2026-088.json`. Three sci-fix ledger entries (unsigned, changelog unreleased), see
  Verification.
- Tests (four-part set where behaviour changed):
  - oracle: the existing closed-form Rolke tests (known, OFF and Gaussian backgrounds, efficiency scaling) unchanged
    and passing; `test_refitted_ends_against_sympy_stats_likelihood` (sympy.stats densities, symbolic),
    `test_refitted_ends_match_the_closed_form_profile` (closed form, ends and 200 inside points),
    `test_binomial_efficiency_at_one_is_infinite_nll`, `test_large_n_binomial_efficiency_and_high_cl` (n up to 1e5,
    40 of 50 and 8 of 10, CL up to 0.9999); `test_clopper_pearson_is_the_core_interval`; the existing SciPy CP test;
  - coverage: the existing FC-with-toys switch test (`test_toys_switch_to_the_engine_construction`);
  - negative: `test_failed_profile_fit_fails_the_run` (refits fail too: still failed, exit 1),
    `test_large_n_edge_case_is_json_not_a_traceback` (CLI), `test_model_evaluation_error_is_a_structured_failure`,
    `test_lower_end_on_the_bound_is_zero`, `test_failed_conditional_fit_is_refitted_from_the_nearest` (refit path
    used, ends equal the unmocked run, no refit in a normal run); the existing fit-failure and rejection tests;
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
  - G4-1 Rolke, corrected after review r1 B1 (the 672-input grid of commit 3f6347fa5 was too narrow: n <= 1000,
    CL <= 0.95). Reviewer's grid, 3465 inputs (n up to 100000, CL 0.5 to 0.9999999, binomial 1 of 1 and 1 of 100;
    scripts `$HUB/.hepstats/tmp/FUP4-REUSE/r2/rolke_grid.py`, `cmp.py`; outputs FORK
    `$HUB/.hepstats/tmp/review-fup4-reuse/before.json`, head `r2/final.json` (= `r2/headC.json`)): ok -> ok 2975,
    all byte-identical; failed -> failed 375; failed -> ok 110; traceback -> failed JSON 5; ok -> failed 0;
    anything -> traceback 0. [Corrected in r2, see Verification r3: this check of the 110 recoveries
    (`r2/verify_recoveries.py`) used the core fitter and its bound e >= 1e-9, so it reproduced the bound's ends;
    74 of the 110 were set by the bound.] Each of the 110 recoveries was checked against a fine profile scan with
    warm-started conditional fits (`r2/recoveriesC.json`): 2 Delta NLL at each end equals z^2 to 1e-4 relative. The
    single-refit variant (120 recoveries, `r2/recoveries.json`) had one that disagreed (n 30000, OFF 4/tau 2, 1 of
    1, CL 0.9999999: 28.3819 against 28.3740); the committed two-refit rule keeps it failed. The engine route with
    the edge fix (`$HUB/.hepstats/tmp/FUP4-REUSE/engine-route-plus-fix.py`) left 4 ok -> failed (O3).
  - G4-6 CP, 188 points (n 1 to 100000; CL 0.6827 to 0.99): 24 identical, max change 9.8e-15 absolute
    (1.4e-11 relative at 4.6e-5); both versions within 2.1e-13 of `scipy.stats.beta.ppf`.
  - G4-5 TS map vs `fit_ns` (HEALPix nside 8 and 16, 768 and 3072 positions, 3030 events with PSF widths 1.5-4 deg and
    a 30-event source): TS within 5.3e-13, n_s within 1.3e-6 (relative above 1); map 0.05 s and 0.25 s against 3.2 s
    and 11.8 s for one engine fit per position (47-61x). The DOM-7 studies evaluate maps per scramble, so the fast
    path stays.
  - G4-3 MEM at the CLI default integration (32 points, 8 replicas; models AFB with and without the profiled
    transfer function, TOP): Brent 7-10 conditional fits, 3.0-3.2 s; `intervals.profile_interval` 52 fits, 15.9-21.4 s;
    ends agree within 1.9e-4 sigma (Brent's xtol is 1e-3 sigma). A `fit` run would take about 5-7 times longer.
  - [r1 text; superseded by Verification r3 for the counts and the S1 entry.] No released number changes: every
    interval printed at FORK is byte-identical. Released status changes in two
    entries (docs/evidence/sci-fixes.json, VALIDATION HEPSTATS-FUP4-REUSE-R1): ROLKE-BINOMIAL-EDGE (S4, C1 D2;
    traceback -> failed JSON; S4 needs no advisory) and ROLKE-PROFILE-REFIT (S2, C2 D2; failed -> interval). Per
    docs/maintenance.md an S2 entry needs an advisory or an `advisory_waiver`; it carries a waiver, reason "changes
    only the status of rolke runs that ended failed with no interval", like earlier entries whose only change was the
    status of input that produced no result. The waiver is unsigned, for the maintainer's confirmation.
  - Parent records (D2): the evidence test file at the fix copied into a `git archive` export of the parent with the
    parent's tests folder. Edge, parent 71aaea907: 3 of 4 tests error with the defect (ValueError, traceback without
    JSON, uncaught ModelEvaluationError), 1 passes on both; refit, parent 0e5a9b658: 3 of 3 error (RareFailed, no
    interval). All pass at the fix. Logs: `$HUB/.hepstats/tmp/FUP4-REUSE/split/{edge,refit}-{parent,fix}*.txt`.
- Tests (login node, lrun; `$HUB/.hepstats/FUP4-REUSE/after/units.txt`, r1 head; the r2 rerun: Verification r2
  below): test_rare_event_limits 49 OK (45 + 4),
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
- Verification r2 (after review r1 B1, at the head of the ledger commit; `$HUB/.hepstats/FUP4-REUSE/after-r2/units.txt`):
  test_rare_event_limits 54 OK, test_sky_anisotropy 35 OK, test_point_source 40 OK, tests.core.test_matrix_element
  17 OK, tests.tools.test_scifix_ledger 23 OK, test_documented_output_claims 5 OK, tests.tools.test_shipped_links 5 OK,
  tests.tools.test_run_required_backends 6 OK, test_doc_consistency 10 OK, test_reference_links 6 OK;
  `tools/scifix_ledger.py report` passed (no ROLKE entry below the minimum); ruff (core, contracts, changed files)
  clean; mypy no issues in 226 files; `check_naming.py` rc 0; `check_wiring.py --since FORK`, `check_layering.py`,
  `skill_scripts.py --check`, `reference_inventory.py --check` rc 0; CHANGELOG and VALIDATION: no line removed
  against FORK; sci-fixes.json: no FORK entry changed, 2 new entries, neither signed. Static part at the new head:
  campaign static-head2 (Batch runs).
- Verification r3 (after review r2, 2026-12-20; VALIDATION HEPSTATS-FUP4-REUSE-R2; scripts and outputs in
  `$HUB/.hepstats/tmp/FUP4-REUSE/r3/`, `r4/`, `r5/`; the reviewer's scripts in `$HUB/.hepstats/tmp/review-fup4-reuse-r2/scripts/`):
  - grid 3465 against FORK: ok -> ok 2941 byte-identical; ok -> failed 34 (unbounded; 23 printed at FORK, 11
    not_used); failed -> failed 471 (227 now say unbounded; r3 S2 correction); failed -> incomplete 14 (refit; ends in not_used, none printed on the grid); traceback ->
    failed JSON 5; 0 tracebacks. Probe 486: ok -> ok 243 byte-identical; ok -> failed 2 (unbounded, both printed at
    FORK: n 100000, b 10 +- 5, efficiency 0.99 +- 0.5, CL 1 - 1e-6 and 1 - 1e-9); traceback -> result 45 (k / m >
    1 - 1e-9; reviewer's scan to 9.1e-8); traceback -> failed JSON 90; failed -> printed interval 1 (r3 S2
    correction, it was recorded as incomplete: n 50, b 10 +- 5, efficiency 1.0 +- 0.1, CL 1 - 1e-9 -> [0, 146.96], a
    refit, within 5.9e-8 of the reviewer's scan, not bound-set); failed -> failed 24 (18 now say unbounded).
  - Every one of the 36 FORK-ok -> failed flips is set by the bound: the reviewer's independent scan
    (`r5/verify_emin.py`, its e bound as a parameter) gives an upper end that grows 1000-fold between e bounds 1e-9
    and 1e-12 (`r5/vscale_*.json`); 6 of them were not even at the bound's value at FORK (the fitter stopped short),
    so only the s -> infinity limit, not a bound test, catches them. No flip that is not bound-set: no blocker.
  - The analytic limit criterion against the reviewer's scan over all grid inputs with a Gaussian efficiency
    (`r4/sinf.py`, `r4/sinf.json`): flags the 34 bound-set ones and none of the 664 with a finite end; none within
    0.05 of z^2. For efficiency means >= 0.5 the profile is at most its limit for every s >= s-hat, so a flagged run
    has no finite crossing; for smaller means a finite first crossing could exist while the set {2 Delta NLL <= z^2}
    still reaches infinity, and failing is then the honest answer (none on the grid or probe).
  - The 14 refit recoveries against the reviewer's independent scan (`r5/verify.json`): lower ends to 1.1e-6, upper
    ends to 1.5e-5 relative in s (2 of 14 above 1e-5: n 1000, b 0 and 0.1, 1 of 1, CL 0.999; core fitter tolerance on
    the flat upper profile, review r2 S4). 22 recoveries of the first fix with 1 of 1 trials stay failed (their
    refits agree to about 1e-5, not 1e-10; `r3/lost_gaps.txt`); their ends were up to 1.4e-3 off in s.
  - Ledger: ROLKE-BINOMIAL-EDGE follow-up e6443bd54; ROLKE-PROFILE-REFIT follow-ups 05a43881f, d06353993 (counts,
    title, note and advisory_waiver corrected: no printed number changes on the grid, 14 runs failed -> incomplete;
    reworded after r3 S2, see Verification r4); new
    ROLKE-UNBOUNDED-END (S1, C3 D2: sympy.stats symbolic and SciPy independent implementation, invariant, a negative
    control emulating the pre-fix code; parent d06353993, fix 6aa804626, follow-up 64a87f2d4; unsigned, needs the
    maintainer's sign-off before the next minor release). Advisory SFA-2026-088 (S1, introduced 0.82.0 at 33dc21362,
    open range, fixed_commit 6aa804626; SFA-2026-086/-087 are taken by fup4-bench and fup4-dom9, 088 is unused on
    every branch and worktree). `tools/scifix_advisories.py check` passed (80 advisories); `scifix_ledger.py
    report` passed, no ROLKE entry below the minimum, ROLKE-UNBOUNDED-END listed as unsigned S1.
  - Parent records (D2) on `git archive` exports with the head test file: see VALIDATION HEPSTATS-FUP4-REUSE-R2 and
    `$HUB/.hepstats/tmp/FUP4-REUSE/r3/*-parent.txt`, `r5/*-parent.txt`.
  - Units at the head (login node, lrun; `$HUB/.hepstats/FUP4-REUSE/after-r3/units.txt`): test_rare_event_limits 64
    OK, test_sky_anisotropy 35 OK, test_point_source 40 OK, tests.core.test_matrix_element 17 OK,
    tests.tools.test_scifix_ledger 23 OK, tests.tools.test_scifix_advisories 32 OK (after registering SFA-2026-088 in
    `tests/tools/fixtures/advisory_matrix.json` and the outputs-only sets of the test, as fup4-bench did for 086;
    these lines will need a union with 086/087 at integration), test_scifix_schemas 3 OK,
    test_documented_output_claims 5 OK, test_doc_consistency 10 OK, test_reference_links 6 OK,
    tests.tools.test_shipped_links 5 OK, tests.tools.test_run_required_backends 6 OK. ruff (core, contracts, changed
    files) clean; mypy no issues in 226 files; check_wiring --since FORK, check_layering, skill_scripts --check,
    reference_inventory --check, capability_map --check rc 0; scifix_advisories check passed; check_naming --base FORK rc 0;
    CHANGELOG and VALIDATION: no line removed against FORK; sci-fixes.json: no FORK entry changed, 3 new, none signed.
- Verification r4 (after review r3, 2026-12-20; VALIDATION HEPSTATS-FUP4-REUSE-R3; scripts and outputs in
  `$HUB/.hepstats/tmp/FUP4-REUSE/r6/`; fix a456cc3fd):
  - B1-r3 (orchestrator ruling: option (a) concerns the asymptotic interval). Without toys the run fails as
    unbounded, as at r3. With toys the Feldman-Cousins result and its status are kept; `rolke.upper` is null with
    the `unbounded` block (or `end_beyond_bound` / `limit_not_evaluated`), and that end is not scanned. Toys
    arguments reach the engine, so plug-in without `--theta-gen` is rc 2 again. The reviewer's three runs at head:
    conditional-fixed-aux rc 0 ok [0, 0], unconditional-prior rc 3 incomplete [0, 50], plug-in rc 2 rejected, as
    at FORK, plus the marker.
  - Toys against FORK (`r6/toys_cmp.py`, the reviewer's 3 runs plus an own grid of 80 at seeds 918273 + i): 65
    byte-identical; 7 same status and result with only the marker; 10 FORK failed in the upper scan (a profile fit
    at s 1.1e4 to 1e9, for an end that does not exist, each unbounded without toys) and now give the calibrated
    result (3 ok, 3 incomplete) or the engine's input error (4 plug-in, rc 2); 1 differs only in
    `engine.fit_diagnostics.toy` (binomial 40 of 50: 4 more failed toy fits, same rows), bisected to
    ROLKE-BINOMIAL-EDGE 0e5a9b658 (O9). The 10 FORK-failed toys runs that now give a result are a status change
    outside "FORK-ok unchanged". The orchestrator accepted it (2026-12-20, do not reproduce FORK's failure). It is
    recorded in the ledger note, SFA-2026-088 (observables, remedy), CHANGELOG and VALIDATION HEPSTATS-FUP4-REUSE-R4,
    with the 10 inputs. The FC construction code is unchanged.
  - S4-r3: the second guard reports `end_beyond_bound` (not bracketed), not "unbounded"; a Gaussian-efficiency run
    whose limit fit does not converge fails (`limit_not_evaluated`). Grid 3465 and probe 486 at a456cc3fd are
    byte-identical to the r5 head outputs: neither branch fires, and the r3 table against FORK stands.
  - S1-r3: the SciPy test asserts exit code and status first (parent: assertion, exit 0) and is counted as
    behavioral (transcribed NLL). ROLKE-UNBOUNDED-END: C2 D2 (O8). S2-r3 and S3-r3: VALIDATION R3 corrections; the
    ROLKE-PROFILE-REFIT waiver and title reworded; the advisory's trigger, bias backgrounds and observables (toys
    `rolke.upper`) corrected.
  - Checks at the r4 head (login node, lrun; `$HUB/.hepstats/FUP4-REUSE/after-r4/units.txt`): the twelve targeted
    modules OK (test_rare_event_limits 67, sky 35, point_source 40, matrix_element 17, scifix_ledger 23,
    scifix_advisories 32, scifix_schemas 3, documented_output_claims 5, doc_consistency 10, reference_links 6,
    shipped_links 5, run_required_backends 6); ruff clean; mypy no issues in 226 files; check_naming --base FORK rc 0;
    check_wiring --since FORK, check_layering, skill_scripts, reference_inventory, capability_map rc 0;
    scifix_advisories check passed (80); scifix_ledger report passed, ROLKE-UNBOUNDED-END listed below the minimum
    (C2D2 < C3D2) and unsigned; CHANGELOG and VALIDATION: no line removed against FORK; sci-fixes.json: no FORK entry
    changed, 3 new, none signed.
- Verification r5 (after review r4 ACCEPT-COND, 2026-12-20; VALIDATION HEPSTATS-FUP4-REUSE-R5; scripts and
  outputs in `$HUB/.hepstats/tmp/FUP4-REUSE/r7/` and the reviewer's `.../review-fup4-reuse-r4/`):
  - C1-r4: the toys-path result change of ROLKE-BINOMIAL-EDGE (0e5a9b658) is its own sci-fix, ROLKE-BINOMIAL-TOYS
    (S2, C2 D2: a sympy.stats oracle for the toy fit n' 1, 19 of 20, b 1, which raised at FORK, and the reviewer's
    repro as a behavioral test; both fail by assertion at 71aaea907 and pass at 0e5a9b658). Advisory SFA-2026-089
    (S2, introduced 0.82.0 at 33dc21362, fixed_commit 0e5a9b658; 089 is unused on every branch and worktree). The
    reviewer's 54-run table and the repro are in VALIDATION R5. The R3/R4 wording ("Only ... reaches the toy fits",
    "Not changed") is corrected there and in the ROLKE-UNBOUNDED-END and ROLKE-BINOMIAL-EDGE notes and O9.
  - Nit: a ModelEvaluationError in `limit_at_infinite_s` gives NaN (`limit_not_evaluated`), with a test (b3a5067c7).
- Verification r6 (after review r5 ACCEPT-COND, 2026-12-20; VALIDATION HEPSTATS-FUP4-REUSE-R6): C1-r5
  documentation only (ROLKE-BINOMIAL-TOYS gaps and title, SFA-2026-089 summary and remedy, CHANGELOG, O9, new O10);
  the CHANGELOG count includes the 6 traceback -> failed JSON runs; the `limit_not_evaluated` reason and message say
  "could not be evaluated" (test adjusted). No other code change.
- Targeted-module rule: class 1 = modules naming a changed file (grep for the four script/module names: the ten
  modules above, plus tests.skills.test_cli_robustness); docs readers of CHANGELOG/VALIDATION (the four doc tests
  above). Not run here: tests.skills.test_cli_robustness (176 s; reads the scripts' file names only, the changed
  functions are not on its path) and the whole-tree scanners (test_batch_privacy 506 s and the rest of the brief's
  list); the static-head campaign covers the static checks. If the reviewer wants them, they go into a small units
  campaign.

## Independent review

## Step 0 default tools

## Test timings and optional modules
No new test module. Modules changed: test_rare_event_limits (70 tests at r5, about 75 s under load; the sympy.stats limit
oracle about 20 s, the other sympy oracle about 2 s), tests.tools.test_scifix_advisories (fixture entry for SFA-2026-088), test_sky_anisotropy (+1), test_point_source
(+2, about 2.4 s), tests.core.test_matrix_element (+1, about 7 s). None needs pyhf or ROOT.

## Deferred metamorphic tests
None (T1 is integrated; no P1 item).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FUP4-REUSE-static-fork-1 | full | cb5eef14f | static-fork | superseded by -2 | - | - | 0 | - | - |
| FUP4-REUSE-static-fork-2 | full | cb5eef14f | static-fork | withdrawn (reuse FUP4-LAYER-static-fork-2) | - | - | 0 | - | - |
| FUP4-REUSE-static-head-3 | full | 3f6347fa5 | static-head | superseded by -4 | - | - | 0 | - | - |
| FUP4-REUSE-static-head-4 | full | 3f6347fa5 | static-head | approved and submitted; superseded evidence (head moved for review r1 B1) (config 31c115de, bundle 55549728) | | | | - | - |
| FUP4-REUSE-static-head2-5 | full | 2b97117d0 | static-head2 | superseded by -6 | - | - | 0 | - | - |
| FUP4-REUSE-static-head2-6 | full | 2b97117d0 | static-head2 | superseded before submission (head moved for review r2) | - | - | 0 | - | - |
| FUP4-REUSE-static-head3-7 | full | aee949aa5 | static-head3 | superseded by -8 | - | - | 0 | - | - |
| FUP4-REUSE-static-head3-8 | full | aee949aa5 | static-head3 | superseded before submission (head moved for review r3) | - | - | 0 | - | - |
| FUP4-REUSE-static-head4-9 | full | 7d8525dbb | static-head4 | superseded by -10 | - | - | 0 | - | - |
| FUP4-REUSE-static-head4-10 | full | 7d8525dbb | static-head4 | superseded before submission (docs changed: accepted toys status change) | - | - | 0 | - | - |
| FUP4-REUSE-static-head5-11 | full | 670e4832d | static-head5 | superseded by -12 | - | - | 0 | - | - |
| FUP4-REUSE-static-head5-12 | full | 670e4832d | static-head5 | superseded before submission (review r4 C1) | - | - | 0 | - | - |
| FUP4-REUSE-static-head6-13 | full | 6782f7075 | static-head6 | superseded by -14 | - | - | 0 | - | - |
| FUP4-REUSE-static-head6-14 | full | 6782f7075 | static-head6 | superseded before submission (review r5 C1) | - | - | 0 | - | - |
| FUP4-REUSE-static-head7-15 | full | 09ad26342 | static-head7 | superseded by -16 (plain block-5 request, replaced by the add_exclude_wn11 request) | - | - | 0 | - | - |
| FUP4-REUSE-static-head7-16 | full (check) | 09ad26342 | static-head7 | s001 (config e60fe399, bundle 26d3e786) | 8624196_0 | done (hpa-wn05, 781 s, COMPLETED) | 1.74 | complete, 1/1 (closed 2026-12-20T07:10:43Z) | 31 pass, 0 fail, 2 skip; check by check equal to FUP4-LAYER-static-fork-2 (33 of 33: the same 31 pass, the same 2 skip, claude-plugin-validate and codex-plugin-load); content scan of the 19 campaign files: no NUL byte, no truncated log, no font error, all JSON parse, stderr empty; record git_commit 09ad26342 |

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
  - Resolution (orchestrator, 2026-12-19): option B. G4-1 is a kept exception (reason: the engine route turns 4
    degenerate binomial 1-of-1 results into failures; `intervals.profile_interval` has no growth or tolerance
    argument). The root-cause fix is committed as robust-fix ROLKE-BINOMIAL-EDGE (0e5a9b658) and sci-fix
    ROLKE-PROFILE-REFIT (8ecafc14c, tightened to two agreeing refits after the recovery check); claims corrected in
    the Scope, Design and Verification sections, CHANGELOG (own Unreleased entry rewritten) and VALIDATION (appended
    section HEPSTATS-FUP4-REUSE-R1; the earlier section is unchanged, as append-only requires).
- O4 (open, with O1; core API addition, A4 #3, not this package): option C of O3 = a growth or tolerance argument in
  `intervals.profile_interval` / `_crossing` (CORE_VERSION minor). With it, G4-1 (rolke) and G4-3
  (`matrix_element.profile_interval`) could become thin wrappers of the shared engine; rolke would still need the
  refit rule of ROLKE-PROFILE-REFIT and its own failure messages. Re-check on the 3465-input grid before any switch.
- N1 (review r1, note): `tail_estimation.clopper_pearson` raises TailError for n = 0 or CL outside (0, 1);
  `sky_anisotropy._clopper_pearson(k, toys)` is reached only under `if toys:` with `--toys` checked to [1, MAX_TOYS]
  (SkyError otherwise) and the default CL 0.95, so the error is unreachable from the CLI.
- O5 (2026-12-20, review r2 B1; resolved by user decision "fix it", option (a)): with a Gaussian efficiency rolke
  printed an upper end set by the fit's bound e >= 1e-9 where the likelihood has none (23 printed intervals and 11
  not_used ends on the review grid, at FORK and release 0.82.0; e.g. `--n 0 --b 50 --efficiency 0.5 --sigma-eff 0.3
  --cl 0.95` -> [0, 5.32e8]). Cause: e -> 0 costs only (mean / width)^2 / 2 in NLL, so 2 Delta NLL may stay below
  z^2 for every s, and the crossing search then stops where e reaches its bound. Options were (a) fail / flag
  unbounded with an S1 sci-fix and advisory, (b) report the upper end as +inf, (c) keep and document; the user chose
  (a): sci-fix ROLKE-UNBOUNDED-END, advisory SFA-2026-088 (Design, Verification r3). The 23 inputs printed at FORK,
  all with efficiency 0.5 +- 0.3: (n 0, b 50, CL 0.95); (n 0, b 5000, CL 0.95); (n 0, OFF 200/tau 0.5, CL 0.95); (n 1,
  b 5000, CL 0.95); (n 1, OFF 200/tau 0.5, CL 0.95); (n 2, b 50, CL 0.95); (n 2, b 5000, CL 0.95); (n 2, OFF 200/tau
  0.5, CL 0.95); (n 5, b 50, CL 0.95); (n 5, b 5000, CL 0.95); (n 5, OFF 200/tau 0.5, CL 0.95); (n 20, b 50, CL 0.95);
  (n 20, b 5000, CL 0.95); (n 20, OFF 200/tau 0.5, CL 0.95); (n 100, b 5000, CL 0.95); (n 100, OFF 200/tau 0.5, CL
  0.95); (n 1000, b 5000, CL 0.95); (n 30000, OFF 200/tau 0.5, CL 0.95); (n 100, b 5000, CL 0.999); (n 100, OFF
  200/tau 0.5, CL 0.999); (n 1000, b 5000, CL 0.999); (n 100, b 5000, CL 0.9999999); (n 1000, b 5000, CL
  0.9999999) (full list with
  the 11 not_used ones:
  `$HUB/.hepstats/tmp/FUP4-REUSE/r5/flips.json`, with FORK outputs in `flips_fork.json`).
- O8 (open, for the maintainer's sign-off; review r3 S1): ROLKE-UNBOUNDED-END (S1) is graded C2 D2, below the S1
  minimum C3 D2. The only independent oracle kind is the sympy.stats densities; the SciPy test minimises an NLL
  written in the test (transcribed formula) and is counted as behavioral. The Rolke, Lopez, Conrad 2005 paper
  (hepstats:S30) is held as abstract and metadata only and could not be read offline, so no equation of it is cited.
  To reach C3: a located equation of that paper, or a third-party profile-likelihood implementation, as a second
  independent kind.
- O9 (note, review r3 toys check): with toys and a binomial efficiency (k < m), the toy fits use the row bound
  e <= 1 - 1e-9 of the observed k of m (ROLKE-BINOMIAL-EDGE). 1 of 83 toys runs shows 4 more toy fits, all failed
  at a boundary (boundary_not_a_minimum), in `engine.fit_diagnostics.toy`, with identical rows and interval; the
  likely cause is a toy with k' = m fitted against that bound (not traced further). Corrected after review r4 C1:
  "Not changed" held for that run only. For k / m close to 1 the same change of the model changes toys results.
  At FORK toy fits that stepped onto e = 1 raised and were counted as failed toys; they now converge, so rows,
  status and, in one run, the interval change. This is now sci-fix ROLKE-BINOMIAL-TOYS (S2, SFA-2026-089; accepted
  by the orchestrator 2026-12-20; VALIDATION HEPSTATS-FUP4-REUSE-R5). Corrected after review r5 C1 (VALIDATION
  R6): the fix is partial. At k / m of 0.98 and above, the toy fits with n' <= b and k' near m that raised at FORK
  partly still fail. They stop at the internal bound e = 1 - 1e-9 (boundary_not_a_minimum) although the minimum is
  interior (n' 1, 49 of 50, b 1: (0, 0.98)), so the earlier "not the e = 1 defect" was wrong: it is a fitter
  limitation of the same origin. Fewer fail than at FORK (50 of 49 seed 123457: 68 -> 60; 200 of 197 seed 55501:
  97 -> 94). The failures are flagged and the runs stay incomplete. Remedy: O10.
- O10 (**done 2026-12-26** by sci-fix ROLKE-BINOMIAL-EFFICIENCY-COORDINATE: the efficiency is fitted in its logit; a start at
  k' / m does not help; orchestrator ruling 2026-12-20): binomial toy fits with k' near m and n' <= b stop
  at the internal bound e = 1 - 1e-9 although the minimum is interior. A start or refit of e at k' / m for binomial
  toys (rolke's model or toy generator) would remove these failed toys. That would change toys results (fewer
  failed toys, statuses), so it is a sci-fix for its own package. Not done here.
- O6 (open, pre-existing, not this package): the core fitter's tolerance on very flat profiles. Two FORK-ok inputs (1
  of 1 trials, OFF 200 / tau 0.5, n 30000 and 100000, CL 0.9999999) carry not_used ends about 500 times below an
  independent scan's (finite: e about 7e-7 there, not bound-set); FORK-ok printed ends differ from an independent scan
  by up to 1.2e-2 relative (n 1000, OFF 200 / tau 0.5, 1 of 100, CL 95 %; review r2 S4). A tighter conditional-fit
  tolerance in rolke or in `intervals.Problem.profile` would change released numbers (A4 #8) and is for the
  orchestrator to decide. Also pre-existing: a known b = 0 is fixed at 1e-3 (`b0 = max(b, 1e-3)`), which shifts
  lower ends near 0 slightly (review r2 note).
- O7 (**done 2026-12-26**, same fix; note, review r2 S3): inputs such as 9999 of 10000 trials at n 3 end as "the fit on the data failed
  (boundary_not_a_minimum)" (failed JSON; FORK: a traceback): a limit of the core fitter at e near 1, not a wrong
  number.
