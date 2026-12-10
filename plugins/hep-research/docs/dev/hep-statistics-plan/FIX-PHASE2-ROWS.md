# FIX-PHASE2-ROWS: the five phase-2 capability rows name their applicability contracts

- Spec: orchestrator fix package, gate-2 carry-forward condition c2 (R6a-design.md section 7; enforced row test of
  FIX-R1B-R2-APPLICABILITY)
- Branch / FORK: hepstats/fix-phase2-rows / 42a3692ec
- Status: done, ready for review (resumed 2026-12-10 after a safe stop)

## Current state check
- At FORK, `tests/contracts/test_applicability_contracts.py` `R6_ROW_EXEMPTIONS` held 51 entries (GRADED_BEFORE_R6),
  among them the five phase-2 rows: TST-2 "Multiple testing: Bonferroni, ...", TST-3 "Choice of the chi2 form ...",
  UNC-1 "Covariances estimated from samples (UNC-1) ...", UNC-4 "Expected results and sensitivity (UNC-4) ...",
  INF-3 "Bayesian inference (samplers, priors, convergence)".
- Their tools' contracts (`multiple_testing.json`, `sensitivity_and_gof.json`, `covariance_fit.json`,
  `expected_bands.json`, `bayes_diagnostics.json`, all contract_version 1.2.0) already carry an `applicability`
  block on every operation (checked with a script over `contracts/tool_contracts/*.json`). The tools evaluate them at
  run time and print `assumption_ledger`. So no block had to be added.
- The rows did not name the contract file or `contracts/tool_contracts/<x>.json`, so they failed the row rule.
- `bayes_diagnostics.py` has subcommands `diagnose`, `reweight`, `demo-sampler` (E1) and `import` (INF-3) that are
  not operations of `bayes_diagnostics.json`; the INF-3 row grades them as well (see Open issues).

## Scope
Narrowed: documentation and test only. No contract, schema, vocabulary, version or behaviour change, so no CHANGELOG
entry (goal 4 does not apply).

## Design
- `docs/capability-matrix.md`: each of the five rows gains in its status cell "applicability declared by the
  operations ... of tool contract `<x>.json` (conditions ..., evaluated at run time, outcomes in its
  `assumption_ledger`; FIX-PHASE2-ROWS, gate-2 condition c2)" and in its evidence cell
  "tool contract `contracts/tool_contracts/<x>.json`" (the R1b/R2 form). The INF-3 status cell also states that
  `diagnose`, `reweight`, `demo-sampler` and `import` are not operations of that contract.
- `tests/contracts/test_applicability_contracts.py`: the five exemptions removed (51 -> 46); new
  `T14CapabilityMatrix.test_phase2_rows_name_their_contracts` (per row: hep-statistics, status starts with tested,
  contract file named in the status cell, contract path in the row, every graded operation named in the status
  cell, every contract operation has a non-empty applicability block equal to the applicability table's, and the row
  is not exempt).
- Version pin removed in two places (c360a78a6, one `sed` over the module): the assertion
  `contract_version == "1.2.0"` was dropped from the new test above AND from the FIX-R1B-R2 acceptance test
  `test_model_spec_and_toy_harness_rows_name_their_contracts` (FORK line 482). Both are kept dropped: an exact
  version pin is not part of the row rule and would fail on any later additive contract bump. The 1.2.0 minimum
  stays enforced elsewhere: `contracts/tool_contract.py` lines 408-412 reject an applicability block in a 1.0.0 or
  1.1.0 contract (`tool.needs_1_2_0`), and `tests/contracts/test_tool_contract.py` runs that check on every shipped
  contract (line 35, `test_every_shipped_contract_passes`) and pins the version rules (line 400); both row tests
  still require a non-empty applicability block on every operation.
- `FIX-R1B-R2-APPLICABILITY.md`: append-only section "Correction 2026-12-10 (FIX-PHASE2-ROWS)": its earlier
  "8 comply / 50 exempt" counts are superseded by review r2's 58 graded / 7 compliant / 51 exempt (correct at
  42a3692ec); after this fix 58 / 12 / 46 (checked by script: 46 `R6_ROW_EXEMPTIONS`, 58 graded rows).

## Verification
Login node, lrun, 2026-12-10, `PYTHONDONTWRITEBYTECODE=1`, TMPDIR `$HUB/.hepstats/tmp/FIX-PHASE2-ROWS`. Logs and
`summary.txt` in `$HUB/.hepstats/FIX-PHASE2-ROWS/baseline/` (FORK) and `after/` (HEAD). Runner
`$HUB/.hepstats/tmp/FIX-PHASE2-ROWS/runmods.sh` (the `bc` call replaced by shell integer arithmetic on `date +%s%N`).

### Baseline
FORK 42a3692ec in a real detached worktree (`git worktree add --detach`, removed after the runs; the earlier
`git archive` baseline was invalid because `tests/` is export-ignore and was deleted). Package-local checks only, no
Slurm campaigns (orchestrator instruction for this package).

### Module list (same at FORK and HEAD, 27 modules)
Rule (brief, class 1-3): readers of the changed files, test-file and whole-tree scanners, the changed module, and the
tests of the five tools whose rows changed.
- Readers of `docs/capability-matrix.md` (grep over *.py): tests.adapters test_acts_tracking, test_adapter_declarations,
  test_calo_records, test_calo_stated_text, test_photon_likelihood_records, test_photon_likelihood_stated_text;
  tests.skills test_doc_consistency, test_documented_output_claims; tests.tools test_check_ownership,
  test_check_wiring (tools/check_ownership.py, tools/check_wiring.py read it), test_pyproject.
- Changed module and contract/table side: tests.contracts.test_applicability_contracts, tests.core.test_applicability_tools.
- The five tools: tests.skills.hep_statistics test_multiple_testing, test_chi2_forms, test_sample_covariance_fit,
  test_expected_bands, test_bayes_inference.
- Scanners (test file and docs/dev changed): tests.tools test_shipped_links, test_subprocess_timeouts,
  test_reference_inventory, test_check_packaging_size, test_reference_soft_budget; tests.core.test_constant_literals;
  tests.integration.test_handoffs; tests.skills test_reference_links, test_no_bytecode.
- Left out: test_tool_contract (no contract changed; `contracts/tool_contract.py` run on the five contracts instead);
  test_mcmc, test_evidence, test_sampler_formats, test_sample_covariance (helpers, no code changed); slow-tier
  acceptance modules (HEP_SLOW_TESTS; no code changed); tests.adapters.test_batch_privacy (about 506 s, over the
  login-node budget and no Slurm for this package; its packaging scan is covered by test_check_packaging_size at
  both sides; no code, script, config or shipped path changed). No test module outside tests/ reads the changed files.

### Tests
| module | FORK | HEAD |
|---|---|---|
| test_applicability_contracts | 20 OK | 21 OK (+1 new test) |
| the other 26 modules | all OK (test_acts_tracking 35 skipped) | all OK, same counts and skips |

test_multiple_testing passed on both sides this time (the Sidak tie flake did not occur). After the final edit
(version pin dropped, correction appended) 13 modules were rerun at HEAD into `after-final/`:
test_applicability_contracts (21 OK), test_doc_consistency, test_documented_output_claims, test_shipped_links,
test_reference_links, test_handoffs, test_reference_inventory, test_reference_soft_budget, test_subprocess_timeouts,
test_constant_literals, test_pyproject, test_check_packaging_size, test_check_wiring: all OK. FORK worktree removed.
Mutation checks (earlier session): dropping the contract name from the UNC-4 row fails the new test; re-adding the
TST-2 exemption fails the stale-exemption test and the new test.

### Full checks
- `chk 0` (tools/check_wiring.py) at FORK and HEAD: rc 0, no new gaps; `tools/check_wiring.py --since 42a3692ec`:
  rc 0, no new gaps.
- `contracts/tool_contract.py` on multiple_testing, sensitivity_and_gof, covariance_fit, expected_bands,
  bayes_diagnostics: rc 0 at FORK and HEAD (contracts unchanged).
- Append-only (A3.1): `git diff 42a3692ec` of FIX-R1B-R2-APPLICABILITY.md has only added lines; CHANGELOG.md and
  VALIDATION.md unchanged; no other pre-existing docs/dev record touched.
- Static full campaign (`run_all_checks --part static`) not run at FORK or HEAD. Deviation from A3 steps 2 and 7,
  made on orchestrator instruction on 2026-12-10 ("local checks only, no campaigns" for this docs/test-only
  package); the targeted modules and checks above stand in for it.

## Deferred metamorphic tests
none

## Batch runs
none

## Independent review

## Test timings and optional modules
No new test module (one new test method in an existing module, about 0.1 s). No pyhf/ROOT module.

## Open issues
- INF-3 row (`diagnose`, `reweight`, `demo-sampler`, `import` graded by the row but not operations of
  `bayes_diagnostics.json`): resolved by user ruling 2026-12-10, option (a), the row grades are accepted as they are.
  The row states the gap; no contract change.
- Follow-up (not changed here): two more rows could comply by naming their contracts: "Expected discovery
  sensitivity ... goodness of fit" (`docs/capability-matrix.md` line 134, operation `gof`) and "Covariance fits ..."
  (line 182, operation `fit`). For a later package; review r1 N4.
- No other open issue.

## Resume
Steps 2-7 done; step 8 (independent review) and merge are the orchestrator's.
