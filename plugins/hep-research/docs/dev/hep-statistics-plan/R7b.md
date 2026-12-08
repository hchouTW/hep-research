# R7b Numerical guards: fault classes that need the toy harness; fix what R7a missed

- Spec: Part B §3.7, §4 R7 (phase-2 acceptance), §7.4 (task edition v10.16); depends on R2, R6b, R7a
- Branch / FORK: hepstats/r7b / fa7345440913d527b9d8b145f0238f437f7469fa
- Status: done-ready-for-review (code a53a6a313; static and module campaigns complete at FORK and HEAD)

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
  null; identified -> `profile_interval_68` (Delta(-ln L) = 0.5, linear interpolation on the 0.05 grid) replaces the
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
| `isotope_fraction.py fit` | R7a degenerate isotopes (equal mass 8.39 GeV) | fraction A 1.0 +- 4.4e-4 (Hessian), warning converged-at-boundary | A 1.0, error null, `profile_interval_68` [0.784, 1.0], `identified: true`, scans; composition uncertainty uses half the interval |
| `isotope_fraction.py fit` (`fit_bin`) | identical templates | fractions with Hessian or no errors, covariance-warning | value and error null, `identified: false`, warning |
| `likelihood_limits.py shape-limit` | n below b (mu-hat = 0) | ledger without it | `boundary-minimum` item; `fit_diagnostics.observed.boundary_minima` |
| `covariance_fit.py fit` | a parameter on a valid bound | no item | output `boundary_minimum`; ledger `boundary-minimum` |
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
  `contracts/fixtures`.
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

## Independent review

## Step 0 default tools

## Test timings and optional modules

- Changed modules: `tests.core.test_fault_injection` 6.0 s (42 tests, was 3.2 s), `tests.core.test_numerical_guards`
  2.8 s (31 tests). No pyhf or ROOT (NumPy, SciPy optional; dependent cases skip).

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
