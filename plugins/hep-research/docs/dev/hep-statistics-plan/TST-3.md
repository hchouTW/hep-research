# TST-3 Choice of χ² form and GoF

- Spec: Part B §6.3 TST-3 (phase 2, order 2.3; depends on R2, R6b)
- Branch / FORK: hepstats/tst-3 / fa7345440 (fa734544077, merge of hepstats/fix-audit-timeout)
- Status: done (ready for integration). Step 8 accepted (r7); step 9 done (8011f49e9); step 10 confirmed at 8011f49e9
  (static-final8 and units-final8 match FORK and units-final7)

## Current state check
- Search commands (plugin, docs/dev excluded): `rg -n -i 'neyman|pearson|baker.?cousins|saturated|deviance'`,
  `rg -n -i 'chi2.form|least.squares|min.expected|gagunashvili|weighted hist|binned_chi2|sumw2'`,
  `rg -n 'shape.gof|shape_gof|def gof|fit_yields'`; capability-map/matrix rows for goodness of fit.
- Existing implementations found:
  - `skills/hep-statistics/scripts/sensitivity_and_gof.py` `gof` (FORK lines 104-161): Poisson ML yields of fixed
    templates (`fit_yields`: EM then damped Newton), saturated deviance (Baker-Cousins likelihood chi2), parametric
    bootstrap with refits, Pearson/Neyman only when every fitted expectation >= `--min-expected` (5 [Proposal]) and
    every count > 0; R6b applicability declaration (`model-feasible`, `fit-converged`, `toy-fit-failures`,
    `chi2-expected-counts`).
  - `core/stats/likelihood_limits.py:1503` `shape_gof`: saturated GoF with nuisances and constraint terms, toys
    redraw the auxiliaries; chi2 reference labeled approximate. Not declared (not among R6b's first ten).
  - `skills/hep-ml/scripts/domain_shift_report.py:105` `binned_chi2`: chi2 = sum (w_r/W_r - w_t/W_t)^2 /
    (s_r/W_r^2 + s_t/W_t^2) with chi2(k - 1) reference (`chi2_sf`), on quantile bins of the pooled sample.
  - `skills/hep-statistics/scripts/efficiency.py turn-on-chi2`: Neyman chi2 on efficiency points, routes to the
    binomial likelihood below 10 [Proposal] passing/failing events (a precedent for the route pattern).
  - `skills/hep-statistics/references/inference-recipes.md:136-141` (Goodness of fit): the sentence the spec names
    ("biases the fitted normalization at small counts").
- Differences from the spec's "Current state":
  - As stated, with one finding the spec does not mention: `fit_yields` (the fit of `gof`) shortened the Newton step
    of every yield when one yield headed to the y = 0 boundary and then declared convergence on the small relative
    step, before the other yields reached the maximum. On 15000 background-only gof inputs (20 bins, a signal
    template at zero yield) the reported deviance was too high by up to 1.3e-4; at about 0.5 events per bin the
    fitted total was up to 0.61% below the observed total while flagged converged (22 of the 300 test data sets
    above 0.3%; 0.88% in 20000 further data sets). Fixed here (in scope: TST-3's
    acceptance "the Baker-Cousins normalization equals sum N exactly" fails without it); registered as a sci-fix.
  - The weighted chi2 of `domain_shift_report.py` is algebraically the statistic (W1 w2 - W2 w1)^2 /
    (W1^2 s2_2 + W2^2 s2_1) (the same expression multiplied out). The spec's "replaced by Gagunashvili's statistic"
    is not taken: I could not verify the reference from the repository (no record cites it; citations are never
    made from memory), so the spec's other option, toy calibration, is implemented.

## Scope
As specified, narrowed in two places (reasons above and under Open issues):
- `sensitivity_and_gof.py` extended (no new script): `fit` (Baker-Cousins default for fits to unweighted histograms),
  `chi2-fit --form pearson|neyman` (display or high-count use, with the spec's route/refuse rules), `compare-weighted`
  (toy-calibrated weighted-histogram chi2). The weighted chi2 is calibrated with toys; Gagunashvili's statistic is not
  implemented (unverified citation).
- `domain_shift_report.py` (hep-ml) code is not changed (cross-owner); its reference page gets an appended paragraph
  pointing to the calibrated comparison (pre-approved coordination Q4).
- `likelihood_limits.py shape-gof` is unchanged ("align"): it already uses the Poisson likelihood with toy
  calibration; its applicability declaration belongs to T2 (beyond R6b's first ten).
- `inference-recipes.md` sentence corrected as the spec states.
No contract schema, vocabulary or version change; the tool contract instance gains three operations (1.2.0).

## Design
Files:
- `skills/hep-statistics/scripts/sensitivity_and_gof.py`
  - `_template_model(doc, purpose)`: the input checks of `gof` (unchanged messages) shared with `fit`/`chi2-fit`;
    `fit` additionally rejects all-zero counts, more templates than bins, and non-integer counts with a pointer to
    `compare-weighted` (the Poisson likelihood does not apply to weighted histograms); non-finite counts are now
    rejected for `gof` too (an `inf` passed the old integer check).
  - `_projected_newton(n, A, y, form, iters, tol)` minimizes the convex objective (Poisson sum(nu - n ln nu),
    Pearson, Neyman) over y >= 0: Newton on the free yields; a yield at or below 1e-12 (1 + total) whose gradient
    pushes it down is held (active set); step shortened so no free yield falls below a tenth of its value, then
    halved until the objective does not increase; converged only when the relative step < 1e-10 AND the KKT
    conditions hold (|y_j g_j| and the negative part of g_j * total within 1e-6 objective units plus 1e-12 of
    |objective| + N). `fit_yields` = EM start + this (the sci-fix); `fit_yields_chi2` = this from the Poisson yields.
  - `fit_counts` (`fit`): yields, fitted and observed totals, deviance, ndof, display Pearson/Neyman under the gof rule.
  - `chi2_fit` (`chi2-fit`): yields, totals, chi2, `expected_normalization_bias` (+k/2 or -k, labeled asymptotic).
  - `compare_weighted` (`compare-weighted`): X2 over bins not empty in both; r_ji = s2/w (empty bin: the histogram's
    total s2/W); pooled p_i = (w1/r1 + w2/r2)/(W1/r1 + W2/r2), normalized; toys m ~ Poisson(W_j p_i / r_ji), w = r m,
    s2 = r^2 m, in chunks of 20000; p = (1 + exceedances)/(toys + 1); a toy with an empty histogram counts as an
    exceedance (reported). Asymptotic chi2(k_used - 1) only when neither warn condition fires (`chi2_sf` of
    `core/stats/statistical_toys.py`, standard library).
  - `gof` output gains `fit_statistic` (additive, Q6).
- `contracts/tool_contracts/sensitivity_and_gof.json` (+ regenerated `core/stats/applicability_table.json`):
  - `fit` (method `poisson-likelihood-template-fit`): `model-feasible` (reject), `fit-converged` (fail),
    `chi2-expected-counts` (warn, 5 [Proposal], overridable; `--min-expected` is its override).
  - `chi2-fit` (method `pearson-neyman-chi2-template-fit`): `model-feasible` (reject); `neyman-zero-count` (computed
    `neyman_defined`, refuse: the form was asked for explicitly, so the spec's "refuse if the user explicitly asked
    for Neyman" applies; the implicit case, Neyman shown for display in `gof`/`fit`, is withheld and the deviance is
    used, the route half of the rule); `chi2-fit-counts` (min(count, Poisson-fitted expectation) >= 5 [Proposal],
    route to `fit`); `chi2-normalization-bias` (computed (k/2 or k)/sqrt(N) <= 0.1 [Proposal], route to `fit`): the
    spec's "k/N not negligible" made concrete as the bias against the Poisson error sqrt(N) of the total, i.e.
    relative bias k/N against relative error 1/sqrt(N); 0.1 sigma inflates the mean squared error of the total by 1%;
    `fit-converged` (fail).
  - `compare-weighted` (method `weighted-histogram-chi2-homogeneity`): `nonnegative-weights` (reject: sumw >= 0,
    sumw2 >= 0, both zero or both positive, sumw2 <= sumw^2; sums from mixed-sign weights that still satisfy these
    cannot be detected from histograms, stated in the reason); `weights-uniform-across-bins` (max_j max_i r/min_i r - 1
    <= 1e-6, not a proposal, overridable; warn: asymptotic withheld); `effective-counts` (min over used bins of both
    histograms of w^2/s2 >= 5 [Proposal], warn).
  - shared conditions: none apply (reasons in the contract).
- Ledger items: the condition ids above; a route gives `result: fail, action: method-switched, method_switched_to: fit`
  followed by the `fit` ledger (as `efficiency.py`'s `_merge`), `requested_form` in the output.
- Documentation: `inference-recipes.md` Goodness of fit (corrected sentence; new bullets for `fit`, `chi2-fit`,
  weighted histograms; inserted before the "A good GoF p-value" bullet, not at the section end, where TST-1 appends);
  `applicability.md` (override bullet); hep-ml `robustness-and-distribution-shift.md` (appended paragraph and link);
  `docs/capability-matrix.md` (capability row after the sensitivity row; three declaration rows after the `gof` row,
  not at the table end where siblings append); `docs/capability-map.json` (TST-3 inserted after TST-2 in
  `fits-and-limits` items; md regenerated); CHANGELOG; VALIDATION; reference inventory regenerated. No SKILL.md or
  `core-stats-guide.md` change (the Step 0 GoF row already routes to `sensitivity_and_gof.py gof`); no new script or
  helper, so no registry or README count change.
- Tests (written before running the implementation on them; tolerances in the module docstring, fixed before the
  first run):
  - `tests/skills/hep_statistics/test_chi2_forms.py` (fast tier, about 4 s): oracle (closed forms; SciPy
    trust-exact; Baker-Cousins total exact at 0.5-50 events per bin; weighted formula equals the domain-shift form and
    the classic equal-total form; unweighted toy p equals chi2 p); `BoundaryFit` (sci-fix regression: total and
    convergence at the boundary; SciPy L-BFGS-B bounded oracle); acceptance (`NormalizationBias`, `ShapeBias`);
    coverage (`WeightedCalibration`, §7.1 one-sided rule for discrete p-values, m = 4); negative benchmarks
    (12 rejected inputs, refusal, routes, infeasible, missing declaration); ledger and labels (route and warning reach
    `result_artifact.py` and the gate summary; overrides recorded; contract equals table).
  - Metamorphic (T1 integrated, so added here): `tests/core/metamorphic_cases_tst3.py` (bin reordering of the three
    fit forms and of the weighted chi2; template-label swap), registered with one line in `tests/core/metamorphic.py`
    `CASE_MODULES`; property tests in `test_chi2_forms.py` (histogram swap and weight-scale invariance).
  - Tier (A9.6): every criterion fits the fast tier at its full count (whole module about 4 s on the login node), so no
    Slurm study and no preregistration file. The fixed seeds make each check deterministic.
  - Pre-registration (A4 #5): the test tolerances are those required by Part B (acceptance) and §7.1 (coverage rule),
    fixed in the test docstring; no decision rule beyond the spec's criteria. The two [Proposal] thresholds of
    `chi2-fit` (5, 0.1) are overridable defaults (§3.5 convention), not pre-registered criteria.

## Verification
- Commits compared: FORK fa7345440 against HEAD 84ce85e81, the campaigns' commit; 84ce85e81 renames the forbidden
  variable name `tmp` in test_chi2_forms. The final code commit is 106e40faf, which adds one FILL entry to
  test_cli_input_fuzz (rerun on the login node).
- Static checks:
  - FORK: `TST-3-static-fork-1` (job 8230100) completed with 29 pass, 1 fail and 2 skip. The fail is
    `packaging_scan`, known: VALIDATION.md is over 2 MiB (FIX-VALIDATION-VOLUMES).
  - HEAD: `TST-3-static-head-n-13` at 84ce85e81 (job 8239460) gives the same result as FORK, check by check.
  - The earlier HEAD run `TST-3-static-head-c3-5` at 0c2a63001 (job 8230378) agreed with FORK except `naming`. That
    difference was a TST-3 defect, fixed in 84ce85e81; the comparison is in Batch runs. All 14 profile-tests checks
    pass at FORK and at 0c2a63001.
- Unit modules (coverage rule and list in Batch runs): the same 792 modules (`$HUB/.hepstats/TST-3/units-all3.txt`)
  at both commits.
  - FORK: `TST-3-units-fork-all3-11` (job 8238428).
  - HEAD: `TST-3-units-head-n-14` at 84ce85e81 (job 8240211). Both pilots: chunk c0000, 32/32 OK. The full runs are
    `TST-3-units-head-n-15` and `TST-3-units-fork-all3-16`, waiting for submissions to resume.
  - `TST-3-units-head-all3-12` at 0c2a63001 was submitted (2026-12-08T00:04Z) before the fix. It is superseded for
    the comparison, which uses 84ce85e81; the orchestrator closes it once its jobs are collected.
  - The 71 registered-profile modules are covered by the static `profile-tests:<id>` checks.
- Results: Batch runs. Static checks are identical at FORK and HEAD. Unit modules differ only as expected or as
  explained, after the test_cli_input_fuzz fix in 106e40faf.
- Final (step 10) at 8011f49e9, the final commit:
  - `TST-3-static-final8-33`: 29 pass, 1 fail (packaging_scan, known), 2 skip, identical to static-fork-1 check by
    check; 14 profile-tests pass.
  - `TST-3-units-final8-34` and `-35` (the VALIDATION readers, 295 modules, all in the final7 list): 292 OK, 3 failed
    (test_run_all_checks, test_geant4_thin_silicon, test_batch_privacy), the same as at FORK. Every module equals
    units-final7 in status and test count, except test_multiple_testing, which passes now (the known Sidak tie flake
    failed in final7). The failing tests inside the 3 modules are identical to units-final7.
- Login node (S3 Python 3.13, NumPy 2.4.6, SciPy 1.17.1):
  - At 84ce85e81: `test_chi2_forms` 28 OK, and the full-tree `tools/check_naming.py` passes with no new findings.
  - At 0c2a63001:
    - `test_sensitivity_and_gof`, `test_metamorphic`, `test_applicability_contracts` and `test_applicability_tools`
      OK.
    - `test_scifix_ledger`, `test_scifix_schemas` and `test_scifix_advisories` 58 OK; `scifix_advisories.py check`
      passed.
    - `check_wiring --since FORK` passes with no new gaps; `insert_interpreter_guard --check` passes.
    - Step-7 git checks pass: CHANGELOG/VALIDATION append-only, no signed-off sci-fix entry changed, no path join into
      left-out folders.
  - At 1b28ec881:
    - `test_shipped_links`, `test_domain_shift_report`, `test_reference_links`, `test_capability_map` and
      `test_reference_soft_budget`, together with the four 0c2a63001 modules above: 153 tests OK, 3 skipped.
    - Tool contract check, `build_applicability_table --check`, `capability_map --check`, `reference_inventory
      --check`, `skill_scripts --check` and `check_layering` pass.
    - The `check_naming --base` result recorded at that time was misread; see the naming finding above.
- Measured values: VALIDATION `HEPSTATS-TST-3` and `HEPSTATS-TST-3-C3`.

## Independent review

## Step 0 default tools

## Test timings and optional modules
- `tests.skills.hep_statistics.test_chi2_forms`: 28 tests, about 5 s (login node). Needs NumPy (SciPy for two
  oracles); neither
  pyhf nor ROOT.
- `tests.core.test_metamorphic` gains three cases (well under 1 s).

## Deferred metamorphic tests
- none (T1 is integrated; the cases are registered here).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| TST-3-static-fork-1 | full | fa7345440 | static-fork | approved, submitted by the orchestrator | 8230100 | COMPLETED | 1.15 (8 CPU x 8:39) | 1/1 chunk | 29 pass, 1 fail (packaging_scan, known), 2 skip |
| TST-3-static-head-2 | full | 1b28ec881 | static-head | superseded, not submitted | | | | | superseded by TST-3-static-head-c3-5 |
| TST-3-units-fork-3 | pilot | fa7345440 | units-fork | rejected at approval, not run | | | | | item 7: list missed readers |
| TST-3-units-head-4 | pilot | 1b28ec881 | units-head | superseded, not submitted | | | | | superseded by TST-3-units-head-c3-6 |
| TST-3-static-head-c3-5 | full | 0c2a63001 | static-head-c3 | approved, submitted by the orchestrator | 8230378 | COMPLETED | 0.96 (8 CPU x 7:14) | 1/1 chunk | 28 pass, 2 fail (packaging_scan, known; naming, new: TST-3 defect, fixed in 84ce85e81), 2 skip |
| TST-3-units-head-c3-6 | pilot | 0c2a63001 | units-head-c3 | rejected at approval, not run | | | | | item 7: list missed readers |
| TST-3-units-fork-all-7 | pilot | fa7345440 | units-fork-all | rejected at approval, not run | | | | | item 7 (second, A4 #14): profile and two other test modules missing |
| TST-3-units-head-all-8 | pilot | 0c2a63001 | units-head-all | rejected at approval, not run | | | | | item 7 (second, A4 #14): profile and two other test modules missing |
| TST-3-units-fork-all2-9 | pilot | fa7345440 | units-fork-all2 | rejected at approval, not run | | | | | item 7 (third): unregistered profile's modules missing |
| TST-3-units-head-all2-10 | pilot | 0c2a63001 | units-head-all2 | rejected at approval, not run | | | | | item 7 (third): unregistered profile's modules missing |
| TST-3-units-fork-all3-11 | pilot | fa7345440 | units-fork-all3 | approved, submitted by the orchestrator | 8238428 | COMPLETED (hpa-wn13, 4:50) | 0.08 | chunk c0000 | 32/32 modules OK; records NUL scan clean |
| TST-3-units-head-all3-12 | pilot | 0c2a63001 | units-head-all3 | approved, submitted 2026-12-08T00:04Z (before the fix) | | | | | superseded for the comparison (uses 84ce85e81, TST-3-units-head-n-14); closed by the orchestrator after collection |
| TST-3-static-head-n-13 | full | 84ce85e81 | static-head-n | approved, submitted by the orchestrator | 8239460 | COMPLETED (hpa-wn07, 8:30) | 1.13 (8 CPU) | 1/1 chunk | 29 pass, 1 fail (packaging_scan, known), 2 skip; identical to static-fork-1; NUL scan clean |
| TST-3-units-head-n-14 | pilot | 84ce85e81 | units-head-n | approved, submitted by the orchestrator | 8240211 | COMPLETED (hpa-wn21, 3:32) | 0.06 | chunk c0000 | 32/32 modules OK (same modules as the FORK pilot, all OK there); NUL scan clean |
| TST-3-units-head-n-15 | full | 84ce85e81 | units-head-n | submitted by the orchestrator | 8240962 | 24/24 COMPLETED (hpa-wn23) | about 1.5 | 25/25 chunks with the pilot | 780 OK, 12 failed: 11 as at FORK, plus test_cli_input_fuzz (TST-3 defect, fixed in 106e40faf); NUL scan clean |
| TST-3-units-fork-all3-16 | full | fa7345440 | units-fork-all3 | submitted by the orchestrator | 8240883 | 24/24 COMPLETED (hpa-wn20, hpa-wn23) | about 1.7 | 25/25 chunks with the pilot | 779 OK, 13 failed (11 pre-existing, test_chi2_forms absent, test_hep_detector_audit timeout); NUL scan clean |
| TST-3-static-final-17 | full | 106e40faf | static-final | approved (orchestrator) | | | | | superseded by the step-8 text fix; context only |
| TST-3-units-final-18 | pilot (single chunk) | 106e40faf | units-final | approved (orchestrator) | | | | | superseded by the step-8 text fix; context only |
| TST-3-static-final2-19 | full | b6fde8bfd | static-final2 | not submitted | | | | | superseded by the re-review text fix (853393643) |
| TST-3-units-final2-20 | pilot (3 chunks) | b6fde8bfd | units-final2 | not submitted | | | | | superseded by the re-review text fix (853393643) |
| TST-3-units-font-fork-21 | pilot (single chunk) | fa7345440 | units-font-fork | submitted by the orchestrator | 8242269 | 1/1 COMPLETED (4:15) | about 0.1 | 1/1 | 6/6 OK (FORK baseline for the 6 font-cache modules); NUL scan clean (orchestrator and mine, 8 files of records/ and outputs/) |
| TST-3-static-final3-22 | full | 853393643 | static-final3 | not submitted | | | | | superseded by the r3 text fix (22283e28a); the approver judged it would have passed |
| TST-3-units-final3-23 | pilot c0000 of a 3-chunk campaign | 853393643 | units-final3 | not submitted | | | | | superseded by the r3 text fix (22283e28a); the approver's coverage findings are folded into -25 |
| TST-3-static-final4-24 | full | 22283e28a | static-final4 | not submitted | | | | | superseded by the r4 text fix (336fba7e7); the approver would have approved it |
| TST-3-units-final4-25 | pilot c0000 of a 3-chunk campaign | 22283e28a | units-final4 | not submitted | | | | | superseded by the r4 text fix (336fba7e7); the approver's scan found no missed module |
| TST-3-static-final5-26 | full | 336fba7e7 | static-final5 | approved, not submitted | | | | | superseded by the r5 text fix (07e3fc073) |
| TST-3-units-final5-27 | pilot c0000 of a 3-chunk campaign | 336fba7e7 | units-final5 | approved, not submitted | | | | | superseded by the r5 text fix (07e3fc073) |
| TST-3-static-final6-28 | full | 07e3fc073 | static-final6 | not submitted (stopped by the orchestrator) | | | | | superseded by the r6 text fix (06c378a79) |
| TST-3-units-final6-29 | pilot c0000 of a 3-chunk campaign | 07e3fc073 | units-final6 | not submitted (stopped by the orchestrator) | | | | | superseded by the r6 text fix (06c378a79) |
| TST-3-static-final7-30 | full | 06c378a79 | static-final7 | approved, submitted by the orchestrator | 8244508 | COMPLETED (7:09) | about 1.0 (8 CPU x 7:09) | 1/1 chunk | 29 pass, 1 fail (packaging_scan, known), 2 skip; identical to static-fork-1 and static-head-n-13 check by check; all 14 profile-tests pass; NUL scan clean (orchestrator and mine, 5 files) |
| TST-3-units-final7-31 | pilot c0000 of a 3-chunk campaign | 06c378a79 | units-final7 | approved, submitted by the orchestrator | 8244644 | COMPLETED | | 1/3 chunks | 106 modules: 104 OK, 2 failed (test_batch_privacy, test_geant4_thin_silicon; the same at FORK and HEAD); test counts equal HEAD; NUL scan clean (orchestrator and mine, 108 files) |
| TST-3-units-final7-32 | full (c0001-c0002) | 06c378a79 | units-final7 | approved, submitted by the orchestrator | 8245057 | COMPLETED (20 and 21 min) | | 3/3 chunks with the pilot | 316 modules: 312 OK, 4 failed (3 pre-existing; test_multiple_testing Hypothesis edge in unchanged code, see below); NUL scan clean (orchestrator and mine, 322 files) |
| TST-3-static-final8-33 | full | 8011f49e9 | static-final8 | approved, submitted by the orchestrator | 8245231 | COMPLETED (7:06) | about 0.9 (8 CPU x 7:06) | 1/1 chunk | 29 pass, 1 fail (packaging_scan, known), 2 skip; identical to static-fork-1 check by check; 14 profile-tests pass; NUL scan clean (orchestrator and mine, 5 files) |
| TST-3-units-final8-34 | pilot c0000 of a 3-chunk campaign | 8011f49e9 | units-final8 | approved, submitted by the orchestrator | 8245311 | COMPLETED (18:01) | 0.3 | 1/3 chunks | 99 modules: 96 OK, 3 failed (test_run_all_checks, test_geant4_thin_silicon, test_batch_privacy; pre-existing); every module equal to units-final7 in status and test count; NUL scan clean (orchestrator and mine, 101 files) |
| TST-3-units-final8-35 | full (c0001-c0002) | 8011f49e9 | units-final8 | approved, submitted by the orchestrator | 8245662_0, 8245662_1 | COMPLETED (hpa-wn23, 15:58 and 16:10) | about 0.5 (1 CPU) | 3/3 chunks with the pilot | 295 modules: 292 OK, 3 failed (test_run_all_checks, test_geant4_thin_silicon, test_batch_privacy; pre-existing, same failing tests as units-final7); every module equal to units-final7 in status and test count except test_multiple_testing (OK now, the known Sidak flake in final7); NUL and truncation scan clean (orchestrator and mine, 311 files) |

- `TST-3-units-fork-3` and `TST-3-units-head-c3-6`: rejected at approval (item 7, first rejection: the 85/86-module
  lists missed `test_batch_privacy`, `test_shipped_links`, `test_check_layering`, `test_check_packaging_size`,
  `test_reference_soft_budget`, `test_routing_static`, with no reason recorded); lists kept as
  `$HUB/.hepstats/TST-3/units-{fork,head}.txt.rejected-1`. They had been built from a grep for the touched names only.
- Coverage rule of the new module list (the R7b rule; files changed = `git diff --name-only FORK 0c2a63001`, 22 files
  in the plugin; every one of the 789 test modules checked against each class by
  `$HUB/.hepstats/TST-3/units-coverage.py`, per-module reasons in `units-coverage.json`). The list is the union of:
  1. Named readers: the module names a changed file by path, file name, stem or dotted module name, also as joined
     path pieces (`"evidence" / "sci-fixes.json"`) (70 modules).
  2. Import closure: the module's static import closure inside the plugin (AST, every import statement) reaches a
     changed .py (3 modules: the changed `.py` files are `sensitivity_and_gof.py`, `tests/core/metamorphic.py`, the new
     case module and two test modules).
  3. Whole-tree scanners and copiers: rglob, os.walk, git ls-files, copytree, `**` glob or iterdir in the module, or a
     changed folder (advisories, tool_contracts, references, evidence) named in it (242 modules), including
     `test_batch_privacy`, `test_check_packaging_size`, `test_subprocess_timeouts`, `test_constant_literals`,
     `test_no_bytecode`, `test_outputs_keep_their_version`, `test_check_instruction_text`, `test_check_retired_names`,
     `test_scifix_ledger`.
  1t. Indirect readers (added so that tool-driven tests are caught, e.g. `test_shipped_links` through
     `tools/check_packaging.py`, `test_routing_static` through `tools/check_routing_static.py`): the module imports or
     runs (by file name) a helper that is itself a named reader, a scanner or a changed-folder reader, or imports one.
     Because `contracts/__init__.py` names `core/stats/applicability_table.json`, this class reaches 772 modules.
  4. The earlier lists (86 modules).
  The union is 779 of the 789 modules under `tests/`. The remaining 10 (`test_g4sim_external`, `test_g4sim_philox`,
  `test_g4sim_split`, `test_elements`, `test_repro`, `test_source_density`, `test_cli_input_fuzz_simcal_a`,
  `test_cli_input_fuzz_simcal_b`, `test_symbolic_interpreter`, `test_skill_resources`) are cheap and were added
  anyway. Correction (second rejection): that list was the whole `tests/` tree, not the whole test tree. The script
  scanned only `tests/`.
- `TST-3-units-fork-all-7` (FORK) and `TST-3-units-head-all-8` (HEAD 0c2a63001): modules, pilots at 1 CPU / 2000 MB /
  01:00:00, the same 789 modules at both (`$HUB/.hepstats/TST-3/units-all.txt`, ':' in `--list`), chunks of 32 (25
  chunks, throttle 25). The order balances the chunks by `tools/module_timings.json` (untimed modules at 60 s): every
  chunk is about 595 s of CI time. At FORK `test_chi2_forms` does not exist (an expected import error there).

- `TST-3-units-fork-all-7` and `TST-3-units-head-all-8`: rejected at approval (item 7, second rejection, A4 #14).
  `units-coverage.py` scanned only `tests/`, so 75 `test_*.py` modules elsewhere in the plugin were neither listed
  nor given a reason. User ruling 2026-12-07: "Cover profiles via static".
- Corrected coverage (`$HUB/.hepstats/TST-3/units-coverage.py` now scans every `test_*.py` of the plugin, 864
  modules; the rule reaches 851; per-module reasons are in `units-coverage.json`):
  - The 789 modules under `tests/` are all listed (above).
  - Profile test modules: see the correction after the third rejection below.
  - `docs/dev/cr-propagation/test_workflow_check.py` is added by dotted name (`docs:dev:cr-propagation:test_workflow_check`,
    the form FIX-VALIDATION-VOLUMES confirmed in `hepstats_job.py`; it runs OK on the login node).
  - `skills/hep-computing/assets/event-display/test_page.py`: see the correction below.
- `TST-3-units-fork-all2-9` (FORK) and `TST-3-units-head-all2-10` (HEAD 0c2a63001) are module pilots at 1 CPU /
  2000 MB / 01:00:00. Both use the same 790 modules (`$HUB/.hepstats/TST-3/units-all2.txt`: the 789 `tests/` modules
  plus `test_workflow_check`) in chunks of 32 (25 chunks, throttle 25). The chunks are balanced by
  `tools/module_timings.json` at about 597 s of CI time each.
- `TST-3-units-fork-all2-9` and `TST-3-units-head-all2-10`: rejected at approval (item 7, third rejection). The
  profile `profiles/theory/cr-positron-phenomenology` is not in `profiles/registry.json`, so `run_all_checks.py` has no
  `profile-tests` check for it. Its two modules reach changed code by the rule above: `test_artifacts` through
  `contracts/__init__.py`, `test_model` through `core/status.py`. User ruling 2026-12-07: "Add both, resubmit".
- Corrections to the second-rejection entry:
  - Not all 73 profile test modules are covered by the static campaigns. 71 are covered, by the 14 `profile-tests:<id>`
    checks of the registered profiles (list `$HUB/.hepstats/TST-3/profile-tests-static.txt`; `TST-3-static-fork-1`, `TST-3-static-head-c3-5`; `tools/run_all_checks.py`
    runs a discover in each registry profile's tests folder).
  - Every profile folder with tests was checked against `registry.json`. Only `cr-positron-phenomenology` (2
    modules) is unregistered. The `profiles/` tree is unchanged between FORK and HEAD.
  - Hyphenated folders can be addressed. The earlier statement that the modules runner cannot address them was false.
    `profiles.theory.cr-positron-phenomenology.tests.test_model` and `.test_artifacts` both pass by dotted name from
    the plugin root (login node, OK), as `docs.dev.cr-propagation.test_workflow_check` does. `hepstats_job.py` writes
    the log as `records/<chunk>/<dotted name>.log`, and that file name is valid with hyphens.
  - Both modules are added in the ':' form: `profiles:theory:cr-positron-phenomenology:tests:test_model` and
    `...:test_artifacts`.
  - `skills/hep-computing/assets/event-display/test_page.py` stays excluded. TST-3 does not touch it, and it holds no
    unittest TestCase: it is a command-line Playwright/Chromium check of a built bundle, and `python3 -m unittest` on
    it reports "NO TESTS RAN". The earlier entry called `test_event_display_templates` an equivalent cover; it is not
    one.
- `TST-3-units-fork-all3-11` (FORK) and `TST-3-units-head-all3-12` (HEAD 0c2a63001) are module pilots at 1 CPU /
  2000 MB / 01:00:00. Both use the same 792 modules (`$HUB/.hepstats/TST-3/units-all3.txt`: the 789 `tests/` modules,
  `test_workflow_check` and the two cr-positron-phenomenology modules) in chunks of 32 (25 chunks, throttle 25). The
  chunks are balanced at about 602 s of CI time each.
- Static comparison, FORK (static-fork-1, job 8230100) against HEAD 0c2a63001 (static-head-c3-5, job 8230378), check
  by check from the two check-run records:
  - All 14 `profile-tests:<id>` checks pass at both commits: ams-02, eic, synthetic-collider, detector-atlas,
    geometry-cases, cr-secondary-antiprotons, cr-secondary-ratio, dis-parton-model, drell-yan-lo,
    heliospheric-modulation, higgs-bb-width, qcd-r-ratio, qed-benchmark, tmd-gaussian-lo. Profile-tests comparison:
    agree.
  - Same at both: check_layering, host_manifests, host_neutral, instruction_text, measure_entrypoints,
    naming_registry, ownership, reference_inventory, registry, retired_names, routing_static, rule_registry,
    stanza_consistency and wiring pass; claude-plugin-validate and codex-plugin-load skip; packaging_scan fails at
    both (known, VALIDATION.md over 2 MiB, FIX-VALIDATION-VOLUMES).
  - Differs: `naming` passes at FORK and fails at HEAD with 2 new findings (`naming.common.forbidden`, the variable
    name `tmp` at `tests/skills/hep_statistics/test_chi2_forms.py:71` and `:641`). This is a TST-3 defect. My earlier
    login-node `check_naming --base` run was misread as a pass. Fixed in 84ce85e81 (`work_dir`); the full-tree
    `tools/check_naming.py` passes on the login node with no new findings.
  - Because HEAD changed, the static check and the unit pilot are re-prepared at 84ce85e81: `TST-3-static-head-n-13`
    and `TST-3-units-head-n-14` (same 792-module list, 25 chunks, throttle 25). `TST-3-units-head-all3-12` (at 0c2a63001)
    had already been submitted (2026-12-08T00:04Z) before the fix. It is superseded for the comparison, which uses
    84ce85e81.

- NUL-byte scan (user rule 2026-12-08, after the ceph fault on hpa-wn22/23/24): every collected TST-3 campaign used
  here was scanned byte by byte (`records/` and `outputs/`):
  - static-fork: 5 files, 31672 B, 0 NUL bytes.
  - static-head-n: 5 files, 31670 B, 0 NUL bytes.
  - units-fork-all3: 34 files, 7693 B, 0 NUL bytes.
  - units-head-n: 34 files, 9541 B, 0 NUL bytes.
  - None had an empty file. None ran on hpa-wn22/23/24: the hosts were wn13, wn21 and wn07.
- Static comparison at the final code commit, FORK (static-fork-1) against HEAD 84ce85e81 (static-head-n-13): the
  results are identical check by check (29 pass, 1 fail, 2 skip at both). The 14 `profile-tests:<id>` checks pass at
  both, `naming` now passes at HEAD, and `packaging_scan` fails at both (known).
- Unit pilots, FORK (units-fork-all3-11) against HEAD (units-head-n-14): chunk c0000 has 32 modules, all OK at both,
  including `test_sensitivity_and_gof`. Wall time was 4:50 and 3:32 for about 602 s of CI time, against the
  01:00:00 limit.
- Full requests, with the resources kept from the pilots (1 CPU / 2000 MB / 01:00:00, 25 chunks, throttle 25,
  max 51 core-hours each): `TST-3-units-head-n-15` (HEAD) and `TST-3-units-fork-all3-16` (FORK). The FORK full run is
  needed for a module-by-module FORK/HEAD comparison. Both wait for submissions to resume.

- Full unit runs, FORK fa7345440 (`TST-3-units-fork-all3-16`, job 8240883) against HEAD 84ce85e81
  (`TST-3-units-head-n-15`, job 8240962), each merged with its pilot chunk to 25/25 chunks and 792 modules:
  - NUL-byte scan, byte by byte over `records/` and `outputs/`: 842 files in each campaign, 0 NUL bytes, no empty
    file. Every one of the 792 module logs in each campaign has its unittest summary line. I searched the whole log,
    not only its tail: `test_g4proto_reacquire` and `test_reference_inventory` print subprocess JSON after the summary.
  - Hosts: FORK ran on hpa-wn13 (pilot), hpa-wn20 (11 chunks) and hpa-wn23 (13). HEAD ran on hpa-wn21 (pilot) and
    hpa-wn23 (24), starting from 03:38Z on 2026-12-08. hpa-wn23 is one of the nodes named in the ceph fault. The
    orchestrator reports it was not drained when these chunks ran; their records are complete and free of NUL bytes,
    and FORK and HEAD agree module by module except for the cases explained below. The HEAD pilot chunk ran on
    hpa-wn21 at about 01:35Z, before wn21 began draining for ceph, and its scan was clean, so it stays valid.
  - Same verdict and test count at both commits for 777 modules. Of these, 11 fail identically at both and are not
    TST-3 defects: `test_batch_privacy`, seven `tests.examples` modules (`ams_flux_ratio`, `collider_angular`,
    `detector_resolution_and_recasting`, `geant4_thin_silicon`, `ml_classifier_to_inference`, `published_comparison`,
    `qed_prediction`), `test_spectrum_plot_com5`, `test_ci_plan` and `test_run_all_checks`.
  - Expected differences:
    - `test_chi2_forms` errors at FORK because the module does not exist there; 28 OK at HEAD.
    - `test_metamorphic` has 21 tests OK at FORK and 24 OK at HEAD (the three TST-3 cases).
  - `test_hep_detector_audit` fails at FORK and is OK at HEAD. The failure is a timeout: `cherenkov_time_imaging.py
    reconstruct` did not finish within 60 s. This is load-dependent and outside TST-3, which does not touch
    hep-detector.
  - `test_cli_input_fuzz` is OK at FORK and fails 3 subtests at HEAD. This is a TST-3 defect: the fuzz fills required
    options that have no FILL entry with "1", and argparse refused `chi2-fit --form 1` with a usage error. Fixed in
    106e40faf (FILL gains `"--form": "pearson"`); the module passes at 106e40faf on the login node (5 OK, 267 s).
- Final code commit: 106e40faf. It changes only one entry in that test file's FILL dict since the campaigns' 84ce85e81.
  Confirmation at 106e40faf, as the orchestrator decided:
  - `TST-3-static-final-17`: a static check (8 CPU / 16000 MB / 02:00:00, `--layout static --shards 1 --jobs 2`).
  - `TST-3-units-final-18`: one chunk at 1 CPU / 2000 MB / 01:00:00, throttle 1; under the single-chunk ruling it
    counts as its own pilot. Its modules, by the coverage rule from the one changed file:
    - `tests.skills.hep_statistics.test_cli_input_fuzz` itself;
    - `test_cli_input_fuzz_simcal_a` and `_simcal_b`, which import `FuzzCases` and `CALIB_A`/`CALIB_B` from it;
    - `tests.skills.test_documented_output_claims`, which names its test nodes.
    No other module names or imports it. Estimated about 560 s of CI time.

- `TST-3-static-final-17` and `TST-3-units-final-18` (at 106e40faf) are superseded by the text fix after step 8 and
  are kept as context only. The orchestrator collects them.

## Step-8 review (2026-12-08, `$HUB/.hepstats/reviews/TST-3-step8.md`): REJECT on B1, addressed
- B1 (blocking): "up to 0.3% below the observed total" was false. Recomputed with
  `$HUB/.hepstats/TST-3/b1_shortfall.py` (FORK `fit_yields`, output in `b1_shortfall.txt`):
  - On the test's 300 data sets every fit was flagged converged, with a shortfall of up to 0.6104%; 22 data sets were
    more than 0.3% short.
  - On 20000 further data sets (seed 1) the maximum was 0.8757%, the 99% quantile 0.4759% and the 99.9% quantile
    0.6645%.
  - The exhaustive figure is 7.5e-3 sum N (7.53e-3, 7.25e-3 and 6.98e-3 in the three domains).
  - Corrected in: the SFA-2026-070 `impact.bias` (and `modified`); the sci-fix title; the CHANGELOG TST-3 entry;
    VALIDATION HEPSTATS-TST-3 (the boundary row) and HEPSTATS-TST-3-C3 (7e-3 became 7.5e-3); the test_chi2_forms
    docstrings (the 0.3% one, plus "3e-3 to 7e-3" and "7e-3"); and this record.
  - For CHANGELOG and VALIDATION I edited lines that TST-3 itself added after FORK, so both files still have only
    additions against FORK (26 and 48 insertions, 0 deletions). This keeps the append-only rule, which is measured
    against FORK; no line that existed at FORK changed.
- N1: the sci-fix note now says "121 SciPy subtests plus the total check".
- N2: the compare-weighted docstring states the limits. The scaled Poisson is exact for one weight per bin and
  matches only the mean and variance of a weight distribution within a bin; p_i is a plug-in estimate; the calibration
  was validated with one weight per bin at 50 to 1000 events per bin, not at low effective counts. inference-recipes
  gains a short version.
- N3: follow-up, under Open issues.
- N4 (pre-existing): a bin where every template and the count are zero gives a NaN Hessian (`n / nu**2` with
  nu**2 underflowing), so `fit` and `gof` report "did not converge", exit 1, at FORK as at HEAD. It fails closed.
  Noted, not changed in TST-3; follow-up under Open issues.
- N5: "whatever the count per bin" became "leading order in 1/mu per bin; it does not vanish at high counts" in the
  docstring and in the `expected_normalization_bias` label; inference-recipes says "at leading order".
- N6: inference-recipes keeps the attribution on the weaker statement, as at FORK ("can still be biased when counts
  are small (Baker and Cousins say so too)"), and states separately that the shape bias is O(1/N).
- N7: noted. The 1.3e-4 deviance figure is a development measurement, disclosed in the sci-fix gaps. The reviewer's
  own setup gave the same order (at most 4.1e-5).
- N8: noted. The advisory `fixed_commit` is the first fix, 38dc2d7c3; the 3/242 non-converged residue, fixed in
  3ea3c6bfc, was never silent. Both are disclosed in the gaps.
- N9: noted. The toy p-value in the same-weights configuration has P(p <= 0.05) = 0.060, against the bound 0.0654
  (+1.45 sigma): within the pre-registered rule, slightly anti-conservative.
- Font cache (orchestrator, 2026-12-08): the shared matplotlib font cache was empty from 01:32Z to about 05:00Z.
  Six modules in the full unit runs errored identically at FORK and HEAD for that reason and are not evidence:
  `tests.examples.test_ams_flux_ratio`, `test_collider_angular`, `test_detector_resolution_and_recasting`,
  `test_ml_classifier_to_inference`, `tests.skills.hep_authoring.test_spectrum_plot_com5` and
  `tests.tools.test_ci_plan`. They are rerun in the final confirmation at FORK and HEAD.

## Final confirmation at b6fde8bfd (after step 8): superseded
- `TST-3-static-final2-19` and `TST-3-units-final2-20` were never submitted. They are superseded by the re-review fix
  (853393643). Their module list left out the indirect-reader class under a blanket "text only" reason; the approver
  rejected that reason (2026-12-08). `TST-3-units-font-fork-21` (FORK, the 6 font-cache modules) stays valid and was
  submitted.

## Step-8 re-review (2026-12-08, `$HUB/.hepstats/reviews/TST-3-step8-r2.md`): B1 and N1-N9 confirmed; B2 addressed
- B2 (blocking): the gof deviance impact "about 1e-4" was too small. Recomputed with
  `$HUB/.hepstats/TST-3/b2_deviance.py` (FORK against fixed `fit_yields`, BoundaryFit's generator; output in
  `b2_deviance.txt`):
  - the test's 300 data sets: up to 4.49e-4, with 13 above 1.3e-4;
  - 20000 further data sets: up to 4.51e-4;
  - per-bin scan, 5000 data sets per point: 4.0e-4 at 0.25, 4.3e-4 at 0.5, 5.8e-4 at 1, 7.4e-4 at 2 and 1.15e-3 at
    5 events per bin; 0 at 10 to 100 events per bin.
  - Corrected in the sci-fix title ("up to about 5e-4 (about 1e-3 at 5 events per bin)"), the CHANGELOG entry (lines
    TST-3 added; still additions only against FORK) and the SFA-2026-070 `remedy`. The scoped 1.3e-4 statements
    (15000 background-only inputs) stay as they are.
  - I grepped the whole diff since FORK for other impact figures and checked each:
    - 0.61%/0.88% and 7.5e-3 sum N: recomputed for B1.
    - 1.3e-4: scoped; the reviewer found the same order (at most 4.1e-5) on a different setup.
    - The normalization biases, the calibration rates and the capability-matrix "13-22%": recomputed by the reviewer,
      equal.
- R1: with one free normalization the high-count limits are N + (k - 1)/2 (Pearson) and N - (k - 1) (Neyman); the
  reviewer measured +4.506 and -9.08 at k = 10. Corrected in the docstring, the `expected_normalization_bias` label,
  inference-recipes, the test docstring and VALIDATION HEPSTATS-TST-3 (its own row: leading terms and high-count
  limits). The output value and the routing keep k/2 and k, now stated as a conservative bound.
- R2: noted. The toy p-value is a parametric bootstrap; p_i and W_j are plug-in estimates, as the docstring says.
- R3: noted. The B1 and B2 scripts live under `$HUB/.hepstats/TST-3/` (not shipped). The figures can also be
  reproduced from BoundaryFit's generator with the FORK `fit_yields`.
- R4: noted. The reference-inventory `last_commit` column lags because of the git columns, which are excluded from
  `--check`; it is cosmetic.

## Final confirmation at 853393643 (superseded by 22283e28a; -22 and -23 not submitted)
- `TST-3-static-final3-22`: a static check at 853393643 (8 CPU / 16000 MB / 02:00:00).
- `TST-3-units-final3-23`: pilot c0000 of a 3-chunk campaign at 853393643, 1 CPU / 2000 MB / 01:00:00.
  - 304 modules in chunks of 102, 102 and 100, each about 2514 s of CI time. The full request for c0001-c0002 follows
    the pilot.
  - List: `$HUB/.hepstats/TST-3/units-final3.txt`. Per-module reasons: `units-final3-reasons.json`, from
    `units-coverage-final.py` with base 84ce85e81.
  - The list is the union of these classes:
    1. Named readers (51 modules).
    2. Tool-mediated readers (38): the module imports or runs (by `x.py`) a helper whose code names a changed file
       as a whole string literal outside docstrings, or a changed helper. The 14 such helpers are:
       - `tools/run_required_backends.py`, `scifix_ledger.py` and `scifix_advisories.py` (sci-fixes.json);
       - `tools/reference_inventory.py`, `check_instruction_text.py`, `check_retired_names.py` and `check_wiring.py`
         (CHANGELOG/VALIDATION);
       - `tools/skill_scripts.py`, `insert_interpreter_guard.py` and `platform_checks.py` (skill_scripts.json);
       - the two `docs/dev/*/workflow_check.py` (VALIDATION.md);
       - `skills/hep-computing/scripts/extract_names.py`. It has "CHANGELOG.md" only as a conventional file name, and
         the approver found no read; its 8 modules are included anyway, since that is cheap;
       - `sensitivity_and_gof.py`.
       This class includes `tests.tools.test_run_required_backends`.
    3. Import closure (5 modules).
    4. Whole-tree scanners and copiers in the module itself (254).
    5. Modules that run a helper scanning the whole plugin tree (14 more): `tools/check_packaging.py`,
       `check_ams_optional.py`, `core/protected/identity.py` and `tools/run_all_checks.py`.
    6. The 6 font-cache modules.
  - Left out, one reason per helper group (full lists in `units-final3-reasons.json`):
    - 49 helpers name a changed file only in comments, docstrings or prose messages, with no read at run time. Most
      cite a VALIDATION.md section or `tools/skill_scripts.json` in text. `core/interpreter_guard.py` and
      `core/status.py`, the largest groups of the earlier indirect class, are among them.
    - About 20 helpers scan a tree that their caller or their own fixtures supply. That covers artifacts dirs,
      project or bundle roots, examples' stages, check-run folders and data dirs, none of which holds a file changed
      since 84ce85e81. Examples: `contracts/validate.py`, the `examples/*/run.py`, `evaluate_design.py`,
      `check_manuscript.py`, `check_diagram_sources.py` (skills/hep-authoring by default), `propagation_fit.py`
      (modulation tool sources) and `tools/reconcile_check_runs.py`.
    - The modules the approver named (extract_names, propagation_fit, test_workflow_check, test_routing_tables,
      test_pyhf_adapter_statuses) read no changed file at run time. Any of them in the list are there through another
      class.

## Step-8 round 3 (2026-12-08, `$HUB/.hepstats/reviews/TST-3-step8-r3.md`): REJECT on B3 and B4 (text only), addressed in 22283e28a
- B3: the FORK gof deviance excess grows about as N s^2, where s is the relative shortfall of the fitted total (0.1 to
  0.7%). B2's equal-mix generator has no boundary cases above about 10 events per bin, which hid this.
  - Recomputed with `$HUB/.hepstats/TST-3/b3_deviance_scaling.py` (single-row FORK fits; outputs in
    `b3_deviance_scaling.txt` and `b3_pshift.txt`). Templates are falling(k) and flat, with the falling yield 0 in
    the truth.
  - Largest excess:
    - k = 5: 2.4e-2 at 100 events per bin, 0.17 at 1000, 0.85 at 1e4 and 2.5 at 1e5;
    - k = 20: 8.2e-2 at 100 and 2.4 at 2.5e4 events per bin.
  - Boundary fraction: about 0.5 (0.48 to 0.51 counting exact zero yields of the fixed fit, b5 script; the 0.48 to
    0.73 first recorded here counted floating-point noise, r4 N14). N s^2 against the largest excess: 0.92 to 1.00.
  - Background-only setup (falling slope 3, a Gaussian signal at zero yield, 20 bins): 2.4e-6, 5.2e-6, 4.1e-5,
    3.7e-4 and 3.3e-3 at N = 20 to 2e5. That is linear above 2000 events.
  - gof on the worst k = 5 data set (2000 toys):
    - N = 5e4: chi2 p 1.0e-3 (FORK) against 1.4e-3 (fixed);
    - N = 5e5: 3e-4 against 1.1e-3; the flat yield was short by 1119 events, about 1.6 sqrt(N).
  - Over 2000 data sets the asymptotic p shifted by up to 0.07 at 5e4 events and 0.13 at 5e5. Fifteen and 33 data
    sets, respectively, crossed p = 0.05.
  - The reviewer's example (0.037 to 0.051 at 5e4; 0.009 to 0.023 at 5e5) is the same effect.
  - Corrected:
    - SFA-2026-070: summary ("off", growing with N), remedy (rerun any gof result with a yield at or near zero, the
      scaling, examples) and impact.bias (scaling and examples; 1.3e-4 and 5e-4 kept with their scope; the
      background-only figure grows linearly);
    - the sci-fix title and gaps;
    - CHANGELOG (TST-3's own lines);
    - the VALIDATION boundary row (TST-3's own row).
  - CHANGELOG and VALIDATION are still additions only against FORK (28 and 48).
- B4: VALIDATION normalization-bias row now reads "a mean of at least 20 and at least 11.8 expected events in every
  bin (61.2, 11.8 and 117.6)".
- N11: test docstring now gives the 1/k offset (10% at k = 10, 2% at k = 50) and an MC error of 1 to 2.3% of k/2 or k
  (from the recorded runs).
- N10: recorded as a follow-up (Open issues). No code change.
- N12: noted (FORK batch fits keep stepping converged rows); B3 uses single-row FORK fits.
- Sweep of the remaining quantitative claims in the diff since FORK, checked for hidden scale or scope:
  - The 0.6%/0.61%/0.88% shortfalls are scoped to 0.5 events per bin; the general range 0.1 to 0.7% is now stated
    with the N s^2 scaling.
  - 7.5e-3 sum N: the exhaustive domains, stated as such.
  - The normalization biases are leading terms with the high-count limits (R1). The routing thresholds are 5 and
    0.1 [Proposal].
  - The calibration rates, "13-22%" and "bias 0.79 sqrt(N)" are configuration-stated.
  - 1225 histograms, 121 subtests and 128/139/402 are counts.
  - No other impact figure lacks a scope.

## Final confirmation at 22283e28a (superseded by 336fba7e7; -24 and -25 not submitted)
- `TST-3-static-final4-24`: a static check at 22283e28a (8 CPU / 16000 MB / 02:00:00).
- `TST-3-units-final4-25`: pilot c0000 of a 3-chunk campaign at 22283e28a, 1 CPU / 2000 MB / 01:00:00.
  - 316 modules in chunks of 106, 106 and 104, each about 2587 s of CI time. The full request for c0001-c0002
    follows the pilot.
  - List: `$HUB/.hepstats/TST-3/units-final4.txt`. Reasons: `units-final4-reasons.json`.
  - It folds in the approver's coverage findings on -23. These were added:
    - `tests.core.test_metamorphic`: CASE_MODULES loads metamorphic_cases_tst3 via import_module;
    - `tests.skills.test_cli_contract`: globs skills/*/scripts/*.py;
    - `tests.skills.hep_statistics.test_step0_decision_tree`: runs `sensitivity_and_gof.py --help`;
    - `tests.tools.test_check_naming`: loads check_naming, then extract_names.
  - `units-coverage-final.py` was fixed. It now:
    - follows relative imports;
    - resolves dotted names and .py paths held in non-docstring strings, in files that use import_module,
      spec_from_file_location, run_path or subprocess, transitively;
    - treats wildcard globs over skills/*/scripts, references, evidence or advisories as scanners, in the module and
      in its import-closure helpers (class 3g), including patterns held in string lists.
  - The rerun found 8 more modules: test_toy_ensemble_model (via test_applicability_tools), five hep_authoring
    test_review_* modules, test_skill_resources and test_example_authoring. All are included. Nothing from -23 was
    dropped.
  - Left out explicitly: modules that reach `core/protected/identity.py` only through `contracts/validate.py` and
    `guard.py`. identity hashes the whole tree only in protected mode, and the digest changes at every commit, so it
    carries no package-specific signal (approver, 2026-12-08).
- FORK baseline for the 6 font-cache modules: `TST-3-units-font-fork-21` (job 8242269), 6/6 OK. It replaces the
  font-cache errors of the earlier full FORK run.
  - My NUL scan of its records/ and outputs/ (8 files) is clean.
  - Per module: test_ams_flux_ratio 17, test_collider_angular 13, test_detector_resolution_and_recasting 13,
    test_ml_classifier_to_inference 10, test_spectrum_plot_com5 5 and test_ci_plan 26 tests, all OK.

## Step-8 round 4 (2026-12-08, `$HUB/.hepstats/reviews/TST-3-step8-r4.md`): REJECT on B5 (text only), addressed in 336fba7e7
- B3, B4 and N11 confirmed. The reviewer reproduced the p-shift numbers with seed 11.
- B5: N s^2 holds only with two templates, where one yield stays free once the other is at the boundary. With three
  or more templates the free yields freeze in the wrong split while the total is nearly exact.
  - Recomputed with `$HUB/.hepstats/TST-3/b5_three_templates.py` (output in `b5_three_templates.txt`). Templates:
    flat, falling(k, 1) and a Gaussian (centre 0.5, width 0.1). Truth: half flat, half falling. Single-row FORK fits;
    seeds 21 and 22.

    | k | events per bin | data sets | largest excess | share above 0.1 | rel. total difference at the max |
    |---|---|---|---|---|---|
    | 20 | 0.5 | 3000 | 0.21 / 0.21 | 8.4% / 8.0% | 5e-10 / 4e-7 |
    | 20 | 2 | 3000 | 0.59 / 0.69 | 21% / 22% | 3e-7 / 4e-6 |
    | 10 | 10 | 2000 | 1.31 / 1.29 | 22% / 21% | 4.3e-4 / 3.5e-4 |
    | 10 | 100 | 2000 | 1.29 / 2.31 | 12% / 13% | 2.2e-4 / 7.8e-4 |
    | 10 | 1000 | 1000 | 0.92 / 0.50 | 3.9% / 3.9% | 5e-4 / 5e-4 |

  - gof on the worst 100-per-bin data set (seed 21, 2000 toys): toy p 0.11 (FORK) against 0.15 (fixed); asymptotic
    chi2 p 0.085 against 0.129. The reviewer's case was 0.256 against 0.335.
  - Corrected:
    - SFA-2026-070: summary; how_to_recognize, now "a fitted yield at or near zero" with a note that the total is not
      a usable check; impact.bias, with the two- and three-template cases and each configuration; remedy;
    - the sci-fix title and gaps;
    - CHANGELOG (own lines; 30 additions against FORK);
    - the VALIDATION boundary row (own row; 48 additions).
  - "About 5e-4 at 0.5 per bin" is scoped to two templates (the test's generator).
- N13: two-template seed spread, k = 5, seeds 11, 303 and 404 (b5 script part b):
  - largest excess 0.83 to 0.88 at 1e4 and 2.5, 2.9 and 3.2 at 1e5 events per bin;
  - largest chi2-p shift 0.068 to 0.073 and 0.130 to 0.135;
  - crossings of p = 0.05: 15, 7 and 9 at 5e4 events; 33, 19 and 29 at 5e5 events.
  The texts now give ranges ("about 2 to 3"; 7 to 15 and 19 to 33).
- N14: the boundary fraction is about 0.5 (corrected above).
- N15: s is "typically" 0.1 to 0.7% with a template at true yield zero. In the background-only setup s is about
  0.01% (median 0.007 to 0.012%, max 0.013 to 0.014% at 2000 to 2e5 events; `b5_bkg_shortfall.py` and `.txt`).
- N16: "3e-4 to 1.1e-3" is labelled as the asymptotic chi2 p. The toy p barely changed (0.002 against 0.0015).
- Scope check before committing: every impact figure in the advisory, sci-fix entry, CHANGELOG and VALIDATION row
  now names its template count, bins, truth, number of data sets and seeds (or "one seed").

## Final confirmation at 336fba7e7 (superseded by 07e3fc073; -26 and -27 approved but not submitted)
- `TST-3-static-final5-26`: a static check at 336fba7e7 (8 CPU / 16000 MB / 02:00:00).
- `TST-3-units-final5-27`: pilot c0000 of a 3-chunk campaign at 336fba7e7, 1 CPU / 2000 MB / 01:00:00.
  - Same 316-module list as -25 (`units-final5.txt`; the approver's scan of final4 found no missed module). The
    full request for c0001-c0002 follows the pilot.
  - Reasons file `units-final5-reasons.json`, carried forward from final4 with two changes:
    - the identity exemption is widened to any route to `core/protected/identity.py` or `contracts/identity.py`
      (via guard.py, ledger.py, contracts/project.py, gate.py, geant4_run.py or run_workflow.py). On a dev tree
      `plugin_release()` returns UNKNOWN at both commits, because `_cheaply_different` sees file sizes that differ
      from the release record, so there is no package signal;
    - `evals/routing/tests/test_make_name_variant.py` is left out: it copies the whole plugin tree but lies outside
      the plugin root, so `hepstats_job.py modules` cannot list it (as in earlier approvals).

## Step-8 round 5 (2026-12-08, `$HUB/.hepstats/reviews/TST-3-step8-r5.md`): REJECT on B6 (text only), addressed in 07e3fc073
- B5 confirmed for the geometry measured; N13-N16 handled.
- B6: "O(1) at any count" for three or more templates was a general bound drawn from one well-separated geometry.
  - Recomputed with `$HUB/.hepstats/TST-3/b6_correlated.py` (output `b6_correlated.txt`; single-row FORK fits, every
    one flagged converged). A yield counts as at the boundary when it is <= 1e-6 of the total.
  - Correlated templates, k = 10: flat, e^-x, e^-1.5x and a Gaussian (centre 0.5, width 0.1).
    - Truth 0.4 flat + 0.3 e^-x + 0.3 e^-1.5x (one yield at zero), 200 data sets, seed 31:
      - 100 events per bin: largest excess 1.81, 79% of data sets above 0.1, largest asymptotic p shift 0.13, 4
        crossings of p = 0.05;
      - 1e4 events per bin: 22.6, 50%, 0.57 and 19 crossings. gof on the worst set gave asymptotic p 8.5e-6 (FORK)
        against 0.094 (fixed), and toy p 0.003 against 0.152.
    - Truth 0.5 flat + 0.5 e^-x (two yields at zero), 300 data sets, seed 32:

      | events per bin | largest excess | share above 0.1 | largest p shift | crossings of p = 0.05 |
      |---|---|---|---|---|
      | 100 | 5.29 | 92% | 0.50 | 24 |
      | 1e3 | 18.1 | 85% | 0.83 | 120 |
      | 1e4 | 94.7 | 59% | 0.94 | 114 |
      | 1e5 | 361 | 68% | 0.98 | 149 |

      gof on the worst set at 1e4 events per bin: asymptotic p 7e-21 against 0.047.
  - Well-separated three templates (flat, e^-x, Gaussian; truth half flat and half e^-x; 1000 data sets, seed 33):
    largest excess 1.22 at 10 and 1.39 at 100 events per bin; largest asymptotic p shift 0.13 and 0.14 (N17; the
    reviewer found 0.16).
  - In every configuration, each affected data set (excess > 1e-6) had a yield at the boundary in the fixed fit.
  - The texts now say there is no general bound for three or more templates: O(1) for well-separated templates,
    arbitrarily large and growing with N for strongly correlated ones. They give both examples with their
    configurations and mention the case where all but one yield sit at zero (a total shortfall, as with two
    templates). Changed: the advisory summary, impact.bias and remedy (the remedy action and how_to_recognize are
    unchanged), the sci-fix title and gaps, CHANGELOG (31 additions against FORK) and the VALIDATION row (48).
- N18: `b5_three_templates.py` used an exact `== 0` test. It now uses <= 1e-6 of the total and was rerun. The
  boundary fraction is 0.49 to 0.87, and the other columns are unchanged.
- N19/N20: the texts now say "about 0.8 to 0.9" at 1e4 and "about 2.5 to 3" (2.5, 2.9, 3.2) at 1e5 events per bin.
- Reasons file: the identity wording nit is fixed. The check trips on the file count first, before file sizes.

## Final confirmation at 07e3fc073 (superseded by 06c378a79; -28 and -29 not submitted)
- `TST-3-static-final6-28`: a static check at 07e3fc073 (8 CPU / 16000 MB / 02:00:00).
- `TST-3-units-final6-29`: pilot c0000 of a 3-chunk campaign at 07e3fc073, 1 CPU / 2000 MB / 01:00:00. It uses
  the same 316 modules (`units-final6.txt`) and the reasons file `units-final6-reasons.json` (final5's, with the
  identity wording fixed). The full request for c0001-c0002 follows the pilot.

## Step-8 round 6 (2026-12-08, `$HUB/.hepstats/reviews/TST-3-step8-r6.md`): REJECT on B7 (text only), addressed in 06c378a79
- B6 confirmed: the reviewer reproduced every figure at the recorded seeds, and the boundary claim holds for the
  observed deviance in 24 configurations.
- B7: the recognition rule missed distorted toy p-values. With an interior observed fit the observed deviance is
  exact, but toys that reach the boundary stall and their deviances are inflated, so the pre-fix toy p is too high.
  - Recomputed with `$HUB/.hepstats/TST-3/b7_toy_path.py` (output `b7_toy_path.txt`). Correlated templates (flat,
    e^-x, e^-1.5x and a Gaussian; truth 0.5 flat + 0.5 e^-x). Of 1500 data sets, the 20 interior sets (every fixed
    yield above 0.1% of the total) with the smallest yield share; gof with 2000 toys, seed 1.
  - In every case the observed deviance is identical in the two versions.
    - 1e4 events per bin: toy p 0.45 (FORK) against 0.045 (fixed) at a smallest share of 0.11%; other cases 0.60
      against 0.26 and 0.52 against 0.19.
    - 1e3 events per bin: 0.59 against 0.076, 0.62 against 0.12 and 0.64 against 0.14.
  - The reviewer's cases (0.18 against 0.0025; 0.41 against 0.022) show the same effect.
  - Coordinator's decision: use the broad remedy.
    - SFA-2026-070 remedy: rerun every gof result produced before the fix, whatever its yields and total.
    - trigger: the observed fit or any refitted toy at the boundary.
    - how_to_recognize: every pre-fix gof JSON. A yield at or near zero flags only the observed deviance.
    - impact.bias: the boundary sentence is scoped to the observed deviance, and a toy-path sentence with the
      example above is added.
    - CHANGELOG (32 additions against FORK) and the VALIDATION row (48) mirror the remedy.
- N21: "about 2.5 to 3.2". N22: "about 0.1 to 0.16". N23: the correlated labels now read "(one/two templates
  absent in truth)". N24: noted (one seed per row, labelled). N25: `b5_three_templates.txt` has a note that the
  "N s^2 at max" column is rounding noise for three templates and not used.

## Final confirmation at 06c378a79
- `TST-3-static-final7-30`: a static check at 06c378a79 (8 CPU / 16000 MB / 02:00:00).
- `TST-3-units-final7-31`: pilot c0000 of a 3-chunk campaign at 06c378a79, 1 CPU / 2000 MB / 01:00:00. It uses
  the same 316 modules (`units-final7.txt`) and reasons (`units-final7-reasons.json`). The full request for
  c0001-c0002 follows the pilot.

## Step-8 round 7 (2026-12-08, `$HUB/.hepstats/reviews/TST-3-step8-r7.md`): ACCEPT, conditional on the final7 confirmation
- `TST-3-static-final7-30` and `TST-3-units-final7-31` were approved and submitted by the orchestrator. Nothing under
  the plugin tree changes before they are collected (only this record changes). N26-N30 are follow-ups below.

- `TST-3-static-final7-30` (job 8244508), collected. My NUL scan of records/ and outputs/ (5 files) is clean.
  - Result: 29 pass, 1 fail, 2 skip. The fail is packaging_scan, known at FORK. The skips are
    claude-plugin-validate and codex-plugin-load.
  - It matches `TST-3-static-fork-1` (fa7345440) and `TST-3-static-head-n-13` (84ce85e81) check by check, with
    no difference in any of the 32 checks. All 14 profile-tests checks pass.

- `TST-3-units-final7-31` (pilot c0000, job 8244644), collected. My NUL scan of records/ and outputs/ (108 files) is
  clean.
  - Result: 106 modules, 104 OK and 2 failed.
    - The failures are `tests.adapters.test_batch_privacy` (4 tests) and `tests.examples.test_geant4_thin_silicon`
      (7 tests). They fail identically at FORK (`units-fork-all3`) and HEAD 84ce85e81 (`units-head-n`).
    - Two font-cache modules failed at HEAD-n: `test_collider_angular` and `test_spectrum_plot_com5`. Both are OK
      here and at the FORK font baseline (`units-font-fork-21`).
  - Every other module has the same status and test count as at HEAD-n.
  - The 7 profile modules in the chunk are OK. They were not in HEAD-n, which covered profiles through the static
    profile-tests check.
  - The pilot matches, so the full request `TST-3-units-final7-32` (c0001-c0002) was frozen.

- `TST-3-units-final7-32` (c0001-c0002, job 8245057), collected. My NUL scan of the campaign's records/ and outputs/
  (322 files) is clean. The merged campaign is complete: 316 modules, 312 OK, 4 failed, none timed out.
  - Module-by-module comparison:
    - 287 modules equal 84ce85e81 (`units-head-n`) in status and test count.
    - The 6 font-cache modules equal the FORK baseline (`units-font-fork-21`), all OK.
    - The 21 profile modules are OK; profiles were covered through static profile-tests before.
    - `test_cli_input_fuzz` is now OK. It failed at 84ce85e81 and was fixed in 106e40faf.
    - `test_batch_privacy`, `test_geant4_thin_silicon` and `test_run_all_checks` fail the same way at FORK and
      84ce85e81.
    - `tests.skills.hep_statistics.test_multiple_testing` failed one Hypothesis property:
      - the property is `Properties.test_adjusted_bounds_and_nesting` (200 random examples, not derandomized);
      - the falsifying example is p = [0.25], level 0.25, where Bonferroni rejects and Sidak does not;
      - the code under test, `core/stats/multiplicity.py`, is identical at FORK and 06c378a79 (git diff empty), and
        the same call gives the same result on this tree, so the example fails at FORK too; the FORK and 84ce85e81
        runs did not draw it.
      Not a TST-3 regression. Follow-up for the multiplicity owner (TST-2 area): a floating-point edge at p = level
      in the Sidak rejection, or a tolerance in the nesting property.
- Step 9 (A3.1):
  - The documentation and registries were updated during steps 6-8: CHANGELOG, VALIDATION, the sci-fix entry and
    SFA-2026-070 with their fixture and test registrations, inference-recipes, applicability, capability-matrix,
    tool contract, applicability table, reference inventory and skill_scripts.
  - Added now: VALIDATION section HEPSTATS-TST-3-CHECKS (append-only, 63 additions against FORK), with the static
    and unit campaign evidence, in commit 8011f49e9.
  - No new sci-fix entry. The `review` field is unwritten.
  - `reference_inventory --check` and `check_wiring --since FORK` pass.
- Step 10: after 06c378a79 only VALIDATION.md (and this record) changed. Its readers were computed with
  `units-coverage-final.py`, base 06c378a79, plus the whole-tree scanner helpers: 295 modules, all of them in the
  final7 list, about 6969 s of CI time.
  - That exceeds 300 s, so they run as a campaign: `TST-3-units-final8-34`, pilot c0000 of a 3-chunk campaign (99
    modules per chunk, about 2323 s each). List: `units-final8.txt`; reasons: `units-final8-reasons.json`.
  - A final static campaign runs alongside: `TST-3-static-final8-33`. Both are at 8011f49e9.

- Step 10, collected:
  - `TST-3-static-final8-33` (job 8245231) matches `TST-3-static-fork-1` check by check: 29 pass, 1 fail
    (packaging_scan), 2 skip. All 14 profile-tests checks pass.
  - `TST-3-units-final8-34` (pilot c0000, job 8245311): 99 modules, 96 OK. The 3 failures are pre-existing.
    Every module equals its result in units-final7.
  - Both NUL scans are clean (mine: 5 and 101 files).
  - The full request `TST-3-units-final8-35` (c0001-c0002) is frozen.
- Step 10, full run collected (`TST-3-units-final8-35`, jobs 8245662_0 and _1, both COMPLETED on hpa-wn23, exit 0):
  - Merge complete: 3/3 chunks, 295 modules, 292 OK, 3 failed, 0 timed out, no problems or provenance warnings.
  - My scan of records/, outputs/ and submissions/ (311 files; 200 new for c0001-c0002): 0 NUL bytes; every module
    log has a `Ran N tests` line followed by an OK/FAILED summary (no truncated log); all output JSON files parse.
    No "Failed to find font" in any log.
  - Module-by-module comparison with units-final7 (script `$HUB/.hepstats/tmp/TST-3/cmp_final8.py`): all 295 modules
    are in units-final7; 294 equal it in status and test count (6079 tests in total).
    - test_run_all_checks (19 tests, 1 failure), test_geant4_thin_silicon (7 tests, 7 failures, 1 skip) and
      test_batch_privacy (4 tests, 1 failure) fail as in units-final7 and at FORK; the sorted FAIL/ERROR lines are
      identical to units-final7.
    - test_multiple_testing: 24 tests, OK now; it failed in units-final7 on the known Sidak tie flake (Hypothesis
      example p = level = 0.25 in the unchanged `core/stats/multiplicity.py`). Not a TST-3 change.
  - All three units-final8 chunks ran on hpa-wn23 (one of the nodes of the 2026-12-08 ceph fault). The scans are
    clean; under the 02:40Z ruling the chunks become suspect only if the node later shows ceph_write_problem (for the
    orchestrator to check; this package does not poll Slurm).
- Step 10 result: no new failure against FORK or units-final7. The package is done and ready for integration.

## Open issues
- Follow-up (multiplicity owner): `test_multiple_testing::Properties::test_adjusted_bounds_and_nesting` can fail on
  a floating-point edge (p = level = 0.25, one test) in the unchanged `core/stats/multiplicity.py`. It is not
  derandomized, so it shows up only when Hypothesis draws that example.
- Follow-ups from step-8 r7 (text in shipped files; deferred so the final7 runs stay valid):
  - N26: the SFA-2026-070 `summary` describes only the observed-fit path. It should also name the toy path (toys
    that reach the boundary inflate the toy deviances).
  - N27: the sci-fix title and gaps do not name the toy path.
  - N28: the VALIDATION row says the toy p "is still too high"; it should say "can be too high".
  - N29: the 0.11% smallest-yield share in the toy example may suggest that only tiny yields are affected. The
    effect also appears at 0.5-2.3% of the total (reviewer).
  - N30: the share of the 1e3-per-bin toy example (0.59 against 0.076) is 0.21%; state it next to the example.
- Follow-up (step-8 r3 N10): `chi2-fit` is flagged not converged on a few percent of valid inputs at N >= 1e5. The
  reviewer measured, at k = 5 with two templates:
  - N = 1e6: Pearson 48 of 1000, Neyman 22 of 1000;
  - N = 1e5: Pearson 8 of 500.
  The point is the optimum, but the KKT tolerance (`_KKT_ABS + 1e-12 (|f| + N)`, about 2e-6) is below the reachable
  |y g|. It fails closed (exit 1). Suggested fix: a relative |y g| criterion, or accept a zero restart step. The
  Poisson fit is not affected.
- Follow-up (hep-ml, step-8 N3): `domain_shift_report.py` still prints a chi2(k - 1) p-value for weighted samples with
  no run-time label. Only the hep-ml reference page gained the warning (Q4 scope). The spec says that p-value is
  wrong with bin-dependent weights; a run-time label, or calibration through `compare-weighted`, is for a hep-ml
  package.
- Follow-up (step-8 N4, pre-existing): a bin with every template and the count zero makes `fit` and `gof` fail
  (NaN Hessian). Dropping such bins, or using `np.where(n > 0, ...)` in `_grad_hess`, is a later fix.
- Follow-up (outside TST-3): `profiles/theory/cr-positron-phenomenology` has tests but is missing from
  `profiles/registry.json`, so no `profile-tests` check runs it. Registering it (or saying why it is not registered)
  belongs to the profile's owner.
- Deviation (accepted by the orchestrator, 2026-12-07): Gagunashvili's statistic (spec: "calibrated with toys, or
  replaced by Gagunashvili's statistic") is not implemented because its citation could not be verified; the
  toy-calibrated option is. Adding it later needs a verified citation (hep-citations), not a statistic from memory.
- `gof` (FORK behavior, unchanged) reports the toy p-value as k/toys, with a 95% bound at k = 0; the new
  `compare-weighted` uses (1 + k)/(toys + 1), the rule TST-1's spec states for permutation and bootstrap p-values.
  Changing `gof` would change an existing output value (A4 #8). Orchestrator decision 2026-12-07: `gof` unchanged;
  follow-up for a later package.
- Coordination with TST-1 (parallel): TST-3 owns the binned weighted-histogram comparison (`compare-weighted`) in
  `sensitivity_and_gof.py`; no shared GoF helper was created. If TST-1's `two_sample.py` needs the binned weighted
  chi2, it can import `sensitivity_and_gof.weighted_chi2` or the helper can move to `core/stats` later (orchestrator
  decision). Both packages edit the Goodness of fit section of `inference-recipes.md`; TST-3 inserts before the
  "A good GoF p-value" bullet, away from the section end. Both may append a line to `CASE_MODULES` of
  `tests/core/metamorphic.py` (the framework's intended registration; adjacent appends).
- Known integration-wide condition: `packaging_scan` fails at FORK because VALIDATION.md is over 2 MiB
  (FIX-VALIDATION-VOLUMES); recorded as known in the FORK/HEAD comparison.
- Sci-fix `GOF-YIELD-FIT-STALLED-BOUNDARY` (S1, C3 D2 after the orchestrator's decision of 2026-12-07 to reach the
  S1 minimum in this package; no maintainer sign-off, `scifix_ledger.py report` lists it under `unsigned_s1` only):
  for the final report (A3.1). Fix commit 38dc2d7c3 (separate commit, parent = FORK) and follow-up 3ea3c6bfc (a
  free yield at the floor no longer shortens the others' step; found by the new exhaustive oracle, where 38dc2d7c3
  left 3 of 242 five-bin histograms flagged not converged). Oracles: SciPy L-BFGS-B (third-party) and an exhaustive
  profiled maximum over 1225 small histograms; invariant: bin/template permutations; negative control: the pre-fix
  fitter emulated in the test. Parent records (exhaustive, invariant, SciPy, total) fail by assertion on the parent
  tree with the test module added (`adds new modules`) and pass on the follow-up; VALIDATION `HEPSTATS-TST-3-C3`.
  No revert mutant (D3 not claimed). Advisory `docs/evidence/advisories/SFA-2026-070.json` (S1 needs an advisory or a
  waiver, `test_scifix_ledger`), registered in `tests/tools/fixtures/advisory_matrix.json` (last entry, so the
  closing lines change) and in the two id sets of `tests/tools/test_scifix_advisories.py` (inserted as a new line
  before the last id). Coordination: a sibling that also adds an advisory in parallel would pick the same next id
  (070) and edit the same lines; the orchestrator renumbers at integration if so.
