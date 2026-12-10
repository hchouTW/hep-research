# FIX-PHASE2-ROWS: the five phase-2 capability rows name their applicability contracts

- Spec: orchestrator fix package, gate-2 carry-forward condition c2 (R6a-design.md section 7; enforced row test of
  FIX-R1B-R2-APPLICABILITY)
- Branch / FORK: hepstats/fix-phase2-rows / 42a3692ec
- Status: in progress (stopped at a safe point on the coordinator's request, 2026-12-10; see Resume)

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

## Verification
Login node, lrun, 2026-12-10, logs in `$HUB/.hepstats/FIX-PHASE2-ROWS/after/` (per-module timings in summary.txt
read 0.0s: `bc` is missing on the node; use the unittest "Ran ... in" times).
- HEAD (working tree = this commit): `test_applicability_contracts` 21 OK (0.5 s); `test_applicability_tools` 36 OK
  (9 s); `test_chi2_forms` 28 OK; `test_sample_covariance_fit` 17 OK; `test_expected_bands` 22 OK (25 s);
  `test_multiple_testing` 24 run, 1 failure = the known Sidak tie flake (falsifying example p = [0.25],
  level 0.25, bonferroni vs sidak nesting; brief "Known flakes"). The rest of the list was not run (stopped).
- Mutation checks: dropping the contract name from the UNC-4 row fails the new test; re-adding the TST-2 exemption
  fails the stale-exemption test and the new test.
- FORK baseline: INVALID. It was run on a `git archive` export, which leaves out `tests/` (export-ignore in the plugin
  `.gitattributes`), so every module failed to import. The export was deleted. Redo with a real checkout.

## Independent review

## Test timings and optional modules
No new test module (one new test method in an existing module). No pyhf/ROOT module.

## Open issues
- INF-3 row: `diagnose`, `reweight`, `demo-sampler` (E1, graded before R6) and `import` (INF-3) are graded by the row
  but are not operations of `bayes_diagnostics.json`. The row now passes the rule through `posterior`, `evidence`,
  `bayes-factor` and says so explicitly. Options: (a) accept as is (recommended for this fix: the rule as enforced is
  met, the gap is stated in the row); (b) add contract operations with applicability blocks for those subcommands
  in a phase-3 package (a contract change under the R6 outline, with run-time checks and tests); (c) split the row
  into the INF-3 engine row and the E1 row and keep the E1 row exempt. Orchestrator decision.
- Goal 3 (dated correction note appended to FIX-R1B-R2-APPLICABILITY.md: "50 exempt" in its earlier lines; 51 is
  correct before this fix) is not done yet.

## Resume
Done (committed): matrix rows, exemptions removed (46 left), new row test, this record.
Not done / untested:
1. Append to `FIX-R1B-R2-APPLICABILITY.md` (append-only) a section "## Correction 2026-12-10 (FIX-PHASE2-ROWS)":
   the "50 exempt" counts in "User decision 2026-12-10" are superseded by review r2's "51 exempt"; 51 was correct at
   42a3692ec; after FIX-PHASE2-ROWS, 46.
2. FORK baseline with a real checkout: `git -C $HUB/FIX-PHASE2-ROWS worktree add --detach
   $HUB/.hepstats/tmp/FIX-PHASE2-ROWS/forkwt 42a3692ec` (remove it after), then
   `W_MODS=$HUB/.hepstats/tmp/FIX-PHASE2-ROWS/mods.txt lrun $HUB/.hepstats/tmp/FIX-PHASE2-ROWS/runmods.sh
   <forkwt>/plugins/hep-research $HUB/.hepstats/FIX-PHASE2-ROWS/baseline` (22 modules; recorded timings sum to
   about 300 s, dominated by test_bayes_inference 127 s; replace `bc` in runmods.sh with python or `date` arithmetic).
3. Same runner at HEAD into `after/` (complete list: test_bayes_inference and the 15 reader/scanner modules after it
   were not run), plus `chk 0 <plugin dir>` (CHECKS = tools/check_wiring.py) at FORK and HEAD,
   `tools/check_wiring.py --since 42a3692ec`, `contracts/validate.py`/`contracts/tool_contract.py` on the five
   contracts, and the A3.1 append-only check.
4. Module list rule: readers of the changed files (capability-matrix.md: tests/adapters acts/calo/photon modules,
   adapter_declarations, doc_consistency, documented_output_claims, check_ownership, check_wiring, pyproject),
   test-file scanners (shipped_links, subprocess_timeouts, constant_literals, handoffs), the module itself,
   test_applicability_tools and the five tools' test modules. Left out: test_tool_contract (contracts unchanged),
   test_mcmc/test_evidence/test_sampler_formats/test_sample_covariance (helper modules, code unchanged), slow-tier
   acceptance modules (HEP_SLOW_TESTS, code unchanged); gate-3 suite covers the rest.
