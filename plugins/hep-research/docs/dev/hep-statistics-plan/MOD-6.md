# MOD-6 Robust likelihoods and errors-in-variables

- Spec: Part B §6.4 MOD-6 (A5.2 row); rules: §4 R1 agreement and approximation rules, §3.5-§3.8 (applicability,
  ledger), §7.1-§7.4
- Branch / FORK: hepstats/mod-6 / 3bb3e9403c071abc9083961d746c1cfc97897401 (hepstats/integration)
- Status: WAITING_JOBS: static and targeted-module campaigns at FORK and at 995e80b0c, pilot of the study
  robust_calibration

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
- Errors in variables: the true x profiled per point (weighted orthogonal distance), joint Gauss-Newton curvature;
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
- Registries: `core/OWNERS.json` stats files, `test_core_stats_guide` HELPERS, `test_cli_input_fuzz` NO_CLI and
  FILL_BY_SCRIPT (`--loss huber`), `test_cli_robustness` MISSING_FILE_ARGS, `test_reconstruction_old_recipes`
  LATER_CONTRACTS. No R6 row exemption.

## Verification
- Oracles (`tests/core/test_robust.py`, 23 tests): Pearson-York data (a 5.47991, b -0.480533, chi2 11.8663, 8 dof)
  and York 2004 algorithm (rtol 1e-8, se rtol 1e-6), Deming closed form; WLS equality of `gauss`; Huber efficiency
  0.950 and t efficiency (quadrature against 2e6 Monte Carlo draws); sandwich n var at n = 20000; outlier oracle
  (Bonferroni argmin at the planted point, leave-one-out row = direct refit). Negative benchmarks (chi2 fails): a +25
  sigma outlier moves LS by > 3 se and the robust fits by < 1 se; regression dilution of ordinary LS with x errors;
  Neyman-Scott shared-scale MLE about (n - 2)/(2n); nonlinear errors-in-variables bias (exponential, sigma_x 0.5,
  300 toys, seed 12: z > 3, observed 3.6, and toy sd over se > 1.5, observed 2.7; thresholds set after seeing the
  values: a fast-tier demonstration, not an acceptance). Fault injection: degenerate x not converged; symmetric two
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
- Full checks: static-head and units-head campaigns at 995e80b0c.

## Independent review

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
| MOD-6-static-fork-2 | full | 3bb3e9403 | static-fork (check, static layout) | requested | | | | | |
| MOD-6-static-head-4 | full | 995e80b0c | static-head (check, static layout) | requested | | | | | |
| MOD-6-units-fork-6 | pilot | 3bb3e9403 | units-fork (693 modules, 25 chunks of 28, throttle 12) | requested | | | | | |
| MOD-6-units-head-8 | pilot | 995e80b0c | units-head (696 modules, 25 chunks of 28, throttle 12) | requested | | | | | |
| MOD-6-batch-privacy-fork-10 | pilot | 3bb3e9403 | batch-privacy-fork (tests.adapters.test_batch_privacy alone) | requested | | | | | |
| MOD-6-batch-privacy-head-12 | pilot | 995e80b0c | batch-privacy-head (tests.adapters.test_batch_privacy alone) | requested | | | | | |
| MOD-6-robust-calibration-14 | pilot | 995e80b0c | robust-calibration (study, 44 chunks of 50, throttle 10; pilot one chunk) | requested | | | | | |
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
- The bias test of `test_robust.py` uses thresholds set after seeing the observed values (above): it demonstrates
  the O(sigma_x^2) bias, it is not an acceptance test.
