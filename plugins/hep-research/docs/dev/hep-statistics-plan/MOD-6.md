# MOD-6 Robust likelihoods and errors-in-variables

- Spec: Part B §6.4 MOD-6 (A5.2 row); rules: §4 R1 agreement and approximation rules, §3.5-§3.8 (applicability,
  ledger), §7.1-§7.4
- Branch / FORK: hepstats/mod-6 / 3bb3e9403c071abc9083961d746c1cfc97897401 (hepstats/integration)
- Status: DONE_READY: study verdict pass, FORK/HEAD comparison complete (redo units-fork3), readers of f2dd47380
  79/79 OK; readers of the final VALIDATION commit 116fc76f8 52/52 OK (readers-final2 c0001 26/26, readers-final4a
  1/1, readers-final5 25/25; readers-final2 c0000 and readers-final4b suspect and not used); last 2-h window closes
  2026-12-11T13:10:38Z (readers-final5, hpa-wn11). VALIDATION HEPSTATS-MOD6 and HEPSTATS-MOD6-CAMPAIGNS unchanged:
  the readers campaigns re-check that commit and add no result, so the later commits are record-only

## Current state check
- Search commands: `rg -n -i 'huber|student|robust|errors.in.variables|deming|york|odr|orthogonal distance|outlier'`
  over the plugin (docs/dev/hep-statistics-plan excluded); `core/OWNERS.json`; `rg -n 'scipy.odr'`.
- Existing implementations found: no robust-loss fit, errors-in-variables fit or outlier diagnostic. Related only:
  Student-t densities in `core/stats/distributions.py` (only the density would be reused; not needed),
  scale nuisances in `covariance_fit`, `core/simcal` map terms, the rigidity-scale nuisance of `propagation_fit`.
  `scipy.odr` is deprecated in SciPy 1.17 (removal planned for 1.19), so it is not used.
- Differences from the spec's "Current state": none.

## Scope
- In: `skills/hep-statistics/scripts/robust_fit.py` (`fit`, `eiv`, `outliers`) over `core/stats/robust.py`
  (NumPy/SciPy, imported lazily), tool contract `robust_fit.json` (1.2.0, applicability on all three operations,
  table regenerated), references (`core-stats-commands.md` section, `likelihood-fitting.md` section, skill-scripts
  line, README), capability-matrix row plus three applicability rows, capability-map item, CHANGELOG, tests, the
  calibration study.
- Out: robust losses for binned Poisson or unbinned likelihoods (only points with known errors); errors in variables
  with correlated x-y errors or a fitted shared scale (refused: Neyman-Scott); point removal (diagnostics only).
- Validated scope (r1 N2): errors-in-variables interval coverage is tested for a straight line only (study
  configuration E); nonlinear errors-in-variables calibration (`eiv_calibrate`, `eiv-bias-small`) is demonstrated by
  the post-hoc exponential test, not coverage-tested. Stated in the matrix row and both references.
- Why not the R1 model spec or `covariance_fit` (r1 N10): per-point robust losses need independent points (rho acts
  on each residual), and a correlated covariance has no Cholesky-whitened robust analogue (the whitened residuals
  mix points, so down-weighting one no longer down-weights one measurement). The package is therefore a standalone
  point-fit tool with its own model families; wiring into the R1 model spec is left to a later package.

## Design
- Losses: `gauss` (chi2), `huber` (k = 1.345, 95% efficiency at the Gaussian) and fixed-nu `student-t` (nu = 4,
  efficiency 0.926 by quadrature). Minimizer: scipy `least_squares` with loss huber (f_scale k) or cauchy
  (f_scale sqrt(nu), which gives the t minimizer); multistart: data-driven start, the LS solution, and for t also
  the Huber solution and LS fits to the halves of points below and above the median LS residual; distinct minima
  within TIE_DELTA_NLL = 0.5 are reported (`unique-minimum` warns).
- Covariance: Huber sandwich A^-1 B A^-1 with n/(n - p), never the Hessian; Student-t Fisher ((nu+1)/(nu+3) J'J)^-1
  and sandwich. Gaussian intervals only for `gauss`; a robust fit gives no interval without toys (exit 3
  incomplete, condition `interval-toy-calibrated` calibrate). Toys: studentized parametric bootstrap from the
  declared contamination model (`gaussian`, `student-t` nu, or `mixture` fraction < 0.5, width, shift); toys without
  a declared model are rejected.
- Errors in variables: the true x profiled per point (weighted orthogonal distance); errors from the Gauss-Newton
  (expected-information) approximation of the profile curvature (r1 N7; the exact profile Hessian gives se about 1%
  smaller on Pearson-York; the docstring of robust.py says "profile curvature" and is left unchanged because the
  study pins that file);
  for a line the theta-block covariance equals York et al. 2004 exactly (test). No shared fitted scale (Neyman-Scott:
  the MLE is about half, test); bias and interval from toys (nonlinear bias O(sigma_x^2), test), Wilks not assumed;
  GOF chi2 with n - p.
- Outliers: standardized residual r / sqrt(1 - h), leave-one-out refits (deleted residual), Bonferroni p, parameter
  shift in standard errors; nothing removed.
- Scale and parameterization robustness: analytic Jacobians; internal log(width) for peaks; the minimizer works on
  delta = (z - z0) / d, d = 1 / (norm of the Jacobian column at the start) (scipy trf otherwise stops at once from
  near-zero starts: found by the two-cluster fault test); positive-definiteness and inversion in correlation form
  (`inverse_pd`). Tests: amplitude scaling by 1e-12 and 1e12 for every loss (rtol 1e-6), a peak of width 5e-6 at
  x = 1000 against its rescaled twin, an exponential with amplitude 1e15 and slope 1e-6, an errors-in-variables
  peak.
- Caps (o = refuse above): MAX_POINTS 5000, MAX_EIV_POINTS 500, MAX_OUTLIER_POINTS 1000, MAX_TOYS 10000
  (partition and merge); CALIBRATION_TOLERANCE 0.1, EDM_MAX 1e-5 ([Proposal]).
- Applicability and ledger (r1 N9): `fit` contamination-declared (reject), independent-points (declared, warn),
  fit-converged (fail), unique-minimum, leverage-bounded (0.5), gaussian-residuals (0.05), toy-failure-rate (0.01),
  enough-toys (200) (warn), interval-toy-calibrated (calibrate); `eiv` shared-scale-not-fitted (reject),
  independent-points, fit-converged, goodness-of-fit (0.001), toy-failure-rate, enough-toys, eiv-bias-small (0.2),
  interval-toy-calibrated; `outliers` independent-points, fit-converged, leave-one-out-refits, leverage-bounded,
  no-flagged-outliers. Ledger: result_artifact items with the applicability outcome and the calibration action
  (`calibrated` or `method-switched`); incomplete without toys.
- Registries: `core/OWNERS.json` stats files, `test_core_stats_guide` HELPERS, `test_cli_input_fuzz` NO_CLI and
  FILL_BY_SCRIPT (`--loss huber`), `test_cli_robustness` MISSING_FILE_ARGS, `test_reconstruction_old_recipes`
  LATER_CONTRACTS. No R6 row exemption.

## Verification
- Baseline: campaigns static-fork, units-fork and batch-privacy-fork at FORK (submitted after r1; pending).
- Oracles (`tests/core/test_robust.py`, 23 tests): Pearson-York data (a 5.47991, b -0.480533, chi2 11.8663, 8 dof)
  and York 2004 algorithm (rtol 1e-8, se rtol 1e-6), Deming closed form; WLS equality of `gauss`; Huber efficiency
  0.950 and t efficiency (quadrature against 2e6 Monte Carlo draws); sandwich n var at n = 20000; outlier oracle
  (Bonferroni argmin at the planted point, leave-one-out row = direct refit). Negative benchmarks (chi2 fails): a +25
  sigma outlier moves LS by > 3 se and the robust fits by < 1 se; regression dilution of ordinary LS with x errors;
  Neyman-Scott shared-scale MLE about (n - 2)/(2n); nonlinear errors-in-variables bias (exponential, sigma_x 0.5,
  300 toys, seed 12: z > 3, observed 3.6, and toy sd over se > 1.5, observed 2.7; thresholds set after seeing the
  values: a demonstration, not evidence; since r1 N1 the matrix row and the test say so too). Fault injection: degenerate x not converged; symmetric two
  clusters with nu = 1 give two minima (not unique).
- CLI (`tests/skills/hep_statistics/test_robust_fit.py`, 14 tests): gauss interval value +- z se; robust without
  toys exit 3; calibrated huber and t; rejections (toys without contamination or seed, toys 20000, fit_scale);
  Pearson-York through `eiv`; outliers; ledger through `result_artifact.build`, `validate_artifact` and the
  publication gate; declarations equal the contract (tool_contract.check pass).
- Targeted modules: `$HUB/.hepstats/T2/modlist2.py` (FORK..HEAD): 697 modules (`$HUB/.hepstats/MOD-6/modlist2.tsv`;
  class1 38, class2 608, class3 51), including `tests.core.test_intervals_studies`. Lists `units-fork.list` (693:
  without the three new modules and `tests.adapters.test_batch_privacy`, run alone) and `units-head.list` (696),
  ordered by `$HUB/.hepstats/T2/order.py` (25 chunks of 28, estimated max chunk about 513 s). Excluded modules with
  hand-written dynamic loading checked (`$HUB/.hepstats/MOD-6/excluded_dyn.txt`, 123): sys.path insertions are
  resolved by the list rule; the hand loaders are `tests.adapters.test_calo_scenarios` (t08_scenarios, calo
  assets), `profiles.reference.geometry-cases.tests.test_cases` (geant4 gate scripts) and profile tests under
  hyphenated folders (covered by the static campaigns' profile-tests checks); none reaches a changed file.
- Login node (lrun, single-thread BLAS): new modules 41 OK in 28.5 s; `test_core_stats_guide` failed once (helper
  not named in the command reference; fixed in 995e80b0c, then OK); `test_cli_input_fuzz` failed three robust_fit
  cases (the required `--loss` filled with "1"; fixed by FILL_BY_SCRIPT, robust_fit cases OK); OK:
  `test_reconstruction_old_recipes`, `test_applicability_contracts`, `test_capability_map`, `test_shipped_links`,
  `test_documented_output_claims`, `test_reference_links`, `tests.core.test_intervals_studies` (1 skip),
  `tests.core.test_applicability_tools`, `tests.skills.test_cli_robustness` (135 s).
- Login-node static checks: check_layering ok, check_wiring --since FORK pass, check_instruction_text pass,
  build_applicability_table --check ok, capability_map --check ok, skill_scripts --check ok, reference_inventory
  --check pass, measure_entrypoints, check_routing_static, scifix report rc 0, append-only CHANGELOG/VALIDATION and
  sci-fixes sign-off checks ok, path-join check ok; check_naming --base BASE_COMMIT: four new findings (dfdx, obj,
  PY_WX, PY_WY) fixed in 12d0fb9a0.
- Study `robust_calibration` (prereg 3a95c3057, code commit 12d0fb9a0; later commits change docs and tests only):
  seeds 202642001 (data) and 202642002 (calibration toys), 2200 toys in 44 chunks. Families: coverage of the
  toy-calibrated intervals (§7.1 CMB-2 pattern, m 6: huber and t slope in clean G and symmetric-mixture M, EIV slope
  and intercept in E), agreement robust vs chi2 on clean data (R1 agreement rule, m 4, 0.02 relative power
  tolerance), bias under one-sided outliers (R1 approximation rule, m 2, tau 0.3 [Proposal]) with the chi2 estimate
  (exact bias 0.8) as negative control. Fast-tier test `tests.skills.hep_statistics.test_robust_study` (seed 999).
  Full disclosure in the prereg's `disclosure` and `timing` fields.
- Collection 2026-12-10 ~16:30Z (A9.6): content scan of records/ and outputs/ of static-fork, static-head2,
  batch-privacy-head2 and the units-head2 pilot (`scan_campaign.py` plus a grep): no NUL byte, no truncated unittest
  log, no bad JSON, no "Failed to find font"; hosts hpa-wn11 and hpa-wn13, neither excluded nor drained (`sinfo`
  drained with a ceph reason: wn12, wn22; `sacctmgr show event` for wn11 and wn13 since 12:00Z: none), so no chunk
  is suspect. static-head2 equals static-fork check by check. units-fork, batch-privacy-fork and robust-calibration
  had no chunk submitted at this collection.
- Collection 2026-12-10 ~21:50Z (A9.6): units-head2 (full), batch-privacy-fork, the units-fork pilot and the study
  pilot. Content scan: no NUL, no bad JSON, no font error; the one "truncated" flag is
  `skills.hep-computing.assets.event-display.test_page` (108 bytes, "NO TESTS RAN": the hyphenated module, known on
  both sides in INF-4 and CMB-1), not a truncation. 2-h rule: all chunks ended by 18:23:43Z on hpa-wn11, wn13 and
  wn17; `sacctmgr show event` since 14:00Z for these nodes: none; `sinfo -R`: only wn12 and wn22 (ceph, earlier):
  no suspect chunk, every window closed (21:48Z). units-head2 failures: (1) that `test_page` module ("NO TESTS RAN");
  (2) `tests.skills.hep_statistics.test_multiple_testing.Properties.test_adjusted_bounds_and_nesting`, Hypothesis
  example p = [0.25], level 0.25, bonferroni against sidak at the rejection edge: the known Sidak flake (INF-1, INF-4,
  CMB-1, R9, R10b, TST-1, TST-3 records); MOD-6 does not touch multiple_testing. Both are compared with units-fork when
  it completes. batch-privacy fork and head equal: closed.
- Collection 2026-12-10 ~22:55Z: units-fork (full) and robust-calibration (full), both closed by block 7. hpa-wn13
  was drained for ceph_write_problem at 22:37:33Z (`sacctmgr show event`): the 8 units-fork chunks that ended there from
  22:11Z to 22:24Z are suspect (2-h rule) and redone in units-fork3; the units-fork pilot c0000 (18:23Z), the study
  pilot c0000 (17:27Z) and every earlier wn13 chunk (units-head2 by 18:16Z, static-head2, batch-privacy) ended before
  20:37:33Z. No robust-calibration chunk ran on wn13 after 20:37:33Z. Content scan of both campaigns clean.
- Study verdict (committed script at 995e80b0c on the merged file, all 44 chunks): pass, no inconclusive reason.
  Coverage 0.6695, 0.6723 (G Huber, t), 0.6650, 0.6795 (M Huber, t), 0.6759, 0.6732 (E slope, intercept) against
  0.6527; agreement |mean d| within z sigma_comb for all four (sd d slope 0.133 Huber, 0.168 t, as expected from the
  efficiencies); bias 0.194 (Huber) and 0.090 (t) within 0.31, the chi2 control 0.791 rejected (requirement 0.355
  met). Every coverage point is below nominal, within delta. Details: VALIDATION HEPSTATS-MOD6.
- units-head2 against units-fork (non-suspect chunks): 469 modules compared, no difference; the Sidak Hypothesis
  flake fails identically at FORK (same example). The new modules are OK at HEAD. 224 FORK modules wait for
  units-fork3 (among them the `test_page` module, "NO TESTS RAN" at HEAD).
- Approver coverage note (units-fork3 review): units-head2 at db46825bb covers the readers of the 995e80b0c..db46825bb
  changes (test_skill_scripts, test_cosmic_ray_flux, test_core_stats_guide, test_cap_override_s7,
  test_weighted_unbinned_fit, test_sweighted_fit, test_input_inspector, test_reference_inventory, test_robust).
- Collection 2026-12-11 ~00:24Z: units-fork3 (8 redo chunks) and readers-final c0001-c0002, all on hpa-wn14 (no drain
  event; drains with a ceph reason: wn12, wn13 22:37:33Z, wn22, wn29 00:12:36Z). Windows: units-fork3 23:41:53Z to
  23:48:25Z ends, closing by 01:48:25Z; readers c0000 01:29:16Z, c0001 02:09:24Z, c0002 02:13:17Z. Scans clean.
- FORK/HEAD complete (units-fork with units-fork3 in place of the suspect chunks against units-head2): FORK 693, 691 OK;
  HEAD 696, 694 OK; same status and test count on every common module; differences only the three new modules (OK);
  test_page and the Sidak flake fail alike on both sides (`$HUB/.hepstats/tmp/MOD-6/compare_units_final.txt`).
- Readers of f2dd47380: 79/79 OK (readers-final). VALIDATION HEPSTATS-MOD6-CAMPAIGNS appended in the final commit
  (append-only). Its readers on the login node (lrun, UNC-4 `valreaders.list` without test_batch_privacy and the
  hyphenated module, plus test_validation_volumes, test_doc_consistency, test_shipped_links; 1130 tests, 1815 s):
  all OK except `test_g4sim_digi_assess.WithBinary.test_recommends_g4sim_digi_and_apply_writes_a_plan_digi_jobs_passes`
  (a measured saving of -0.52 core-minutes on the loaded login node: a timing assertion, not a text reader; the same
  module is OK in readers-final, units-head2 and units-fork on batch nodes). wn14 rechecked at 01:00Z: no drain event.
- Grade: capability-matrix row raised to tested (fast tier plus the study), with the straight-line EIV scope.
- Full checks: static-head2, units-head2 and batch-privacy-head2 campaigns at db46825bb (the r1 docs commit; the
  study stays at 995e80b0c, its pinned files byte-identical).

## Independent review
- r1 (2026-12-10, `$HUB/.hepstats/tmp/review-MOD-6/review-r1.md`): ACCEPT-CONDITIONAL, no B findings. The reviewer
  independently confirmed the efficiencies, the asymptotic and n = 30 biases, the sandwich, York/Deming, the nonlinear
  errors-in-variables profile, Neyman-Scott, the refusals, scale robustness, prereg integrity and the module list;
  tau 0.3 accepted as an instance of the R1 approximation rule (no A4 #5 stop). Conditions N1 and N2 fixed in
  db46825bb; N3-N10 handled in docs and this record (Open issues). The study evidence and the FORK/HEAD comparison
  were not reviewed in r1 (no campaign had run); the evidence above is for the next review.

## Test timings and optional modules
- `tests.core.test_robust` about 22 s, `tests.skills.hep_statistics.test_robust_fit` about 23 s,
  `tests.skills.hep_statistics.test_robust_study` about 3 s (login node, single-thread BLAS; 31 s for the first two
  together). All need NumPy and SciPy (skip without them); none needs pyhf or ROOT. Not added to
  tools/module_timings.json or tools/optional_modules.json (brief).

## Deferred metamorphic tests
- None deferred: amplitude scaling and the rescaled-x twin are in `test_robust.py`.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| MOD-6-static-fork-2 | full | 3bb3e9403 | static-fork (check, static layout) | s001 | 8342414 | COMPLETED (516 s, max RSS 2189 MB) | 1.15 (hpa-wn11) | complete (1/1) | 30 pass, 0 fail, 2 skip (claude-plugin-validate, codex-plugin-load) |
| MOD-6-static-head-4 | full | 995e80b0c | static-head (check, static layout) | requested | | | | | |
| MOD-6-units-fork-6 | pilot | 3bb3e9403 | units-fork (693 modules, 25 chunks of 28, throttle 12) | s001 (c0000) | 8343144 | COMPLETED (160 s, max RSS 102 MB) | 0.04 (hpa-wn13) | 1/25 | 28 modules ok |
| MOD-6-units-fork-24 | full | 3bb3e9403 | units-fork c0001-c0024 (same list; 1 CPU, 2000 MB, 1 h; throttle 12, 8-node exclusion) | submitted | 8346033 | all COMPLETED (max 720 s, max RSS 698 MB) | 2.18 incl. pilot (hpa-wn13, hpa-wn14) | complete (25/25), closed by block 7 22:34Z | c0001-c0004, c0014, c0016, c0020, c0022 (array indices 0-3, 13, 15, 19, 21) ended on hpa-wn13 22:11-22:24Z, drained 22:37:33Z: suspect, records not used, redone in units-fork3; the other 17 chunks (469 modules) equal HEAD |
| MOD-6-units-fork-23 | | | (plain block-5 request) | superseded by the 8-node exclusion request -24 | | | | | |
| MOD-6-units-head-8 | pilot | 995e80b0c | units-head (696 modules, 25 chunks of 28, throttle 12) | requested | | | | | |
| MOD-6-batch-privacy-fork-10 | pilot | 3bb3e9403 | batch-privacy-fork (tests.adapters.test_batch_privacy alone) | s001 | 8342551 | COMPLETED (237 s, max RSS 365 MB) | 0.07 (hpa-wn13) | complete (1/1) | 1 module ok; equal to batch-privacy-head2; closed |
| MOD-6-batch-privacy-head-12 | pilot | 995e80b0c | batch-privacy-head (tests.adapters.test_batch_privacy alone) | requested | | | | | |
| MOD-6-robust-calibration-14 | pilot | 995e80b0c | robust-calibration (study, 44 chunks of 50, throttle 10; pilot one chunk) | s001 (c0000) | 8342809 | COMPLETED (109 s, max RSS 64 MB, sampled: elapsed far above 15 s) | 0.03 (hpa-wn13) | 1/44 | 46 count keys, 50 runs per test, 0 failed in every test (outcome counts not read) |
| MOD-6-robust-calibration-26 | full | 995e80b0c | robust-calibration c0001-c0043 (preregistered S6 resources: 1 CPU, 2000 MB, 1 h; throttle 10, 8-node exclusion) | submitted | 8347313 | all COMPLETED (max 129 s, max RSS 71 MB) | 1.31 incl. pilot (hpa-wn20; c0000 on hpa-wn13 ended 17:27Z) | complete (44/44), closed by block 7 22:53Z; merged sha256 1aa7cf5984ec | pass (VALIDATION HEPSTATS-MOD6) |
| MOD-6-units-fork3-28 | pilot (redo) | 3bb3e9403 | units-fork3 pilot | REJECTED by the approver on the mechanism only (block 6 runs `submit --pilot`, which takes c0000, not a suspect chunk); withdrawn | | | | | not run |
| MOD-6-units-fork3-31 | full (redo) | 3bb3e9403 | units-fork3 c0001-c0004, c0014, c0016, c0020, c0022: redo of the 8 suspect units-fork chunks (same list and config, hash 7bd88ae4…, bundle 831ec0dc…; 1 CPU, 2000 MB, 1 h; throttle 12, 8-node exclusion). Orchestrator ruling (as for CMB-1 and MOD-5): the original units-fork pilot c0000 (same list, config content and resources) covers the redo under the 2026-12-09 ruling | submitted | 8348207 | all 8 COMPLETED (max 611 s, max RSS 339 MB) | 0.75 (hpa-wn14) | 8/8 redo chunks; closed in the ledger 00:25:18Z (the other 17 planned chunks covered by units-fork) | 223 modules OK, test_page "NO TESTS RAN" (as at HEAD) |
| MOD-6-units-fork3-27 | | | (plain block-5 request) | superseded by the 8-node exclusion request -28 | | | | | |
| MOD-6-readers-final-30 | pilot (c0000 of 3) | f2dd47380 | readers-final: readers of the post-verdict docs commit (79 modules, 3 chunks of at most 27, slow modules spread by order.py, estimated max chunk 494 s; whole-tree scanners incl. test_batch_privacy, test_handoffs, test_no_bytecode, test_pyproject, test_subprocess_timeouts, test_check_packaging_size, test_reference_inventory, test_validation_volumes, test_capability_map, test_check_naming; UNC-4 VALIDATION readers; every test module naming VALIDATION, the capability matrix or hep-statistics-plan; test_applicability_contracts, test_tool_contract, the three MOD-6 modules; list `$HUB/.hepstats/MOD-6/readers.list`, one `+`-joined token; dry run plan_digest b65dbd480626; 1 CPU, 2000 MB, 1 h, throttle 3, 8-node exclusion) | submitted | 8348136 (c0000) | COMPLETED (347 s, max RSS 176 MB) | 0.10 (hpa-wn14) | 1/3 | 27 modules ok; scan clean (no NUL, no truncated log, no font error); wn14 not drained (2-h window closed 01:29:16Z) |
| MOD-6-readers-final-32 | full | f2dd47380 | readers-final c0001-c0002 (same config c0d6829e…, bundle f436e5ed…; 1 CPU, 2000 MB, 1 h kept: pilot 347 s, 176 MB; throttle 3, 8-node exclusion) | submitted | 8348906 | COMPLETED (257 s and 490 s, max RSS 360 MB) | 0.21 (hpa-wn14) | complete (3/3), closed by block 7 00:21:13Z | 52 modules ok; with c0000 79/79 OK |
| MOD-6-readers-final2-34 | pilot (c0000) | 116fc76f8 | readers-final2: readers of the final VALIDATION commit (52 modules: UNC-4 valreaders incl. test_batch_privacy and test_g4sim_digi_assess, plus test_validation_volumes, test_doc_consistency, test_shipped_links; 2 chunks of 26, each module at its maximum over all timing sources, only test_batch_privacy over 300 s; list `$HUB/.hepstats/MOD-6/readers2.list`) | submitted | 8351504 | COMPLETED (774 s, 366 MB) | 0.22 (hpa-wn17) | 1/2 | 26/26 OK, but SUSPECT: hpa-wn17 drained ceph_write_problem 04:38:50Z, within 2 h of the 02:41:58Z end; not used; redone in readers-final3 |
| MOD-6-readers-final2-36 | full (c0001) | 116fc76f8 | readers-final2 c0001 (1 CPU, 2000 MB, 1 h from the pilot) | submitted | 8353748 | COMPLETED (379 s, 373 MB) | 0.11 (hpa-wn14) | 2/2, closed by block 7 04:25:59Z | 26/26 OK, valid (wn14 no drain; window to 06:24:45Z) |
| MOD-6-readers-final3-38 | pilot (single chunk, own pilot) | 116fc76f8 | readers-final3: redo of readers-final2 c0000 (the same 26 modules, same config apart from campaign_dir, S6 pilot resources, throttle 1, 8-node exclusion). hpa-wn17 and hpa-wn32 could not be added for this redo: batch_campaign refuses more than 8 exclude nodes ("at most 8 nodes, got 10"); both are draining for ceph_write_problem, hence unschedulable. Dry run plan_digest 6e7d05094175 | requested | | | | | |
| MOD-6-readers-final4a-40 | pilot (single chunk, own pilot) | 116fc76f8 | readers-final4a: test_batch_privacy alone (max 600 s, SEL-6/timing.summ), split from readers-final3 after the item-5 rejection; S6 pilot resources (1 CPU, 2000 MB, 1 h), throttle 1, 8-node exclusion; config 912bd4bb712d, bundle 4ffc310b62a3; list `$HUB/.hepstats/MOD-6/readers3a.list`; dry run plan_digest 8beabb76fa46 | submitted | 8357293 | COMPLETED (222 s, 361 MB; 06:22:56-06:26:38Z) | 0.06 (hpa-wn14) | 1/1, closed by block 7 06:43:59Z | 1/1 OK (4 tests); scan clean (no NUL, font error or truncated log; OK line present); hpa-wn14 not drained, 2-h window to 08:26:38Z |
| MOD-6-readers-final4b-42 | pilot (single chunk, own pilot) | 116fc76f8 | readers-final4b: the other 25 modules of readers-final3 (same order), sum of maxima over all timing sources 2043 s, only test_cr_propagation (601 s) over 300 s; S6 pilot resources, throttle 1, 8-node exclusion; config db947faa36e8, bundle ce65ba35a9c3; list `$HUB/.hepstats/MOD-6/readers3b.list`; dry run plan_digest f76b34288ef1. Argparse proof: the two parsed --list tokens are disjoint and their union equals the 26 modules of readers-final3 | submitted | 8357990 | COMPLETED (342 s, 241 MB; 07:10:00-07:15:42Z) | 0.10 (hpa-wn12) | 1/1, closed by block 7 07:19:50Z | 25/25 OK (576 tests); scan clean (every log has its OK line; the trailing status fail line of test_reference_inventory is its own negative-case output, also in readers-final2); but SUSPECT: hpa-wn12 (back in service 03:05:08Z) drained again ceph_write_problem 07:33:19Z, within 2 h of the 07:15:42Z end; not used; redone in readers-final5 |
| MOD-6-readers-final5-44 | pilot (single chunk, own pilot) | 116fc76f8 | readers-final5: redo of the suspect readers-final4b (the same 25 modules in the same order, list `$HUB/.hepstats/MOD-6/readers3b.list`; argparse: --list token identical to readers-final4b's; same S6 resources 1 CPU, 2000 MB, 1 h, throttle 1, same 8-node exclusion; config c4eb497679ca, bundle bacbde56acd9; dry run plan_digest c209df756ed4) | submitted | 8359935 | COMPLETED (379 s; 11:04:19-11:10:38Z) | 0.11 (hpa-wn11) | 1/1, closed by block 7 11:17:56Z | 25/25 OK (576 tests); scan at 11:19Z clean (no NUL in logs, outputs or Slurm logs, JSON parses, no font error, no timeout, every log has its OK line); outside the 07:20-07:50Z incident; hpa-wn11 not drained, 2-h window to 13:10:38Z. readers-final4a rescanned at 11:19Z: still clean, no NUL; hpa-wn14 not drained, window closed 08:26:38Z |
| MOD-6-readers-final2-33, -35, -readers-final3-37, -readers-final4a-39, -readers-final4b-41, -readers-final5-43 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-6-readers-final-29 | | | (plain block-5 request) | superseded by the 8-node exclusion request -30 | | | | | |
| MOD-6-robust-calibration-25 | | | (plain block-5 request) | superseded by the 8-node exclusion request -26 | | | | | |
| MOD-6-static-head2-16 | full | db46825bb | static-head2 (check, static layout; after r1) | s001 | 8342202 | COMPLETED (447 s, max RSS 1832 MB) | 0.99 (hpa-wn13) | complete (1/1) | 30 pass, 0 fail, 2 skip; check by check equal to static-fork |
| MOD-6-units-head2-18 | pilot | db46825bb | units-head2 (same 696-module list, throttle 12; after r1) | s001 (c0000) | 8342438 | COMPLETED (251 s, max RSS 251 MB) | 0.07 (hpa-wn13) | 1/25 | 28 modules ok, 0 failed, 0 timed out |
| MOD-6-units-head2-22 | full | db46825bb | units-head2 c0001-c0024 (same list; 1 CPU, 2000 MB, 1 h kept: pilot 251 s, 251 MB; throttle 12, 8-node exclusion) | submitted | 25 chunks in all | all COMPLETED (max 944 s, max RSS 916 MB) | 2.75 (hpa-wn13 17, hpa-wn17 8) | complete (25/25) | 694 ok, 2 failed (known, below); FORK comparison pending units-fork |
| MOD-6-units-head2-21 | | | (plain block-5 request) | superseded by the 8-node exclusion request -22 | | | | | |
| MOD-6-batch-privacy-head2-20 | pilot | db46825bb | batch-privacy-head2 (after r1) | s001 | 8342279 | COMPLETED (208 s, max RSS 363 MB) | 0.06 (hpa-wn13) | complete (1/1) | 1 module ok |
| MOD-6-static-head-4, -units-head-8, -batch-privacy-head-12 | | 995e80b0c | | superseded after review r1 (docs commit db46825bb) | | | | | |
| MOD-6-static-head2-15, -units-head2-17, -batch-privacy-head2-19 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-6-static-fork-1, -static-head-3, -units-fork-5, -units-head-7, -batch-privacy-fork-9, -batch-privacy-head-11, -robust-calibration-13 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests above | | | | | |

## Open issues
- Merge notes: `core/OWNERS.json` stats files, `core-stats-commands.md` Contents (item 24, also used by MOD-5),
  README helper count (fifty-two), capability-matrix rows, capability-map fits-and-limits items,
  `test_cli_input_fuzz` FILL_BY_SCRIPT and NO_CLI, `core/stats/applicability_table.json` (regenerate after merging
  siblings) may meet sibling edits.
- `[Proposal]` values: HUBER_K 1.345, STUDENT_NU 4, TIE_DELTA_NLL 0.5, EDM_MAX 1e-5, CALIBRATION_TOLERANCE 0.1,
  leverage 0.5, enough-toys 200, toy-failure-rate 0.01, eiv-bias-small 0.2, the caps; study tau_approx 0.3.
- Disclosure: login-node development explorations (other seeds and settings, listed in the prereg) and one timing
  run of the study script at seed 999 (output discarded) happened before the prereg; no study outcome was computed
  before it. The asymptotic biases (Huber 0.182, t 0.085, chi2 0.8) were computed by quadrature before tau was
  chosen.
- Verdict precedence (stated before any result): `robust_calibration.py verdict` returns inconclusive whenever an
  inconclusive reason exists, also over a failing row; the report lists each row's own outcome, and any failing
  coverage or bias row blocks the tested grade whatever the overall label.
- Review r1 (ACCEPT-CONDITIONAL, no B findings; `$HUB/.hepstats/tmp/review-MOD-6/review-r1.md`). Fixed in docs and
  tests only; `robust.py`, `robust_fit.py` and `studies/MOD-6` are byte-identical to 995e80b0c (the study runs
  there):
  - N1: the nonlinear EIV bias test is labelled a demonstration (thresholds set after observation) in the matrix row
    and in `test_robust.py` (docstring and assertion comment).
  - N2: straight-line-only EIV coverage stated in the matrix row, `likelihood-fitting.md`, `core-stats-commands.md`
    and Scope.
  - N3, tau reasoning: tau_approx 0.3 absorbs the known asymptotic robust bias (Huber 0.182, t 0.085; the reviewer's
    independent n = 30 run: 0.199 and 0.094), so a correct implementation passes by design (margin about 0.11, 20
    sigma_comb); it fails on an implementation defect or a finite-sample bias above about 0.31. "Smaller bias with
    injected outliers" follows from the robust rows passing together with the chi2 control (bias 0.8) being
    rejected at the same tau and toy count, not from the robust rows alone. The biases are population quadratures,
    not study outcomes, and were disclosed.
  - N4, agreement family: with a symmetric design and symmetric errors, d = theta_robust - theta_LS is symmetric
    about 0 for any odd, equivariant psi, so E[d] = 0 whatever k or nu: family 2 (m 4) detects only
    symmetry-breaking defects and cannot fail otherwise. The substantive agreement evidence is the efficiency tests
    and test_agreement_without_outliers. The verdict report will give sd_d descriptively against
    se_LS sqrt(1/eff - 1), about 0.14 (Huber) and 0.17 (t) on the slope; VALIDATION will not present family 2 as
    more than this.
  - N5: the prereg field `rule_verbatim_r1_agreement` (line 12) ends with a paraphrase ("(task spec R2 acceptance;
    toy count so that ... beta = 0.2)") that is not spec text, and drops the spec's ", with sigma_comb estimated by
    bootstrap when the compared quantity is a variance or a ratio (heavy tails)". Not material (d is a mean); the
    prereg is not edited.
  - N6, known limitation: the run-time `interval-toy-calibrated` verdict compares toy and analytic intervals with
    CALIBRATION_TOLERANCE 0.1 of the half-width and no z sigma_comb term (§3.6 asks for the R1 approximation rule);
    at 200 toys the label is partly noise. The reported interval is the calibrated one either way. Code not changed
    now (the study pins robust_fit.py); documented in `likelihood-fitting.md`; a later fix adds the MC-error term.
  - N7: wording fixed in the record and references (above); robust.py docstring left.
  - N8: no scale is estimated; k and the t scale are in units of the declared sigma, so a misstated sigma changes the
    effective k, the t Fisher covariance and the toys. Stated in `likelihood-fitting.md`; no `sigma-known` condition
    added now (it would change robust_fit.py and the contract, which the study pins); candidate for a later package.
  - N9: Baseline bullet and the applicability/ledger line added. N10: Scope reason added.
- The bias test of `test_robust.py` uses thresholds set after seeing the observed values (above): it demonstrates
  the O(sigma_x^2) bias, it is not an acceptance test.
