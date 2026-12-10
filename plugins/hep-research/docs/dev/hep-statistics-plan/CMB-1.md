# CMB-1 Non-Gaussian combination and correlation scans

- Spec: Part B §6.7 CMB-1 (phase 3, order 3.1, P1; depends on R1b, R6b)
- Branch / FORK: hepstats/cmb-1 / 42a3692ecc66ccc7d3f9e91ea601720642e0fd52
- Status: in progress (waiting for jobs: FORK/HEAD static and units campaigns and the coverage-study pilot)

## Current state check
- Search commands (plugin root, docs/dev excluded): `rg -n -i 'rho[-_ ]scan|rho_scan|correlation[- ]scan|scan.*correlation
  coefficient'` (no hit); `rg -n -i 'combine_likelihood|likelihood[- ]level combination|profile curves?.*(sum|add)|sum of
  (the )?profile|curve sum'` (only `combinations.md:48` "Likelihood-level combination" and a CHANGELOG line); `rg -l
  '\brho\b' -g '*.py' skills core examples tools adapters contracts profiles` (correlation coefficients of unrelated
  tools: AR(1) and length models in `build_covariance.py`, `validate_covariance.py`, MCMC, detector scripts); `rg -n
  duplicate_auxiliary -g '*.py'`; `grep -n 'def \|scan' skills/hep-statistics/scripts/build_covariance.py`; the
  pyhf-combine adapter folder (`model_card.py`, `pyhf_nuisance_diagnostics.py`, `backend_comparison.py`).
- Existing implementations found (all as the spec says):
  - `skills/hep-statistics/scripts/combine_measurements.py` `gls` (GLS after `plan_combination`; contract
    `combine_measurements.json` with applicability): Gaussian only.
  - `skills/hep-statistics/scripts/combine_asymmetric.py` `log_likelihood`, `combine_measurements` (Barlow
    linear_variance and linear_sigma likelihoods, independent inputs only; no correlation model).
  - `contracts/comparison/combination.py` `plan_combination` (AC15): duplicate ids, comparison gate, missing
    covariance, undeclared shared auxiliary, every cross block needs evidence or a scoped assumption.
  - `contracts/validate.py:2742` `check_model_card` (`stats.duplicate_auxiliary`).
  - `skills/hep-statistics/scripts/build_covariance.py scan` (AR(1) rho, length and tau scans of a Gaussian covariance
    proposal, chi2 per value).
  - `skills/hep-statistics/references/combinations.md`: rho variation ("vary the uncertain correlations and report the
    spread") and likelihood-level combination, without a tool.
  - `adapters/pyhf-combine/`: published workspaces; no tool for published profile curves or tables with a
    shared-nuisance correlation model.
- Missing (confirmed): a tool that scans the combined result against rho; correlated non-Gaussian combination.
- Differences from the spec's "Current state": none.

## Scope
As specified (a): one new skill script with a new tool-contract instance (1.2.0); no contract schema, vocabulary,
CONTRACTS_VERSION or CORE_VERSION change; no other skill's file edited; no change of existing behaviour; no new
dependency (NumPy and SciPy, already used).

## Design
Files: `skills/hep-statistics/scripts/combine_likelihoods.py` (NumPy + SciPy, imported lazily; `--help` without them);
`contracts/tool_contracts/combine_likelihoods.json` (1.2.0, operations `combine` and `rho-scan`, applicability on
both); generated `core/stats/applicability_table.json`; `tests/skills/hep_statistics/test_combine_likelihoods.py`;
study `docs/dev/hep-statistics-plan/studies/CMB-1/combination_coverage.{py,prereg.json}`; registrations below.

Model. Inputs per dataset id: `gaussian` {value, sigma, shifts}, `asymmetric` {value, plus, minus, method, shifts}
(Barlow's likelihoods, equal to `combine_asymmetric.log_likelihood`; outside the approximation's domain a steep
finite wall), `table` (a 1-D profile curve, or a 2-D curve in (POI, theta) with `constraint_removed`; cubic splines,
no extrapolation in the POI; beyond the nuisance grid a continuous quadratic wall that `table-range` reports).
Shifts: measured value = POI + sum_k shift_k nu_k + statistical part. Correlation model per nuisance exposed by two or
more inputs: nu_ik = sqrt(rho_k) theta_k + sqrt(1 - rho_k) eta_ik, unit-Gaussian constraints on theta_k and each
eta_ik, each added once (nu_ik ~ N(0,1), corr = rho_k, 0 <= rho_k <= 1). Profile over (theta, eta) by BFGS with the
analytic gradient on a 101-point POI grid (warm starts), joint L-BFGS-B minimum, interval ends by brentq at
Delta(-ln L) = 1/2 between the last grid point above and the first at or below the threshold; a later dip below the
threshold is a warning (disjoint region). BLUE weights in the Gaussian approximation for parametric inputs
(information, and the negative-weight warning).

Conditions (`combine`: method `likelihood-combination`; `rho-scan`: `likelihood-combination-rho-scan`):

| Condition | on_fail | Check |
|---|---|---|
| `rho-in-unit-interval` (rho-scan only) | reject | static: every --rho in [0, 1] |
| `combination-plan` | refuse | `plan_combination` combinable (a dataset with a likelihood counts as covariance present) |
| `curve-sum-independent` | refuse | every declared correlation of two inputs names a source both expose as a nuisance; the message routes to the joint likelihood |
| `correlation-declared-consistent` | refuse | a nuisance both expose with rho > 0 has a declared correlation with that source; a declared independence contradicts it |
| `constraint-counted-once` | refuse | `check_model_card` on the combined constraint list (constraints still inside tables, plus one per nuisance) reports no `stats.duplicate_auxiliary` |
| `duplicate-input` | refuse | no identical likelihood under two ids (the rho = 1 copy, §7.4) |
| `fit-converged` | fail | every profile fit and the joint minimum converged (success, or gradient norm < 1e-5) |
| `interval-inside-range` | fail | Delta(-ln L) reaches 1/2 inside [low, high] on both sides |
| `table-range` | fail | no profiled table nuisance at its grid edge (at the maximum and both interval ends) |
| `rho-declared` (combine only) | calibrate (calibration input `input`, its `rho_scan`) | every nuisance with `declared: false` has an attached rho scan: action calibrated, scan reported; else incomplete (exit 3) |
| `blue-weights-positive` | warn | smallest Gaussian-approximation BLUE weight >= 0; not checked when an input is a table |

Shared conditions: davies, ensemble-consistency and flip-flopping do not apply (no test over an unidentified
parameter; no toys; always the two-sided Delta(-ln L) = 1/2 interval). Ledger items: every condition above, per run.

Tests (four-part, §7.1; tolerances fixed in the module docstring before the first run):
- Oracle: Gaussian inputs with two systematics equal GLS (`combine_measurements.gls` with the model covariance) at
  rho 0, 0.3, 0.7, 1 to 1e-6 sigma; Barlow terms equal `combine_asymmetric.log_likelihood` (1e-12) and independent
  asymmetric inputs equal `combine_asymmetric.py measurements` (1e-6); tabulated Poisson inputs with a shared
  normalization equal the exact pooled likelihood, profiled directly from Poisson probabilities in the test (rho 1,
  rho 0.5), to 0.01 sigma_comb on the value and both ends; independent 1-D curves equal the exact product.
- Coverage: smoke (100 Gaussian toys within 4 binomial errors) and the study script's determinism and merge; the
  criterion itself is the preregistered study (below).
- Negative: the curve sum with a fully shared systematic gives (s_s^2 + s_t^2)/2 = 1.0 against s_s^2/2 + s_t^2 = 1.5
  from the exposed form (s_s = s_t = 1), and is refused when the correlation is declared; plan refusals; undeclared or
  contradicted correlations; a constraint counted twice; a duplicated input; rejected inputs (exit 2); an undeclared
  rho incomplete without a scan (exit 3) and calibrated with one; a negative BLUE weight warns (value outside the
  inputs); an interval cut by the range, a table edge and an unconverged fit fail.
- Label and ledger: the ledger reaches `result_artifact.py` and the publication gate summary; the contract equals the
  table and passes `tool_contract.check`; every declared condition is recorded in both operations.
- Metamorphic (P1): a Poisson sample split in halves equals the pooled sample (shared normalization, rho = 1); input
  order invariance (Gaussian and tabulated); rho-scan rows equal separate GLS results.

Coverage study (A9.6 tier 3, login-node micro-benchmark below): `combination_coverage.prereg.json` instantiates §7.1
part 2 with the CMB-2 pattern (an existing rule, no new decision rule): m = 3 tested configurations (G-rho1:
Gaussian inputs with a fully shared systematic; P-rho1 and P-rho05: tabulated Poisson inputs with a shared
normalization), C = 0.6827, delta = 0.03, alpha = 0.05: N >= 1090 and N >= 2167 (binomial error 0.01), so 2400 per
configuration; recorded negative control G-curve-sum (curve sum with the sharing hidden, expected 0.586);
unconditional-prior ensemble; failed toys count as not covering, more than 1% failed in a tested configuration makes
the verdict inconclusive; seed 202631000 (bases 202631000-202631003 inside the reserved 202631000-202631999; checked
2026-12-10 against the `"seed"` of every `studies/*prereg.json` on all 41 `hepstats/*` branches, largest 202617201;
`toy_seed` hashes (seed, index), so distinct bases give distinct streams); 9600 items, chunks of 300; bias and pull
moments recorded.

Registrations (A3.1): capability-matrix Capabilities row (names `combine_likelihoods.json`; grade
demonstrated-on-synthetic-data until the study passes) and two Applicability-declarations rows; capability map item
CMB-1 on `covariance-and-combinations` (md regenerated); `skill-scripts.md` line (NumPy and SciPy imported when used, so no `(needs ...)` marker, as `model_comparison.py`;
`test_markers_match_imports`) (before the `- Inference scripts elsewhere` append point); `core-stats-commands.md` section 24; `combinations.md`
(likelihood-level combination, the two rules); `applicability.md`; README count fifty-one -> fifty-two and a list
line; `MISSING_FILE_ARGS` (`test_cli_robustness.py`); `LATER_CONTRACTS` (own line); CHANGELOG; VALIDATION
(HEPSTATS-CMB-1-COMBINATION); `tools/skill_scripts.json`, `docs/reference-inventory.*` regenerated; interpreter guard
inserted. SKILL.md and `core-stats-guide.md` untouched (no Step 0 row; quick-load budget), so no ROUTES entry.

## Verification
- Baseline: not run on the login node (brief-common "Parallelism"): FORK-side static and targeted-modules campaigns
  are prepared together with the HEAD-side ones (Batch runs).
- Tests: `tests.skills.hep_statistics.test_combine_likelihoods` 27 tests OK (46 s, login node, lrun).
- Step 6 tool checks (login node, 2026-12-10): `check_routing_static`, `reference_inventory --check`, `capability_map
  --check`, `skill_scripts --check`, `check_wiring --since FORK`, `measure_entrypoints --no-cli`, `check_layering`,
  `check_instruction_text`, `build_applicability_table --check`, `insert_interpreter_guard --check`,
  `contracts/tool_contract.py combine_likelihoods.json` (with the help check): exit 0. `check_naming --base
  BASE_COMMIT`: two new findings in the test module (`ds`, `tmp`), renamed; rerun: no new findings.
- Login-node targeted run (lrun, 19 modules, 190 tests, 566 s): test_core_stats_guide, test_cli_robustness,
  test_applicability_contracts, test_reconstruction_old_recipes, test_capability_map, test_skill_scripts,
  test_python_compat, test_reference_links, test_doc_consistency, test_shipped_links, test_check_wiring,
  test_routing_tables, test_reference_inventory, test_documented_output_claims, test_reference_soft_budget,
  tests.core.test_applicability_tools, test_cli_input_fuzz, test_combine_measurements, test_combine_asymmetric: one
  failure, `DependencyMarkers.test_markers_match_imports [combine_likelihoods.py]` (the line claimed `(needs NumPy and
  SciPy)` but the imports are lazy); fixed (line in the `model_comparison.py` form); rerun of test_core_stats_guide,
  test_combine_likelihoods and test_reference_inventory: OK.
- Development exploration (A9.3, under 2 CPU-minutes, seeds 202631900+, not the study's): 150 toys each of P-rho1
  and P-rho05 covered 0.72 and 0.70 (no failed toy); the study's own toys were not looked at beyond the 20 per
  configuration of the micro-benchmark (0.089, 0.21, 0.36, 0.002 s per toy for G-rho1, P-rho1, P-rho05, G-curve-sum;
  about 27 CPU-minutes for 9600 items, about 110 s for the slowest chunk of 300).
- Step-7 path-join check (shipped Python): no offending line.
- Full checks: pending (campaigns).

## Independent review

## Test timings and optional modules
- `tests.skills.hep_statistics.test_combine_likelihoods`: 27 tests, 46 s (login node, lrun, OMP threads 1, load
  about 10). No pyhf or ROOT.

## Deferred metamorphic tests
None: the module has its own metamorphic tests (split sample, input order, scan rows).

## Batch runs
none yet

## Open issues
none

## Resume
- See Verification and Batch runs.
