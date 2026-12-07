# R7a Numerical-guard core: generalize `fit_diagnostics.py` and `_caps.py`; multistart, KKT second-order conditions, Hessian rules

- Spec: Part B §3.7, §4 R7 (phase-1 part), §7.4 (fault classes without the toy harness), §2.3 C3 (task edition v10.16)
- Branch / FORK: hepstats/r7a / bd0d795e4e42aab6c436d2ad12fc0177ee8dc906
- Status: done (closed). Step-8 review: 9 findings, all resolved. Re-review: A–G2, resolved or recorded.
  Verification review: READY TO MERGE; its five non-blocking items resolved (tests, docstring, record and appended
  CHANGELOG/VALIDATION only; code unchanged since 57c958acd). units-head3 at 25aa72a55: 148/148 modules identical to
  FORK. Step 9: sci-fix ISOTOPE-FRACTION-TRAPPED-START and advisory SFA-2026-069; step 10 final checks pass
  (Verification).

## Current state check

- Search commands (worktree `plugins/hep-research`):
  `rg -n 'fit_diagnostics|boundary_kkt|newton_fit|EDM_TOL|FitLog' --glob '!docs/dev/**'`;
  `rg -n '_caps\.' core skills --glob '*.py'`; `rg -n 'MAX_MEAN' core skills`;
  `rg -n 'template_fit|_fit_yields_full|_fit_bb' skills core`; `grep -n 'sobol\|n_starts\|basin' core/simcal/fit.py`;
  `grep -n 'kkt\|_verdict\|EDM_MAX' skills/hep-statistics/scripts/covariance_fit.py`;
  `grep -n 'fit_diagnostics\|kkt\|EDM_TOL' skills/hep-statistics/scripts/modulation_series_fit.py`;
  `grep -n 'identif' docs/dev/hep-statistics-plan/R6a-design.md contracts/schemas/*.json`; `grep -n CONTRACTS_VERSION contracts/__init__.py` (worktree and `$IT`: 3.30.0).
- Existing implementations found:
  - `core/stats/fit_diagnostics.py` (190 lines at FORK): `newton_fit` (damped Newton, numerical derivatives,
    h = 1e-4 max(1, |x|)), `_verdict` (finite NLL, Cholesky of the free Hessian, EDM <= 1e-5; reasons invalid_domain,
    invalid_domain_nearby, hessian_not_positive_definite, gradient_not_small, max_iterations, line_search_stalled),
    `boundary_kkt` (first-order sign test only, lower bound only), `FitLog`. No eigenvalue analysis, no condition
    number, no second-order boundary test, no multistart, no identifiability scan.
  - Consumers of `fit_diagnostics`: `core/stats/likelihood_limits.py` (`_glob_from` at mu = 0: conditional fit plus
    `boundary_kkt`; `_fit_summary`), `skills/hep-statistics/scripts/propagation_fit.py` (`boundary_kkt`, `newton_fit`
    with max_iter = 0 as a judge), hep-detector `calorimeter_resolution.py` `_minimize` (newton_fit, reads ok, reasons,
    x, edm, iterations), `adapters/pyhf-combine/assets/backend_comparison.py` (`core.log.summary()["observed"]`),
    `examples/pbar-r2-setup1/r2_driver.py` (propagation_fit internals, own `boundary_kkt_failed` reason),
    `examples/bc-usine-reproduction/run.py`, `result_artifact.py` (copies `fit_diagnostics`), `roofit_fit_check.py`
    (own block, does not import the module).
  - `core/stats/_caps.py`: `exceed` (overridable validated-range caps), `report`, `timed_range`; the non-overridable
    caps (Poisson mean `_poisson.MAX_MEAN`, toy counts) are plain raises in each module (`likelihood_limits.py` 5x
    `if ... > MAX_MEAN: raise LikelihoodError(...)`, `poisson_diagnostics.py`).
  - Multistart: `core/simcal/fit.py` `find_extremum` (scrambled Sobol `sobol_starts`, `n_starts(d) = max(2d, 16)`,
    segment barrier tau_bar = max(0.1, 4 sigma_noise) in -2 ln L, ties tau_tie, flags multimodal/tie; NumPy/SciPy);
    `template_fit._fit_bb` (three starts, replace only when deeper by BB_START_MARGIN = 0.05 ln L, SFA-2026-063);
    `propagation_fit.py` restart cap.
  - `covariance_fit.py` bounds path: L-BFGS-B, active set pinned, first-order KKT step test (1e-5 scale step),
    `_verdict` on the parameters off their bounds (strict-complementarity second order implicitly); no weakly-active
    full-Hessian test. `modulation_series_fit.py`: own verdict, any parameter on a bound is not converged (no KKT).
  - hep-measurement `isotope_fraction.py fit_bin` (line 199-200 at FORK): naive fit, then
    `template_fit._fit_yields_full(..., "bb", [max(v, 1.0) for v in y0])` from one start, bypassing `_fit_bb`.
  - hep-detector `charge_confusion_rate.py`: own rate scan (`_bb_maximum`, SCAN_R grid + golden section + polish),
    not affected by the trapped start (CHARGECONF-TEMPLATE-MAXIMUM evidence).
  - Statistical-result contract: no `identified` field anywhere (`ext_statistical_result*.json`, validate.py).
  - R6a design (`R6a-design.md` §5.1): plans the ledger overlay as `ext_statistical_result_v3_31.json` at the
    contracts version R6b releases with (`LEDGER_FROM`), ledger `source` value `numerical-guard`; the
    `boundary-minimum` ledger item is R7b's/R6b's. Nothing about `identified`.
- Differences from the spec's "Current state": §3.7 is accurate on `fit_diagnostics` (EDM_TOL 1e-5, positive-definite
  Hessian, `boundary_kkt`); `boundary_kkt` is lower-bound only (callers flip the function for upper bounds). The
  numerical Hessian's rounding floor (about 1e-6 to 1e-5 relative at h = 1e-4) means an exactly degenerate pair of
  parameters factorizes and converges at FORK (found by the two-POI contour probe) — the spec's "zero eigenvalues"
  need a noise-aware tolerance, not a fixed one. `modulation_series_fit.py` does not use `fit_diagnostics` (its bound
  rule is conservative), so R7a cannot change CRFLUX-R4.

## Scope

As specified for phase 1, narrowed where the spec assigns the rest to later packages:
- In: Hessian rules, second-order boundary conditions, multistart and identifiability scan in `fit_diagnostics.py`;
  `_caps.refuse` for non-overridable caps; the consumers whose verdicts the A5.2 row names, where the change is the
  numerical-guard rule itself (`likelihood_limits.py` at mu = 0, `covariance_fit.py` active bounds,
  `isotope_fraction.py` single start — the SFA-2026-063 bypass, found to be a live escape); the `identified` result
  field (contracts 3.31.0, pre-approved); the §7.4 fault classes that need no toy harness run on the existing tools,
  with the escapes listed (phase-1 gate condition).
- Out (R7b): fixing the remaining escapes E1, E2 and the not-exercised risks below; the `boundary-minimum` ledger
  item (R6b/R7b); routing every engine's verdict through `fit_diagnostics` (simcal, modulation_series_fit,
  propagation_fit keep their own rules); the R2-dependent fault classes. Out (R7c): `optimizer.noise` generalization.
- Recommendation recorded under "auto continue": keep the interior verdict's status rule unchanged (Cholesky decides
  converged/failed; the eigenvalues only add reasons or the warning `hessian_ill_conditioned`), so no interior fit
  that converged at FORK fails after R7a. A stricter rule (fail on a numerically singular Hessian) would change
  many tools' statuses at once and belongs with the per-tool profile-interval switch in R7b.

## Design

Files and interfaces:
- `core/stats/fit_diagnostics.py` (standard library only):
  - `hessian_report(hess, noise=None)`: eigenvalues (Jacobi, `_linalg.jacobi_eigh`) of the unit-diagonal form
    D^-1/2 H D^-1/2 (unit-invariant; raw matrix when a diagonal entry <= 0); classes positive-definite,
    ill-conditioned (cond > COND_MAX = 1e6 [Proposal]; 1e8 before step 8), singular (|lambda| <= max(ZERO_EIG_REL =
    1e-9 [Proposal] x largest, NOISE_FACTOR = 3 [Proposal] x the largest scaled entry of the measured noise |H(h) -
    H(2h)|, `_fd_noise`; before step 8: 10 x the worst case 4 eps |f| / (h_i h_j))), indefinite; null vectors in
    original coordinates.
  - `_verdict`: unchanged status; on a Cholesky failure adds `hessian_negative_eigenvalue` (indefinite) or
    `hessian_singular`; a converged fit with class ill-conditioned or singular gets warning `hessian_ill_conditioned`.
    `FitResult` gains `warnings`, `hessian` (defaults, positional construction unchanged); `as_dict` adds them when
    present; `FitLog.summary()` adds `warnings` per context only when non-empty.
  - `boundary_minimum(f, x, index, bound, free=None, *, upper, scale, tol, edm_tol, free_verified) -> BoundaryResult`
    (after step 8: index, bound, upper, scale may be lists for several bounds, checked jointly: the strict ones stay
    on their bounds, the weak ones W with the free F need the Hessian positive definite, or H_FF positive definite
    and the Schur complement over W copositive, `_copositive` by Kaplan's criterion on its unit-diagonal form; bound
    step 1e-4 max(1, |bound|) / min(scale, 1); the text below is the first version, one bound):
    `boundary_kkt` first (unchanged function); one-sided H_bb and second-order one-sided derivative d2 from the
    feasible side (step 1e-4 max(1, |bound|)); weakly active iff d2 <= max(sqrt(2 edm_tol max(H_bb, 0)), tol x
    max(scale, 1)) (the drop the unconstrained quadratic could still give is within the EDM tolerance); strict: free
    block positive definite (skipped with free_verified when the caller's conditional fit verdict already judged it);
    weak: full Hessian (free block central, cross terms one-sided in the bound, central in the free coordinate)
    positive definite; Cholesky failure + indefinite -> `boundary_second_order_violated`; + singular ->
    `boundary_hessian_singular`, needs_profile_scan; Cholesky ok but singular within noise -> ok with warning
    `boundary_hessian_singular`, needs_profile_scan.
  - `profile_scan(f, x_hat, index, lo, hi, *, points=21, flat_dnll=FLAT_DELTA_NLL=0.5 [Proposal])`: profile by warm-started
    newton_fit; identified True if the rise reaches flat_dnll, False if not, None if an inner fit failed or f is
    undefined at a grid point. After step 8: only converged points count (failed ones None), the rise is measured
    from the lowest converged point, `below_x_hat` and a note when the profile falls below f(x_hat).
  - `n_starts(d) = max(2d, 16)`, `start_points(box, n, seed)` (Halton + seeded Cranley-Patterson shift, <= 25 dims),
    `multistart(f, starts, *, fit, barrier=0.05, tie=0.005, segment_points=19) -> MultistartResult` (basins by the
    straight-segment barrier without profiling, lowest basin, lexicographic tie-break, flags multimodal/tie,
    `no_start_converged`).
- `core/stats/_caps.py`: `FIXED_KINDS` and `refuse(name, value, cap, error, message, kind)` (always raises, names the
  kind); `likelihood_limits.py` routes its five Poisson-mean refusals through it (message text appended).
- `core/stats/likelihood_limits.py` `_glob_from`: `boundary_minimum(..., free_verified=True)` replaces `boundary_kkt`;
  events `boundary_kkt_ok` (kept), `boundary_weakly_active`, `boundary_hessian_singular`; failure reason from
  `bm.reasons[0]`; `_fit_summary` criterion text extended.
- `skills/hep-statistics/scripts/covariance_fit.py`: after the active set settles, one `boundary_minimum` call over all
  active bounds in scaled coordinates (NLL = chi2 / 2, free_verified=True; per bound before step 8); not ok ->
  CovFitError (exit 1) naming every bound.
- `skills/hep-measurement/scripts/isotope_fraction.py` (hep-measurement; Q3 pre-approval): `fit_bin` calls
  `template_fit._fit_bb(data, m, mc, [max(v, 1.0) for v in y0])` (first candidate identical to the old single fit, so
  untrapped results are bit for bit unchanged); `main` adds a warning per bin whose outcome is
  `converged-at-boundary` or `covariance-warning`.
- Contract (contracts 3.31.0, pre-approved; next free minor after `$IT`'s 3.30.0): overlay
  `contracts/schemas/ext_statistical_result_v3_31.json` (`identified` boolean; `identifiability` {method
  profile-scan|prior-width, flat_dnll > 0, parameters, flat_parameters, note}); `validate.py` `IDENTIFIED_FROM =
  "3.31.0"`, overlay applied natively from it or with --strict, `_identifiability_rules`: identified false without
  identifiability.method -> unresolved `stats.identifiability_untyped`, and (step 8) identified false beside a
  numeric point estimate or error in results (a parameter of interest, or a key matching `POINT_ESTIMATE_KEY`:
  best_fit*, *_hat, *_err, *_error, *_uncertainty) -> unresolved `stats.unidentified_point_estimate`;
  `result_artifact.py` copies both fields;
  `CONTRACTS_VERSION` 3.31.0 with a history entry; current fixtures (143 + the eic fixture), the four shipped
  templates/examples, `contracts/vocab/core.json` `contracts_version`, the six `make_artifacts.py` CONTRACTS constants
  and the two version-asserting tests moved to 3.31.0, as the 3.30.0 bump did. Schema diff (the only schema change):
  new file; no base-schema or vocabulary edit; no artifact label (spec: "no new artifact label").
- Applicability conditions (§3.5): none declared here (R6b migrates declarations). Ledger items (§3.6): none written
  in R7a; `boundary_minimum`'s result (regime, reasons) is the evidence R7b/R6b will write as `boundary-minimum`
  with `source: numerical-guard`.
- Test plan (four-part set): `tests/core/test_numerical_guards.py` (oracles, negative benchmarks, propagation,
  Hypothesis property, metamorphic invariances, fixed caps, contract field); `tests/core/test_fault_injection.py`
  (§7.4 table on the tools; escapes as expected failures).

Changed verdicts (condition of the pre-approval: tool, input, old -> new, reason):

| Tool | Input | Old verdict | New verdict | Reason |
|---|---|---|---|---|
| hep-measurement `isotope_fraction.py fit` (per-bin `fit_bin`) | SFA-2026-063 toys (5e5, 1e-2, 4), (1e6, 1e-2, 1), (1e6, 5e-2, 1), (1e6, 5e-2, 4) as two isotopes | rate 1.37e-6 / 6.8e-7 / 6.9e-7 / 6.6e-7, outcome covariance-warning / covariance-warning / converged / converged, status ok (-4.2 / -7.7 / -32.0 / -28.5 sigma from the oracle) | 6.870e-3 / 9.958e-3 / 5.041e-2 / 4.760e-2, outcome converged (within 0.03 sigma) | single Barlow-Beeston start bypassed SFA-2026-063's three starts |
| `isotope_fraction.py fit` | two isotopes of equal mass 8.39 GeV (example config, no nuisances) | status ok, warnings: only the MC-tails warning | status ok, warning "bin 1: the fit is converged-at-boundary; its Hessian fraction errors are unreliable ..." | outcome other than converged now warned, as template_fit._overall and charge_confusion_rate |
| `likelihood_limits.py contour` | s1 = s2 in both bins (n 92/64, b 60/50) | status incomplete, `fit_diagnostics.observed` without warnings | status incomplete, `observed.warnings = {"hessian_ill_conditioned": 1}` | exactly flat direction factorized on rounding noise |
| `likelihood_limits.py` shape/contour fits, `covariance_fit.py` bounded fits, `calorimeter_resolution.py --shape-fit`, `backend_comparison.py` | any failed fit with a non-positive-definite Hessian | reasons [hessian_not_positive_definite, ...] | reasons add hessian_negative_eigenvalue or hessian_singular | refined reason (status unchanged) |
| `likelihood_limits.py` (`mu = 0`), `covariance_fit.py` (active bound) | weakly active bound with an indefinite full Hessian | ok | failed (`boundary_second_order_violated`; covariance_fit exit 1) | second-order KKT. In likelihood_limits not reachable when every mean is affine in the parameters (signal strength, normal `background_norm`, linear shapes: the NLL is convex, Hessian positive semidefinite); reachable in principle with `signal_norm` or log-normal constraints, no case found (sweep below). The first version said "zero cross term": false (review finding 5, p3 cross term about 3); corrected in VALIDATION HEPSTATS-R7A-GUARDS-REVIEW |
| `covariance_fit.py fit` (step 8) | plugin model m = [1 - 1.5 a b, a, b], y = 0, unit covariance, bounds a, b >= 0, start (0, 0) (review p5) | ok at (0, 0), chi2 1.0 (FORK and the first R7a version: each bound passes alone) | exit 1, "parameters on their bounds (0 at 0, 1 at 0) are not a valid boundary minimum (boundary_second_order_violated ...)" | joint second-order test; the true minimum a = b = (2/9)^(1/2) has chi2 8/9 |
| `likelihood_limits.py shape-limit`, `shape-gof` (step 8 sweep) | 10 of 36 synthetic runs with `mu = 0` weakly active (n near b, or a signal small against the background's fluctuation) | `fit_diagnostics.events` without it | event `boundary_weakly_active` | the second-order regime is now reported; status unchanged |
| `likelihood_limits.py shape-limit` (step 8 sweep) | one bin n = 411, b = 420.5, s = 0.0179, nuisances background_norm 0.01 and signal_norm 0.05 | ok, no warning | ok, `observed.warnings = {"hessian_ill_conditioned": 1}` | the h = 1e-4 step cannot resolve mu's curvature: finite-difference 4.5e-5 against the true 7.8e-7 (the h and 2h estimates differ by 100%); the Hessian error of mu at FORK was rounding noise |
| `likelihood_limits.py contour` (step 8 sweep) | bins n 16/10, b 13.3/14.6, s1 6.5518/0.3783, s2 13.3146/0.7717 | failed (exit 1), reasons hessian_not_positive_definite, max_iterations | failed (exit 1), reasons add hessian_singular | refined reason |
| hep-detector `calorimeter_resolution.py --shape-fit` | shipped example `resolution-shape.example.json` | minimizer.calls 257 | minimizer.calls 297; every fit value identical | the verdict evaluates the Hessian a second time at 2h (noise estimate) |
| `propagation_fit.py` and the examples that call it (`pbar-r2-setup1/r2_driver.py`, `pbar-dm-search/p2_likelihood.py`, `propagation-fit`, `bc-propagation-fit`, `bc-usine-reproduction`) | any failed fit with a non-positive-definite Hessian (`propagation_fit.py:1662` copies `res.reasons`) | reasons [hessian_not_positive_definite, ...] | reasons add hessian_negative_eigenvalue or hessian_singular | refined reason (review finding 8); status unchanged; not run in the sweep (their module tests run in the units campaigns) |
| `fit_diagnostics.newton_fit` (re-review A, decided) | 1e6 + (x0^2 + x1^2 + 1.98 x0 x1) / 2 (reviewer p1, correlation 0.99 at abs(f) = 1e6) | FORK: converged, no warning; after step 8: converged, positive-definite, no warning | converged, class singular, warning `hessian_ill_conditioned` | smallest eigenvalue 0.01 below 3x one evaluation's rounding (eps 1e6 / h^2 = 0.022): not resolved by the finite differences. Widened (verification review): the warning fires when the unit-diagonal smallest eigenvalue is below about 3 eps max(1, abs(f)) / h^2; `newton_fit` from (0.3, -0.2), correlations 0.5/0.8/0.9/0.95/0.99: at abs(f) = 1e6 it warns from 0.95 (0.5-0.9 clean), at 1e7 for every correlation from 0.5 (0.99 failed); after step 8 (fe87fa21d) only 0.9 and 0.95 at 1e7 warned, none at 1e6; abs(f) 1 and 1e3: no warning anywhere. Status equals FORK's in every case (converged; 0.99 at 1e7 failed on all three) |
| `fit_diagnostics` verdict (re-review A) | exactly flat direction, rank 2 in 3 dimensions, random scales and point, abs(f) = 1e3 and 1e6 (400 draws, probe q4) | after step 8: 1 of 200 and 3 of 200 classed positive-definite, no warning | always singular: failed (hessian_singular) or converged with `hessian_ill_conditioned` | noise floor at one evaluation's rounding |
| reviewer inputs, `likelihood_limits.py shape-limit` (n, b about 1e4, s 20-50, background_norm sigma 0.01; p4/p6) | first R7a version: `observed.warnings {"hessian_ill_conditioned": 2}` (FORK: none) | no warning, as FORK | the false singular class from the worst-case noise bound (review finding 1) is gone |

No other verdict changed in the tests run or in the step-8 FORK-vs-HEAD sweep (Verification). `backend_comparison.py`
(pyhf adapter) shares the `FitLog` summary change but was not run (pyhf is not installed on the login node).
CRFLUX-R3 and CRFLUX-R4 hold (Verification).

## Verification

- Baseline: static `run_all_checks.py --part static --no-cli --jobs 2` -> `$HUB/.hepstats/R7a/baseline/check-run-2026-12-07T020439Z.json`: 30 pass, 2 skip (--no-cli), 0 fail. Caveat: this run overlapped with the first edits of `fit_diagnostics.py` and `likelihood_limits.py` (started before them, finished after); its result equals R4's final static result at the same fork tree (30/2/0), so it is kept. Units (45 modules of `$HUB/.hepstats/R7a/units-local.list`, 181 s by `module_timings.json`, run with `lrun` on the clean FORK tree with the edits stashed) -> `$HUB/.hepstats/R7a/baseline/units.txt`: 700 tests OK, 31 skipped (176 s). Modules above the 300 s login-node budget (148 modules of `units-job.list`, about 2,900 s by `module_timings.json`): Slurm campaign at FORK, see Batch runs.
- Tests: `tests/core/test_numerical_guards.py` 20 tests OK (about 1.1 s; Hypothesis present); `tests/core/test_fault_injection.py` 12 tests: 10 OK, 2 expected failures (E1, E2), about 3.4 s. The two "fixed in R7a" isotope tests fail on the FORK version of `isotope_fraction.py` (checked by restoring it: rate 1.37e-6 against oracle 6.89e-3; no warning) and pass after. Development runs: `test_covariance_fit`, `test_modulation_series_fit_t2`, `test_isotope_fraction` 64 tests OK (2 skipped, 138 s); CRFLUX-R3 `r3_campaign.py data` (50.8 s): all eight tolerance rows pass with the recorded values (`$HUB/.hepstats/R7a/crflux-r3/after`); CRFLUX-R4 golden joint form (`C90PerBin.test_joint_form_is_unchanged`) passes.
- Full checks (after): `run_all_checks.py --part static --no-cli --jobs 2` -> `$HUB/.hepstats/R7a/after/check-run-2026-12-07T023428Z.json`: 29 pass, 2 skip, 1 fail (`naming`: `FLAT_DNLL`, "dnll resolves in no vocabulary layer", a new name of this package); renamed to `FLAT_DELTA_NLL` (naming only) and `tools/check_naming.py` rerun: pass, no new findings (`$HUB/.hepstats/R7a/after/naming.json`); every other check as at baseline. Units after (the same 45 modules plus the two new ones) -> `$HUB/.hepstats/R7a/after/units.txt`: 732 tests OK, 31 skipped, 2 expected failures (203 s) = baseline's 700 plus the 32 new tests; no baseline test changed outcome. A3.1 step-7 checks: `check_wiring.py --since FORK` no findings; `skill_scripts.py --check` and `reference_inventory.py --check` ok after regeneration (line numbers in `core-stats-commands.md` moved); `capability_map.py --check` ok; `check_routing_static.py` ok; `measure_entrypoints.py --no-cli` ok (hep-statistics quick load 21,402 bytes, SKILL.md 11,368: unchanged, SKILL.md and the guide not edited); `check_layering.py` ok; `check_instruction_text.py` no findings; `insert_interpreter_guard.py --check` fails only on `adapters/geant4/assets/g4sim_simcal_eval.py`, untouched by R7a (pre-existing at FORK); append-only (CHANGELOG, VALIDATION: additions only; no pre-existing docs/dev record edited); signed-off sci-fix entries: none changed; path-join: none. Targeted modules above the login-node budget (148 modules, Slurm, see Batch runs): 148/148 OK at FORK and at c5f281a0c, identical per module (same test counts and status lines; 3,077 tests each side). No module fails only at HEAD, and none fails on either side, so there is nothing to set against the gate-0 baseline failures. The campaign ran before the `FLAT_DELTA_NLL` rename (naming only); the step-10 final rerun covers HEAD 9b82b9e9f or later. The units-head campaign was prepared at c5f281a0c, before the `FLAT_DELTA_NLL` rename (naming only, same behavior).

- Step 8 rework (login node, Python 3.13.18):
  - Static `run_all_checks.py --part static --no-cli --jobs 2` -> `$HUB/.hepstats/R7a/after2/check-run-2026-12-07T030912Z.json`: 30 pass, 2 skip, 0 fail.
  - Units: the 45 local modules plus the two new ones -> `$HUB/.hepstats/R7a/review/units.txt`: 742 tests OK, 31 skipped, 2 expected failures (187 s). That is baseline 700 plus 42 new tests (`test_numerical_guards` 25, `test_fault_injection` 17).
  - CRFLUX-R3 `r3_campaign.py data` (52.8 s, `$HUB/.hepstats/R7a/review/crflux-r3/out`): identical to the recorded run in all 596 fields except wall and CPU time.
  - CRFLUX-R4: `modulation_series_fit.py` does not import the changed code; `test_modulation_series_fit_t2` runs in the units-head2 campaign.
  - FORK-vs-HEAD verdict sweep (`$HUB/.hepstats/R7a/review/sweep2.jsonl`, 46 runs; inputs written by `make_docs.py` in the scratch copy, synthetic, seed 20261207): no status or exit code changed; the remaining differences are the rows of the changed-verdict table.
  - A3.1 checks: `check_wiring --since FORK`: no findings. `reference_inventory`, `skill_scripts`: ok after regeneration. `check_layering`: ok. `check_instruction_text`: no findings. `measure_entrypoints`: ok, hep-statistics quick load 21,402 bytes, unchanged.
  - The 148 job modules at HEAD d9eb57638: campaign units-head2 (Batch runs).
- Re-review rework (login node, Python 3.13.18), at code commit 57c958acd and docs commit 25aa72a55:
  - Units: the 45 local modules plus the two new ones -> `$HUB/.hepstats/R7a/rr/units.txt`: 745 tests OK, 31 skipped, 2 expected failures (185 s). That is baseline 700 plus 45 new tests (`test_numerical_guards` 28, `test_fault_injection` 17).
  - FORK-vs-HEAD sweep at 57c958acd (`$HUB/.hepstats/R7a/review/sweep3/`):
    - kept with it: inputs (`docs/`), `make_docs.py`, `compare.py`, `HEAD`, and `sweep.jsonl`;
    - inputs are identical to the step-8 sweep's;
    - 46 runs, no status or exit code changed, the same differences as the step-8 sweep (the changed-verdict table).
  - CRFLUX-R3 `r3_campaign.py data` at 57c958acd (`$HUB/.hepstats/R7a/review/crflux-r3-final/out`, 53 s; the commit is stamped in `crflux-r3-final/HEAD`, 57c958acdd2a680f7e1392b99219624e93369436): identical to the recorded run in all 596 fields except wall and CPU time. The step-8 sweep and R3 outputs (`sweep2.jsonl`, `review/crflux-r3/out`) predate the final step-8 code (re-review B) and are superseded by these.
  - Static checks at 25aa72a55: `run_all_checks.py --part static --no-cli --jobs 2` -> `$HUB/.hepstats/R7a/after3/check-run-2026-12-07T033755Z.json`: 30 pass, 2 skip, 0 fail. `check_wiring --since FORK`: no findings. `check_layering`: ok. `measure_entrypoints`: ok, hep-statistics quick load 21,402 bytes.
  - The 148 job modules at the final commit 25aa72a55: campaign units-head3 (Batch runs).
- Step 10 (final; login node, lrun, Python 3.13.18), after the verification-review items and step 9; code unchanged
  since 57c958acd:
  - Static `run_all_checks.py --part static --no-cli --jobs 2` -> `$HUB/.hepstats/R7a/final/check-run-2026-12-07T040317Z.json`: 30 pass, 2 skip, 0 fail. `check_naming.py --base BASE_COMMIT`: exit 0.
  - Units: the 45 local modules plus `test_numerical_guards`, `test_fault_injection` and `tests.tools.test_shipped_links` -> `$HUB/.hepstats/R7a/final/units.txt`: 751 tests OK, 31 skipped, 2 expected failures (227 s): the re-review's 745 plus the new F test and the 5 tests of `test_shipped_links`. `test_numerical_guards`: 29 tests OK.
  - Step-9 modules: `tests.tools.test_scifix_ledger`, `test_scifix_advisories`, `test_scifix_schemas`, `test_capability_map` -> `$HUB/.hepstats/R7a/final/scifix-units.txt`: 76 tests OK (7.4 s). `scifix_advisories.py check`: passed, no problems or warnings. `scifix_ledger.py report`: passed; ISOTOPE-FRACTION-TRAPPED-START listed under `below_minimum` (C2D3 against C3D2) and `unsigned_s1`.
  - A3.1 step-7 checks: append-only (CHANGELOG, VALIDATION): ok; signed-off sci-fix entries changed since FORK: none; path join into left-out folders: none; `check_wiring --since FORK`, `capability_map --check`, `reference_inventory --check`, `skill_scripts --check`, `check_layering`, `check_instruction_text`, `check_routing_static`: all exit 0.
  - The 148 job modules: units-head3 at 25aa72a55, identical to FORK per module (Batch runs).

## Independent review

Step 8 (orchestrator's fresh-context reviewer, 2026-12-07): not ready to merge, 9 findings. Probes p1-p6 in
`/var/tmp/hepstats-59527/r7a-review/`. Each finding and how it was resolved:
1. BLOCKING. The Hessian zero tolerance was about 40 times too large: 10 times the worst case 4 eps |f| / h^2.
   - Effect: well-conditioned Hessians at large |f| were classed singular with `hessian_ill_conditioned` (p1: |f| = 1e6, min eigenvalue 0.5, tolerance 0.887; p4/p6: shape-limit with n, b near 1e4 warned twice, FORK not at all). The ill-conditioned class could not be reached.
   - Fixed: the noise is measured as |H(h) - H(2h)| (`_fd_noise`), NOISE_FACTOR 3, COND_MAX 1e6 (the resolution of a numerical Hessian at h = 1e-4). p1: every case positive-definite, tolerance 0.0087 at |f| = 1e6. A 1e-6 ridge is now ill-conditioned (test).
   - Consumers rerun FORK against HEAD (sweep: `likelihood_limits` shape-limit, shape-gof, contour; `calorimeter_resolution`). `propagation_fit` and `backend_comparison` were not run (see the changed-verdict table). Every remaining change is in the changed-verdict table and in CHANGELOG. No existing threshold was relaxed: COND_MAX and NOISE_FACTOR are this package's own unreleased [Proposal] constants, and COND_MAX was made stricter.
2. covariance_fit checked weakly active bounds one at a time (p5). Fixed: `boundary_minimum` takes several bounds and checks them jointly (positive definite, or a copositive Schur complement; copositivity, not only positive definiteness, so negative curvature pointing out of the feasible cone is still a valid minimum). `covariance_fit` makes one call over all active bounds. p5 with two bounds is refused (test).
3. profile_scan counted failed inner fits as a rise and measured the rise from f(x_hat). Fixed: only converged points count, the rise is measured from the profile minimum, and `below_x_hat` plus a note flag an x_hat that is not the minimum (tests with p1's cases).
4. There were no tool-level tests of the new behaviour. Added to `tests/core/test_fault_injection.py`:
   - `covariance_fit` with one and with two weak bounds refused, and a strict bound accepted;
   - `likelihood_limits` weak bound (p6: n = b, s = 1e-3): `boundary_weakly_active` and no spurious singular event;
   - the non-positive-definite Hessian class on `likelihood_limits.py contour` (failed, `hessian_singular`).
5. The "zero cross term" claim in VALIDATION was false (p3). Corrected in the changed-verdict table and in a new appended VALIDATION section (HEPSTATS-R7A-GUARDS-REVIEW). The real reason it is unreachable: convexity for means affine in the parameters. It is reachable in principle with `signal_norm` or log-normal constraints.
6. The bound step ignored the scale (p6: a spurious boundary_hessian_singular). Fixed: 1e-4 max(1, |bound|) / min(scale, 1). It only grows for a small scale, because a smaller step only adds rounding noise (a first try with 1/scale made a weakly active mu = 0 look singular at s = 15.8). Test added.
7. The escape list was missing entries. Added under Open issues; the two-weak-bound case is fixed, not an escape.
8. `propagation_fit.py:1662` copies `res.reasons`. Listed in the changed-verdict table and in CHANGELOG.
9. `identified: false` with a point estimate still validated. Fixed within the pre-approved outline: new rule `stats.unidentified_point_estimate` (unresolved), with a test.

Confirmed by the reviewer and unchanged: the KKT rule, the unit-diagonal scaling, the multistart constants, the
isotope fix, CRFLUX-R4, contracts 3.31.0 backward compatibility, append-only CHANGELOG and VALIDATION.

Re-review (a second fresh reviewer, at efff7ad47): findings 1-9 of the first review are confirmed resolved. Probes
q1-q4 and s07 are in `/var/tmp/hepstats-59527/r7a-rr/`. New findings and their resolutions:
- A. The measured noise |H(h) - H(2h)| can be small by chance, so an exactly flat direction was classed
  positive-definite (q4: 1 of 200 at abs(f) = 1e3, 3 of 200 at 1e6).
  - Fixed: the noise is floored at one evaluation's rounding, NOISE_FLOOR (1) x eps max(1, abs(f)) / (h_i h_j).
  - Test: `test_flat_direction_is_never_positive_definite` with the reviewer's 400 draws. It fails with the floor
    removed (checked).
  - p1 rechecked and decided: correlation 0.99 at abs(f) = 1e6 now warns, and the changed-verdict table says why;
    0.5 and 0.9 stay clean. No released threshold was loosened.
- B. Fixed: the sweep and CRFLUX-R3 were rerun at the committed code (57c958acd), with all inputs and scripts kept
  under `$HUB/.hepstats/R7a/review/sweep3/`. The results are unchanged from the step-8 sweep.
- C. Fixed: `_copositive` returns undecided above COPOSITIVE_MAX = 12 weakly active bounds, so `boundary_minimum`
  fails with `boundary_hessian_singular` and needs_profile_scan. This is documented in `boundary_minimum` and
  core-stats-commands.md, with a test at 13 bounds (k = 12 takes 1.35 s, q2).
- D. Fixed:
  - a non-finite H(2h) entry falls back to the a-priori bound 4 eps max(1, abs(f)) / h^2 (the code's form; the
    re-review CHANGELOG and VALIDATION text said 4 eps |f| / h^2, corrected in appended notes);
  - `hessian_report` ignores non-finite noise entries;
  - `_copositive` returns undecided for a non-finite tolerance or entry;
  - tests: q1's domain-edge cases now converge without a spurious warning; NaN tolerance and NaN entries in
    `_copositive`.
- E. Fixed: the bound-step test uses f = 1e3 + ..., and it also asserts that the plain step (scale 1) is flat
  within noise. A reverted step fails it.
- F. Fixed: the Schur-path tolerance uses |S(h) - S(2h)| (the Schur complement recomputed at the doubled steps),
  floored by the W-block noise.
- G. Fixed: `stats.unidentified_point_estimate` only fires for a parameter of interest or a name in
  `identifiability.parameters`, bare or decorated with best_fit_, hat_, _hat, _err, _error, _uncertainty or _sigma.
  Tests cover other parameters and limits (not refused) and listed parameters (refused).
- G2. Recorded, not changed: the quartic minimum (x0 - 1)^4 + x1^2 is classed ill-conditioned with the warning, not
  singular, so `needs_profile_scan` is not set. The interior verdict has no profile-scan flag, and the warning
  already says to use profile intervals. Routing interior warnings to `profile_scan` is R7b's per-tool
  profile-interval switch.

Verification review (a third fresh reviewer, at 25aa72a55; probes v1-v5 and mutants mutA, mutE, mutF in
`/var/tmp/hepstats-59527/r7a-v3/`): A–G2 confirmed resolved; verdict READY TO MERGE after two non-blocking fixes.
Code was left unchanged so that units-head3 (at 25aa72a55) stays valid evidence. Items and resolutions:
1. (should-fix) Fix F had no discriminating test. Probe v4: two free and two weakly active coordinates, Schur
   complement exactly singular with its null direction (1, 1) inside the cone; at HEAD never
   `boundary_second_order_violated`; with mutF (`hessian_report(schur, floor)`, the W-block noise alone) 56-62 of 300
   draws at abs(f) = 1e3 falsely violated. Resolved: `BoundaryMinimum.test_schur_noise_is_measured_on_the_complement`
   (seed 7, rho 0, 0.9, 0.999, 300 draws each, abs(f) = 1e3). Passes at HEAD; fails on mutF (the mutF
   `fit_diagnostics.py` swapped into a copy of the tree: FAILED, failures=1).
2. (should-fix) The changed-verdict row for the new `hessian_ill_conditioned` warning was too narrow. Resolved after
   recomputing (`newton_fit` from (0.3, -0.2), correlations 0.5-0.99, abs(f) 1, 1e3, 1e6, 1e7, at HEAD, fe87fa21d and
   FORK): the reviewer's numbers hold (0.95 at 1e6; every correlation from 0.5 at 1e7; fe87fa21d warned only from 0.9
   at 1e7); status equals FORK everywhere. The row is widened, a new CHANGELOG bullet is appended, and VALIDATION
   HEPSTATS-R7A-GUARDS-VERIFY corrects HEPSTATS-R7A-GUARDS-REREVIEW.
3. (minor) Edge gaps of the G rule (`POINT_ESTIMATE_KEY`): `MU_HAT` (case), `mu_hat_err`, `mu_hat_error` (stacked
   decorations), `sigma_mu`, `err_mu` (prefix forms) are not caught. Not changed now (`validate.py` untouched);
   recorded as an R7b follow-up under Open issues.
4. (minor) Resolved: the `_fd_noise` docstring says the floor is relative to abs(f), not to the size of the summands
   (an NLL formed as a difference of large sums with abs(f) near 0 can round above it; then only the measured
   difference covers that noise). Docstring only.
5. (minor) Resolved: the fallback is 4 eps max(1, abs(f)) / h^2 in the code; the CHANGELOG and VALIDATION text of the
   re-review said 4 eps |f| / h^2 and are corrected by appended notes (CHANGELOG verification-review bullet,
   VALIDATION HEPSTATS-R7A-GUARDS-VERIFY); the record's re-review item D is corrected in place.
   `core-stats-commands.md` does not state the fallback (no change). crflux-r3-final is stamped with 57c958acd
   (`crflux-r3-final/HEAD`, Verification).

## Step 0 default tools

## Test timings and optional modules

- New modules: `tests.core.test_numerical_guards` 1.0 s (25 tests after step 8; 29 tests at the final commit, measured at step 10 below), `tests.core.test_fault_injection` 3.2 s (17 tests, 2 expected failures, after step 8) (login node, lrun). Neither needs pyhf or ROOT (NumPy and SciPy are optional: the dependent cases skip; Hypothesis optional).

## Deferred metamorphic tests

- None deferred: the property (boundary verdict of random positive-definite quadratics) and metamorphic tests (unit rescaling of the Hessian class, permutation of free coordinates, mirror of a lower into an upper bound) are in `tests/core/test_numerical_guards.py`. For T1: a metamorphic test of `multistart` (the best minimum invariant under a permutation of the starts) would fit the T1 suite.

## Batch runs

| Request | Campaign | Kind | Commit | Items (chunks) | Resources | Status |
|---|---|---|---|---|---|---|
| R7a-units-fork-1 | units-fork (`MODE=modules`, baseline) | pilot | FORK bd0d795e | 148 modules of `$HUB/.hepstats/R7a/units-job.list` (15 chunks of 10) | 1 CPU, 2000 MB, 01:00:00, edr1-al9_short_serial | pilot completed (job 8215481) |
| R7a-units-head-2 | units-head (`MODE=modules`, after) | pilot | c5f281a0c | the same list | the same | pilot completed (job 8215483) |
| R7a-units-fork-3 | units-fork | full, chunks c0001-c0014 | FORK bd0d795e | the remaining 138 modules | 1 CPU, 2000 MB, 00:30:00, throttle 15 | completed (job 8215545) |
| R7a-units-head-4 | units-head | full, chunks c0001-c0014 | c5f281a0c | the same | the same | completed (job 8215531) |
| R7a-units-head2-5 | units-head2 (`MODE=modules`, HEAD after step 8) | pilot | d9eb57638 | the same 148 modules (15 chunks of 10) | 1 CPU, 2000 MB, 01:00:00 | pilot completed (job 8215637, 263 s, max RSS 157 MB) |
| R7a-units-head2-6 | units-head2 | full, chunks c0001-c0014 | d9eb57638 | the remaining 138 modules | 1 CPU, 2000 MB, 00:30:00, throttle 15 (sized as units-fork/units-head: largest chunk about 920 s expected) | completed (job 8215646) |
| R7a-units-head3-7 | units-head3 (`MODE=modules`, final commit) | pilot | 25aa72a55 | the same 148 modules (15 chunks of 10) | 1 CPU, 2000 MB, 01:00:00 | pilot completed (job 8215698, 289 s, max RSS 161 MB) |
| R7a-units-head3-8 | units-head3 | full, chunks c0001-c0014 | 25aa72a55 | the remaining 138 modules | 1 CPU, 2000 MB, 00:30:00, throttle 15 (sized as before: largest chunk about 920 s expected) | completed (job 8215708) |

Pilots: units-fork c0000 job 8215481 COMPLETED, 386 s, max RSS 267 MB; units-head c0000 job 8215483 COMPLETED, 378 s, max RSS 181 MB. Full-run sizing: c0000 took 1.47x its `module_timings.json` sum (262 s); the largest chunk sums to 626 s (c0004), so about 920 s expected; 30 min gives about 2x headroom over that. 2000 MB is 7x the pilots' peak. All remaining chunks run at once (throttle 15, user preference). units-head runs at c5f281a0c, before the `FLAT_DELTA_NLL` rename (naming only); the step-10 final rerun covers HEAD 9b82b9e9f or later.

Evidence (A9.6): both campaigns collected by block 7, 15/15 chunks each, all 28 array tasks COMPLETED. Merged results `$HUB/.hepstats/jobs/R7a/units-fork.merged.json` and `units-head.merged.json`: modules 148, modules_ok 148, modules_failed 0, modules_timed_out 0 on both sides. Computational-run artifacts `units-fork.run.json` (`batch-campaign-R7a-units-fork-1cfe11044388`) and `units-head.run.json` (`batch-campaign-R7a-units-head-936c960e159d`); module logs under `$HUB/.hepstats/jobs/R7a/<K>/records/<chunk>/`. Per-module comparison of the logs (FORK against c5f281a0c): every one of the 148 modules has the same test count and the same final status line at both commits; 3,077 tests at each, 1,542 s and 1,543 s of test time in total.

Intermediate evidence: units-head2 (jobs 8215637 and 8215646, at d9eb57638) was collected by block 7, 15/15 chunks.
`units-head2.merged.json`: modules 148, modules_ok 148, modules_failed 0, modules_timed_out 0. Compared per module
with units-fork, every module has the same test count and the same status line (3,077 tests on each side), and none
fails only at HEAD. The final run is units-head3 at 25aa72a55, after the re-review fixes.

Final evidence (A9.6): units-head3 (pilot job 8215698, full job 8215708, at 25aa72a55) was collected by block 7,
15/15 chunks, all 14 array tasks COMPLETED. `units-head3.merged.json`: status complete, modules 148, modules_ok 148,
modules_failed 0, modules_timed_out 0, no problems, no provenance warnings; computational-run artifact
`units-head3.run.json`. Compared per module with units-fork (rglob `*.log` under `records/`, last "Ran N tests" and
final status line): all 148 modules identical, 3,077 tests on each side, none fails on either side. The commits after
25aa72a55 change no code (tests, the `_fd_noise` docstring, the sci-fix ledger and advisory with their test
registries, capability matrix, record, appended CHANGELOG and VALIDATION), so the campaign stays valid evidence for the
final commit; the changed test modules run on the login node at step 10.

The units-head2 campaign reruns the job modules at HEAD after the step-8 fixes, which changed `fit_diagnostics.py`, `covariance_fit.py` and `validate.py`. Compare it per module with units-fork (FORK); the units-head results above are from c5f281a0c, before the rework.

The modules list: every test module that imports a changed file (`fit_diagnostics`, `likelihood_limits`, `_caps`, `covariance_fit`, `isotope_fraction`, `result_artifact`, `contracts`) or reads a moved fixture, minus the 45 run on the login node; about 2,900 s by `tools/module_timings.json` (above the 300 s login-node budget, A9.3). Next steps are in `$HUB/.hepstats/jobs/R7a/resume.json` (full campaigns after the pilots, then a per-module comparison of FORK and HEAD).

## Open issues

- Coordination (record only; no question): R6a-design §5.1 names its ledger overlay `ext_statistical_result_v3_31.json` at the contracts version R6b releases with. R7a takes 3.31.0 (the user's 2026-12-07 instruction: next free minor after `$IT`'s 3.30.0) and the file name `ext_statistical_result_v3_31.json` for `identified`. Recommendation for R6b: release the ledger at 3.32.0 in `ext_statistical_result_v3_32.json` (`LEDGER_FROM = "3.32.0"`), or add `assumption_ledger` to the 3.31 overlay if R6b and R7a release together.
- Escapes left for R7b (phase-2 gate: "all escapes listed in phase 1 of R7 are fixed"): E1 `combine_measurements.py` near-singular covariance combined without a conditioning warning; E2 `isotope_fraction.py` indistinguishable isotopes: fraction at a boundary with a Hessian error of 4e-4, no identifiability profile scan (`identified: false`). Not exercised (risks for R7b): `calorimeter_resolution.py --shape-fit` single start (multiple minima) and its `_minimize` dropping `FitResult.warnings`; single-start fits in `covariance_fit.py` (nonlinear and broken-power-law models; `break-scan` scans the break) and in `likelihood_limits.py` shape fits (damped Newton from one start; the conditional-below-global refit is the only restart); `charge_confusion_rate.py` (own rate scan, not fault-injected here); a weakly active `mu = 0` with `signal_norm` or log-normal nuisances (second-order refusal reachable in principle, none found); `propagation_fit.py` and `r2_driver.py` first-order-only bound test (outside v1); `profile_scan` and `identified` are not yet produced by any CLI (only `result_artifact.py` carries them).
- Step 9 (done): the `isotope_fraction.py` single-start fix is registered as sci-fix `ISOTOPE-FRACTION-TRAPPED-START`
  (`docs/evidence/sci-fixes.json`): severity S1 (a silently wrong fraction with status ok), C2 (one independent kind:
  the CHARGECONF-TEMPLATE-MAXIMUM profile scan, locator), D3 (parent record on 351950bf0: fails by assertion, fraction
  1.37e-6 against 6.89e-3; passes on the fix 32e26cfd2; revert mutant killed), below the S1 minimum C3 with the gaps
  stated; no `review` field (unsigned S1: list it in the final report, A7.3). Advisory
  `docs/evidence/advisories/SFA-2026-069.json` (S1, affected from 0.14.0, introduced b92ecb24b, open range, fixed
  commit 32e26cfd2; outputs only), with its rows in `tests/tools/fixtures/advisory_matrix.json` and the two sets of
  `tests/tools/test_scifix_advisories.py::ShippedAdvisories::test_scripts_without_artifacts_are_listed_apart`. At
  the release that ships it, add the `fixed` event and change the ledger's `changelog` to the release. The fix hash
  holds only if hepstats/r7a is merged with a merge commit (hashes kept). VALIDATION HEPSTATS-R7A-SCIFIX-ISOTOPE.
  Capability matrix: the "Fit verdicts and failure propagation" row names the R7a guards and the two new test
  modules. `core/OWNERS.json` unchanged (no new core module).
- R7b follow-up (verification review item 3): `stats.unidentified_point_estimate` misses `MU_HAT` (upper case),
  stacked decorations (`mu_hat_err`, `mu_hat_error`) and prefix forms (`sigma_mu`, `err_mu`); `contracts/validate.py`
  `POINT_ESTIMATE_KEY` was left unchanged in R7a so that units-head3 stays valid.
- Unsigned S1 sci-fix for the final report (A7.3): `ISOTOPE-FRACTION-TRAPPED-START` (no maintainer `review`).
