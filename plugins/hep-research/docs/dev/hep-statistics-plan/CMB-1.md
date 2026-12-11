# CMB-1 Non-Gaussian combination and correlation scans

- Spec: Part B §6.7 CMB-1 (phase 3, order 3.1, P1; depends on R1b, R6b)
- Branch / FORK: hepstats/cmb-1 / 42a3692ecc66ccc7d3f9e91ea601720642e0fd52
- Status: done-ready-for-integration (code commit da4c63f3a; review r2 ACCEPT-CONDITIONAL, conditions met; coverage study passed; readers run at c8f235b08 149/149 OK; last 2-h window 2026-12-11T01:42:52Z)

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
How the negative control is read (stated here after review r1 N8, the prereg is not edited): G-curve-sum is
recorded, with no pass or fail of its own; its expected coverage 2 Phi(sqrt(2/3)) - 1 = 0.586 lies about 7 binomial
errors below the threshold C - delta = 0.6527 at N = 2400. A G-curve-sum point estimate at or above 0.6527 means the
study cannot tell the hidden-sharing curve sum from a correct combination, so the study is suspect: the verdict of the
tested configurations is then reported as inconclusive, not as a pass, and the cause is investigated before any
capability-matrix grade change.

Registrations (A3.1): capability-matrix Capabilities row (names `combine_likelihoods.json`; grade
demonstrated-on-synthetic-data until the study passes) and two Applicability-declarations rows; capability map item
CMB-1 on `covariance-and-combinations` (md regenerated); `skill-scripts.md` line (NumPy and SciPy imported when used, so no `(needs ...)` marker, as `model_comparison.py`;
`test_markers_match_imports`) (before the `- Inference scripts elsewhere` append point); `core-stats-commands.md` section 24; `combinations.md`
(likelihood-level combination, the two rules); `applicability.md`; README count fifty-one -> fifty-two and a list
line; `MISSING_FILE_ARGS` (`test_cli_robustness.py`); `LATER_CONTRACTS` (own line); CHANGELOG; VALIDATION
(HEPSTATS-CMB-1-COMBINATION); `tools/skill_scripts.json`, `docs/reference-inventory.*` regenerated; interpreter guard
inserted. SKILL.md and `core-stats-guide.md` untouched (no Step 0 row; quick-load budget), so no ROUTES entry.

## Step 0 default tools
n/a (no SKILL.md Step 0 row; not an R4 item).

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
- `tests.core.test_intervals_studies` (orchestrator rule 2026-12-10 and review r2 condition: the frozen units list
  lacks it although the diff regenerates `applicability_table.json`), lrun on the login node in the clean run
  worktrees: FORK 42a3692ec (`run-CMB-1-static-fork2`) 11 tests OK (skipped 1: `test_run_needs_pyhf`, pyhf not
  installed), 8.3 s; HEAD da4c63f3a (`run-CMB-1-static-head2`) 11 tests OK (the same skip), 3.9 s. Logs
  `$HUB/.hepstats/CMB-1/intervals_studies_static-fork2.txt`, `intervals_studies_static-head2.txt`.
- Full checks: static, units (692 modules) and batch-privacy at FORK and HEAD agree (Batch runs, collection 2).
- Coverage study `combination_coverage` (A9.6 evidence): preregistration
  `docs/dev/hep-statistics-plan/studies/CMB-1/combination_coverage.prereg.json`, commit b63e5dcbd, unchanged since;
  run commit da4c63f3a, campaign `coverage2`, configuration hash 0bed73bdad07 (full requests; 3b8b9c225ee0 for the
  pilot request -22), bundle d27bd3fdd609; partition edr1-al9_short_serial; jobs 8337579 (c0000, hpa-wn11), 8342376
  (c0016, hpa-wn13), 8342493 (c0001-c0015, c0017-c0031, hpa-wn11). Collection 3 (17:01Z): `batch_campaign.py status`
  complete, 32 of 32 chunks done, no duplicate or quarantined chunk, longest 68 s, peak 76 MB; merged file
  `$HUB/.hepstats/jobs/CMB-1/coverage2.merged.json` (status complete, 32 of 32 chunks, no problem or provenance
  warning), 2400 toys per configuration, 0 failed. Record scan (`scan_cov2_full.txt`): no NUL byte, no truncated
  record, no drained node. 2-h rule (`rule2h_4.txt`; drained now only hpa-wn12, hpa-wn22): no suspect chunk; windows
  open until 18:05:08Z (c0016, hpa-wn13) and 18:34:04Z to 18:36:19Z (c0001-c0031, hpa-wn11); c0000's closed at 12:28Z.
- Verdict (`combination_coverage.py verdict` in `run-CMB-1-coverage2`, output
  `$HUB/.hepstats/jobs/CMB-1/coverage2.verdict.json`): pass. Coverage +- binomial error against C - delta = 0.6527:
  G-rho1 0.6796 +- 0.0095, P-rho1 0.6746 +- 0.0096, P-rho05 0.6929 +- 0.0094 (all pass; mean pulls 0.011, -0.020,
  0.037, widths 0.994, 1.019, 0.981). Negative control G-curve-sum (recorded): 0.5800 +- 0.0101, against the expected
  0.586; it is below 0.6527, so by the N8 reading (Design) the study tells the hidden-sharing curve sum from a correct
  combination and the pass stands. Grade raised to tested in `docs/capability-matrix.md`; numbers appended to
  VALIDATION (HEPSTATS-CMB-1-COMBINATION).

## Review r1 response (2026-12-10; review by the orchestrator's step 8, REJECT with B1, B2)
- B1: `rho_values(..., unit=True)` for the `rho_scan` key of the input rejects values outside [0, 1] (exit 2);
  `--rho` of `rho-scan` stays with the static condition `rho-in-unit-interval`. Test: `test_rejected_inputs` (rho_scan
  [0, 1.5] and [-0.5, 0.5]).
- B2: `op_combine` runs `numeric_checks` on the nominal fit merged with every scan row and `_blue_check` on the
  nominal and every row (as `op_rho_scan`); the `rho-declared` calibration outcome is `fails` when a row used for it
  failed (else `holds`); the spread has `open_interval_rows` and `open_interval_rho`, and the verdict text names the
  open rows. Test: `test_every_row_of_an_attached_scan_is_checked` (probe3 inputs: failed, one open row at rho = 1;
  the scan-only negative BLUE weight warns).
- N4: a bracket without a sign change in `crossing` sets the fit not converged (`fit-converged` fails). Test:
  `test_crossing_without_a_sign_change_is_not_converged`.
- N5: Poisson tolerance tightened from 0.01 to 1e-4 sigma_comb (`POISSON_TOL`; also the independent-curve product and
  the split-sample test); measured 7e-9 to 6.2e-6 sigma_comb over the four comparisons; reason in the module docstring.
- N8: reading of G-curve-sum stated under Design (Coverage study); prereg unchanged.
- N14: "## Step 0 default tools: n/a" added.
- N2 (optional, done): `test_correlated_asymmetric_inputs_equal_a_direct_profile` (rho 0.6, 1e-6 sigma_comb).
- N6 (optional, not done): a warning for a sourced declaration with rho = 0, or for a pair with both an independence
  and a sourced declaration, would be a new warn condition in the contract; left for a later change and noted under
  Open issues.
- Prereg question: the code change comes before the study ran, and the prereg file is unchanged since its commit
  b63e5dcbd. The brief requires the prereg to be committed before the campaign's first request and unchanged since
  (A9.6 evidence 1); a new campaign name at the fix commit (`coverage2`) keeps that true, so no new prereg is needed.
  The study reaches only the crossing change (N4): every toy runs `fit()` and its `crossing` bracket, so the change
  can only turn a silently wrong interval into a failed toy; it calls `combine` without a rho scan, so B1 and B2 do
  not touch it. 0 of 80 toys differ (20 per configuration, identical counts at b63e5dcbd and at the fix commit, the
  micro-benchmark toys already disclosed); the r2 reviewer found 0 of 160 differ (40 per configuration). Wording
  corrected after review r2 N7.
- Code, docs (core-stats-commands section 24, script docstring, contract reason of `rho-declared`, regenerated
  applicability table), CHANGELOG entry (own, not yet integrated) and VALIDATION (appended lines) updated.

Post-verdict readers run at the final HEAD c8f235b08 (R3a rule: the docs commits after the campaign commit da4c63f3a
touch VALIDATION, CHANGELOG, `docs/capability-matrix.md` and this record):
- List (`$HUB/.hepstats/CMB-1/readers_final.tsv`, each module with its reason): 149 modules = modlist2 class 1 (28,
  names a changed file) and class 3 (45 glob scanners, 9 `--help` runners) of `git diff da4c63f3a..c8f235b08`, R3a's
  readers-final2 list (59 more; test_simcal_engine absent at HEAD), the whole-tree .md scanners, test_skill_scripts,
  test_batch_privacy, test_cosmic_ray_flux, test_reference_inventory, test_doc_consistency, test_intervals_studies.
  Class 2 (import closure only) left out, as for R3a (orchestrator, 2026-12-10). `--list` is one `+`-joined token
  (6076 bytes, no whitespace); dry run: shlex gives 11 tokens and the job entry's argparse parses mode modules, 149
  modules, ranges 0-50, 50-100, 100-149, module timeout 1800 s. 3 chunks of 50, S6 resources, throttle 3, 8-node
  exclusion.

| Request | Kind | Campaign (mode) | Commit | Resources | Max core-h | Config hash | Bundle | State |
|---|---|---|---|---|---|---|---|---|
| CMB-1-readers-final-37 | pilot | readers-final (modules) | c8f235b08 | 1 CPU, 2000 MB, 01:00:00 | 7 | 0a9db9c130ce | 279eb70ff00e | superseded |
| CMB-1-readers-final-38 | pilot | readers-final (modules) | c8f235b08 | 1 CPU, 2000 MB, 01:00:00 | 7 | c0d6829eefc9 | 279eb70ff00e | collected: c0000 hpa-wn13, 17:58:18Z to 18:10:18Z, 727 s, 422 MB, 50/50 OK |
| CMB-1-readers-final-39 | full, c0001-c0002 | readers-final (modules) | c8f235b08 | 1 CPU, 2000 MB, 01:00:00 | 7 | 0a9db9c130ce | 279eb70ff00e | superseded |
| CMB-1-readers-final-40 | full, c0001-c0002 | readers-final (modules) | c8f235b08 | 1 CPU, 2000 MB, 01:00:00 | 7 | c0d6829eefc9 | 279eb70ff00e | failed: job 8346360, exit 120 on hpa-wn13 at 22:34:20Z (wn13 drained ceph_write_problem 22:37:33Z, site cause); campaign closed |
| CMB-1-readers-final2-41 | full, c0001-c0002 | readers-final2 (modules) | c8f235b08 | 1 CPU, 2000 MB, 01:00:00 | 7 | ad4112b11c45 | cf2375aa8e37 | superseded |
| CMB-1-readers-final2-42 | full, c0001-c0002 | readers-final2 (modules) | c8f235b08 | 1 CPU, 2000 MB, 01:00:00 | 7 | 301c7b5fae60 | cf2375aa8e37 | collected: c0001 hpa-wn14 675 s 427 MB 50/50 OK, c0002 hpa-wn14 435 s 151 MB 49/49 OK; campaign closed |

- readers-final2 is the redo campaign (2026-12-09 ruling) for c0001-c0002 with the same list and chunk layout; it was
  requested as `full` with CHUNKS c0001 c0002 because `--pilot` in a fresh campaign takes c0000; its c0000 was never
  submitted. Evidence: readers-final c0000 plus readers-final2 c0001-c0002 = 149 of 149 modules OK, none failed, empty
  or timed out.
- Record scan (`scan_rf.txt`, `scan_rf2.txt`): no NUL byte, no truncated log in the evidence chunks (the only truncated
  log is in readers-final's failed c0001). 2-h rule (`rule2h_rf.txt`, `rule2h_rf2.txt`, 23:55Z): readers-final c0000
  ended 18:10:18Z on wn13, more than 2 h before its drain at 22:37:33Z (window closed 20:10:18Z): valid;
  readers-final2 c0001 and c0002 on hpa-wn14, no drain, windows open until 01:42:52Z and 01:38:53Z (2026-12-11).
- Against the campaigns at da4c63f3a: 146 of the 149 modules ran in units-fork and units-head2, all OK there; the
  modules that failed in those campaigns (event-display test_page, test_multiple_testing, test_combine_likelihoods at
  FORK) are not in the readers list. The 3 readers-only modules: test_intervals_studies (OK at FORK and HEAD locally,
  Verification) and two ams-02 profile tests (covered by the static profile-tests checks at FORK and HEAD). No
  regression from the post-verdict docs commits.

## Independent review
Step 8 (A3, A6.1 #4) by fresh-context reviewer subagents started by the orchestrator, read-only. Full reviews:
`$HUB/.hepstats/tmp/review-CMB-1/review-r1.md` (probes probe1-4.py) and `$HUB/.hepstats/tmp/review-CMB-1-r2/review-r2.md`
(probe5.py, toys.py).

Round 1 (2026-12-10, diff 42a3692ec..c2c8d13ec, code b63e5dcbd): REJECT, two blocking findings.
| Finding | Handling |
|---|---|
| B1: `combine` did not range-check `rho_scan` values; rho 1.5 or -0.5 gave ok and calibrated | Fixed in da4c63f3a: `rho_values(..., unit=True)` rejects values outside [0, 1] (exit 2); negative cases in `test_rejected_inputs` |
| B2: the attached scan that calibrates `rho-declared` was not checked row by row (outcome hard-coded "holds"; numeric and BLUE checks on the nominal fit only; open rows dropped from the spread) | Fixed in da4c63f3a: numeric checks over the nominal fit and every row, BLUE warning over all rows, outcome `fails` when a row fails, `open_interval_rows` and `open_interval_rho` in the spread; `test_every_row_of_an_attached_scan_is_checked` |
| N1, N3, N7, N9-N13 (construction, tables, BLUE, prereg arithmetic and seeds, applicability blocks, registrations, matrix row, append-only) | Agreements; no action |
| N2: no oracle for correlated asymmetric inputs | Added `test_correlated_asymmetric_inputs_equal_a_direct_profile` (rho 0.6, 1e-6 sigma) |
| N4: `crossing` could return a non-root silently | A bracket without a sign change makes the fit not converged; `test_crossing_without_a_sign_change_is_not_converged` |
| N5: Poisson tolerance 0.01 sigma unjustified (measured 1e-6 to 6e-6) | Tightened to `POISSON_TOL` = 1e-4 sigma for all four comparisons, reason in the docstring |
| N6: declared-correlation consistency checked one way only | Left open (would be a new contract condition); Open issues |
| N8: reading of a G-curve-sum result above 0.6527 | Stated under Design (Coverage study); prereg not edited; applied at the verdict (control 0.580, pass stands) |
| N14: "## Step 0 default tools" missing | Added (n/a) |

Round 2 (2026-12-10, diff 42a3692ec..a0c2f583c, fix da4c63f3a): ACCEPT-CONDITIONAL, no blocking finding.
| Finding or condition | Handling |
|---|---|
| Condition 1: HEAD campaigns at da4c63f3a show no new failure against FORK | Met: static, units (692 modules) and batch-privacy agree (Batch runs, collection 2) |
| Condition 2: coverage2 merged, scanned, verdict pass, grade raised only then with the N8 reading | Met: 32/32 merged, scan and 2-h rule clean, verdict pass, control 0.580 below 0.6527; grade tested (Verification) |
| Condition 3: stale b63e5dcbd requests withdrawn or closed | Never submitted (empty submissions); listed as stale in Batch runs and resume.json; closing is the orchestrator's (A6.1 #7) |
| Orchestrator condition: `test_intervals_studies` at FORK and HEAD | Met: 11 OK (1 skip) on both (Verification) |
| N1-N6, N8, N10, N11 (fixes verified, tolerances, N8 reading, Step 0, new oracle, N6 open acceptable, CHANGELOG, full-diff recheck, unit rerun) | Agreements; no action (N1's note on the call-count test and the unchanged brentq path recorded here) |
| N7: record wording "the fix does not change the study's toys" not strictly true | Reworded (Review r1 response, Prereg question): the study reaches only the crossing change; 0 of 160 toys differ |
| N9: new behaviour (an informative scan can fail `combine`; `fails` vs `undecided` wording; `_merged` collapses which side was open) | Noted; documented behaviour, safe direction; no code change after the verdict |

## Test timings and optional modules
- `tests.skills.hep_statistics.test_combine_likelihoods`: 27 tests, 46 s (login node, lrun, OMP threads 1, load
  about 10); after review r1, 30 tests, 44 s. No pyhf or ROOT.

## Deferred metamorphic tests
None: the module has its own metamorphic tests (split sample, input order, scan rows).

## Batch runs
Module-list rule (A3.1 / brief-common, the INF-3/INF-4 `modlist2.py` rule unchanged): `$HUB/.hepstats/CMB-1/modlist2.py
PLUGIN FORK HEAD extra(empty) old(empty) fixed.list` (fixed list = INF-4's `fixed.list`: brief-common class 3,
step-10 readers, UNC-4 `valreaders.list`). Result `$HUB/.hepstats/CMB-1/modlist.tsv`: 693 modules (class 1: names a
changed file; class 2: closure reaches a changed .py or a reader, which with the regenerated
`applicability_table.json` includes every module reaching `core/stats/applicability.py`; class 3: scanners, globs,
skill-folder iteration, `--help` runners, fixed list); exclusions with reasons in `modlist2.excluded.tsv`.
`tests.adapters.test_batch_privacy` runs alone in single-chunk campaigns on both sides; the other 692 modules run in
`units-fork`/`units-head`, 25 chunks of 28, throttle 25, ordered with `order.py` (slowest first to the lightest chunk;
INF-4 `timing.summ` plus 90 s for `test_combine_likelihoods`): estimated largest chunk 1224 s, total 30,096 s. Same
list (`$HUB/.hepstats/CMB-1/units.list`), layout, starts, stops and seeds at FORK and HEAD. Only
`test_combine_likelihoods` is absent at FORK (expected failure there).

Every config was frozen with block 5, then `add_exclude_wn10.sh` (8-node exclusion, check-config, refreeze, request);
each plain block-5 request is superseded by the next one.

| Request | Kind | Campaign (mode) | Commit | Resources | Max core-h | Config hash | Bundle | State |
|---|---|---|---|---|---|---|---|---|
| CMB-1-static-fork-1 | full | static-fork (check) | 42a3692ec | 8 CPU, 16000 MB, 02:00:00 | 48 | 1ce67ed61cea | 11283c4d3e2c | superseded |
| CMB-1-static-fork-2 | full | static-fork (check) | 42a3692ec | 8 CPU, 16000 MB, 02:00:00 | 48 | cce849fcad50 | 11283c4d3e2c | collected (8334321, hpa-wn12): suspect under the 2-h rule, redone as static-fork2 |
| CMB-1-static-head-3 | full | static-head (check) | b63e5dcbd | 8 CPU, 16000 MB, 02:00:00 | 48 | e59964e1bb46 | 68c275894124 | superseded |
| CMB-1-static-head-4 | full | static-head (check) | b63e5dcbd | 8 CPU, 16000 MB, 02:00:00 | 48 | 2d01268f8932 | 68c275894124 | stale (code before the review r1 fixes; replaced at da4c63f3a) |
| CMB-1-units-fork-5 | pilot | units-fork (modules) | 42a3692ec | 1 CPU, 2000 MB, 01:00:00 | 51 | b67f9bbc0bb7 | e888c722c56f | superseded |
| CMB-1-units-fork-6 | pilot | units-fork (modules) | 42a3692ec | 1 CPU, 2000 MB, 01:00:00 | 51 | 0412abf07132 | e888c722c56f | pilot c0000 collected (8335945) |
| CMB-1-batch-privacy-fork-7 | pilot | batch-privacy-fork (modules) | 42a3692ec | 1 CPU, 2000 MB, 01:00:00 | 3 | f7d920f8d923 | 9f2030f91554 | superseded |
| CMB-1-batch-privacy-fork-8 | pilot | batch-privacy-fork (modules) | 42a3692ec | 1 CPU, 2000 MB, 01:00:00 | 3 | af5d9cc016f4 | 9f2030f91554 | collected (8334454, hpa-wn12): suspect under the 2-h rule, redone as batch-privacy-fork2 |
| CMB-1-units-head-9 | pilot | units-head (modules) | b63e5dcbd | 1 CPU, 2000 MB, 01:00:00 | 51 | d2caec98e389 | e2543d4a62e5 | superseded |
| CMB-1-units-head-10 | pilot | units-head (modules) | b63e5dcbd | 1 CPU, 2000 MB, 01:00:00 | 51 | 4fab98b9284a | e2543d4a62e5 | stale (code before the review r1 fixes; replaced at da4c63f3a) |
| CMB-1-batch-privacy-head-11 | pilot | batch-privacy-head (modules) | b63e5dcbd | 1 CPU, 2000 MB, 01:00:00 | 3 | 403c18da0529 | 1e1cbcdea644 | superseded |
| CMB-1-batch-privacy-head-12 | pilot | batch-privacy-head (modules) | b63e5dcbd | 1 CPU, 2000 MB, 01:00:00 | 3 | 521da2316ab0 | 1e1cbcdea644 | stale (code before the review r1 fixes; replaced at da4c63f3a) |
| CMB-1-coverage-13 | pilot | coverage (study) | b63e5dcbd | 1 CPU, 2000 MB, 01:00:00 | 65 | 85f2393b5edd | 164cdf059e4a | superseded |
| CMB-1-coverage-14 | pilot | coverage (study) | b63e5dcbd | 1 CPU, 2000 MB, 01:00:00 | 65 | 574cbb1d3e4f | 164cdf059e4a | stale (code before the review r1 fixes; replaced at da4c63f3a) |
| CMB-1-static-head2-15 | full | static-head2 (check) | da4c63f3a | 8 CPU, 16000 MB, 02:00:00 | 48 | 4664889cf993 | 5c93efba5116 | superseded |
| CMB-1-static-head2-16 | full | static-head2 (check) | da4c63f3a | 8 CPU, 16000 MB, 02:00:00 | 48 | afb8b298f469 | 5c93efba5116 | collected (8336029) |
| CMB-1-units-head2-17 | pilot | units-head2 (modules) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 51 | d19a1f3a9584 | 12e97994ecf3 | superseded |
| CMB-1-units-head2-18 | pilot | units-head2 (modules) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 51 | eee53a2bfacf | 12e97994ecf3 | pilot c0000 collected (8336039) |
| CMB-1-batch-privacy-head2-19 | pilot | batch-privacy-head2 (modules) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 3 | 4d36d5ef525a | a59eeee24e3a | superseded |
| CMB-1-batch-privacy-head2-20 | pilot | batch-privacy-head2 (modules) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 3 | 66c1f8b99240 | a59eeee24e3a | collected (8336044) |
| CMB-1-coverage2-21 | pilot | coverage2 (study) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 65 | 4c4d7e2918f2 | d27bd3fdd609 | superseded |
| CMB-1-coverage2-22 | pilot | coverage2 (study) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 65 | 3b8b9c225ee0 | d27bd3fdd609 | pilot c0000 collected (8337579, hpa-wn11, 11 s) |
| CMB-1-units-fork-23 | full, c0001-c0024 | units-fork (modules) | 42a3692ec | 1 CPU, 2000 MB, 01:00:00 | 51 | b67f9bbc0bb7 | e888c722c56f | superseded (throttle 12, 8 excluded) |
| CMB-1-units-fork-24 | full, c0001-c0024 | units-fork (modules) | 42a3692ec | 1 CPU, 2000 MB, 01:00:00 | 51 | e6efc8bc7ca7 | e888c722c56f | collected (8341358), compared, closed |
| CMB-1-units-head2-25 | full, c0001-c0024 | units-head2 (modules) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 51 | d19a1f3a9584 | 12e97994ecf3 | superseded (throttle 12, 8 excluded) |
| CMB-1-units-head2-26 | full, c0001-c0024 | units-head2 (modules) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 51 | a0e2e3cdfa63 | 12e97994ecf3 | collected (8342096), compared, closed |
| CMB-1-static-fork2-27 | full | static-fork2 (check) | 42a3692ec | 8 CPU, 16000 MB, 02:00:00 | 48 | 0cc332d23052 | 82c5e781d29b | superseded (throttle 1, 8 excluded) |
| CMB-1-static-fork2-28 | full | static-fork2 (check) | 42a3692ec | 8 CPU, 16000 MB, 02:00:00 | 48 | 13c910a6e6cd | 82c5e781d29b | collected (8340460), compared, closed |
| CMB-1-batch-privacy-fork2-29 | pilot | batch-privacy-fork2 (modules) | 42a3692ec | 1 CPU, 2000 MB, 01:00:00 | 3 | ac315582dfbf | 9fd467aa92f3 | superseded (throttle 1, 8 excluded) |
| CMB-1-batch-privacy-fork2-30 | pilot | batch-privacy-fork2 (modules) | 42a3692ec | 1 CPU, 2000 MB, 01:00:00 | 3 | 6a82fcddbfcc | 9fd467aa92f3 | collected (8340844), compared, closed |
| CMB-1-coverage2-31 | full, c0001-c0031 | coverage2 (study) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 65 | 4c4d7e2918f2 | d27bd3fdd609 | superseded |
| CMB-1-coverage2-32 | full, c0001-c0031 | coverage2 (study) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 65 | 0bed73bdad07 | d27bd3fdd609 | rejected by the approver (item 5: the 11 s pilot had no memory sample, the study does not measure its memory, and c0000 is the lightest configuration) |
| CMB-1-coverage2-33 | full, c0016 | coverage2 (study) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 65 | 4c4d7e2918f2 | d27bd3fdd609 | superseded |
| CMB-1-coverage2-34 | full, c0016 | coverage2 (study) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 65 | 0bed73bdad07 | d27bd3fdd609 | collected (8342376, hpa-wn13): sizing chunk of the heaviest configuration |
| CMB-1-coverage2-35 | full, c0001-c0015 c0017-c0031 | coverage2 (study) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 65 | 4c4d7e2918f2 | d27bd3fdd609 | superseded |
| CMB-1-coverage2-36 | full, c0001-c0015 c0017-c0031 | coverage2 (study) | da4c63f3a | 1 CPU, 2000 MB, 01:00:00 | 65 | 0bed73bdad07 | d27bd3fdd609 | collected (8342493, 30 tasks, hpa-wn11), merged, closed |

Sizing chunk c0016 (coverage2-34, job 8342376, hpa-wn13, 16:04:00Z to 16:05:08Z), checked 16:13Z, counts only:
- `batch_campaign.py status`: done, COMPLETED, exit 0, elapsed_s 68, max_rss_mb 72.5 (sampled; the c0000 pilot's 0.87
  MB at 14 s was not a real sample). sacct: Elapsed 00:01:08, TotalCPU 00:55.3 (below elapsed, single-threaded),
  MaxRSS 74196K on the batch step, ReqMem 2000M.
- Output: P-rho05 300 toys, 0 failed; no other configuration touched (items 4800-5100).
- Scan (`scan_cov2.txt`): no NUL byte, no truncated record, node not drained. 2-h rule (`rule2h_3.txt`): no drain on
  hpa-wn13; window open until 18:05:08Z. The units-fork and units-head2 windows have closed with no suspect chunk.
- Sizing of the full request: the heaviest configuration takes 68 s and 72.5 MB per chunk of 300 toys, so every chunk
  is expected under about 1.5 min and under 100 MB; the request keeps the S6 resources (1 CPU, 2000 MB, 01:00:00:
  27-fold memory and about 50-fold time headroom), chunks c0001-c0015 and c0017-c0031 (30 chunks), the same
  configuration hash and bundle, throttle 10, the 8-node exclusion.

coverage2-32 was rejected (first rejection of this campaign; a second goes to the user, A4 #14). Remedy as the
approver set it: one extra sizing chunk of the heaviest configuration at the S6 pilot resources, c0016 = items
4800-5100 = P-rho05 toys 0-299 (`run_items`: configuration index divmod(item, 2400), order G-rho1, P-rho1, P-rho05,
G-curve-sum), requested as `full` with CHUNKS c0016 (not `--pilot`, which would take the next unsubmitted chunk),
the same configuration hash and bundle as -32, throttle 10. After collection: elapsed well over 15 s, MaxRSS
sampled, peak well under 2000 MB, CPU time not far above elapsed, scan and 2-h rule clean; then the full request for
c0001-c0015 and c0017-c0031 citing c0016's elapsed_s and max_rss_mb.

Collection 2 (block 7 by the orchestrator; checked 15:11Z):
- coverage2 pilot c0000 (8337579, hpa-wn11, 10:28:20Z to 10:28:31Z, 11 s): counts only, no outcome read. 300 G-rho1
  toys (items 0-300, the first 300 of the 2400 G-rho1 toys of the prereg: 4 configurations x 2400 = 9600 items,
  chunks of 300), 0 failed, all other configurations 0 toys; every prereg field present for all four configurations.
  The chunk was reproduced on the login node from `run-CMB-1-coverage2` (`combination_coverage.py run --start 0 --stop
  300`): the result is identical (compared by hash, values not displayed), so the job ran the intended preregistered
  toys (seeds from the prereg, `toy_seed(202631000, i)`). 11 s for 300 Gaussian toys is 0.037 s per toy on an idle
  node (0.089 s on the loaded login node). Full request coverage2-32: c0001-c0031 at the S6 resources (1 CPU, 2000 MB,
  01:00:00; the slowest configuration, P-rho05, took 0.36 s per toy on the login node, about 110 s per chunk), throttle
  10.
- 2-h rule (`rule2h_2.txt`; sacct, sacctmgr events and `sinfo -R`: drained now only hpa-wn12 and hpa-wn22): no suspect
  chunk in static-fork2, batch-privacy-fork2, units-fork (c0000-c0024), static-head2, units-head2 (c0000-c0024),
  batch-privacy-head2 or coverage2 c0000; the windows of units-fork c0001-c0024 close by 15:27Z and of units-head2
  c0001-c0024 by 15:58Z (wn11, wn13, wn14): recheck at the next collection.
- Record scan (`scan_full.txt`): no NUL byte; one TRUNC flag on both sides, units-fork and units-head2 c0017
  `skills.hep-computing.assets.event-display.test_page` ("NO TESTS RAN", the same at FORK and HEAD, as recorded by
  INF-4).
- FORK vs HEAD:
  - static-fork2 vs static-head2: 30 pass, 2 skip (claude-plugin-validate, codex-plugin-load), 0 fail on both.
  - batch-privacy-fork2 vs batch-privacy-head2: 1/1 OK on both.
  - units-fork vs units-head2, 692 modules in 25 chunks each: FORK 689 OK, 3 failed or empty; HEAD 691 OK, 1 empty.
    The empty module on both sides is event-display.test_page (NO TESTS RAN). FORK only:
    `test_combine_likelihoods` (absent at FORK, expected) and `test_multiple_testing`
    (`Properties.test_adjusted_bounds_and_nesting`, Hypothesis example p = [0.25], level 0.25: the known Sidak tie at
    p == level, brief-common "Known flakes"; HEAD passed). No module fails at HEAD that passes at FORK; no timeout.
  - Campaigns closed in the ledger after comparison (orchestrator): static-fork, batch-privacy-fork, static-head2,
    batch-privacy-head2, static-fork2, batch-privacy-fork2, units-fork, units-head2. coverage2 stays open for its
    full request.

After review r1 the HEAD side was frozen again at the fix commit da4c63f3a under new campaign names (`*-head2`,
`coverage2`; the earlier run worktrees are at b63e5dcbd), with the same module list and layout as `units-fork`
(checked: identical `--list` and chunk starts, stops and seeds) and the same changed-file set, so the list is
unchanged. The FORK side (static-fork-2, units-fork-6, batch-privacy-fork-8) stays valid. Pilots: every `pilot`
request submits one chunk (block 6 `--pilot`, c0000) at the S6 pilot resources (1 CPU, 2000 MB, 01:00:00); the
32-chunk plan of `coverage2` is the campaign's plan, and its other 31 chunks get a `full` request after the pilot.
The coverage prereg is unchanged since b63e5dcbd (empty diff in `run-CMB-1-coverage2`).

Pilots collected by the orchestrator (2026-12-10): units-fork-6 (8335945, hpa-wn14, 361 s, 132 MB), static-head2-16
(8336029, wn13, 459 s, 2145 MB), units-head2-18 (8336039, wn14, 320 s, 132 MB), batch-privacy-head2-20 (8336044, wn14,
189 s, 362 MB); static-fork-2 (8334321) and batch-privacy-fork-8 (8334454) ran on hpa-wn12 and ended 08:13:12Z.
- 2-h rule (checked 10:17Z with `sacct -X --format NodeList,End`, `sacctmgr show event` and `sinfo -R`; script
  `$HUB/.hepstats/CMB-1/rule2h.py`, output `rule2h_1.txt`): hpa-wn12 was drained for ceph_write_problem at 08:56:33Z,
  within 2 h of the end of static-fork-2 and batch-privacy-fork-8, so both are suspect and redone as new campaigns
  (static-fork2, batch-privacy-fork2; same commit, command and resources, throttle 1). The other four: no drain
  within 2 h so far; their windows close at 11:02Z (units-fork c0000), 11:13Z, 11:17Z and 11:22Z: recheck at the next
  collection.
- Record scan (`scan_campaign.py`, `scan_pilots.txt`): no NUL byte or truncated log in any of the six; only the
  wn12 node flag on the two suspect runs.
- FORK vs HEAD: static 30 pass, 2 skip (claude-plugin-validate, codex-plugin-load), 0 fail on both sides (static-fork-2
  suspect; confirmed by static-fork2); units c0000 28/28 OK on both sides; batch-privacy 1/1 OK on both sides
  (fork suspect; confirmed by batch-privacy-fork2).
- Sizing of the full units requests: c0000 is the heaviest chunk by estimate (1224 s of the INF timing file; the
  chunks are balanced to at most 1224 s) and took 320 to 361 s, ratio 0.26 to 0.29, so every chunk is expected under
  about 6 min and far below the 1 h limit even at ratio 1; the largest single module estimate is 847 s
  (test_propagation_fit_m1), below the default `--module-timeout` 1800 s; peak memory 132 MB of 2000 MB. Full
  requests keep the S6 resources (1 CPU, 2000 MB, 01:00:00), chunks c0001-c0024, the same list and order (frozen
  plan of the existing campaigns), throttle 12 (global throttle binding).
- coverage2-22: refused by block 6 for the S7 throttle limit and re-queued by the orchestrator; its full request
  (c0001-c0031, at least the S6 resources) follows its pilot.
- The study toys reach the code changed in review r1: every toy calls `combine` (`combination_coverage.py:97`), which
  runs `fit()` and its `crossing` bracket for both interval ends; a bracket without a sign change now makes the toy's
  status failed, so it counts as not covering and toward `max_failed_fraction` (before the fix it would have returned
  a non-root silently). 20 toys per configuration were identical before and after. At collection the N8 reading of
  G-curve-sum (Design) is applied by hand: verdict prints it as recorded; at or above 0.6527 the study is reported
  inconclusive.

Coverage study campaign: prereg committed in b63e5dcbd before its first request; 9600 items, 32 chunks of 300
(about 110 s for the slowest chunk at the micro-benchmark rate), throttle 32; the toy seeds come from the prereg
(base 202631000), the chunk seeds of the plan only label chunks.

## Open issues
- Review r1 N6 (optional): no warning yet for a sourced correlation declared with rho = 0, or for a pair with both an
  independence and a sourced declaration.

## Resume
- Done, ready for integration at HEAD (this record-only commit after c8f235b08): step 8 r2 ACCEPT-CONDITIONAL with its
  conditions met, coverage study passed, FORK and HEAD campaigns agree, and the post-verdict readers run
  (readers-final c0000 plus readers-final2 c0001-c0002) is 149/149 OK. Every CMB-1 campaign is closed. The last 2-h
  window closes at 2026-12-11T01:42:52Z (readers-final2 c0001, hpa-wn14). Run worktrees `$HUB/run-CMB-1-*` hold no
  work and may be removed (A9.4).
