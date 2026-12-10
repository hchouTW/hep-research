# CMB-1 Non-Gaussian combination and correlation scans

- Spec: Part B §6.7 CMB-1 (phase 3, order 3.1, P1; depends on R1b, R6b)
- Branch / FORK: hepstats/cmb-1 / 42a3692ecc66ccc7d3f9e91ea601720642e0fd52
- Status: in progress (stopped at a safe point on the coordinator's request, 2026-12-10)

## Current state check
- Read so far (no search commands run yet beyond file reads): `skills/hep-statistics/scripts/combine_asymmetric.py`
  (Barlow linear_variance / linear_sigma likelihoods, independent inputs only), `combine_measurements.py` (GLS after
  `plan_combination`, tool contract `combine_measurements.json` with applicability), `contracts/comparison/combination.py`
  (`plan_combination`, AC15), `contracts/validate.py:2742` `check_model_card` (`stats.duplicate_auxiliary`),
  `references/combinations.md` (describes the rho scan and likelihood-level combination, no tool),
  `core/stats/applicability.py` (Context API), `tests/contracts/test_applicability_contracts.py` (R6a §7 row test).
- Matches the spec's "Current state" so far; the A2 point-2 search over the whole plugin is still to do.

## Scope
Planned: as specified (new tool; no contract schema, vocabulary or version change, a new tool-contract instance only).

## Design (draft, not implemented)
- New `skills/hep-statistics/scripts/combine_likelihoods.py` (NumPy + SciPy), operations `combine` and `rho-scan`,
  contract `contracts/tool_contracts/combine_likelihoods.json` (1.2.0, applicability block on every operation),
  regenerated `core/stats/applicability_table.json`.
- Input: `datasets` + `correlations` (passed to `plan_combination`; a dataset with a likelihood counts as covariance
  present), `likelihoods` per dataset: `table` (nll grid in the POI and the exposed nuisances, constraint terms removed,
  cubic interpolation; no nuisances = 1-D profile curve) or parametric `gaussian` / `asymmetric` (Barlow forms reused
  from combine_asymmetric.py) with signed systematic shifts; `correlation_model` per nuisance:
  nu_ik = sqrt(rho_k) theta_k + sqrt(1 - rho_k) eta_ik, unit-Gaussian constraints added once; profile over
  (theta, eta) per POI value; interval at Delta NLL = 0.5.
- Conditions: `combination-plan` (refuse), `curve-sum-independent` (refuse: 1-D curves with a declared shared source;
  message names the joint likelihood / (POI, theta) curves), `constraint-counted-once` (refuse),
  `duplicate-input` (refuse: identical likelihood under two ids, the rho = 1 copy), `rho-declared` (calibrate,
  calibration input `rho_scan`), `blue-weights-positive` (warn, Gaussian approximation, not-checked for tables),
  `fit-converged` (fail), `interval-inside-range` (fail); shared davies / ensemble / flip-flopping not applying.
- Tests (four-part): oracle = GLS (`combine_measurements.gls`) for Gaussian inputs at several rho; exact pooled Poisson
  likelihood with a shared normalization nuisance (rho = 1 and 0.5) for tabulated inputs (tolerance 0.01 sigma_comb,
  to be fixed in the test docstring before the first run); negative = curve sum with a shared systematic gives
  (s_s^2 + s_t^2)/2 instead of s_s^2/2 + s_t^2 and is refused; ledger to result_artifact and publication gate;
  metamorphic: split Poisson sample combined = pooled, input-order invariance.
- Coverage study (prereg needed before any request): `studies/CMB-1/combination_coverage.{py,prereg.json}`,
  m = 3 configurations, C = 0.6827, delta = 0.03, N = 2400 per configuration (>= 1090 by §7.1 and >= 2167 for
  binomial error <= 0.01), ensemble unconditional-prior. Seed range reserved: 202631000-202631999 (scan 2026-12-10 of
  all 41 hepstats/* branches: largest existing base 202617301, claimed ranges up to 202617999).
- Registrations per A3.1 (capability-matrix row naming `combine_likelihoods.json`, Applicability declarations rows,
  capability-map items +CMB-1, skill-scripts.md line, core-stats-commands.md, combinations.md, MISSING_FILE_ARGS,
  LATER_CONTRACTS, CHANGELOG, VALIDATION, README counts, skill_scripts.json, reference inventory).

## Verification
- Baseline: not run (no campaign prepared; nothing frozen, no request ids).

## Independent review

## Batch runs
none

## Open issues
none

## Resume
- Done: read the brief, spec sections (A2-A4, A5, A6.1, A7.2, A9.3-A9.6, §3.5-3.6, §6.1, §6.7, §7, §8) and the
  existing combination code; drafted the design above; seed scan.
- Uncommitted / untested: nothing besides this record; no code written.
- Next: (1) A2 point-2 search, fill Current state check; (2) write the tests, then combine_likelihoods.py, contract,
  table; (3) prereg + study script, micro-benchmark; (4) registrations; (5) block 5 campaigns (static-fork/head,
  whole-tests-tree units-fork/head pilots, study pilot) with add_exclude_wn10.sh; resume.json; return WAITING_JOBS.
