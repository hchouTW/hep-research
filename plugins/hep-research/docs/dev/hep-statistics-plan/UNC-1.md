# UNC-1 Corrections for covariances estimated from samples

- Spec: Part B §6.5 UNC-1 (A5.2 row 2.2, depends on R6b, P1); rules: §4 R2 (R1 agreement and approximation rules),
  §3.5–§3.8 (applicability, ledger), §7.1–§7.3
- Branch / FORK: hepstats/unc-1 / 9f95ea54925ce21803ba8892405864fdac22b8fd (hepstats/integration after R6b)
- Status: done-ready-for-review (focused re-review ACCEPT; its two points done and rerun: VALIDATION
  HEPSTATS-UNC1-CORRECTION and HEPSTATS-UNC1-RERUN)

## Current state check
- Search commands: `rg -n -i 'hartlap|sellentin|dodelson|percival|ledoit|shrinkage|covariance.from.samples|bootstrap_report_factor'`
  over the plugin (docs/dev/hep-statistics-plan excluded); `rg -n covariance_fit` in SKILL.md, references, capability
  map and matrix; `core/OWNERS.json` (simcal steward); `contracts/tool_contract.py` route rules.
- Existing implementations found:
  - `core/simcal/likelihood.py:748` `bootstrap_report_factor(B, p) = (B - p - 2)/(B - 1)`, only a unit test caller
    (`tests/core/test_simcal_likelihood.py:269`); `bootstrap_covariance` above it (simcal sets, B >= max(500, 50p)).
  - D34 of `docs/dev/simulator-calibration/decision-sheet.md:220` (per-block (B - 1)/(B - p_s - 2)).
  - No Sellentin-Heavens, Dodelson-Schneider, Percival or Ledoit-Wolf code anywhere (only TMVA `Shrinkage`, a
    learning rate, in hep-ml text; a "shrinkage toward the common value" test in simcal pooling, unrelated).
  - `covariance_fit.py fit` (R6b-migrated, typed `CovFitError.condition`); `core/simcal` steward is hep-statistics,
    so reusing it from `core/stats` is inside the skill and allowed by `check_layering.py` (core -> core).
- Differences from the spec's "Current state": none in substance. Repository facts that shape the design:
  `contracts/tool_contract.py` requires `route_to` to name another operation of the same contract that is a
  subcommand (no self-route: `tool.route_cycle`), so the Sellentin-Heavens route needs its own subcommand; the R6b
  test T14 required the declared operations to equal R4's ten (adjusted, see Design).

## Scope
As specified, implemented in `covariance_fit.py` (plain fit path only) plus a helper module. Out of scope (stated in
the tool): the multiplicative, multi-dataset and grid paths reject `--covariance-from-samples` (exit 2). No contract
schema or version change (only the tool-contract instance and the generated table). R7b's E1 (combine_measurements
near-singular covariance) untouched.

## Design
Files:
- `core/stats/sample_covariance.py` (new helper, no CLI; NumPy, SciPy lazily): `degrees_of_freedom` (nu = N - 1 about
  the sample mean, N about a known mean), `hartlap_factor` (estimated mean: calls simcal `bootstrap_report_factor`;
  known: (N - p - 1)/N), `expected_corrected_chi2` (p, or p(1 + 1/N) for a prediction from the same replicas),
  `exact_factor_vs_true` ((nu - 1)/(nu - 1 - (p - n_theta))), `exact_factor_vs_hartlap`
  ((nu - 1)(nu - p - 1)/[(nu - p + n_theta - 1)(nu - p + n_theta)]), `unbiased_fisher_inverse_factor`
  ((nu - p - 1)/(nu - p + n_theta)), `dodelson_schneider_factor`, `percival_m1` (N = nu + 1, need N > p + 4),
  `sellentin_heavens_deviance` / `_logpdf` (multivariate t, nu - p + 1 dof), `hotelling_sf` / `_cdf`,
  `sample_covariance`, `ledoit_wolf` (LW 2004 intensity on the standardized replicas: variances kept, correlations
  times 1 - lambda; scale-equivariant; a correlation target, Schafer-Strimmer "D", not sklearn's scaled identity),
  `gaussianity` (step-8 fix 2: D'Agostino skewness test for N >= 8 and Anscombe-Glynn kurtosis test for N >= 5, closed
  form with NumPy, Bonferroni over the tests run; first version: normal-approximation z-scores, Bonferroni over 2p),
  `exact_factor_vs_uncorrected` (step-8 fix 1: (nu - 1) nu/[(nu - p + n_theta - 1)(nu - p + n_theta)], defined for
  nu - 1 > p - n_theta), `data_is_a_replica`.
- `skills/hep-statistics/scripts/covariance_fit.py`: additive block `fit_from_samples` before `ENTRY` (R1b appends its
  model-spec adapter at the file end; no overlap), new options on `fit` (`--covariance-from-samples N`,
  `--sample-mean`, `--parameter-errors`, `--shrinkage`), new subcommand `fit-sellentin-heavens`, the dispatch branch
  and the context loading for both operations in `main`, docstring paragraphs.
  - Hartlap path: the GLS fit with S (same estimate as with h S^-1); chi2 = h chi2_uncorrected; parameter errors =
    naive errors with h S^-1 times sqrt(factor): exact (default; multiplies the Hartlap-corrected parameter
    covariance), percival (same), dodelson-schneider (a factor on F^-1, applied to the unbiased estimate of F^-1, the
    Hartlap-corrected covariance times (nu - p - 1)/(nu - p + n_theta)); `multiplies` is in the output.
  - Sellentin-Heavens: -2 ln L = (nu + 1) ln(1 + chi2/nu), same argmin; errors from its curvature,
    variance times (nu + chi2_min)/(nu + 1).
  - p-value for both: Hotelling's T^2 with d = dof (exact for linear models: chi2_min = (Z^T y)^T (Z^T S Z)^-1 (Z^T y)
    with Z spanning null(X^T)).
  - p = dimension of the quadratic form (n minus the rank of the declared constraints); n_theta = parameters seen.
- `contracts/tool_contracts/covariance_fit.json`: `fit` gains 4 options/inputs, output `sample_covariance`, and the
  conditions below; new operation `fit-sellentin-heavens` (method `sellentin-heavens-fit`). Table regenerated.
- Applicability conditions (all checked only with `--covariance-from-samples`; on_fail; thresholds `[Proposal]`,
  overridable): `data-not-a-replica` (refuse; y equal to a replica or their mean, only with `cov_samples`),
  `data-independent-of-samples` (declared; refuse in the first version, warn after step-8 fix 3),
  `samples-exceed-dimension` (nu >= p; refuse), `samples-gaussian`
  (Bonferroni p >= 0.01; warn; not-checked without replicas), `model-linear-in-parameters` (warn; not-checked for a
  plugin), `hartlap-defined` (nu > p + 1; route), `hartlap-samples-sufficient` (N/p >= 3; route),
  `parameter-error-approximation` (|approx/exact - 1| <= 0.10, inf when undefined; route in the first version, warn
  after step-8 fix 1b; only with dodelson-schneider or percival), `shrinkage-not-bias-corrected` (warn, always fires
  with Ledoit-Wolf). Routes go to `fit-sellentin-heavens` (executed in-process). Choices for the reviewer: (a) the
  independence declaration was `refuse` in the first version; step 8 changed it to `warn` (fix 3, recorded under
  Independent review); (b) N/p >= 3
  is a `[Proposal]`: at N/p = 3 the corrected chi2 variance is about 1.6 times chi2's, at N/p = 2 more than twice
  (Hotelling's law); (c) the default `--sample-mean` is `estimated` (np.cov convention), reported in the output.
- Ledger: every condition above writes its item; `result_artifact.py` copies them unchanged (test).
- Registries: `HELPERS` (`test_core_stats_guide.py`), `NO_CLI` (`test_cli_input_fuzz.py`), `modules.stats.files`
  (`core/OWNERS.json`); capability map item UNC-1 on `covariance-and-combinations`; capability-matrix capability row
  and the two applicability rows; T14 of `tests/contracts/test_applicability_contracts.py` changed from "declared
  operations equal R4's ten" to "R4's ten among the declared operations, matrix rows two-way with the declared
  operations" (every later package that declares an operation needs this).
- Docs: `core-stats-commands.md` section 13 "Covariances estimated from samples" (appended; names
  `sample_covariance.py`), `applicability.md` paragraph; no SKILL.md or `core-stats-guide.md` edit (quick-load
  headroom ~98 B; the script is already listed there).
- Test plan (four-part set, §7.1):
  - Oracle: `tests/core/test_sample_covariance.py` (spec numbers 2.80, 2.036, 3.67, 2.48, 1.9 and the N = 40
    deviations; simcal equality; Sellentin-Heavens density integrates to 1 and gives Hotelling's CDF; Ledoit-Wolf
    against an independent loop implementation) and `test_sample_covariance_fit.py` (CLI against a hand GLS).
  - Coverage / acceptance: `tests/skills/hep_statistics/test_sample_covariance_acceptance.py`, slow tier; its
    header is the pre-registration (written and committed before any full-count run; the rules and tolerances are
    the spec's: agreement rule 0.02 relative `[Proposal]` default of §4 R2, approximation rule tau = 0.12 with the
    spec's UNC-1 negative control; m = 8, alpha = 0.05, beta = 0.2, z = 2.734). Toy counts: A1-A3 12,000 each
    (Hotelling relative sd 0.592 / 0.584 need >= 11,190 / 10,910), A4-A5 100,000 (pilot sigma 0.0083 at 40,000 ->
    >= 89,000), A6-A7 with control 20,000, A8 20,000; seeds 61001 + k. The 40,000-toy login-node pilot of A4-A5
    ran before the pre-registration was written and set only that toy count (from its measured sigma); the criteria,
    tolerances, alpha, m and beta are the spec's, not tuned on the pilot. Micro-benchmark (login node): about 11,000
    vectorized toys per second, so the module runs about a minute: tier 2 (slow committed test), as a Slurm
    `MODE=modules --slow` campaign. A development smoke at a tenth of the toys (no claim) ran all six without
    error (A6/A7 underpowered at that count, as expected).
  - Negative benchmarks: each refuse/route/reject (fit and SH op), the override record.
  - Label and ledger: artifact copy and gate summary (`Propagation`).
  - Property / metamorphic (P1): Hypothesis property of Ledoit-Wolf (PSD, intensity in [0, 1], scale-equivariance);
    metamorphic bin reordering and the §7.3 amplitude scaling (data and replicas times c) on both operations.

## Verification
- Baseline: campaigns UNC-1-static-fork-1 (static checks at FORK: 30 pass, 2 skip, 0 fail) and UNC-1-units-fork-2
  (pilot, 4 of the 58 targeted modules in `$HUB/.hepstats/UNC-1/modules-fork.txt`, chunk 4; 4/4 OK), then
  UNC-1-units-fork-6 (full): see Batch runs.
- Tests (login node, before the campaigns): `tests.core.test_sample_covariance` 14 OK (about 2 s CPU);
  `tests.skills.hep_statistics.test_sample_covariance_fit` 17 OK (about 10 s CPU; 150 s wall under login-node load);
  `test_sample_covariance_acceptance` skips without HEP_SLOW_TESTS. Static checks run on the login node: see below.
- Acceptance (VALIDATION HEPSTATS-UNC1-CAMPAIGNS): A1 +0.0009 (bound 0.0148), A2 +0.0005 (0.0145), A3 +0.0087
  (0.0150), A4 -0.0017 (0.0131), A5 -0.0039 (0.0137): pass by the agreement rule; A6 DS +0.104 and A7 Percival +0.086
  (bound tau + z sigma about 0.15): pass by the approximation rule; the negative control (-0.378) is rejected; A8 KS
  p = 0.088 >= 0.00625, its control p = 0: pass. All power requirements held with the measured sigma. The run is the
  pre-registered one (no rerun, nothing changed after seeing it).
- Targeted modules (VALIDATION HEPSTATS-UNC1-UNITS): units-fork 57/58 OK (1327 tests), units-head 60/61 OK (1364
  tests); every common module has the same test count and outcome; the only failure,
  `tests.skills.hep_measurement.test_cli_contract` (12 subtests), is pre-existing at FORK with identical failing
  subtests. No new failure. The record's step-7 comparison is complete.
- Static: static-head equals static-fork check by check (32 checks: 30 pass, 2 skip, 0 fail).
- Full checks: at f67181ce1, UNC-1-static-head-3 (static checks), UNC-1-units-head-4 (pilot of 61 modules: the
  58 FORK modules plus the 3 new ones, list `$HUB/.hepstats/UNC-1/modules-head.txt`, chunk 4) and
  UNC-1-acceptance-slow-5 (the slow-tier acceptance module with `--slow`; one chunk, so the pilot is the whole
  campaign: its record is the acceptance verdict). All completed (Batch runs rows -3 to -7). Login-node step-7 checks at f67181ce1: append-only
  CHANGELOG/VALIDATION ok; signed-off sci-fix entries unchanged (none); no path join into left-out folders;
  check_naming against BASE_COMMIT: no new findings (three names renamed after the first run:
  `sellentin_heavens_deviance`, `bootstrap_relative_error`, `scratch`); 107 tests of the touched registry and
  applicability modules OK. Quick-load files (SKILL.md, core-stats-guide.md) unchanged: 0 B used.
  After the pilots: full requests for units-fork and units-head (RES from the pilots).

## Independent review
- Step-8 independent review (orchestrator, 2026-12-07): ACCEPT WITH FIXES. Verified: the spec numbers (2.80, 2.036,
  3.667, 2.475), the Hartlap conventions, the DS/Percival N_eq, the SH density and Hotelling p-value, the LW intensity
  (Schafer-Strimmer target D variant), the A1-A8 pre-registration order and slow log (6 ran; a rerun was
  bit-identical), contract and registries, append-only, FORK-versus-HEAD evidence.
- Fix 1 (required, statistics defect): the routes to Sellentin-Heavens replaced calibrated parameter errors with
  undercovering ones. Reviewer toy coverage of a nominal 68% interval: p = 20, N = 30 SH 43.9% against exact 67.2%;
  N = 59 58% against 67.7%; p = 8, N = 20 56% against 67.0%; p = 20, N = 23 30% against 68.0%. Done:
  (a) `hartlap-samples-sufficient` routes only the chi2 report (SH deviance, uncorrected chi2); the parameter errors
  keep the exact frequentist factor (valid for nu > p + 1); (b) `parameter-error-approximation` replaces the
  approximation by the exact factor. Its on_fail is now `warn`, not `route`: `contracts/tool_contract.py` allows a
  route only to another subcommand, and the exact factor is an option of the same operation. The warning names the
  replacement, and `parameter_errors.requested` keeps the request. (c) In `fit-sellentin-heavens` and on the
  `hartlap-defined` route, `parameter_errors` says "sellentin-heavens posterior curvature", `frequentist: false`,
  with a note that it undercovers; `theta_errors_frequentist` holds the exact errors (null when
  nu - 1 <= p - n_theta). New test: `test_sample_covariance_coverage.py` C1-C5 (slow tier, coverage of the CLI's own
  `theta_errors`).
- Fix 2 (required): `samples-gaussian` fired far above 1% (14.6% at N = 30, p = 20). Done: D'Agostino and
  Anscombe-Glynn in closed form (NumPy; oracle against scipy.stats.skewtest/kurtosistest to 1e-10), the same
  Bonferroni rule over the tests run, not-checked below N = 8 (skewness) and N = 5 (kurtosis). The calibration test
  is K1-K3 in the same module.
- Commit order of the new slow test: 1dcbf8adc (code fixes, fast tests), then 1e4d60dc3 (the module with its
  pre-registration header; not run before). After that commit, a smoke at 40 and 300 toys (no claim) checked that the
  code paths run. Criteria: R1 approximation rule; tau = 0.03 for coverage (spec section 7.1 item 2) and 0.005 for
  the false-alarm rate (half the nominal), each with a negative control (the SH curvature; the pre-fix normal
  approximation); m = 8, z = 2.734; toys 3200 per coverage setting and 6000 per false-alarm setting.
- Fix 3: an undeclared `data-independent-of-samples` now warns instead of refusing. Reason: spec section 3.5 keeps
  refuse for results that are certainly wrong. An undeclared independence is often true (replicas generated from
  the model), so the result is only possibly wrong. The ledger item (fail, warned) and the gate still show it.
- Note for judging C1-C5 (approver, 2026-12-07): the pre-registered two-sided R1 approximation rule accepts
  under-coverage down to about 0.630 (0.6827 - 0.03 - 2.734 x 0.0082), where the one-sided section 7.1 pattern would
  require a point estimate >= 0.6527. The rule was fixed before any run and is kept; the report states for each
  setting whether it also clears 0.6527.
- Campaigns after the fixes (Batch runs -8, -11, -12; -9 and -10 were rejected at approval and re-prepared as pilots): static-final (static checks), units-final (the 61 modules of
  units-head plus `test_sample_covariance_coverage`, 62 modules, chunk 4, full, sized by the units-head pilot: the added
  module skips in this tier), slow-final (`test_sample_covariance_acceptance` and `test_sample_covariance_coverage`
  with `--slow` in one chunk: A1-A8 must pass unchanged, and C1-C5, K1-K3 are judged).
- Login-node checks after the fixes: fast modules 34 OK; HEP_SLOW_TESTS=1 acceptance 6/6 OK with A1-A8 numbers identical
  to the campaign (A5 -0.0039, A7 +0.0859, control -0.3775); 139 tests of the touched contract, applicability,
  covariance_fit, doc-consistency and capability-map modules OK; check_naming against FORK: no new findings;
  applicability table, reference inventory, skill_scripts and capability map current; append-only ok.
- Results after the fixes (VALIDATION HEPSTATS-UNC1-STEP8 and HEPSTATS-UNC1-FINAL):
  - static-final equals static-head and static-fork check by check.
  - slow-final ran every test of both slow modules (no skips; the toy counts are the pre-registered ones). A1-A8 are
    identical to before.
  - C1-C5 pass: coverages 0.6847, 0.6703, 0.6681, 0.6644, 0.6847 against bound 0.0525. All also clear the one-sided
    0.6527.
  - The SH-curvature controls (0.447, 0.585, 0.564, 0.292) are all rejected.
  - K1-K3 pass: false-alarm rates 0.0090, 0.0070, 0.0177 against bound 0.0085; the normal-approximation control
    (0.146) is rejected. K3 is above nominal (0.0177 against 0.01). Corrected cause (re-review): Bonferroni is
    conservative for valid p-values. The excess comes from the far-tail normal approximation of the Anscombe-Glynn
    kurtosis test: at per-test alpha 0.0005, N = 100, 400,000 toys, kurtosis fires at 0.00117 (about 2.3 times) and
    skewness at 0.00053. Recorded, not tuned; 0.01 stays `[Proposal]`; core-stats-commands section 13 states it.
  - units-final full (-13) sizing: 1 CPU, 2000 MB, 01:00:00. The pilot peaked at 182 MB RSS and 159 s, and the
    units-head campaign over the same modules (one fewer) peaked at 224 MB and 361 s per chunk. 2000 MB is the site
    default, about 9 times the measured peak; 1 h is about 10 times the longest chunk.
- Targeted modules after the fixes (VALIDATION HEPSTATS-UNC1-FINAL): units-final 61/62 OK, 1375 tests.
  - Every module common with units-head has the same outcome.
  - `test_sample_covariance` grew from 14 to 17 tests; the coverage module skips by design.
  - The only failure is the pre-existing hep-measurement `test_cli_contract`, with identical subtests.
  - The A9.6 evidence (job, submission, node, core-hour, config and bundle hashes, env.lock versions) is in that
    VALIDATION section.
- Focused re-review (orchestrator, 2026-12-07): ACCEPT, with two points.
  - The K3 cause is corrected: it is the Anscombe-Glynn far-tail approximation, not Bonferroni. Appended in
    VALIDATION HEPSTATS-UNC1-CORRECTION; core-stats-commands section 13 gained one sentence.
  - The coverage module now asserts the pre-registered control bound |Delta_nc| >= tau + (z + 3.1) sigma (header
    unchanged). Rerun at 7f3a780a8 (coverage-rerun-15): 8/8 ran, every value identical to slow-final, and every
    control clears the bound.
  - static-rerun-14 equals static-final and static-fork (VALIDATION HEPSTATS-UNC1-RERUN).
- Fix 4: this section; stale "pending" texts replaced; the A4-A5 pilot is stated under Design.
- Fix 5: core-stats-commands section 13 marks the 0.01 threshold `[Proposal]` and describes the new routing. The
  CHANGELOG entry (this package's own, added after FORK) was amended in place; the append-only check against FORK
  still passes.
- Optional items, all done: failure-state text of exit 1 (both operations) names the new refusals;
  `data-not-a-replica` is not-checked for `cov` input; the tautological approximation test now uses fixed settings
  (4.2% off: pass; 31% off: warned, exact factor; undefined: warned); the LW docstring names its correlation target.

## Step 0 default tools

## Test timings and optional modules
- `tests.core.test_sample_covariance`: about 2.3 s; `tests.skills.hep_statistics.test_sample_covariance_fit`: about
  10 s CPU (150 s wall on the loaded login node); `tests.skills.hep_statistics.test_sample_covariance_acceptance`:
  skipped in the default tier (slow tier about a minute, measured in the campaign). None needs pyhf or ROOT.

## Deferred metamorphic tests
- None deferred: the package adds its own (bin reordering, amplitude scaling, Ledoit-Wolf scale-equivariance).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| UNC-1-static-fork-1 | full | 9f95ea549 | static-fork | orchestrator | 8222456_0 | COMPLETED | 1.14 | c0000 | 30 pass, 0 fail, 2 skip |
| UNC-1-units-fork-2 | pilot | 9f95ea549 | units-fork | orchestrator | 8222457_0 | COMPLETED | | c0000 (not merged) | 4/4 modules OK, 65 s, 118 MB RSS |
| UNC-1-static-head-3 | full | f67181ce1 | static-head | orchestrator | 8222462_0 | COMPLETED | 0.92 | c0000 | 30 pass, 0 fail, 2 skip; no check differs from static-fork |
| UNC-1-units-head-4 | pilot | f67181ce1 | units-head | orchestrator | 8222504_0 | COMPLETED | | c0000 (not merged) | 4/4 modules OK (incl. the 2 new fast modules; acceptance module skipped by design without --slow), 155 s, 179 MB RSS |
| UNC-1-acceptance-slow-5 | pilot | f67181ce1 | acceptance-slow | orchestrator | 8222506_0 | COMPLETED | 0.005 | c0000 | 6/6 tests ran (log: 7.4 s, none skipped); A1-A8 pass, both negative controls rejected |
| UNC-1-units-fork-6 | full | 9f95ea549 | units-fork | orchestrator | 8222805 | COMPLETED (14/14) | 0.52 (campaign) | c0000-c0014 (merged) | with the pilot: 57/58 modules OK, 1327 tests; test_cli_contract (hep-measurement) fails, pre-existing |
| UNC-1-units-head-7 | full | f67181ce1 | units-head | orchestrator | 8222819 | COMPLETED (15/15) | 0.56 (campaign) | c0000-c0015 (merged) | with the pilot: 60/61 modules OK, 1364 tests; same single pre-existing failure, identical subtests |
| UNC-1-static-final-8 | full | 665a58d87 | static-final | orchestrator | 8223095 | COMPLETED (6:46) | | c0000 | 30 pass, 0 fail, 2 skip; no check differs from static-head or static-fork |
| UNC-1-units-final-9 | full | 665a58d87 | units-final | rejected (approval item 5: a new 62-module set needs its own pilot) | | | | | not run |
| UNC-1-slow-final-10 | pilot | 665a58d87 | slow-final | rejected (approval item 5: a pilot uses the S6 pilot resources, 1 CPU / 2000 MB / 01:00:00) | | | | | not run |
| UNC-1-units-final-11 | pilot | 665a58d87 | units-final | orchestrator | 8223131 | COMPLETED (2:39) | | c0000 (not merged) | 4/4 modules OK (the two slow modules skip by design), 159 s, peak RSS 182 MB |
| UNC-1-slow-final-12 | pilot (one chunk: the whole campaign) | 665a58d87 | slow-final | orchestrator | 8223138 | COMPLETED (4:26) | | c0000 | acceptance 6/6 ran, A1-A8 identical; coverage 8/8 ran (3200 and 6000 toys), C1-C5 and K1-K3 pass, controls rejected |
| UNC-1-units-final-13 | full | 665a58d87 | units-final | orchestrator | 8224178 (15 array tasks) | COMPLETED (15/15) | 0.51 (campaign, with the pilot) | c0000-c0015 (merged) | 61/62 modules OK, 1375 tests; same single pre-existing failure, identical subtests; coverage module skipped by design |
| UNC-1-static-rerun-14 | full | 7f3a780a8 | static-rerun | orchestrator | 8224701 | COMPLETED (6:48) | 0.91 | c0000 | 30 pass, 0 fail, 2 skip; no check differs from static-final or static-fork |
| UNC-1-coverage-rerun-15 | pilot (one chunk: the whole campaign) | 7f3a780a8 | coverage-rerun | orchestrator | 8224710 | COMPLETED (4:18) | 0.072 | c0000 | 8/8 ran with --slow; all 13 result lines identical to slow-final; every control clears tau + (z + 3.1) sigma |

## Open issues
- Merge notes for the orchestrator: `core/OWNERS.json` (comma added to the last `stats.files` entry),
  `core-stats-commands.md` Contents (R1b inserts a 12 and renumbers; this package appends a 13 after the current 12),
  `docs/capability-matrix.md` (`covariance_fit.py fit` applicability row extended), and T14 in
  `test_applicability_contracts.py` may meet sibling edits.
- `[Proposal]` thresholds (N/p >= 3, 10% approximation deviation, Gaussianity p >= 0.01) stay `[Proposal]` values
  (step 8). The independence declaration warns (fix 3).
