# FIX-MULTISTART covariance_fit.py: multistart by default for bounded nonlinear fits (R7b escape E3b)

- Spec: orchestrator follow-up package (gate-2 condition 4; R7b escape E3b, option (a) of R7b's E3 analysis); spec
  section 7.4 ("never a wrong ok without a warning")
- Branch / FORK: hepstats/fix-multistart / 688c4ed1a (688c4ed1acf5c0bdf38b9b3a064d7b75cd89aaf6)
- User decision (2026-12-10, A4 #8 default-behaviour change authorized): option (a): multistart by default for
  nonlinear models when every parameter has finite bounds, a "single start, open bounds" warning otherwise, an
  opt-out, and the CRFLUX-R3 reproduction rerun.
- Status: done-ready-for-review

## Current state check

- At FORK, `covariance_fit.py fit` fits every model from the user start only (BFGS; L-BFGS-B plus an active-set polish
  when `bounds` are given, datasets form only). R7b added a warning for a single-start nonlinear fit with p < 1e-3
  (E3); a trapped fit with an acceptable p was still a silent ok: E3b, pinned as an expected failure in
  `tests/core/test_fault_injection.py` (sigma 1.5, start 3.0: a = 3.06, chi2 33.9, p 0.019, global minimum a = 1.31,
  chi2 25.4).
- `core/stats/fit_diagnostics.py` already holds `n_starts` (max(2d, 16)), `start_points` (Halton with a seeded
  Cranley-Patterson shift) and `multistart` (basins by a segment barrier, ties broken lexicographically). They are
  reused; nothing is duplicated.
- Only the datasets form (`fit_datasets`) takes `bounds`; the plain form (`fit()`), `--covariance-from-samples` and
  `fit-sellentin-heavens` take none. CRFLUX-R3 (`r3_campaign.py`) uses the datasets form with bounds
  `[null, null, null, null, SHIFT_BOUND, [0, null]]`: not fully bounded.

## Scope

- `skills/hep-statistics/scripts/covariance_fit.py`: multistart in `fit_datasets` (both the single-dataset and the
  joint-datasets inputs go through it), the single-start warning in `fit_datasets` and `fit()`, the `multistart`
  input key, docstring.
- `tests/core/test_fault_injection.py`: E3b removed from ESCAPES, the expected failure replaced by passing tests, new
  tests (below).
- `skills/hep-statistics/references/core-stats-commands.md`: the "Known escape" bullet replaced by "Multistart by
  default".
- Records: this file, R7b.md (appended section), CHANGELOG.md, VALIDATION.md (HEPSTATS-FIX-MULTISTART), sci-fix
  ledger entry COVARIANCE-FIT-ACCEPTABLE-LOCAL-MINIMUM-UNWARNED, advisory SFA-2026-078 with its
  `advisory_matrix.json` row and the two id sets of `test_scifix_advisories.py`.
- Not changed: `isotope_fraction.py` (sibling FIX-ISOTOPE-BOUNDARY), the tool contract (no schema change: the
  contract lists top-level outputs `theta`, `covariance`, `chi2`, `assumption_ledger`, `warnings`,
  `sample_covariance`; `multistart` is additive like R7b's `boundary_minimum`, and the opt-out is an input key, not a
  CLI flag, so `invocation.options` is unchanged), `docs/capability-matrix.md` (no row names E3b as open),
  `tools/module_timings.json` and `OWNERS.json` (no new test module).

## Design

- When: `fit_datasets`, model in `NONLINEAR_MODELS` (exponential-normalized, broken-power-law,
  smoothly-broken-power-law, plugin: the set of the R7b poor-fit warning), every FREE parameter (model parameters and
  scale nuisances, fixed ones excluded) has finite lower and upper bounds, and the input does not say
  `"multistart": false`.
- Starts: n = `fit_diagnostics.n_starts(d)` = max(2d, 16), d free parameters: the user start first, then
  `start_points(box, n - 1, MULTISTART_SEED)`, seed 20261210 (fixed; recorded in the output). Each start runs the
  existing bounded single-start fit (refactored into `solve_bounded`: L-BFGS-B, active set, first- and second-order KKT)
  and the `_verdict` (EDM, positive-definite Hessian off the bounds); a start whose fit raises `CovFitError` (incl. a
  plugin error or non-finite prediction) is a failed start, counted in `failed_reasons` by condition or error class
  (`CovFitInputError` still propagates).
- Choice: `fit_diagnostics.multistart` on NLL = chi2 / 2 over the free parameters groups converged endpoints into
  basins and gives the lowest. The user start's minimum is reported when it is within `MULTISTART_TIE` (0.005 NLL) of
  the lowest, so a fit already at the global minimum keeps its exact numbers (test
  `test_multistart_keeps_the_user_start_when_it_is_already_global`). With no converged start the user start's error is
  raised (the single-start behaviour). Tied distinct minima add a warning.
- Output (additive; nonlinear models only, linear models unchanged): `multistart` = `{ran: true, n_starts,
  n_converged, seed, design, user_start_included: true, distinct_minima, flags, basins: [{x, delta_chi2, starts}],
  user_start: {converged, delta_chi2, reported}, failed_reasons}`; without multistart `{ran: false, n_starts: 1,
  reason: "open-bounds" | "opted-out"}` plus a warning "single start, open bounds: ..." or "single start, multistart
  off: ...". The R7b poor-fit warning stays for single-start fits; after a multistart, p < 1e-3 gets its own warning
  (r1 N1). The new warning avoids the phrase "local minimum" so that the R7b trap warning stays recognizable.
- Open bounds: the warning is preferred (R7b option (a)) over relying on the R7b poor-fit warning, which misses E3b.
  Consequence: every nonlinear single-start fit now carries a warning, including CRFLUX-R3's free and null fits and
  the plain-form fits (pbar-p-curvature-offset example; its checks read numbers only).
- Opt-out: input key `"multistart": false` (bool only; anything else exit 2), documented in the module docstring and
  the guide. No CLI flag, to keep the tool contract unchanged (least invasive choice; recorded as a decision).
- Severity S2 like R7b's companion entry COVARIANCE-FIT-SINGLE-START-POOR-FIT-UNWARNED (a silent ok verdict on a
  trapped fit), C2 (scipy.optimize.brute oracle, third-party), D2.
- Commit subject: `hepstats/fix-multistart: sci-fix: ...` carries both the A3.2 prefix and the maintenance.md
  `sci-fix:` marker.

## Verification

- Baseline at FORK (login node, lrun, full-tree export by temporary index and checkout-index under the package
  TMPDIR): R7b's E3b expected failure; the three evidence tests fail by assertion (a = 3.06 with no warning; 3.06 vs
  the brute-force 1.3057; the E3 start 2.5 with bounds [0.1, 5] stops on the bound 5.0);
  `test_multistart_from_the_command_line` errors (KeyError `multistart`, new key, not evidence).
  Log `$HUB/.hepstats/FIX-MULTISTART/dev/parent-fork.txt`.
  The two E3b tests ran there as `test_E3b_...`; they were renamed `test_e3b_...` afterwards for `check_naming.py`
  (rule naming.n1: a segment `E3b`), bodies unchanged.
- Tests (login node, lrun, at 961022fbb plus records; `$HUB/.hepstats/FIX-MULTISTART/final/`):
  test_fault_injection 65 OK (38.9 s; was 56 with 1 expected failure), test_numerical_guards 32 OK (1.9 s),
  test_covariance_fit 23 OK, 1 skipped (114.3 s), test_sample_covariance_fit 17 OK (37.5 s), test_core_stats_guide 15
  OK (67.3 s), test_doc_consistency 10 OK (0.5 s), test_documented_output_claims 5 OK (2.0 s), test_check_ownership 10
  OK (3.0 s), test_run_all_checks 19 OK (5.3 s), test_scifix_advisories 32 OK (18.3 s), test_scifix_schemas 3 OK
  (0.2 s); after the VALIDATION section: test_scifix_ledger and test_validation_volumes (below). Wall times are on a
  shared login node with two lrun jobs at once.
- Readers of covariance_fit.py run at the code commit (login node, lrun, two batches,
  `$HUB/.hepstats/FIX-MULTISTART/dev/batch{A,B}.txt`): batch A 375 tests OK, 10 skipped (300 s: test_covariance_fit,
  test_scale_nuisance_s4, test_sample_covariance_fit, test_sample_covariance_coverage, test_e1_positron_fit,
  test_grid_fit, test_degeneracy, test_applicability_contracts, test_applicability_tools, test_extension_points,
  test_model_spec, test_model_spec_consistency, test_stats_broken_power_law, test_pbar_p_curvature_offset,
  test_numerical_guards, test_metamorphic, test_reconstruction_old_recipes, test_fault_injection); batch B 240 tests
  OK, 18 skipped (352 s: test_cr_propagation, test_bc_propagation_fit, test_core_stats_guide, test_cli_robustness,
  test_documented_output_claims, test_one_owner_per_topic_x2, test_e1_job_hygiene). No test module names r3_campaign;
  the CRFLUX-R4 driver (`modulation_series_fit.py`) does not import covariance_fit.
- CRFLUX-R3 (`r3_campaign.py data`, login node, lrun; R7b's run took about 50 s): FORK (full-tree export) 66 s,
  `$HUB/.hepstats/FIX-MULTISTART/crflux-r3-fork/out`; HEAD 961022fbb 59 s, `.../crflux-r3-head/out`. 644 fields at
  FORK, 652 at HEAD: every common field identical (exact equality) except wall and CPU time (3) and
  `extension_components[0].source` of the free and null fits (2: the absolute path of the tree the plugin was loaded
  from). New at HEAD: `free.multistart`, `null.multistart` (`ran: false, n_starts: 1, reason: open-bounds`) and one
  "single start, open bounds" warning in each. No physics value changed, so no tolerance was needed.
- CRFLUX-R1 after review r1 (login node, lrun, FORK full-tree export and the HEAD working tree run at the same time;
  `$HUB/.hepstats/FIX-MULTISTART/crflux-r1-{fork,head}/`): `r1_fit.py` FORK 249 s wall (527 s user CPU), HEAD 153 s
  wall (805 s user CPU; multithreaded BLAS); the reviewer measured 1403 s at b1e2319f8 without the opt-out and 109 s at
  FORK. `summary.json` is identical in all 172 fields. `fit-of-record.json` is identical except the plugin's absolute
  source path, plus 18 new `multistart` fields (16 starts, user start reported). `r1_attribution.py` FORK 303 s, HEAD
  847 s; `attribution.json` is identical in all 249 fields.
- Checks: `check_naming.py --base 688c4ed1a`, `check_wiring.py --since 688c4ed1a`, `check_ownership.py`,
  `scifix_advisories.py check` (72 advisories, no problems), `scifix_ledger.py report` (exit 0): results below.

- Final at 8ff9cdefa (login node, lrun, `$HUB/.hepstats/FIX-MULTISTART/final2/`): `check_naming.py --base 688c4ed1a`,
  `check_wiring.py --since 688c4ed1a`, `check_ownership.py` all exit 0 (the first run flagged the segment `E3b` in two
  test names; renamed); one run of test_fault_injection, test_numerical_guards, test_scifix_ledger, test_scifix_schemas,
  test_scifix_advisories, test_validation_volumes, test_reference_inventory, test_reference_links, test_doc_consistency,
  test_check_ownership, test_run_all_checks, test_documented_output_claims: 219 tests OK (172 s);
  `scifix_advisories.py check` passed (72 advisories), `scifix_ledger.py report` exit 0. The reference inventory was
  regenerated (core-stats-commands.md size and last commit).

## Independent review

- r1 (fresh context, 2026-12-10, range 688c4ed1a..b1e2319f8; `$HUB/.hepstats/FIX-MULTISTART/review-r1.md`): ACCEPT, no
  blocking findings. The reviewer reproduced E3/E3b, the discrimination at FORK (the 3 evidence tests fail by assertion),
  minimum selection, failure paths, bounds handling, determinism, the CRFLUX-R3 comparison, and the CRFLUX-R1
  results (unchanged). Findings and how each was handled:
  - N1 (poor-fit warning dropped after a multistart; E3 input with bounds [2, 5]: a = 2.103, chi2 1854, no warning):
    fixed. `_multistart_poor_fit_warning` warns when p < POOR_FIT_P after the starts ("fits poorly after N starts":
    a missed basin or a wrong model). Test `test_poor_fit_after_multistart_is_still_warned`.
  - N2 (CRFLUX-R1 `r1_fit.py` 109 s -> 1403 s; `r1_attribution.py` fully bounded too): the profile refits of both
    drivers, warm-started from the multistarted best fit, now pass `"multistart": false`, with a code comment. The fit of
    record, the CLI-vs-function check, the three studies, the fits `r1_attribution.py` reports and its brentq
    error-split refits (cold-started from START) keep multistart. These fixtures belong to the cr-flux-fits work (WP R1),
    not to hep-statistics: a cross-owner edit of two test-fixture drivers, no physics change. Timings and comparison under
    Verification.
  - N3 (core-stats-commands.md still said one known escape remains): changed to "No known escape remains".
  - N4 (reference for keeping the user start was ms.best, a possibly tied basin; `user_start.delta_chi2` could go
    negative): now the lowest basin (`basins[0]`), and delta_chi2 is clipped at 0. Test
    `test_user_start_delta_is_measured_from_the_lowest_minimum`.
  - N5 (the plain form with `"multistart": false` reported open-bounds): `fit()` takes `multistart`; the plain form
    records `reason: "opted-out"` with the matching warning; docstring says the plain form is always one start. Test
    `test_plain_form_opt_out_is_recorded`.
  - N6 (basin grouping by a straight-segment barrier can merge minima; tie missed): a gap line in the ledger entry.
  - N7: this section.
  - Orchestrator note: `--boundary-toys` is not added to `tests/core/test_fault_injection.py` (sibling branch only).
- r2 (2026-12-10): ACCEPT. r2 N1 (ledger `commits.follow_up` empty) fixed: 884393a54 added. r1 N2's remaining
  r1_attribution.py slowdown (about 2.8x) is left to the cr-flux-fits owner.

## Open issues

- After review r1, `r1_attribution.py` takes about 2.8x the FORK time (847 s against 303 s on a shared login node). Its
  brentq error-split refits are cold-started from START, not from a multistarted optimum, so they keep multistart
  (outputs identical to FORK). Opting them out too would be a further cross-owner choice for the cr-flux-fits owner.

- Every nonlinear single-start fit gains a warning (CRFLUX-R3, plain-form plugin fits). Intended by option (a); a
  user can remove it only by bounding every free parameter (the opt-out keeps a warning, by section 7.4).
- Multistart covers only fully bounded boxes and max(2d, 16) Halton points: a basin narrower than the design spacing,
  or a minimum outside the stated box, is not found (ledger gaps).
- `test_fault_injection` takes about 39 s on the loaded login node (`tools/module_timings.json` says 3.2 s for the
  FORK module); the entry was not changed (only new modules are appended there).
- Advisory id SFA-2026-078: no other hepstats branch held 078 at the time of writing; a later merge may renumber.
