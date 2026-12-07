# R7b Numerical guards: fault classes that need the toy harness; fix what R7a missed

- Spec: Part B §3.7, §4 R7 (phase-2 acceptance), §7.4 (task edition v10.16); depends on R2, R6b, R7a
- Branch / FORK: hepstats/r7b / fa7345440913d527b9d8b145f0238f437f7469fa
- Status: waiting for jobs (static and module campaigns at FORK and HEAD; see Batch runs)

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

- Baseline: static and module campaigns at FORK prepared together with HEAD (Batch runs); results on resume.
- Tests (login node, lrun): `tests.core.test_fault_injection` 42 tests OK, 1 expected failure (E3), 6.0 s;
  `tests.core.test_numerical_guards` 31 OK, 2.8 s. On the FORK code (FORK tree exported with `git show`, the new test
  file copied in): 16 of the new tests fail or error (every "fixed in R7b" test: E1 x3, E2 x2, boundary ledger x3,
  toy failure x3, ESS, look_elsewhere, calorimeter, decorations), the caught classes pass (one more errors only because
  the export lacks `contracts/fixtures`).
- Full checks: pending (Batch runs).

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
- `R7b-units-fork2-3` and `R7b-units-head2-4`: rejected at approval (item 7: the module list missed modules that read
  changed files), not run. Their list (389 modules) is kept as `$HUB/.hepstats/R7b/units.list.rejected-1`.
- `R7b-units-fork3-5` (FORK) and `R7b-units-head3-6` (HEAD ad139b24a): modules, pilots at 1 CPU / 2000 MB / 01:00:00,
  the same 399 modules at both (`$HUB/.hepstats/R7b/units.list`), chunks of 16 (25 chunks, throttle 25; block 5 sets
  the throttle to min(50, chunks), so fewer chunks keep it well below the limit of 50; longest chunk about 730 s by
  `tools/module_timings.json`, untimed modules at 60 s).
- Module list: the R7a lists; every test module that names a changed file by path, file name or module name (also
  as joined path pieces such as `"docs" / "reference-inventory.json"`); and the whole-tree readers that read changed
  files: `test_check_instruction_text` (shipped texts), `test_check_retired_names` (tree), `test_ci_plan` (test-module
  imports), `test_subprocess_timeouts` (tests/*.py), `test_check_packaging_size` (shipped file sizes),
  `test_constant_literals` (skills/ and core/ code). Checked and left out: the modules that read one fixed
  reference of another skill, or use "references" as a JSON key; `test_check_naming` and `test_check_packaging_rules`
  (temporary trees); `test_g4sim_digi_packaging_scan` (fixed g4sim file list); `test_reference_links` of hep-measurement
  and hep-detector (their skill's .md files; R7b changed only a script there); adapter scans of their own assets.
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
