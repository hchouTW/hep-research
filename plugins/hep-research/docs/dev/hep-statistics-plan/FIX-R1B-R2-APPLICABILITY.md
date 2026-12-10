# FIX-R1B-R2-APPLICABILITY: applicability declarations of their own for R1b (model-spec/1) and R2 (toy harness)

- Spec: orchestrator follow-up package of gate 2, matrix review condition C1 (spec Part B §8, R6: "applicability
  declarations and ledger exist"; R6a-design.md §7: each hep-statistics row claiming tested/robust/benchmarked names a
  contract with an `applicability` block)
- Branch / FORK: hepstats/fix-r1b-r2-applicability / 688c4ed1a
- Status: done-ready-for-review

## Current state check
- At FORK the capability-matrix rows of R1b ("Shared model specification (model-spec/1)") and R2 ("Toy harness on the
  model specification") claimed `tested (E6 ...)` but said "no applicability operation of its own" and "harness without
  an applicability operation of its own". No tool contract had entry `core/stats/model_spec.py` or
  `core/stats/toy_ensemble.py`; both modules were helpers without a CLI.
- The gate-2 matrix reviewer flagged this as C1. The orchestrator had accepted an indirect reading ("met through the
  operations that use them").
- User decision 2026-12-10: that reading is rejected; R1b and R2 must carry applicability declarations of their own.
- Contract system: `tool_contract.json` `invocation.kind` is `const: "cli"` and `contracts/tool_contract.py` runs
  `<entry> [operation] --help` and compares the usage line. A contract therefore needs an executable entry with one
  subcommand per operation. That is why both modules gained the smallest CLI that does real work (below), on the model
  of `core/stats/resample.py` (INF-2) and `core/stats/intervals.py` (INF-1).
- No test checked the R6a §7 rule for capability rows (50 of the 58 hep-statistics rows claiming tested name no
  contract with an applicability block; out of scope, open issue).

## Scope
- New tool contracts 1.2.0 (no schema, vocabulary or `CORE_VERSION` change; no new rule, no dependency):
  `contracts/tool_contracts/model_spec.json` (tool `model-spec`, operation `check`) and
  `contracts/tool_contracts/toy_ensemble.json` (tool `toy-ensemble`, operation `run-model`), each with a non-empty
  `applicability` block; `core/stats/applicability_table.json` regenerated with `tools/build_applicability_table.py`.
- Run-time evaluation: `model_spec.check_document` (+ CLI `check`); `toy_ensemble.run_model` evaluates its conditions on
  every call (+ CLI `run-model`); `merge` carries the ledgers.
- `applicability.Context.ensemble` gained the keyword `undecidable` (additive; existing callers unchanged).
- Bug fix found on the way: `model_spec.from_callable` passed the generator kinds positionally into
  `Binding.gradient`, so an opaque model with a generator had no kinds and a non-callable gradient. It now uses
  keywords. No shipped caller passed a generator (grep), so no existing output changes.
- Docs: capability matrix (R1b and R2 rows, two applicability rows), `core-stats-commands.md` (both sections renamed to
  the `## \`module.py\`` form the guide test needs, anchors updated in the Contents, `inference-recipes.md` and the
  intervals and model-comparison sections; `check` and `run-model` documented), `core-stats-guide.md` (Exit-code rows).
- Registries: `tests/skills/hep_statistics/test_core_stats_guide.py` (the two modules move from HELPERS to
  SUBCOMMAND_MODULES), `test_cli_input_fuzz.py` (removed from NO_CLI), `tests/contracts/test_reconstruction_old_recipes.py`
  (LATER_CONTRACTS), `tools/skill_scripts.json` (regenerated), `tools/module_timings.json` (new module appended).
  `core/OWNERS.json` already lists both modules under `stats`; no tool scope needed.

## Design
- `check` (method `model-spec-binding`):
  - `data-hash-declared`: computed, `true`, warn. The document does not pin its data with `nll.data_sha256`.
  - `data-hash-matches`: computed, `true`, reject; evaluated when a hash is declared. The document is bound without
    its hash and the comparison goes through the checker; the verdict is the same as `from_document`'s own comparison.
  - `nll-finite-at-init`: computed, `true`, reject. -ln L is finite at the parameter table's init column (inside the
    bounds).
  - Shared: no Davies (no test), no ensemble (check generates no toys; run-model does), no flip-flopping (no
    interval).
  - The output ledger is the condition outcomes followed by `ledger_items()` (source `model-spec`).
- `run-model` (method `model-spec-toy-ensemble`), evaluated inside `run_model`:
  - `generator-provides-kind`, `declared-ensemble-matches`, `generator-rng-matches`: reject. These are the former
    refusals; messages unchanged, prefixed by the condition id; still `EnsembleError`.
  - `toy-failure-rate`: failed fraction <= 0.01, warn. This reuses the existing [Proposal] threshold of `intervals.py`;
    it is overridable.
  - Shared `ensemble-consistency` applies: `applicability.ensemble_kinds` on the `aux` and `theta_gen` of the first 50
    toys. The conditional point is not passed, because the generator refits the nuisances itself. A wrong scheme gives
    status `failed` (exit 1). It is not checked for fewer than two toys, for `unconditional-prior` without a reported
    generation point (`theta_gen` entries None), or for a model with no constrained nuisance. Limitation as in R6a §4:
    a wrong scheme is detected, a wrong distribution within the right scheme is not.
  - `merge` keeps, per (source, name), the worst result (fail > inconclusive > not-checked > pass), with a note when
    the tasks differ; it also keeps the worst status and the union of the warnings.
- CLIs: `run-model` prints task I's toys (index, outcome, main, aux, theta_gen) with the records, which makes it a
  reproducible toy generator for external evaluation. Both CLIs exit 2 with JSON on any bad input (`--ensemble` is
  validated in code, not by argparse choices, so the fuzz test gets JSON). Both entry blocks import the package module
  and call its `main`, so the adapter registry and the `EnsembleError` class are the package's.
- Outputs of other tools: unchanged. `run()`, `coverage()`, `coverage_gate()` and `from_document()` are untouched.
  `run_model` results gain the keys `assumption_ledger`, `status` and `warnings`; its only callers are tests.
  Module-level imports are unchanged (the applicability import is lazy), so the provenance `code_paths` of the
  examples do not change.

## Verification
(login node E6, Python 3.13.18, 2026-12-10; FORK 688c4ed1a)
- New `tests.core.test_model_spec_applicability`: 13 tests OK, 1.3 s. Each condition passes on a valid input and
  fires its on_fail on a violating one, for both operations, the CLIs and merge.
- `tests.core.test_toy_ensemble_model`: 20 tests OK (1 skip, slow tier). `ModelSpecLedgerPropagation` gained
  `test_harness_and_check_ledgers_reach_the_result_and_the_gate`: through `result_artifact.py`, validated, gate
  summary, `gate.ledger_fail_open` only for a failed ensemble check.
- Other targeted modules and the step-7 checks: see "Test runs" below.

## Test runs
Login node E6, Python 3.13.18, 2026-12-10. Code at commit 297f9b3ac (the runs started on the identical working
tree). Logs are in `$HUB/.hepstats/FIX-R1B-R2-APPLICABILITY/after/`.

Seconds are wall time (lrun), with the test count:

| Module | Result | Seconds | Tests |
|---|---|---|---|
| `test_model_spec_applicability` (new) | OK | 1.4 | 13 |
| `test_model_spec` | OK | 11 | 36 |
| `test_model_spec_consistency` | OK | 1.3 | 11 |
| `test_toy_ensemble_model` | OK | 19 | 20 |
| `test_applicability_tools` | OK | 13 | 36 |
| `test_intervals` | OK | 161 | 44 |
| `tests.contracts.test_applicability_contracts` | OK | 0.5 | 19 |
| `test_model_spec_contract` | OK | 0.1 | 15 |
| `test_tool_contract` | OK | 126 | 34 |
| `test_reconstruction_old_recipes` | OK | 1.2 | 4 |
| `tests.tools.test_check_ownership` | OK | 8 | 10 |
| `test_run_all_checks` | OK | 5 | 19 |
| `test_skill_scripts` | OK | 6 | 7 |
| `test_python_compat` | OK | 8 | 7 |
| `test_reference_inventory` | OK after regenerating `docs/reference-inventory.*` with `tools/reference_inventory.py` (stale on the first run: heading anchors and line numbers moved) | 26 | 2 |
| `test_check_instruction_text` | OK | 28 | 3 |
| `test_reference_soft_budget` | OK | 19 | 4 |
| `test_shipped_links` | OK | 2 | 5 |
| `test_check_wiring` | OK | 11 | 14 |
| `tests.skills.test_doc_consistency` | OK | 0.03 | 10 |
| `test_documented_output_claims` | OK | 15 | 5 |
| `test_reference_links` | OK | 6 | 6 |
| `test_cli_robustness` | OK | 123 | 10 |
| `hep_statistics.test_core_stats_guide` | OK | 54 | 15 |
| `hep_statistics.test_cli_input_fuzz` | OK | 290 | 5 |

The new module's 1.4 s is appended at the end of `seconds` in `tools/module_timings.json`.

Static checks, all exit 0 and pass:
- `tools/build_applicability_table.py --check`: not stale.
- `tools/check_naming.py --base 688c4ed1a`: no new findings.
- `tools/check_wiring.py --since 688c4ed1a`: pass.
- `tools/check_ownership.py`: pass, 26 topics.
- `tools/skill_scripts.py --check`: up to date.
- `contracts/tool_contract.py` on both new contracts: pass, help check included.

Not run here: the full static and unit campaigns (step 7/10 Slurm, A9). The regenerated applicability table makes
every module whose import closure reaches `core/stats/applicability.py` class 1 (brief 2026-12-08 (a), about 270
modules), so the orchestrator's campaigns cover them.

## Independent review

## Open issues
- The R6a §7 rule (each hep-statistics row claiming tested, robust or benchmarked names a contract with an
  applicability block) has no general test. 50 of the 58 such rows name none (rows written before R6). This package
  adds the check for the R1b and R2 rows only (`T14CapabilityMatrix.test_model_spec_and_toy_harness_rows_name_their_contracts`).
  Generalizing it is an orchestrator or user decision.

## Review r1 fixes (2026-12-10)
Review r1 (`$HUB/.hepstats/FIX-R1B-R2-APPLICABILITY/review-r1.md`): ACCEPT conditional on B1.
- B1: `run-model --theta` with a non-numeric value raised an uncaught ValueError (traceback, exit 1). It is now
  rejected: JSON, status rejected, exit 2. CLI test added.
- N1: `merge` recomputes `toy-failure-rate` from the merged outcome counts, with the tasks' threshold and any
  override. Before, it kept the worst task's rate. Test: 300 toys, failures at i = 5 and 7, 3 tasks; task 0 warns
  at 0.02, the merged study passes at 2/300, the same value as the single run.
- N2: new reject condition `theta-inside-domain` in `toy_ensemble.json`, evaluated before any toy: theta must be
  finite, inside the parameter table's bounds, with a finite -ln L on the bound data. Tests: a NaN theta and mu = -50
  are rejected (library and CLI). Applicability table regenerated.
- N3: `generator-provides-kind` is recorded not-checked when the model object reports no `generator_kinds`.
- N4: the contract's reason text no longer says that opaque models have no generator.
- N5: `core-stats-commands.md` notes that a merged `ensemble-consistency` is not checked when any task has fewer than
  two toys.

## User decision 2026-12-10: the R6a section 7 rule as an enforced test
The user's answer to open point 1: every hep-statistics row of the Capabilities table claiming tested, robust or
benchmarked must name a tool contract (file name or entry path) with an applicability block. The exception is an
explicit, recorded list of the older non-compliant rows, graded before the rule; their applicability blocks are
deferred to phase 3/4.
- Implemented as `T14CapabilityMatrix.test_every_graded_hep_statistics_row_names_a_contract_with_applicability` in
  `tests/contracts/test_applicability_contracts.py`. The exemptions are the dict `R6_ROW_EXEMPTIONS` in the same
  module: keyed by the first 60 characters of the capability cell, each with the reason `GRADED_BEFORE_R6`.
- The test fails for a new non-compliant row, for a stale exemption (the row now complies or is gone) and for a
  key collision.
- Count: 58 graded hep-statistics rows. 8 comply, among them R1b, R2 and the "Toy ensembles, coverage
  accounting ..." row, which names `core/stats/toy_ensemble.py`. 50 are exempt.
- The earlier R1b/R2-only test is kept as well.
- Open issue 1 above is resolved by this decision.

### Verification of the r1 fixes
Login node E6, 2026-12-10. Logs in `$HUB/.hepstats/FIX-R1B-R2-APPLICABILITY/after-r1/`. All OK.

| Module | Tests | Seconds |
|---|---|---|
| `test_model_spec_applicability` | 16 | 4 |
| `test_toy_ensemble_model` | 20 | 18 |
| `test_model_spec` | 36 | 4 |
| `test_applicability_tools` | 36 | 10 |
| `tests.contracts.test_applicability_contracts` | 20 | 0.5 |
| `test_model_spec_contract` | 15 | 0.1 |
| `test_tool_contract` | 34 | 124 |
| `test_reconstruction_old_recipes` | 4 | 4 |
| `test_check_ownership` | 10 | 17 |
| `test_run_all_checks` | 19 | 5 |
| `test_skill_scripts` | 7 | 23 |
| `test_reference_inventory` (inventory regenerated) | 2 | 108 |
| `test_reference_soft_budget` | 4 | 18 |
| `test_shipped_links` | 5 | 3 |
| `test_doc_consistency` | 10 | 0.04 |
| `test_documented_output_claims` | 5 | 2 |
| `test_reference_links` | 6 | 5 |
| `test_core_stats_guide` | 15 | 31 |
| `test_cli_input_fuzz` | 5 | 301 |

Static checks:
- `build_applicability_table --check`: not stale.
- `check_wiring --since 688c4ed1a`: pass.
- `check_ownership`: pass.
- `check_naming --base 688c4ed1a`: two variables named `new` were flagged (forbidden names table) and renamed to
  `study_item` and `unexempt`; the rerun passes. The two modules that use them were rerun after the rename: OK.

### Review r2 fixes

Review r2 (2026-12-10), N1 and N2:
- The compliance rule is tightened. A row complies when it names the contract file, or names the entry path together
  with the id of one of the contract's applicability-bearing operations as a whole word; the entry path alone no
  longer counts.
- The older row "Toy ensembles, coverage accounting, coverage gate, toy CLs ranges" grades run() and coverage(),
  outside the run-model contract. It is now exempt explicitly (GRADED_BEFORE_R6).
- Counts, replacing the earlier ones: 58 graded, 7 compliant, 51 exempt.
- The exemptions are built from a list of pairs, with an import-time assertion and a test that the keys are unique.
- Check that the exemption works: removing that row's exemption makes the test fail.
- `test_applicability_contracts` 20 tests OK; `check_naming --base 688c4ed1a` passes (SITE_PY 3.13.18).

## Correction 2026-12-10 (FIX-PHASE2-ROWS)
Appended by FIX-PHASE2-ROWS (gate-2 condition c2); the lines above are unchanged.
- The counts "8 comply ... 50 are exempt" in "User decision 2026-12-10" (and "50 of the 58" in Current state check
  and Open issues, written before the rule was tightened) are superseded by "Review r2 fixes": 58 graded, 7
  compliant, 51 exempt. 51 is the number of `R6_ROW_EXEMPTIONS` entries at INTEGRATION 42a3692ec.
- After FIX-PHASE2-ROWS the five phase-2 rows (TST-2, TST-3, UNC-1, UNC-4, INF-3) name their tool contracts and
  their exemptions are removed: 58 graded, 12 compliant, 46 exempt.
