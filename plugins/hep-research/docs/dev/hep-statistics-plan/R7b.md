# R7b Numerical guards: fault classes that need the toy harness; fix what R7a missed

- Spec: Part B §3.7, §4 R7 (phase-2 acceptance), §7.4 (task edition v10.16); depends on R2, R6b, R7a
- Branch / FORK: hepstats/r7b / ff16fd2b1d4481bbc669a9e49c12385731921d75 (after block 4, 2026-12-09; before it
  fa7345440913d527b9d8b145f0238f437f7469fa, the FORK of every campaign in Batch runs)
- Status: done-ready-for-integration (step-8 round 3 ACCEPT; step 10 at 90f00816f: static-final and the readers-final3
  campaign match FORK, see Verification)

## Current state check

- Search commands (worktree `plugins/hep-research`):
  `rg -n 'duplicate_auxiliary' --glob '!docs/dev/**'`; `rg -n -i 'kish|effective_sample|n_eff' core skills contracts`;
  `rg -n 'numerical-guard|boundary-minimum' --glob '!docs/dev/**'`; `rg -n 'coverage_gate|count-as-covering'`;
  `rg -n 'failed_toys|toys_failed|failure_rate' core/stats skills/hep-statistics/scripts`;
  `rg -n -i 'davies|chi.bar|gross.vitells' core skills`; `grep -n 'POINT_ESTIMATE_KEY' contracts/validate.py`;
  `grep -n '_minimize' skills/hep-detector/scripts/calorimeter_resolution.py`; the open follow-ups of `R7a.md` and
  `R2.md`; `core/stats/applicability_table.json` (which operations declare `davies`: none).
- Existing implementations found (at FORK):
  - R7a: `core/stats/fit_diagnostics.py` (`hessian_report`, `boundary_minimum`, `profile_scan`, `multistart`,
    `FitLog`), `tests/core/test_fault_injection.py` (17 tests, escapes E1 and E2 as expected failures),
    `tests/core/test_numerical_guards.py`. `profile_scan` is used by no CLI; no `boundary-minimum` ledger item is
    written anywhere (`numerical-guard` is a valid ledger `source` since contracts 3.32.0, and
    `contracts/validate.py:3148` lists `summary: true` items in the gate's `ledger_summary`).
  - R2: `core/stats/toy_ensemble.py` `run`, `run_model`, `coverage` (C/N, (C+F)/N, C/(N-F)), `coverage_gate`;
    no warning on a high failure fraction; `count-as-covering` used by no shipped caller.
  - R6b: `core/stats/applicability.py` (`Context`, no API for numerical-guard items); `combine_measurements.py`
    conditions `combination-plan`, `cross-blocks-consistent`, `joint-covariance-positive-definite`;
    `likelihood_limits.py shape-limit` and `profile-significance` `asymptotic-counts` (calibrate, threshold 10).
  - Toy failure accounting elsewhere: `likelihood_limits.py` `_fit_summary` (any failed toy -> incomplete);
    `template_fit.py bb_toys`/`wbb_toys` (counts `toys_failed_fit`, `toys_skipped_empty`; status ok; no warning);
    `modulation_series_fit.py` (calibration threshold on failures).
  - Weighted samples: `efficiency.py weighted` (SEL-1: `effective-sample-size` >= 10 routes to the bootstrap);
    `template_fit.py wbb_fit` (effective counts per bin; no check of the template's total effective entries).
  - rho = 1 copy: `combine_measurements.py` refuses a non-positive-definite matrix; `contracts/comparison/combination.py`
    refuses duplicate ids (`combine.duplicate_id`) and an undeclared shared auxiliary; `contracts/validate.py`
    `stats.duplicate_auxiliary` for a model card.
  - Asymptotics outside the domain: `look_elsewhere.py` `local` (half-chi2 local p; no low-count check),
    `brute` (toys), `gross-vitells` (warns on extrapolation only).
  - `calorimeter_resolution.py` `_minimize` returns ok, reasons, x, edm, iterations; `FitResult.warnings` dropped.
  - `contracts/validate.py` `POINT_ESTIMATE_KEY` (R7a): misses `MU_HAT`, `mu_hat_err`, `sigma_mu`, `err_mu`.
- Differences from the spec's "Current state" and from R7a's record:
  - R7a's E2 premise ("the fraction is flat over [0, 1]") does not hold: the profile of the fraction in R7a's
    degenerate-isotope input rises by 2.42 over [0, 1] (the two MC templates of equal mass differ by their own
    statistics, seed 99, 200000 events each); the escape is the Hessian error (4.4e-4) against a profile interval
    [0.784, 1] (width 0.22). An exactly flat profile needs identical templates (test added).
  - No operation declares the shared `davies` condition; the Davies class is exercised on `look_elsewhere.py`
    (toy global p) instead.

## Scope

As specified for phase 2, narrowed where noted:
- Fix R7a's escapes E1 (near-singular joint covariance in `combine_measurements.py`) and E2 (indistinguishable
  isotopes in `isotope_fraction.py`).
- Add the classes that need the toy harness: high toy failure rate (`toy_ensemble.py`, `template_fit.py` toys) and
  very small effective sample size of weighted samples (`template_fit.py wbb-fit`; `efficiency.py` pinned).
- Add the rho = 1 copy class (combination plan, `stats.duplicate_auxiliary`, non-positive-definite refusal: all
  caught, pinned) and the out-of-domain asymptotic class (low counts, Davies, boundary): `look_elsewhere.py` low-count
  escape found and fixed; `shape-limit` low counts and the toy global p pinned.
- The `boundary-minimum` ledger item (moved from R7a): `shape-limit` at `mu = 0`, `covariance_fit.py fit` at its active
  bounds.
- R7a's not-exercised risks: `calorimeter_resolution.py` dropped warnings (fixed); single-start fits of
  `covariance_fit.py` (exercised: broken power law caught; a nonlinear plugin model trapped in a local minimum is a new
  escape, E3, open question below); `likelihood_limits.py` shape fits (convex for affine means, R7a; not re-swept);
  `charge_confusion_rate.py` (own rate scan, CHARGECONF-TEMPLATE-MAXIMUM evidence; not changed); weakly active
  `mu = 0` with `signal_norm` (R7a's sweep found none; not re-swept); `propagation_fit.py` (outside v1, R7c).
- R7a follow-up: `stats.unidentified_point_estimate` decorations.
- Out: the per-tool switch of interior `hessian_ill_conditioned` fits to profile intervals (R7a re-review G2) beyond
  the isotope bins (no other CLI exposes Hessian errors that the warning does not already flag); `optimizer.noise`
  (R7c).

## Design

Files and interfaces:
- `core/stats/fit_diagnostics.py`: `profile_scan(..., fit=None)` (fit(g, start) -> object with ok, x, fval replaces
  newton_fit for an engine with its own minimizer; verdict rule unchanged); `FitLog.boundary` and
  `FitLog.boundary_minimum(regime)` (by context; `summary()[context]["boundary_minima"]` only when present);
  `boundary_ledger_item(parameters, minima, note=None)`.
- `core/stats/applicability.py`: `Context.guard_item(item)` (records a `numerical-guard` item, sets no status).
- `core/stats/likelihood_limits.py`: `_glob_from` counts valid boundary minima by context; `_post_applicability`
  (shape-limit) writes `boundary-minimum` from `fit_diagnostics.observed.boundary_minima`.
- `skills/hep-statistics/scripts/covariance_fit.py`: output `boundary_minimum` {regime, parameters} after a valid
  joint boundary test; `_ledger_ok` writes the item.
- `skills/hep-statistics/scripts/combine_measurements.py`: `COND_WARN = 1e10`, `conditioning(cov)` (correlation
  matrix), output `joint_covariance_conditioning`, warning; ledger condition `joint-covariance-conditioning` (warn;
  threshold 1e10, not a proposal: covariance_fit's existing `COND_WARN`; not overridable) in
  `contracts/tool_contracts/combine_measurements.json`; table regenerated; capability-matrix applicability row.
- `skills/hep-measurement/scripts/isotope_fraction.py` (hep-measurement; changed verdict under Q3/Q6, listed below):
  `fraction_identifiability` (parametrization f_i, total isotope yield, shares of the other isotopes, background
  yields; inner fit = template_fit's simplex in two passes; 21 points over [0, 1]); unidentified -> value and error
  null; identified -> `profile_interval_68` (Delta(-ln L) = 0.5, each end located on the profile by bisection between the
  bracketing grid points to 1e-5; step-8 re-review B1 corrected the earlier linear interpolation) replaces the
  Hessian error; `_uncertainty` for `composition_table.fraction_uncertainty`; warning per unidentified bin.
- `core/stats/template_fit.py`: `COVERAGE_REF`, `_toy_failure_warning` (bb-toys, wbb-toys: failed + skipped >
  sqrt(0.6827 x 0.3173 / toys_used)); `MIN_EFFECTIVE_ENTRIES = 10 [Proposal]` (as SEL-1's `effective-sample-size`),
  `_small_effective_samples` (wbb-fit).
- `core/stats/toy_ensemble.py`: `coverage` warns when F/N > the binomial standard error at nominal; `coverage_gate`
  warns when a `count-as-covering` pass fails with failures counted as not covering.
- `skills/hep-statistics/scripts/look_elsewhere.py`: `LOW_COUNT_BACKGROUND = 10 [Proposal]` (the asymptotic-counts
  threshold), `low_count_warning`: expected background under the signal at the maximum (bins >= 1% of the template's
  peak).
- `skills/hep-detector/scripts/calorimeter_resolution.py` (hep-detector; Q3/Q6): `_minimize` keeps `warnings`;
  `minimizer.warnings` when non-empty.
- `contracts/validate.py`: `_point_estimate_bases` (prefix and suffix decorations removed one at a time, stacked,
  case-insensitive; every stage a candidate).
- Applicability conditions (§3.5): one new (`joint-covariance-conditioning`). Ledger items (§3.6): `boundary-minimum`
  (`numerical-guard`). No schema, vocabulary, contracts or core version change; no new script, module or reference
  page; no OWNERS, README count or test-registry change.
- Test plan (§7.1): oracles (eigenvalues 1 +- rho; Kish 17^2/75; exact symmetry of identical templates; global minimum
  of sin(a x); half-chi2 vs the exact Poisson tail), negative benchmarks (each class), ledger propagation (the item
  through the CLI and `_ledger_rules`), metamorphic (unit rescaling of the combination; swapping the isotope order).

Changed verdicts and outputs (tool, input, old -> new):

| Tool | Input | Old | New |
|---|---|---|---|
| `combine_measurements.py` | any combined input | no conditioning field | `joint_covariance_conditioning`; near-singular (rho = 1 - 1e-12): warning + ledger item warned (status combined, exit 0 unchanged) |
| `isotope_fraction.py fit` | R7a degenerate isotopes (equal mass 8.39 GeV) | fraction A 1.0 +- 4.4e-4 (Hessian), warning converged-at-boundary | A 1.0, error null, `profile_interval_68` [0.7840, 1.0] (0.7844 with the earlier grid interpolation), `identified: true`, scans; composition uncertainty uses half the interval |
| `isotope_fraction.py fit` (`fit_bin`) | identical templates | fractions with Hessian or no errors, covariance-warning | value and error null, `identified: false`, warning |
| `likelihood_limits.py shape-limit` | n below b (mu-hat = 0) | ledger without it | `boundary-minimum` item; `fit_diagnostics.observed.boundary_minima` |
| `covariance_fit.py fit` | a parameter on a valid bound | no item | output `boundary_minimum`; ledger `boundary-minimum` |
| `isotope_fraction.py fit` (rework, B1) | two separated isotopes, data A + B, a flat background whose yield goes to 0 (covariance-warning) | at a53a6a313 (never released): `identified: true`, interval [6069897.5, 0.05], negative uncertainty; at FORK: Hessian errors 0.028 | `identified: true`, intervals [0.4717, 0.5283], uncertainty 0.0283 (agrees with FORK's Hessian 0.0283 and an independent profile; d49bfefd4 gave [0.484, 0.516], 0.016, too narrow, step-8 re-review B1) |
| `isotope_fraction.py fit` (rework) | one-isotope config with a background | at a53a6a313: an inverted interval that depends on the input, for example [1.13e7, 0.05] (one of my login-node probes, input not recorded) or [1.59e9, 0.05] (data = template A, a flat background; re-review N4); at FORK: value 1, error null | value 1, error null, not scanned |
| `isotope_fraction.py fit` (rework) | a scan whose lowest point lies above the best fit, or whose interval excludes the fraction | (not detected) | `identified: null`, `inconclusive_parameters`, warning, Hessian error kept |
| `covariance_fit.py fit` (rework, N1 option b) | nonlinear model from one start with p < 1e-3 (E3: a = 3.37, p 0) | status ok, no warning | status ok, `warnings` (possible local minimum) |
| `combine_measurements.py` (rework, N8) | smallest correlation eigenvalue below n eps lambda_max (3 x 3 at 1 - 1e-15) | for some inputs condition number inf (Infinity in JSON), for example 3 x 3 at rho = 0.9999999999999997 (smallest eigenvalue -3.4e-17); at 1 - 1e-15 a53a6a313 gave a finite 4.71e15 (smallest eigenvalue 6.4e-16, unresolved) | finite lower bound, `lower_bound: true`, warning "at least" |
| `template_fit.py bb-toys`, `wbb-toys` | many failed or skipped toys | status ok, counts only | plus `warnings` |
| `template_fit.py wbb-fit` | weighted template with < 10 effective entries | converged | converged-with-warnings, `small_effective_samples`, warning |
| `toy_ensemble.coverage`, `coverage_gate` | F/N above the binomial error; count-as-covering pass that depends on failures | no warning | `warnings` |
| `look_elsewhere.py` | expected background under the signal < 10 | no warning | `warnings` |
| `calorimeter_resolution.py --shape-fit` | converged fit with `hessian_ill_conditioned` | no warning | `minimizer.warnings` |
| `contracts/validate.py` | identified false with `MU_HAT`, `mu_hat_err`, `sigma_mu`, `err_mu` | validated | `stats.unidentified_point_estimate` (unresolved) |

## Verification

- Baseline: FORK fa7345440, the same checks and the same 475 modules as HEAD (Batch runs).
- Tests (login node, lrun): `tests.core.test_fault_injection` 42 tests OK, 1 expected failure (E3);
  `tests.core.test_numerical_guards` 31 OK; 17 affected modules 372 tests OK (5 skipped, 1 expected failure). On the
  FORK code (FORK tree exported with `git show`, the new test file copied in) 16 of the new tests fail or error, one or
  more for every class R7b fixes (E1 x3, E2 x2, boundary ledger x3, toy failure x3, ESS, look_elsewhere, calorimeter,
  decorations). The tests of already-caught classes pass; one more errors only because the export lacks
  `contracts/fixtures`. Correction (step-8 review N4): the count is 17, not 16 (15 in `test_fault_injection`, 2 in
  `test_numerical_guards`, on a full-tree FORK export with `contracts/fixtures`); the breakdown above sums to 15 and
  omits the two `test_numerical_guards` tests (`test_engine_inner_fit`, `test_fitlog_counts_boundary_minima_by_context`).
  After the rework see Step 8 review and rework; after the re-review fix see Step 8 re-review and fix.
- Step 7 (login node): reference_inventory, skill_scripts, check_wiring --since FORK, check_layering,
  check_instruction_text, capability_map, append-only CHANGELOG/VALIDATION, signed-off sci-fixes unchanged, path-join:
  pass. `check_naming --base` passed there, but the check run's `check_naming` (no `--base`) found five new local names
  at ad139b24a, fixed in a53a6a313.
- Static checks, FORK vs HEAD: static-fork-1 (8229358) and static-head2-9 (8237899) both give 29 pass / 1 fail /
  2 skip, identical check by check. The failure is `packaging_scan`, the known VALIDATION.md size condition.
- Modules, FORK vs HEAD: units-fork4 (8230496 + 8238256) and units-head5 (8237937 + 8238781), 24 of 24 chunks merged
  each.
  - Both have 473 of 475 OK. Per module, test counts and outcomes are identical except the intended changes:
    `test_fault_injection` 17 tests (2 expected failures) -> 42 (1 expected failure), and `test_numerical_guards`
    29 -> 31.
  - The two failures are identical at both commits and known at FORK: `test_batch_privacy` (VALIDATION.md size) and
    `test_geant4_thin_silicon` (stale tool digests since FIX-STATUSES; FIX-G4-DIGESTS in progress).
- Evidence: VALIDATION.md section HEPSTATS-R7B-NUMERICAL-GUARDS.
- Final, code 515e4df64 against FORK fa7345440 (after the step-8 round-3 ACCEPT; Batch runs has the details):
  - static-head4-18 is identical to static-fork-1 (29 pass / 1 fail / 2 skip).
  - units-head7 (pilot -29 plus full -30, 20 chunks) against units-fork4: 473 of 475 OK at both. Per module the
    results are identical except the intended `test_fault_injection` 17 -> 56 tests (2 -> 1 expected failure) and
    `test_numerical_guards` 29 -> 32. The two failures are the same at both commits, with the same messages:
    `test_batch_privacy` (VALIDATION.md size) and `test_geant4_thin_silicon` (stale tool digests).
  - The supplementary pairs are identical at FORK and HEAD: extra 2/2, extra2 60/61, extra3 59/60, extra4 4/4. Their
    failures (`test_run_all_checks` timing coverage, `test_published_comparison` files_read) are the same at FORK.
  - All records were scanned: no NUL bytes, every summary present, exit 0, no font-cache errors.
  - Evidence: VALIDATION.md HEPSTATS-R7B-BATCH-EVIDENCE.
  - Login node at 515e4df64: `test_fault_injection` 56 OK (1 expected failure) in 25 s, plus the step-7 checks (Step 8
    re-review and fix).
- Step 10 (final), commit 90f00816f (step 9 sci-fix registration on top of code 515e4df64; no code change after
  515e4df64: docs, ledger, advisories, advisory matrix and `test_scifix_advisories.py` only):
  - `R7b-static-final-31` (job 8245221, hpa-wn23, 6:38): 32 checks, 29 pass / 1 fail / 2 skip, identical check by
    check to static-fork-1 and static-head4-18; the failure is `packaging_scan` (VALIDATION.md size, known).
  - `R7b-readers-final3-34` (job 8245727, hpa-wn23, 4:48): the 24 readers of the files changed after 515e4df64
    (rule and exclusions: `$HUB/.hepstats/R7b/readers-sweep.md`; Batch runs). 23 OK, 1 failed, 0 timed out. Module by
    module equal to the FORK reference logs in status and test count (units-fork4; `test_run_required_backends`
    from units-extra2-fork; `docs.dev.cr-propagation.test_workflow_check` from units-extra-fork). The failure is
    `tests.adapters.test_batch_privacy` `test_planted_account_fails_the_packaging_check`, the same test and the
    same single finding as at FORK (VALIDATION.md `large-file`: 2,163,690 bytes at 90f00816f, 2,143,662 at FORK).
  - Own scan of readers-final3 (records, outputs, Slurm logs): no NUL bytes; every module log ends in its unittest
    summary (`test_ci_plan` and `test_reference_inventory` print JSON after it; the summary is present); runner
    stderr empty; no "Failed to find font". Node hpa-wn23 is one of the ceph-fault nodes: the chunk is clean by
    the scan; if the node later shows ceph_write_problem for this job's window, the 2026-12-08 ruling makes it
    suspect (new campaign).

## Independent review

Three rounds of the independent step-8 review (fresh-context subagents; I did not write the reviews):

- Round 1, `$HUB/.hepstats/reviews/R7b-step8.md` (2026-12-08, code a53a6a313): REJECT. B1: the isotope
  identifiability scan floored the total yield, so a plateau read as identified, with an inverted interval and a
  negative uncertainty. N1-N8 non-blocking. Reworked in d49bfefd4 (see Step 8 review and rework).
- Round 2, `$HUB/.hepstats/reviews/R7b-step8-r2.md` (2026-12-08, code d49bfefd4): REJECT. Round-1 B1 confirmed fixed,
  the inconclusive rule confirmed not to misfire. New B1: `profile_interval_68` interpolated on the 0.05 grid and was
  too narrow (43% for the separated input, 2.8 times for pure A). N1-N6 non-blocking. Fixed in 515e4df64 (see Step 8
  re-review and fix).
- Round 3, `$HUB/.hepstats/reviews/R7b-step8-r3.md` (2026-12-08, code 515e4df64): ACCEPT, on condition that the HEAD
  campaigns at 515e4df64 match FORK. The reviewer's own minimizer agrees with `profile_interval_68` within 4.3e-6 at
  17 interval ends (2 named inputs, the E2 bin, 4 random bins). No blocking findings; M1-M6 non-blocking (M4 fixed in
  the record, the others are follow-ups in Open issues; no code change, so the frozen campaigns stay valid).

## Step 0 default tools

## Test timings and optional modules

- Changed modules: `tests.core.test_fault_injection` 6.0 s (42 tests, was 3.2 s), `tests.core.test_numerical_guards`
  2.8 s (31 tests). No pyhf or ROOT (NumPy, SciPy optional; dependent cases skip).
- After the step-8 rework (login node): `tests.core.test_fault_injection` 16.5 s (51 tests; the isotope scans of the
  `ProfileScanOnAYieldPlateau` class and the 30-start oracle take most of it), `tests.core.test_numerical_guards`
  32 tests; both well inside the 60 s fast tier.
- After the step-8 re-review fix (login node, lrun): `tests.core.test_fault_injection` 25 s (56 tests, 1 expected
  failure), `tests.core.test_numerical_guards` 2 s (32), `test_isotope_fraction` 2 s, `test_spectrum_transform` 2 s,
  `test_sample_covariance_fit` 3 s, all OK; `test_covariance_fit` 83 s OK (23 tests, 1 skip; R7b does not change
  that test file, its time is the FORK tier's).

## Deferred metamorphic tests

- None: unit rescaling of the combination's conditioning and swapping the isotope order are in
  `tests/core/test_fault_injection.py`.

## Batch runs

- `R7b-static-fork-1` (FORK) and `R7b-static-head-2` (HEAD ad139b24a): check, 8 CPU / 16000 MB / 02:00:00,
  `--layout static --shards 1 --jobs 2`; approved, submitted by the orchestrator.
- Static comparison (static-fork-1 job 8229358, 7:36; static-head-2 job 8229388, 7:08; merged outputs
  `$HUB/.hepstats/jobs/R7b/static-{fork,head}.merged.json`, check records under `records/c0000/`): FORK 29 pass,
  1 fail, 2 skip; HEAD 28 pass, 2 fail, 2 skip. Check by check identical (30 of 32: check_layering, host_manifests,
  host_neutral, instruction_text, measure_entrypoints, naming_registry, ownership, the 13 profile-tests,
  reference_inventory, registry, retired_names, routing_static, rule_registry, stanza_consistency, wiring pass at
  both; claude-plugin-validate and codex-plugin-load skip at both), except:
  - `packaging_scan` fails at both with the same single finding (VALIDATION.md large-file, 2143662 bytes): the known
    integration-wide condition (FIX-VALIDATION-VOLUMES), not an R7b defect.
  - `naming` passes at FORK and fails at HEAD: five new `naming.common.forbidden` findings in R7b code (local names
    `data` in `isotope_fraction.py` `_profile_point` and `fraction_identifiability`, `data` in two fault-injection
    tests, `test` in `_need_scipy`). An R7b defect: the step-7 run used `check_naming.py --base`, the check run does
    not. Fixed in a53a6a313 (renames, no behaviour change); `tools/check_naming.py` without `--base` then passes (990
    violated = 990 known gaps, no new findings). Re-check prepared: `R7b-static-head2-9` (a53a6a313, check values).
- Module pilots after the fix: `R7b-units-head5-10` (HEAD a53a6a313, same 475 modules, chunks of 20, throttle 24,
  1 CPU / 2000 MB / 01:00:00) supersedes `R7b-units-head4-8` (ad139b24a: code before the naming fix; not to be run).
  `R7b-units-fork4-7` (FORK) is unchanged.
- `R7b-units-fork4-7` pilot (FORK, chunk c0000): complete, job 8230496, 4:08; 20 modules, 19 OK, 1 failed:
  `tests.adapters.test_batch_privacy` `test_planted_account_fails_the_packaging_check` (its packaging check on the
  tree copy finds VALIDATION.md large-file, 2143662 bytes: the known FIX-VALIDATION-VOLUMES condition, at FORK).
  `R7b-units-head4-8` withdrawn before submission. `R7b-static-head2-9` and `R7b-units-head5-10` approved.
- `R7b-units-fork4-11`: the full FORK run, chunks c0001-c0023, same configuration as the pilot (config hash
  e92f2fe2), 1 CPU / 2000 MB / 01:00:00 kept (pilot chunk 4:08; longest chunk estimated about 17 min).
- Static re-check after the naming fix: `R7b-static-head2-9` (a53a6a313), job 8237899, 7:25: 29 pass, 1 fail,
  2 skip, the same as static-fork-1 check by check; `naming` passes (990 violated = 990 known gaps, no new findings);
  the one failure is `packaging_scan` with the same single finding as at FORK (VALIDATION.md large-file, 2143662
  bytes; known, FIX-VALIDATION-VOLUMES). No static difference between FORK and HEAD remains.
- `R7b-units-head5-10` pilot (a53a6a313, chunk c0000): complete, job 8237937, 4:53; 19 of 20 modules OK, the same as
  the FORK pilot module by module (same test counts); the failure is the same known `test_batch_privacy` packaging
  finding.
- `R7b-units-head5-12`: the full HEAD run, chunks c0001-c0023, same configuration as its pilot, 1 CPU / 2000 MB /
  01:00:00 kept (approver's correction: the HEAD pilot peaked at 520.7 MB, not 357 MB; 2000 MB is about 3.8x
  headroom). Approved and submitted.
- `R7b-units-fork4-11` (FORK, c0001-c0023): complete, array job 8238256; with the pilot 24 of 24 chunks merged,
  475 modules, 473 OK, 2 failed, 0 timed out:
  - `tests.adapters.test_batch_privacy` (c0000): the known VALIDATION.md size condition (FIX-VALIDATION-VOLUMES).
  - `tests.examples.test_geant4_thin_silicon` (c0011): 7 failures of `J14Replay.test_reproduces_the_committed_output`,
    each a difference in `extension.tools[].version` only (check_geant4_study.py 'bbc9a4e7ba067db9' vs committed
    '1cdfbb85dc3ef34e', geant4_benchmarks.py '9958f9dd1728a926' vs '0fce726f210282bf'). A baseline failure at FORK, not
    an R7b defect: FIX-STATUSES (c10f5c45d, a99687b6a) edited both scripts after the example output was committed,
    and the example was not regenerated. R7b does not touch either script or the example.
  The modules whose logs end without a status line on their last three lines all report OK (trailing output).
- `R7b-units-fork2-3` and `R7b-units-head2-4`: rejected at approval (item 7: the module list missed modules that read
  changed files), not run; list kept as `$HUB/.hepstats/R7b/units.list.rejected-1` (389 modules).
- `R7b-units-fork3-5` and `R7b-units-head3-6`: rejected at approval (item 7, second rejection, A4 #14: missed
  `tests.adapters.test_batch_privacy`), not run; list kept as `$HUB/.hepstats/R7b/units.list.rejected-2` (399
  modules). User ruling 2026-12-07: "Add the module, resubmit".
- `R7b-units-fork4-7` (FORK) and `R7b-units-head4-8` (HEAD ad139b24a): modules, pilots at 1 CPU / 2000 MB / 01:00:00,
  the same 475 modules at both (`$HUB/.hepstats/R7b/units.list`), chunks of 20 (24 chunks, throttle 24: block 5 sets
  the throttle to min(50, chunks)); longest chunk about 1040 s by `tools/module_timings.json` (untimed at 60 s).
- Coverage rule of the module list (the list is the union of these classes; every test module of the tree was
  checked against each; files changed = `git diff --name-only FORK ad139b24a`):
  1. Named readers: the module names a changed file by path, file name, file stem or dotted module name, also as joined
     path pieces (`"docs" / "reference-inventory.json"`), or runs a changed script found through a skill text
     (`test_step0_decision_tree`: covariance_fit.py, look_elsewhere.py, combine_measurements.py through SKILL.md).
  2. Import readers: the module's static import closure inside the plugin (every import statement, module- or
     function-level, AST) reaches a changed .py file (71 modules beyond class 1, mostly through
     `core/stats/applicability.py` and `contracts/validate.py`; a superset of the runtime imports).
  3. Whole-tree scanners and copiers: the module scans, walks, copies or mirrors the plugin tree or a changed top folder
     (skills, core, contracts, tools, tests): `test_batch_privacy` (git ls-files copy, `check_packaging.py --root`),
     `test_outputs_keep_their_version` (copies contracts/ and core/), `test_no_bytecode` (copies skills, core,
     contracts), `test_executor_b2` (mirrors the plugin), `test_e6_harness_carried` (rglob over the plugin root),
     `test_check_instruction_text`, `test_check_retired_names`, `test_check_packaging_size`, `test_subprocess_timeouts`
     (tests/*.py), `test_constant_literals` (skills/ and core/ code), `test_ci_plan` (test-module imports).
  4. The R7a lists (kept).
  Checked and left out, with the reason: scanners of temporary or synthetic trees (`test_check_naming`,
  `test_check_packaging_rules`, `test_measure_entrypoints_budget`, `test_run_all_checks`); copies of fixtures,
  examples or one adapter's assets (`test_g4sim_inventory`, `test_t07_evaluation_scoring` copies only a fixture but is
  in by class 2, `test_reconstruction_*`, `test_simcal_phase3_g4cals`, adapter asset scans); a fixed file list
  (`test_g4sim_digi_packaging_scan`); one fixed reference of another skill, or "references" as a JSON key; the
  `test_reference_links` of hep-measurement and hep-detector (their skill's .md files; R7b changed only a script
  there).
- The first `units-fork`/`units-head` preparations were refused by the bundle check (dotted module names; `--list`
  takes `tests:core:test_x`), no request recorded.
- Known condition: `packaging_scan` fails at FORK (VALIDATION.md over 2 MiB, package FIX-VALIDATION-VOLUMES), not an
  R7b defect.

- After the step-8 rework (code d49bfefd4; the FORK campaigns static-fork-1 and units-fork4 stay valid):
  `R7b-static-head3-13` (check, 8 CPU / 16000 MB / 02:00:00) and `R7b-units-head6-14` (modules pilot, the same 475
  modules, 1 CPU / 2000 MB / 01:00:00, chunks of 24: 20 chunks, throttle 20 as the orchestrator asked; longest chunk
  about 20 min by `tools/module_timings.json`). The chunking differs from units-fork4 (chunks of 20); the comparison is
  per module. Coverage re-check: the files changed since FORK are the list's set plus `VALIDATION.md`; its readers
  (`test_batch_privacy`, `test_check_packaging_size`) are in the list, and the six other modules that name it do so in
  comments only (`test_literature_lookup`, `test_anisotropy_cl_range`, `test_p2_fit_driver`, `test_p2_slim_fit`,
  `test_periodicity_refit_null`, `test_cosmic_ray_phenomenology_th13`). The rework adds no import to plugin code.
- Login node after the rework: 20 affected modules in one process, 476 tests, all OK except 6 errors in
  `test_toy_ensemble_model` (the adapter registry left by an earlier module in the same process; alone it gives 19 OK,
  and the campaigns run each module in its own process).

- Out-of-tree test modules (supplementary pair, after the out-of-tree rulings; the 475-module campaigns are kept as
  approved): `R7b-units-extra-fork` (FORK fa7345440) and `R7b-units-extra-head` (d49bfefd4), the same 2 modules
  (`$HUB/.hepstats/R7b/units-extra.list`) in one chunk, 1 CPU / 2000 MB / 01:00:00, throttle 1; under the user's
  single-chunk ruling each counts as its own pilot.
  - `docs.dev.cr-propagation.test_workflow_check`: in, it runs `docs/dev/cr-propagation/workflow_check.py`, which
    reads the plugin's `VALIDATION.md` (changed by R7b).
  - `profiles.theory.cr-positron-phenomenology.tests.test_artifacts`: in, it runs `contracts/validate.py` (changed by
    R7b) on the profile's theory spec and prediction.
  - `profiles.theory.cr-positron-phenomenology.tests.test_model`: out, my rule does not reach it: it imports only the
    profile's `scripts/positron_model.py` (standard library and NumPy; SciPy in the test), reads the profile's own
    benchmark files and runs `positron_model.py`; none of these is a file R7b changes.
  - Registered profiles are covered by the static profile-tests checks: the 14 profiles in `profiles/registry.json`
    give 14 `profile-tests:*` checks, all passing in static-fork-1 and static-head2-9. `theory:cr-positron-phenomenology`
    is not in the registry, so no static check runs its tests; this is why its test modules are listed here.
  - `skills/hep-computing/assets/event-display/test_page.py` is excluded: it has no TestCase and R7b does not touch it.
  - The coverage rule above (classes 1-4) was applied to `tests/` only; these modules are the out-of-tree readers of
    the changed files.
- Campaign commit vs. branch tip (approver's note, does not block): the HEAD campaigns run at d49bfefd4. The record
  commit 12a0d8548 (and the tip after it) adds the 38-line `HEPSTATS-R7B-CORRECTION` section to `VALIDATION.md`,
  so that section is not in the tree the HEAD campaigns test. Since d49bfefd4, only `VALIDATION.md` and this record
  have changed (`git diff --name-only d49bfefd4..tip`); no code or test changed. Readers of `VALIDATION.md`
  (`test_batch_privacy`, `packaging_scan`, `docs.dev.cr-propagation.test_workflow_check`) therefore see 38 fewer
  lines in the campaign tree than at the tip.
- Submission status (2026-12-08): the approver passed all four requests. They are held, not submitted, because the
  user paused submissions after a ceph fault on hpa-wn22/23/24. The coordinator checked the units-fork4 evidence: its
  3 chunks on those nodes are clean (no NUL bytes, every log ends properly).
- Submissions resumed about 02:40Z on 2026-12-08 (user decision: resume with scanning). Results, collected by the
  orchestrator. All four ran on hpa-wn23, which is back in service:
  - `R7b-static-head3-13`: job 8240947, 7:35, exit 0.
  - `R7b-units-extra-fork-15`: job 8241044, 0:07, exit 0.
  - `R7b-units-extra-head-16`: job 8241058, 0:03, exit 0.
  - `R7b-units-head6-14` pilot (c0000): job 8241069, 4:47, exit 0.
- My own scan of these four campaigns. I read every file under `records/` in Python. There are no NUL bytes
  (static-head3 3 files, extra-fork 2, extra-head 2, units-head6 24). I searched each whole module log for its unittest
  summary, because some logs print JSON after it. Every module log has a `Ran N tests` line and an `OK`/`FAILED` line.
  Every runner meta has exit 0 and no runner error. Script: `scan/scan.py` in the session scratchpad.
- `static-head3` vs `static-fork-1`: identical, 32 checks each, 29 pass / 1 fail / 2 skip. The fail is
  `packaging_scan` (VALIDATION.md over 2 MiB, FIX-VALIDATION-VOLUMES). The skips are `claude-plugin-validate` and
  `codex-plugin-load`. Per-check status shows no difference (static-head2-9 is the same).
- `units-extra-fork` vs `units-extra-head`: identical, both modules OK at FORK and HEAD.
  `docs.dev.cr-propagation.test_workflow_check` ran 3 tests and
  `profiles.theory.cr-positron-phenomenology.tests.test_artifacts` ran 5.
- `units-head6` pilot vs `units-fork4`, per module (the chunking differs: 24 vs 20 modules per chunk): all 24 modules
  in c0000 have the same status and test count as at FORK, and as in units-head5. 23 are OK. 1 failed:
  `tests.adapters.test_batch_privacy`, 4 tests, failures=1, which is the known FORK failure. Its packaging scan finds
  VALIDATION.md `large-file`: 2,143,662 bytes at FORK and 2,147,660 bytes at d49bfefd4, over the limit at both. The
  ugrep "exceeds complexity limits" line in the log is stderr only, and the same at FORK.
- `R7b-units-head6-17`: the full HEAD run, chunks c0001-c0019, same configuration as its pilot (config hash
  0c40848d2c30, manifest unchanged), 1 CPU / 2000 MB / 01:00:00, throttle 20, at most 41 core hours.
- `R7b-units-head6-17` was approved but not submitted: the step-8 re-review (REJECT, B1) superseded d49bfefd4.
  The units-head6 pilot and static-head3 results above stay as the record of d49bfefd4. The FORK campaigns
  (static-fork-1, units-fork4, units-extra-fork-15) stay valid.
- After the re-review fix (code 515e4df64), new HEAD campaigns:
  - `R7b-static-head4-18`: check, 8 CPU / 16000 MB / 02:00:00, one chunk.
  - `R7b-units-head7-19`: modules pilot (c0000), the same 475-module list, chunks of 24 (20 chunks), 1 CPU / 2000 MB /
    01:00:00, throttle 20, at most 41 core hours. The full run (c0001-c0019) follows the pilot.
  - `R7b-units-extra-head2-20`: the same 2 out-of-tree modules, one chunk, 1 CPU / 2000 MB / 01:00:00, throttle 1,
    compared with `R7b-units-extra-fork-15`.
  - Coverage: since d49bfefd4 the fix changes only files already in the changed set since FORK (`isotope_fraction.py`,
    `covariance_fit.py`, `test_fault_injection.py`, `core-stats-commands.md`, `docs/reference-inventory.*`,
    CHANGELOG.md, VALIDATION.md, this record) and adds none, so the 475-module list and the extra pair still cover
    every reader. (Superseded for one class of readers: see the coverage sweep below.)
- Approval round (2026-12-08): `R7b-static-head4-18` and `R7b-units-extra-head2-20` approved and submitted;
  `R7b-units-head7-19` rejected on item 7 (coverage), the campaign's first rejection: `tests.core.test_metamorphic`
  is in no list. It imports `tests.core.metamorphic`, which loads `tests.core.metamorphic_cases_t1` through
  `importlib.import_module`; its case `scaling-covariance-fit` imports `covariance_fit` and calls `fit()`. The gap is
  old (units-fork4 lacks it too): class 2 followed import statements only, and class 1 looked for named files only in
  the test module itself, not in the helpers it loads.
- Coverage sweep (the 2026-12-07 ruling's importlib/subprocess sweep, redone for every file changed since FORK,
  `git diff --name-only FORK 515e4df64`, 24 files). Script and outputs: `$HUB/.hepstats/R7b/sweep/` (`sweep.py`,
  `changed.txt`, `out5.json`; chains per module in `$HUB/.hepstats/R7b/sweep-chains.json`).
  - Method: a reference graph over every .py file of the plugin, walked backwards from the changed files to test
    modules. An edge is any import statement (module- or function-level, AST), `importlib.import_module` or
    `__import__` with a literal name, or a string constant in code (docstrings excluded) that names a file: name with
    extension, path suffix or dotted module. This covers loads by path (`spec_from_file_location`, `runpy`) and
    subprocess runs of scripts in any helper along the chain, not only in the test module. A name or stem that exists
    in several directories is resolved only when the referring file is in the same directory, in a sibling
    `scripts/`, or names the candidate's directory; otherwise it is dropped (for example "run.py" or "validate.py"
    with no directory).
  - Result: 546 test modules reachable. 138 are in neither units.list nor units-extra.list: 16 tests of registered
    profiles and 122 modules under `tests/`.
  - The 16 registered-profile tests are covered by the static profile-tests checks (`profile-tests:*`, all passing in
    static-fork-1, static-head2-9 and static-head3-13, and checked again by static-head4-18). All 16 belong to
    registered profiles; none is unregistered.
  - Bare stems (a string equal to a file's stem, no extension) are weak edges, reviewed by hand: 230 further modules
    reach a changed file only through them, and the stems are generic words ("run", "status", "validate", "gate",
    "design", "use") used as keys, labels or options. No test module or helper loads a changed script by a bare stem
    (a scan for strings equal to the stem of a changed .py outside the lists finds only dict keys, option names and
    labels in non-test modules). Not added.
  - `tests.skills.hep_statistics.test_p2_slim_fit` (checked as asked): statically it reaches `propagation_fit` through
    `p2_slim_fit` -> `p2_likelihood`, and `propagation_fit` imports `covariance_fit` (in `Dataset.__init__`),
    `core.stats.fit_diagnostics` (`_verdict`, `_campaign_verdict`) and `core.stats.toy_ensemble` (`run_toys`,
    `calibrate_families`, `run_spline_lis`) inside functions. A runtime trace (a `sitecustomize` hook recording every
    loaded module and every call into a changed file, in every process; `sweep/trace_sitecustomize.py`, logs
    `sweep/trace-logs/`) shows that the test loads no changed module and calls none: those functions are not reached,
    and the test starts no subprocess. Excluded. (Withdrawn: the approver ruled it class 1 under the 2026-12-07 rule,
    and it is in the extra4 pair below.)
  - `tests.core.test_metamorphic`: the same trace shows it loads `covariance_fit`, `template_fit`, `fit_diagnostics`,
    `likelihood_limits` and `applicability` and calls `covariance_fit.fit`, `_verdict` and `_single_start_warning`.
    Included.
  - The other 121 modules under `tests/` (the 122 less `test_p2_slim_fit`) are included. This includes some that the
    earlier list left out as scanners of temporary trees (`test_check_naming`, `test_check_packaging_rules`,
    `test_run_all_checks`, `test_g4sim_digi_packaging_scan`): the sweep reaches them through imports or file loads,
    so they are in by that rule.
  - Run time: about 2077 s by `tools/module_timings.json` (CI seconds, median for 16 untimed modules). Worker wall
    time per chunk was 0.5-1.9 times the CI sum in units-fork4, so one chunk could exceed the pilot time limit (about
    66 min at 1.9). The 121 modules are split into two lists balanced by timing, 1038 CI s each (about 33 min at
    1.9): `$HUB/.hepstats/R7b/units-extra2.list` (61 modules) and `units-extra3.list` (60, with
    `test_metamorphic`).
- Supplementary single-chunk pairs (each request is its own pilot under the single-chunk ruling; 1 CPU / 2000 MB /
  01:00:00, throttle 1; the same list at FORK fa7345440 and HEAD 515e4df64): `R7b-units-extra2-fork-21`,
  `R7b-units-extra2-head-22`, `R7b-units-extra3-fork-23`, `R7b-units-extra3-head-24`. They supplement the 475-module list, which stays as approved, together
  with the units-extra pair.
- `R7b-units-head7-26`: the units-head7 c0000 pilot requested again, unchanged (same campaign, list, chunking,
  resources and config hash 454b979a4a04); `R7b-units-head7-19` is closed as rejected. `R7b-units-head7-25` is
  withdrawn, not to be submitted: block 5 made a repeat request of a campaign kind "full" with no chunk list (all 20
  chunks), so -26 sets KIND=pilot explicitly.
- Approval round (2026-12-08): `R7b-units-extra2-fork-21`, `-extra2-head-22`, `-extra3-fork-23` and
  `-extra3-head-24` approved; `R7b-static-head4-18` completed (scan clean) and `R7b-units-extra-head2-20` submitted.
  `R7b-units-head7-26` rejected on item 7 (second rejection of units-head7): two class-1 modules in no list,
  `tests.skills.hep_authoring.test_flux_reporting_com2` (`communication_lib.reporting` -> `contracts.audit_report` ->
  `contracts.communication_project` -> `contracts.validate`, confirmed at runtime by the approver) and
  `tests.adapters.test_timing_pid` (runs `fixture_tools/t10_stage2.py` by subprocess; `timing_recipe.counts` ->
  `contracts.reconstruction` -> `contracts.input_inspector` -> function-level `import contracts.validate`). My sweep
  did not resolve dotted names of packages under sys.path-inserted directories. The approver also ruled that
  `test_p2_slim_fit` is class 1 under the 2026-12-07 rule: a runtime trace does not exempt it. My exclusion of it
  above is withdrawn.
- User decision (A4 #14, second rejection of units-head7): add an extra4 pair. Fix the sweep to resolve
  sys.path-inserted packages and rerun it; freeze a single-chunk FORK/HEAD pair "extra4" with the two modules,
  `test_p2_slim_fit` and anything else the fixed sweep finds (split if it would exceed the 1 h pilot limit);
  re-request the units-head7 c0000 pilot unchanged under a new id (KIND=pilot).
- Sweep fix (`$HUB/.hepstats/R7b/sweep/sweep.py`, output `out7.json`):
  - Dotted imports not found as plugin-root modules are resolved by path suffix (`communication_lib.reporting` ->
    `skills/hep-authoring/scripts/communication_lib/reporting.py`, also `pkg/__init__.py`, and `from pkg import name`
    to the package). Relative imports are resolved against the importing file's package. `runpy.run_module` with a
    literal is a load.
  - One string edge was reviewed and banned as a non-load: `core/simcal/chain.py` names `geant4_run.py` only in a
    comment and an error message. Without the ban the fixed sweep also reached `test_simcal_propagate`,
    `test_simcal_data_checks` and `test_simcal_map_patterns` through it; they are not added. (The approver's scanner
    bans the same edge.) The ban only removes reach; modules already listed stay listed.
  - Result against units.list plus the extra, extra2 and extra3 lists: 20 modules missing, 16 tests of registered
    profiles (covered by the static profile-tests checks, as before) and 4 under `tests/`:
    `tests.adapters.test_timing_pid`, `tests.skills.hep_authoring.test_flux_reporting_com2`,
    `tests.skills.hep_statistics.test_p2_slim_fit` (`p2_likelihood` -> `propagation_fit`), and
    `tests.core.test_hostcaps` (`review_lib.store` -> `contracts.review` -> `contracts.revocation` ->
    `contracts.release_manifest` -> `contracts.lineage` -> `contracts.dependencies` -> `contracts.validate`, all
    import statements; found by the fixed sweep, not in the approver's list).
  - The approver's scanner (`scan/myscan3.py`, `out3.json`) finds the same set less `test_hostcaps`.
- `R7b-units-extra4-fork-27` (FORK fa7345440) and `R7b-units-extra4-head-28` (HEAD 515e4df64): the 4 modules
  (`$HUB/.hepstats/R7b/units-extra4.list`, about 5 CI s in all), one chunk each, 1 CPU / 2000 MB / 01:00:00,
  throttle 1; each its own pilot. No split needed.
- `R7b-units-head7-29`: the units-head7 c0000 pilot again, unchanged (KIND=pilot, config hash 454b979a4a04);
  `R7b-units-head7-26` is closed as rejected. The 475-module list stays as approved; the extra, extra2, extra3 and
  extra4 pairs supplement it.
- Results at HEAD 515e4df64 against FORK (collected and scanned by the orchestrator; my own scan as well: no NUL
  bytes, every module log has its unittest summary searched over the whole file, every runner exit 0 with no runner
  error, no "Failed to find font"; script and per-module outputs in `$HUB/.hepstats/R7b/compare/`):
  - `R7b-static-head4-18` (hpa-wn23, 6:53) vs static-fork-1: identical check by check, 32 checks, 29 pass / 1 fail /
    2 skip (`packaging_scan`, the VALIDATION.md size condition; skips `claude-plugin-validate`, `codex-plugin-load`).
  - `R7b-units-extra-head2-20` vs `R7b-units-extra-fork-15`: identical, 2/2 OK (3 and 5 tests).
  - `R7b-units-extra2-fork-21` (job 8243642, 8:15) vs `-extra2-head-22` (8243865, 8:00): 61 modules each, identical in
    status and test count per module, 60 OK. The one failure is the same at both: `tests.tools.test_run_all_checks`
    `test_at_most_a_tenth_of_the_modules_lack_a_timing` (85 untimed modules against 78 allowed; the timing table's
    state at FORK).
  - `R7b-units-extra3-fork-23` (8244105, 10:09) vs `-extra3-head-24` (8244224, 9:55): 60 modules each, identical, 59
    OK. The one failure is the same at both: `tests.examples.test_published_comparison`
    `test_files_read_match_the_committed_output` (the committed files_read list predates a schema file; FORK
    condition). `tests.core.test_metamorphic` is OK at both.
  - `R7b-units-extra4-fork-27` (8244416, 0:23) vs `-extra4-head-28` (8244506, 0:15): identical, 4/4 OK
    (`test_timing_pid` 16 tests, `test_hostcaps` 23, `test_flux_reporting_com2` 4, `test_p2_slim_fit` 23).
  - `R7b-units-head7-29` pilot (c0000, 8244525, 4:01) vs units-fork4 per module: all 24 modules have the same status
    and test count; 23 OK. The one failure is the known `test_batch_privacy` (VALIDATION.md `large-file`: 2,153,989
    bytes at 515e4df64, 2,143,662 at FORK; over the limit at both).
  - `R7b-units-head7-30`: the full run, chunks c0001-c0019, same configuration as its pilot (config hash
    454b979a4a04), 1 CPU / 2000 MB / 01:00:00, throttle 20, at most 41 core hours.
  - `R7b-units-head7-30` result (all 19 chunks complete, hpa-wn23, longest chunk 10:01): with the pilot, 475 modules,
    473 OK. Per module the results are identical to units-fork4 except the intended `test_fault_injection` and
    `test_numerical_guards` changes; the two failures are the same as at FORK, with the same messages.
- Step 10, final commit 90f00816f (after step 9):
  - `R7b-static-final-31` (check, full, config 93ece460): job 8245221, hpa-wn23, 6:38. 29 pass / 1 fail / 2 skip,
    identical check by check (32 checks) to static-fork-1 and static-head4-18; `packaging_scan` known;
    `naming` passes. Per-check table: `$HUB/.hepstats/R7b/compare/static-final.json`.
  - `R7b-readers-final-32`: rejected at approval (item 7, first rejection): 8 readers missing; not run.
  - `R7b-readers-final2-33` (20 modules): rejected at approval (item 7, second rejection): `test_handoffs`,
    `test_reference_soft_budget` and `test_pyproject` missing; not run. User decision (A4 #14, 2026-12-08): add the
    3 modules and refreeze; the rule is not relaxed.
  - `R7b-readers-final3-34` (24 modules, one chunk, its own pilot under the single-chunk ruling; 1 CPU /
    2000 MB / 01:00:00, throttle 1, config 02096a85): the 20 of readers-final2, the 3 added and
    `tests.tools.test_check_layering` (added by the sweep, `$HUB/.hepstats/R7b/readers-sweep.md`, which also gives
    the reason for every exclusion). Job 8245727, hpa-wn23, 4:48; merged complete: 24 modules, 23 OK, 1 failed,
    0 timed out, no problems.
  - readers-final3 against FORK, per module (status, tests): `docs.dev.cr-propagation.test_workflow_check` OK 3
    (FORK: units-extra-fork OK 3); `test_run_required_backends` OK 6 (units-extra2-fork OK 6); against units-fork4:
    `test_acts_tracking` OK 142 (35 skipped), `test_calo_records` 17, `test_photon_likelihood_records` 21,
    `test_handoffs` 16, `test_doc_consistency` 10, `test_documented_output_claims` 5, `test_reference_links` 5,
    `test_check_instruction_text` 3, `test_check_layering` 28, `test_check_packaging_size` 28,
    `test_check_retired_names` 3, `test_check_wiring` 14, `test_ci_plan` 26, `test_pyproject` 13,
    `test_reference_inventory` 2, `test_reference_soft_budget` 4, `test_scifix_advisories` 32, `test_scifix_ledger`
    23, `test_scifix_schemas` 3, `test_shipped_links` 5, `test_subprocess_timeouts` 2, all OK at both; and
    `test_batch_privacy` FAILED 4 tests (1 failure) at both, the same test and finding (VALIDATION.md large-file;
    FIX-VALIDATION-VOLUMES). All 24 equal; no new failure.
  - Scan: no NUL bytes in records/ and outputs/, no truncated log, stderr empty, no font-cache error.

## Step 8 review and rework

Review: `$HUB/.hepstats/reviews/R7b-step8.md` (independent, 2026-12-08): REJECT on one blocking defect (B1), eight
non-blocking items (N1-N8). All addressed in the rework (code commits after cc272ec5d).

- B1 (fixed): the isotope identifiability scan floored the total isotope yield (`tot = max(w[1], 1e-9)`), so an
  inner fit that drove it negative sat on a flat plateau, and `profile_scan`'s warm start carried that solution
  through the scan. A constant offset read as identified; `_crossings` gave lower > upper; `_uncertainty` a negative
  value. Fix in `isotope_fraction.py`:
  - reflected coordinates (|S|, |share|, |background yield|) instead of floors (only the final yields keep the 1e-9
    floor for the logarithm);
  - every grid point fitted from the warm start and from the best fit's coordinates, the lower converged result kept
    (`_two_start_fit`);
  - the best-fit fraction added to the grid (`fit_diagnostics.profile_scan(..., grid=...)`, new additive option), so
    the profile there must reproduce f(x_hat); a scan whose lowest point lies above f(x_hat) by more than DNLL_TOL
    (1e-4) is inconclusive (identified None, Hessian error kept, warning); so is a scan whose interval does not satisfy
    lo <= value <= hi. Without the grid point the DNLL_TOL rule would misfire for an interior best fit between grid
    points;
  - a one-isotope bin is not scanned (f = Y / Y = 1 by definition);
  - `_uncertainty` raises on a negative, non-finite or inverted value (never written).
  - Verified against a 40-random-start brute-force profile at f_A = 0, 0.2, 0.4, 0.45 (equal to 1e-3); the profile's
    plateau near 12.26 is real (the Barlow-Beeston template-statistics terms bound the cost). The interval quoted here
    at d49bfefd4, [0.484, 0.516], was too narrow (grid interpolation, step-8 re-review B1); the corrected interval is
    [0.4717, 0.5283].
  - Tests (`ProfileScanOnAYieldPlateau`, 6 tests): all fail by assertion at a53a6a313 (mock-injected faults use
    functions that exist there).
  - `spectrum_transform.py` still accepts a negative finite `fraction_uncertainty` from other producers; R7b guards the
    producer only (changing the consumer's input rule is outside this fix).
- N1 (E3 as a spec deviation): E3 is a deviation from the R7 phase-2 acceptance ("every class is caught") and from
  section 7.4 ("never a wrong ok without a warning"), decided by the orchestrator under auto-continue (2026-12-07),
  not by the user. Option (b) was cheap and within Q6 in a narrowed form, and is implemented: a warning when a
  nonlinear model (exponential-normalized, broken power laws, plugin) fitted from one start has p < 1e-3
  `[Proposal]`. The unconditional form (every single-start nonlinear fit) was not taken: it would add a warning to every
  CRFLUX-R3 plugin fit and say nothing about the fit. The narrowed warning catches E3 (p = 0) and leaves good fits,
  linear models and CRFLUX-R3 unchanged. Remaining escape E3b (pinned as an expected failure): a trapped fit with an
  acceptable p (sigma 1.5, start 3.0: a = 3.06, chi2 33.9, p 0.019, 8.5 above the global minimum).
- N2 (sci-fix ledger, planned for step 9; nothing written to `docs/evidence/sci-fixes.json`, no `review` field):
  - Planned entries, one per fix:

    | Entry | Severity | Evidence tests failing on FORK by assertion (D2 candidates) | Oracle (C) and gaps |
    |---|---|---|---|
    | E2 isotope fraction Hessian error replaced by the profile interval or null | S1 | `Degeneracy::test_E2_indistinguishable_isotopes_get_a_profile_interval`, `::test_identical_isotope_templates_are_not_identified`, `::test_isotope_identifiability_is_invariant_under_swapping_the_isotopes`; after the re-review also `ProfileIntervalEnds::test_separated_input_matches_the_independent_profile_interval`, `::test_fraction_at_its_boundary_matches_the_independent_lower_end`, `::test_the_ends_lie_where_an_independent_minimizer_finds_a_rise_of_one_half` (fail by assertion at d49bfefd4 and at FORK) | exact symmetry of identical templates (general result); swap invariance (invariant); the interval against an independent minimization (scipy L-BFGS-B and Nelder-Mead in the natural yields, brentq on a 201-point profile: [0.47171, 0.52829], pure A lower end 0.99321; independent implementation, C2 or C3 to be graded at step 9) and an in-test scipy profile at the reported ends (rise 0.5 +- 0.01). E2's own input: [0.7840, 1.0] |
    | E1 near-singular joint covariance warned | S2 | `NearSingularCovariance::test_E1_near_singular_carries_a_warning`, `::test_E1_ledger_item_and_one_warning_from_the_cli` | eigenvalues 1 +- rho (analytic, transcribed formula) |
    | look_elsewhere low-count warning | S2 | `AsymptoticOutsideItsDomain::test_low_count_local_p_is_warned` | exact Poisson tail (analytic) |
    | toy failure rate warnings | S2 | `HighToyFailureRate::test_coverage_warns...`, `::test_gate_pass_that_relies...`, `::test_bb_toys_warn...` | uniform-v coverage 0.9 (analytic) |
    | wbb-fit small effective sample (status change) | S2 | `SmallEffectiveSample::test_weighted_template_with_few_effective_entries_is_warned` | Kish 17^2/75 (analytic) |
    | calorimeter warnings kept | S2 | `MultipleMinimaFromOneStart::test_calorimeter_shape_fit_keeps_the_fit_warnings` | C1 (behavioral); gap: no independent oracle |
    | covariance_fit poor single-start fit warned | S2 | `MultipleMinimaFromOneStart::test_E3_badly_fitting_trap_is_warned`, `::test_trap_warning_judges_the_reported_hotelling_p` (re-review N2) | global minimum from the start 1.3 (consistency); gap: an independent oracle (grid search) |
    | `stats.unidentified_point_estimate` decorations | S2 | `UnidentifiedPointEstimateKeys::test_case_stacked_and_prefix_decorations_are_refused` | C1 |
  - The evidence tests read new keys with `.get`, so that a parent without the guard fails by assertion on the missing
    verdict, not by KeyError (maintenance.md: a missing key new in the fix is a parent error). On a full-tree FORK
    export every test above fails by assertion. The tests of new helpers (`boundary_ledger_item`, `guard_item`,
    `profile_scan(fit=, grid=)`, `FitLog.boundary_minimum`, `conditioning`, the B1 internals) still error there; they
    are not D2 evidence.
  - B1 was introduced and fixed inside R7b, before any release: a follow-up commit of the E2 entry, not a separate
    entry and not a `regression_of`.
  - The boundary-minimum ledger item, `boundary_minimum` and `joint_covariance_conditioning` are additive outputs
    (no number or verdict changes): not sci-fixes.
  - Commits: maintenance.md asks for scientific corrections in separate `sci-fix:` commits. a821208bd bundled the
    S1/S2 changes with additive ones under the A3.2 subject `hep-statistics(R7b): ...`. The branch history is not
    rewritten (the commits are named by reviewed records and frozen campaigns). Step 9 names a821208bd as the `fix`
    commit of these entries and the rework commits as `follow_up`, and records the deviation from the separate-commit
    rule for the orchestrator.
- N3 (Q3 condition): the CRFLUX-R3 and CRFLUX-R4 reproductions are kept. CRFLUX-R3 `r3_campaign.py data` is
  identical at FORK and after the rework in all 630 fields except wall and CPU time
  (`$HUB/.hepstats/R7b/review/crflux-r3-fork/out` against `.../crflux-r3/out`). That includes `covariance_fit.py`'s
  bounds path: the free and null plugin fits have p = 0.94 and 0.56 (no poor-fit warning), and `at_bound` is empty in
  the free, null and variant fits, so neither `boundary_minimum` nor a warning appears in the output.
  CRFLUX-R4's `modulation_series_fit.py` uses only `toy_ensemble.toy_seed` (unchanged), and
  `test_modulation_series_fit_t2` is identical in the FORK and HEAD module campaigns. The cross-owner changes rest on
  the pre-approvals: hep-measurement `isotope_fraction.py` (changed verdicts, Q3; new fields, Q6) and hep-detector
  `calorimeter_resolution.py` (new `minimizer.warnings`, Q6), each listed in CHANGELOG.
- N4: corrected in Verification and in VALIDATION.md (HEPSTATS-R7B-CORRECTION).
- N5: the swap test uses the scan input (`_separated_input`), asserts that the scan path is reached, and compares
  values, verdicts and intervals per isotope. It fails on FORK by assertion (no scan there).
- N6: the toy-failure rule is labelled `[Proposal]` (`toy_ensemble.coverage`, `template_fit.COVERAGE_REF`,
  `_toy_failure_warning`, core-stats-commands).
- N7: core-stats-commands names `skills/hep-measurement/scripts/isotope_fraction.py` and
  `skills/hep-detector/scripts/calorimeter_resolution.py`; `tools/skill_scripts.json` unresolved back to 76 (FORK).
- N8: `conditioning()` reports a finite lower bound with `lower_bound: true` when the smallest eigenvalue is below
  n eps lambda_max (test `test_unresolved_smallest_eigenvalue_gives_a_finite_lower_bound`).

## Step 8 re-review and fix

Re-review: `$HUB/.hepstats/reviews/R7b-step8-r2.md` (independent, 2026-12-08): REJECT on one new blocking defect
(B1), the first B1 confirmed fixed, the inconclusive rule confirmed not to misfire; non-blocking N1-N6.

- B1 (fixed): `profile_interval_68` was systematically too narrow. `_crossings` interpolated Delta(-ln L) = 0.5
  linearly between grid points 0.05 apart; the profile is convex near its minimum, so the chord crosses 0.5 closer to
  the best fit than the profile does. At d49bfefd4: the separated input gave [0.4840, 0.5160] (true [0.4717, 0.5283],
  43% too narrow), pure A a lower end of 0.99755 (true 0.99321, 2.8 times too narrow). FORK's Hessian 0.0283 was
  right there. Introduced in R7b (FORK has no profile interval) and never released.
  - Fix in `isotope_fraction.py`: `_brackets` finds, on each side of the scan minimum, the grid points between which
    the scanned profile first reaches 0.5; `_profile_crossing` bisects on the profile itself between them to
    `CROSSING_XTOL` = 1e-5 in the fraction, each point refitted by the scan's two-start inner fit (warm start from
    the previous point and the best fit's coordinates); `_profile_interval` combines them. An inner fit that fails
    while locating an end makes the scan inconclusive (identified None, Hessian error kept, warning). The base of
    Delta(-ln L) is the scan's own minimum (f(x_hat) - below_x_hat). Quadratic interpolation was not taken (asymmetric
    profiles at a boundary).
  - Results: separated input [0.47171, 0.52830] (A), uncertainty 0.02829 (half-width 0.028294; corrected from 0.02830, round-3 M4); pure A [0.99321, 1.0]; E2's degenerate
    input [0.78404, 1.0] (0.7844 before: the profile is nearly linear over that step, dnll 0.591 at 0.75 and 0.459 at
    0.8). I reproduced the reviewer's independent minimization (`probe/fine.py`, run on the worktree): [0.47171,
    0.52829] and 0.99321, dnll(0.47) = 0.5622, dnll(0.99) = 0.9787 for pure A.
  - Tests: new class `ProfileIntervalEnds` (4 tests). The oracle tests compare with the independent values within
    1e-3 (separated input, pure A) and minimize the profile at each reported end with scipy in the natural yields
    (rise 0.5 +- 0.01); they fail by assertion at d49bfefd4 (0.48402, 0.99755, rise 0.159). A fourth test injects a
    failed crossing (inconclusive). The plateau test's "narrower than 0.1" and "uncertainty below 0.05" checks, which
    rewarded the defect, are replaced by uncertainty = half the interval; the containment test patches
    `_profile_interval`; the E2 test also checks lo = 0.7840 +- 1e-3. `_crossings` is removed (added in R7b, never
    released, no other reader).
  - Cost: two crossings per identified fraction, about 13 bisection points each (1-2 simplex fits per point); the
    separated input fits in about 2.5 s per bin, pure A in about 1 s. `test_fault_injection` 56 tests in about 25 s.
- N1 (record): the N8 row is corrected: inf occurred for inputs such as 3 x 3 at rho = 0.9999999999999997 (smallest
  eigenvalue -3.4e-17); at rho = 1 - 1e-15 a53a6a313 gave a finite 4.71e15 (HEAD 1.50e15 with `lower_bound: true`,
  analytic 3 / (1 - rho) = 3.0e15).
- N2 (fixed): with a sample covariance, `fit_from_samples` now judges the single-start warning on the reported
  `p_value` (the Hotelling value), dropping the warning `fit()` judged on its chi2 p with the uncorrected S. Test
  `test_trap_warning_judges_the_reported_hotelling_p` (the Hotelling p patched to 0.5 for a trapped fit and to 1e-6
  for a good one) fails by assertion at d49bfefd4. The Ledoit-Wolf path reports the chi2 p, which the warning
  already used.
- N3 (process): E3b means the phase-2 gate condition "every section 7.4 class is caught" cannot be met as written.
  This is A4 #11 (Phase gates); the orchestrator raises it with the user at the gate. Recorded in Open issues.
- N4 (record): "[1.13e7, 0.05]" is now an example with its input named (the one-isotope row).
- N5 (noted, unchanged since a53a6a313): a scan with a failed point whose converged points still rise by 0.5 keeps
  `identified: true` and the Hessian error; the failed point shows only in `scans[...].failed_points`. Listing it in
  `inconclusive_parameters` is left open (not a wrong number: the Hessian error is kept and the scan is reported).
- N6 (noted): a scanned bin costs 2 x 22 simplex fits per fraction plus the crossings (above).
- Font cache (orchestrator, 2026-12-08: the shared matplotlib font cache was empty from 01:32Z to about 05:00Z):
  three of the six affected modules are in the 475-module list (`tests.examples.test_ams_flux_ratio`,
  `tests.examples.test_ml_classifier_to_inference`, `tests.tools.test_ci_plan`). No record of any R7b campaign
  contains "Failed to find font" (static-fork, static-head2, static-head3, units-fork4, units-head5, units-head6,
  units-extra-fork, units-extra-head). units-fork4 ran 2026-12-07T18:44Z to 12-08T00:03Z, before the window; the
  three modules are OK there (17, 10, 26 tests). No extra FORK campaign is needed.

## Step 9 sci-fix registration

- Eight entries appended to `docs/evidence/sci-fixes.json` (no `review` field; the user signs), advisories
  SFA-2026-071 to -077 for the first seven entries (VALIDATE-POINT-ESTIMATE-DECORATIONS-MISSED carries an
  `advisory_waiver` instead, because POINT_ESTIMATE_KEY was added by R7a after 0.77.0 and never released; the waiver
  is proposed by the package agent for the maintainer's confirmation), their `outputs_only` rows in
  `tests/tools/fixtures/advisory_matrix.json` and the two id sets of `test_scifix_advisories.py` (as R7a did for -069),
  VALIDATION HEPSTATS-R7B-SCIFIX, one CHANGELOG bullet.
- Parent records: the evidence test files at 515e4df64 copied into full-tree exports (temporary index and
  checkout-index, under the package TMPDIR) of FORK fa7345440, a821208bd, d49bfefd4 and 515e4df64; E6 node, Python
  3.13.18, NumPy 2.4.6, SciPy 1.17.1, lrun. Results of the 88 tests of both modules: FORK 55 pass, 16 fail, 16 error,
  1 expected failure; a821208bd 73/10/4/1; d49bfefd4 81 pass, 4 fail, 2 error, 1 expected failure; 515e4df64 87 pass,
  1 expected failure. Every D2 candidate of the plan fails on FORK by assertion, as planned.
- Grades and commits differ from the plan:
  - C: the plan named "analytic" oracles (1 +- rho, the exact Poisson tail, the uniform-v coverage, the Kish value).
    The ledger counts an independent kind only with a qualifying basis (locator, third-party, exhaustive or person);
    these closed forms are written in the tests with no such basis, so the S2 entries are C1 with the gap stated
    (S2 needs C2). A maintainer who accepts a `person` basis for them can raise them to C2.
  - E2: C2 (scipy's minimizers on the Barlow-Beeston likelihood, third-party, transcribed formula) and D1, not D2:
    its oracle nodes (`ProfileIntervalEnds`) error on FORK (KeyError: `profile_interval_68` is new in the fix), and a
    record of a function or key new in the fix does not count. They fail by assertion at d49bfefd4 and pass at
    515e4df64, so they discriminate the follow-up defect B1. The entry is below the S1 minimum (C3 and D2); gaps listed.
  - COVARIANCE-FIT-SINGLE-START-POOR-FIT-UNWARNED names d49bfefd4 as its `fix` (the warning came with the step-8
    rework), 515e4df64 as the follow-up; the other S2 entries name a821208bd.
- No mutants were run (no D3 claim).
- Advisory id collision risk: branch `hepstats/tst-3` already holds SFA-2026-070 (R7b skipped 070). If another
  unmerged package also takes 071-077, the later merge renumbers.
- Checks after the registration (login node, lrun): `test_scifix_ledger` 23 OK, `test_scifix_schemas` 3 OK,
  `test_scifix_advisories` 32 OK, `scifix_advisories.py check` 70 advisories, no problems, `scifix_ledger.py report`
  exit 0, `insert_interpreter_guard.py --check` ok (0 changed). Committed examples that run R7b-touched scripts
  (`bc-propagation-fit`, `pbar-p-curvature-offset`, through covariance_fit.py) are checked by their test modules in
  units-head7 and match units-fork4; no example output regenerated. No new test module, so no `module_timings` key.

## Open issues

- E3 (new escape, found exercising R7a's not-exercised risk "single-start fits in covariance_fit.py"): a nonlinear
  plugin model (`sin(a x)`, 20 points, sigma 0.1) fitted from start 2.5 stops at a = 3.37, chi2 2023 (p 0), status ok,
  no warning; from 1.3 or 0.4 it reaches a = 1.30, chi2 25.4. The broken power law is caught (refused from a far
  break). Options: (a) multistart by default for plugin and broken-power-law models when every parameter has finite
  bounds (`fit_diagnostics.multistart`, `start_points`), with a warning "single start" when the box is open (a
  default-behaviour change of covariance_fit.py, A4 #8; must keep CRFLUX-R3); (b) only a warning for a nonlinear model
  fitted from one start (additive, Q6, but on every such fit, including CRFLUX-R3 outputs); (c) leave it documented
  (core-stats-commands "Known escape") and pinned as an expected failure. Recommendation: (a) in a follow-up package,
  with the R3 reproduction rerun; (c) until then.
- E3 decision (orchestrator, 2026-12-07, by the recommendation): option (c) in R7b: E3 stays a documented known escape
  (core-stats-commands.md) with the pinned expected-failure test; no default change in R7b. Option (a), multistart by
  default when every parameter has finite bounds, goes to a follow-up package that reruns the CRFLUX-R3 reproduction.
- E3 after the step-8 review: partly caught by the poor-fit warning (option b, Q6); the remaining escape E3b (a trapped
  fit with an acceptable p) is a declared deviation from the R7 acceptance, pinned as an expected failure; option (a)
  stays with the follow-up package.
- `spectrum_transform.py` accepts a negative finite `fraction_uncertainty` (input rule of another tool, not changed).
- Round-3 follow-ups (no code change in R7b; the frozen campaigns stay valid):
  - M1: brackets come from the 21-point scan, so a narrow hump of the profile between grid points is not seen, and a
    bracket with several crossings gives one of them, not necessarily the inner one. Both make the interval wider,
    never narrower. A docstring note on `_brackets` / `_profile_crossing` later.
  - M2: a profile that falls below the best fit by more than `DNLL_TOL` is only noted, not inconclusive (E2 bin 1:
    0.000181 below f(x_hat), still identified; the interval base is the scan minimum, so the interval is right).
  - M3: section 3.7 asks for toy-calibrated PLR or FC intervals at a valid boundary minimum; the tool reports the
    asymptotic Delta(-ln L) = 0.5 interval (for example pure A [0.9932, 1]) with the bin warning and the unvalidated
    label. Hand to phase 2 or INF-1.
  - M5: the E2 test's `lo = 0.7840 +- 1e-3` also passes at d49bfefd4 (0.7844): it is a recheck, not discrimination
    (the `ProfileIntervalEnds` tests discriminate).
  - M6: a scanned bin takes about 1-4.4 s (pure A plus a background 3.2 s; a random two-isotope bin with a background
    4.4 s); `fit_all` scans each bin three times with the nuisance refits.
- Phase-2 gate (re-review N3): because of E3b, the gate condition "every section 7.4 class is caught" cannot be met
  as written. This goes to the user at the phase-2 gate under A4 #11 (the orchestrator raises it there); it also
  belongs in the A7 report.
- N5 (re-review): a failed scan point with a converged rise of 0.5 keeps `identified: true` (see the re-review
  section); open.
- Integration (step 10, read-only `git merge-tree` of hepstats/r7b into hepstats/integration ff16fd2b1): text
  conflicts in CHANGELOG.md, VALIDATION.md (integration has split it into volumes), docs/evidence/sci-fixes.json,
  docs/reference-inventory.json/.md, skills/hep-statistics/references/core-stats-commands.md,
  tests/tools/fixtures/advisory_matrix.json and tests/tools/test_scifix_advisories.py. For the orchestrator's
  block 3 (A1.2 conflict resolution); R7b's VALIDATION sections go into the current volume. Advisory ids: R7b holds
  SFA-2026-071..077; integration holds up to -070 (TST-3); no other hepstats branch uses 071-077 at this time.
- Block 4 (2026-12-09; user decision after block 3 refused R7b, A4 #9: take integration in and keep both sides):
  merge commit 59a3679fe takes hepstats/integration ff16fd2b1 into hepstats/r7b; new FORK ff16fd2b1. Resolution:
  - CHANGELOG.md: union, integration's entries first, then R7b's three entries unchanged (+73 / -0 against FORK).
  - VALIDATION.md (integration's current volume after FIX-VALIDATION-VOLUMES): integration's file followed by R7b's
    five sections HEPSTATS-R7B-NUMERICAL-GUARDS to HEPSTATS-R7B-SCIFIX byte for byte as written (+200 / -0).
  - core-stats-commands.md: both sections kept; Extension points (R8) stays Contents item 18 (as R8's CHANGELOG
    entry says), Numerical guards in phase 2 becomes item 19, its section after R8's.
  - advisory_matrix.json and test_scifix_advisories.py: SFA-2026-070 (TST-3) and 071-077 (R7b) in id order; the
    JSON is valid and keeps integration's format.
  - sci-fixes.json: the resolver's three-way merge by id: integration's 100 entries unchanged plus R7b's 8 (108, no
    duplicate ids, no `review` field on R7b's entries; signed-off entries unchanged against the new FORK).
  - reference-inventory.json/.md and tools/skill_scripts.json regenerated by the conflict block (the inventory's
    git columns once more after the merge commit; no other change). covariance_fit.py, applicability.md,
    capability-matrix.md and applicability_table.json merged cleanly; `build_applicability_table.py --check`: not
    stale.
- Checks after block 4 (login node, lrun; outputs `$HUB/.hepstats/R7b/rebased/`): append-only CHANGELOG/VALIDATION,
  signed-off sci-fixes (none changed), path-join, reference_inventory, skill_scripts, capability_map,
  insert_interpreter_guard --check, check_wiring --since ff16fd2b1, check_layering, check_instruction_text,
  scifix_advisories check, scifix_ledger report, check_packaging (5927 files, no finding: the VALIDATION.md size
  condition is gone at the new FORK): all exit 0. Modules, all OK: test_scifix_advisories 32, test_scifix_ledger 23,
  test_scifix_schemas 3, test_reference_inventory 2, test_doc_consistency 10, test_documented_output_claims 5,
  test_validation_volumes 12, test_calo_records 17, test_photon_likelihood_records 21, test_acts_tracking 142 (35
  skipped), test_reference_links 6, test_shipped_links 5, test_check_retired_names 3, test_reference_soft_budget 4,
  test_check_wiring 14, test_core_stats_guide 15, test_handoffs 16, test_check_packaging_size 28, test_pyproject 13,
  test_subprocess_timeouts 2, test_check_instruction_text 3, test_check_layering 28, cr-propagation
  test_workflow_check 3; for the auto-merged covariance_fit.py: test_fault_injection 56 (1 expected failure, E3b),
  test_numerical_guards 32, test_extension_points 37, test_covariance_fit 23 (1 skipped), test_applicability_contracts
  18, test_bc_propagation_fit 14 (1 skipped), test_pbar_p_curvature_offset 4. test_batch_privacy was not run (about
  190-500 s, over the login-node budget); check_packaging, the check it runs on a tree copy, passes.
- After block 4 the Slurm evidence in Batch runs is at the old FORK fa7345440. No new campaign was frozen: R7b's own
  diff is unchanged and the merged files are text unions. The orchestrator decides whether a readers or units
  campaign at the new HEAD is needed before block 3; block 3 reruns its CHECKS after the merge in any case.

## Follow-up FIX-MULTISTART (gate 2), 2026-12-10

- User decision 2026-12-10 (gate 2, condition 4; A4 #8 default-behaviour change authorized): option (a) of the E3
  analysis above. Package FIX-MULTISTART (branch hepstats/fix-multistart, FORK 688c4ed1a; record
  `docs/dev/hep-statistics-plan/FIX-MULTISTART.md`).
- `covariance_fit.py fit` (datasets form) now fits a nonlinear model whose free parameters all have finite bounds
  from max(2d, 16) starts (user start first, then `fit_diagnostics.start_points` with the fixed seed 20261210; basins
  by `fit_diagnostics.multistart`), reports the lowest minimum (the user start's when within 0.005 NLL) and records a
  `multistart` block. A nonlinear fit from one start (a bound open or missing, the plain form, or
  `"multistart": false`) carries a "single start, ..." warning. Linear models are unchanged.
- E3b is fixed: removed from ESCAPES in `tests/core/test_fault_injection.py`; the expected failure is now the passing
  `test_e3b_acceptable_local_minimum_is_not_a_silent_ok`, with an independent oracle
  (`test_e3b_multistart_matches_an_independent_brute_force_minimum`, scipy.optimize.brute: a = 1.3057, chi2 25.41).
  The phase-2 gate condition "every section 7.4 class is caught" no longer has the E3b exception.
- Q3 condition kept: CRFLUX-R3 `r3_campaign.py data` at FORK and at 961022fbb agree in every common field except wall
  and CPU time and the plugin's absolute source path; new fields are the `multistart` block and one single-start
  warning in the free and null fits (their bounds are not all finite).
- Sci-fix COVARIANCE-FIT-ACCEPTABLE-LOCAL-MINIMUM-UNWARNED (S2, C2, D2; no `review`), advisory SFA-2026-078, VALIDATION
  HEPSTATS-FIX-MULTISTART.

## Follow-up 2026-12-10: M3 closed (package FIX-ISOTOPE-BOUNDARY)
User decision 2026-12-10 (gate 2; it authorizes the cross-owner verdict change of hep-measurement's tool, A4 #2):
close M3. `skills/hep-measurement/scripts/isotope_fraction.py fit` now reports, in a bin whose fit the INF-1 engine
judges a valid boundary minimum (`core/stats/intervals.py` bounded fit, first- and second-order KKT), the
toy-calibrated 68.27% Feldman-Cousins interval of every identified fraction (`toy_calibrated_interval_68`,
`interval_68_method`, row record `boundary_route` with seeds, toy count, grid and p-values) through a model-spec
adapter of the fraction likelihood (`fraction_model`) and INF-1's `neyman_grid`. The asymptotic interval stays as
`profile_interval_68`, so the R7b tests in `tests/core/test_fault_injection.py` are unchanged and pass. Pure A
(seed base 3, 100 toys per grid value): [0.99434, 1] against the asymptotic [0.99321, 1]; the E2 input: [0.6671, 1]
against [0.7840, 1]. No label change: the unvalidated label of the M3 example comes from MC-only template tails,
not from the boundary. Interior bins unchanged byte for byte (example configuration, FORK 688c4ed1a). Record:
FIX-ISOTOPE-BOUNDARY.md.
- Note (orchestrator, merge 2026-12-10): the numbers above predate the review r1/r2 rework (toys now regenerate the MC
  template counts, ensemble `conditional-fluctuated-aux`; per-end `end_mc_error`); the current values are in
  FIX-ISOTOPE-BOUNDARY.md (Independent review r1 and r2 sections).
