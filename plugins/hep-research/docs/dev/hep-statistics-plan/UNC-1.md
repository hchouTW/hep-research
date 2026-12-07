# UNC-1 Corrections for covariances estimated from samples

- Spec: Part B §6.5 UNC-1 (A5.2 row 2.2, depends on R6b, P1); rules: §4 R2 (R1 agreement and approximation rules),
  §3.5–§3.8 (applicability, ledger), §7.1–§7.3
- Branch / FORK: hepstats/unc-1 / 9f95ea54925ce21803ba8892405864fdac22b8fd (hepstats/integration after R6b)
- Status: done-ready-for-review (steps 1-7 complete; step 8 by the orchestrator)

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
  times 1 - lambda; scale-equivariant), `gaussianity` (marginal skewness/kurtosis z-scores, Bonferroni p over 2p),
  `data_is_a_replica`.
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
  `data-independent-of-samples` (declared, refuse), `samples-exceed-dimension` (nu >= p; refuse), `samples-gaussian`
  (Bonferroni p >= 0.01; warn; not-checked without replicas), `model-linear-in-parameters` (warn; not-checked for a
  plugin), `hartlap-defined` (nu > p + 1; route), `hartlap-samples-sufficient` (N/p >= 3; route),
  `parameter-error-approximation` (|approx/exact - 1| <= 0.10, inf when undefined; route; only with
  dodelson-schneider or percival), `shrinkage-not-bias-corrected` (warn, always fires with Ledoit-Wolf). Routes go to
  `fit-sellentin-heavens` (executed in-process). Choices for the reviewer: (a) the independence declaration is
  `refuse` (not warn) because a `warned` item would not hold the gate for a premise the corrections need; (b) N/p >= 3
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
    >= 89,000), A6-A7 with control 20,000, A8 20,000; seeds 61001 + k. Micro-benchmark (login node): about 11,000
    vectorized toys per second, so the module runs about a minute: tier 2 (slow committed test), as a Slurm
    `MODE=modules --slow` campaign. A development smoke at a tenth of the toys (no claim) ran all six without
    error (A6/A7 underpowered at that count, as expected).
  - Negative benchmarks: each refuse/route/reject (fit and SH op), the override record.
  - Label and ledger: artifact copy and gate summary (`Propagation`).
  - Property / metamorphic (P1): Hypothesis property of Ledoit-Wolf (PSD, intensity in [0, 1], scale-equivariance);
    metamorphic bin reordering and the §7.3 amplitude scaling (data and replicas times c) on both operations.

## Verification
- Baseline: campaigns UNC-1-static-fork-1 (static checks at FORK) and UNC-1-units-fork-2 (pilot, 4 of the 58
  targeted modules in `$HUB/.hepstats/UNC-1/modules-fork.txt`, chunk 4; recorded seconds sum 2006 s > 300 s);
  results pending.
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
  campaign: its record is the acceptance verdict). Pending. Login-node step-7 checks at f67181ce1: append-only
  CHANGELOG/VALIDATION ok; signed-off sci-fix entries unchanged (none); no path join into left-out folders;
  check_naming against BASE_COMMIT: no new findings (three names renamed after the first run:
  `sellentin_heavens_deviance`, `bootstrap_relative_error`, `scratch`); 107 tests of the touched registry and
  applicability modules OK. Quick-load files (SKILL.md, core-stats-guide.md) unchanged: 0 B used.
  After the pilots: full requests for units-fork and units-head (RES from the pilots).

## Independent review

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

## Open issues
- Merge notes for the orchestrator: `core/OWNERS.json` (comma added to the last `stats.files` entry),
  `core-stats-commands.md` Contents (R1b inserts a 12 and renumbers; this package appends a 13 after the current 12),
  `docs/capability-matrix.md` (`covariance_fit.py fit` applicability row extended), and T14 in
  `test_applicability_contracts.py` may meet sibling edits.
- `[Proposal]` thresholds (N/p >= 3, 10% approximation deviation, Gaussianity p >= 0.01) and the refuse choice for the
  undeclared independence are for the reviewer/user to accept.
