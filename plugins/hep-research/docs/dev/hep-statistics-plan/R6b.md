# R6b Applicability checker, ledger writing, gate rules; first ten Step 0 default tools

- Spec: Part B §3.5–§3.8, §4 R6 (phase 2, order 2.1); design `R6a-design.md` (user-confirmed 2026-12-07)
- Branch / FORK: hepstats/r6b / 6c25a9488f55eb42dbb9ec8921ff75a41c1ea7b9
- Status: waiting for jobs (static and module campaigns at FORK and HEAD)

## Current state check
- Search commands: `rg -n 'applicability|assumption_ledger|ledger' contracts core skills/hep-statistics`;
  `rg -n 'capability_statuses|artifact_statuses' contracts core`; `ls contracts/tool_contracts`; the R4.md list.
- Existing: no tool contract for any of the ten tools; `assumption_ledger` an untyped free array in the statistical
  result; `capability_statuses` without descriptions; `core/status.py` `ARTIFACT_LABELS` without the two labels;
  validity conditions only as code (`_caps.py` caps, `_poisson.MAX_MEAN`, `FC_MAX_TOTAL_MEAN`, `COND_WARN`, the
  `asymptotic_calibration` gate of `likelihood_limits.py`, `--min-expected` of `gof`).
- Differences from the spec's current state: R7a already took contracts 3.31.0, so R6b is 3.32.0 (overlay
  `ext_statistical_result_v3_32.json`, `LEDGER_FROM = "3.32.0"`); R1b takes 3.33.0.

## Scope
As specified by the design, with the deviations below (D1–D8). The ten operations are those of R4.md.

## Design
Files: `contracts/schemas/tool_contract.json` (1.2.0, `$defs` applicability, shared_condition, applicability_condition,
applicability_check); `contracts/tool_contract.py` (checks of design §3.4, table check); `contracts/vocab/core.json`
(3.32.0, `ledger_actions`, two labels, `robust`, `benchmarked`, every capability status described);
`contracts/registry.py` (`DEMONSTRATED`); `contracts/validate.py` (overlay, `_ledger_rules`, D7 label exemption, gate
`_gate_ledger`, review/evidence resolution, `ledger_summary`); `core/status.py`; `core/__init__.py` (CORE_VERSION
2.3.0); `core/stats/applicability.py` + generated `applicability_table.json`; `tools/build_applicability_table.py`;
six contracts under `contracts/tool_contracts/`; CLI wiring in the six entry files; `result_artifact.py`.
Conditions per operation: see the "Applicability declarations" table of `docs/capability-matrix.md` (generated from
the table). All existing refusals/rejections are mirrored as declared conditions with unchanged exit codes; new
behaviour is warnings only (Q2: §7.4 "wrong ok without warning" → warning).

Deviations from R6a-design (for the reviewer and the user):
- D1 caps: the cap constants stay in the code (`_caps.exceed` call sites); the declaration repeats them and T13
  asserts equality (design §4 wanted `ctx.cap(name)` at every call site; the caps are raised inside library helpers
  shared by non-migrated operations).
- D2 `shape-limit` `asymptotic-counts` is `warn`, not `calibrate`: calibrate-not-done would make every asymptotic
  low-count run exit 3 (breaks `test_cap_override_s7`, `test_result_artifact`, users); the evidence records the
  toy-calibration verdict and `toy_cls`. `profile-significance` keeps `calibrate` (its toys always run).
- D3 ensemble check: `toy_ensemble.run` is not extended (none of the ten uses it); the tools pass a sample of the
  auxiliary observables and generation points drawn as their toy loops draw them; `ensemble_kinds` takes the
  conditional point to tell plug-in from conditional-fixed-aux; `shape_toy_generator(record=)` feeds the metamorphic
  test. Limitation: the sample does not replay the toy loop.
- D4 flip-flopping at the gate: hash plus a valid `decision_record.json` only; the exposure binding stays with
  `contracts/lineage.py`.
- D5 `refuse` and `fail` share the exit-1 failure state with status `failed` (the `failure_states.status` enum has no
  `refused`); the meaning text names both.
- D6 `covariance_fit fit`: `fit-converged` (refuse, EDM/Hessian) and a separate `grid-optimizer-converged` (fail) for
  the stalled grid optimizer, keeping both existing statuses.
- D7 `combine_measurements.py` keeps its hand parser; operation id `combine`; `--help` begins with an argparse-style
  usage line for the help check; E1 (near-singular joint covariance) left to R7b.
- D8 `references/applicability.md` is reachable through `core-stats-commands.md` registered as a hep-statistics hub in
  `tools/wiring_known_gaps.json`, not a SKILL.md Resources row (quick-load headroom ~98 B); swappable at integration.

## Verification
- Baseline: campaign R6b-static-fork-1 (static checks at FORK) and R6b-units-fork-2 (208 modules,
  `R6b-modules.txt`); results pending.
- Tests: `tests/core/test_applicability_tools.py` 27 tests OK (T3, T4 every condition, T5, T7, T12 incl. the
  four-kind metamorphic ensemble test, T13); `tests/contracts/test_applicability_contracts.py` OK (T1, T2 every code,
  T6, T8, T9, T10, T14). Updated fixtures: `test_gate_adversarial`, `test_statistical_semantics`,
  `test_ml_provenance_gate` (empty ledger), version asserts 3.32.0, `HELPERS`/`NO_CLI` registries. Login-node targeted
  run: 283 tests OK, 1 skip. Contracts with the help check: pass. check_layering, check_naming (no new findings after
  two renames), check_wiring, check_packaging, check_instruction_text, check_ownership, skill_scripts,
  insert_interpreter_guard, reference_inventory, build_applicability_table --check: pass.
- Full checks: R6b-static-head-3 and R6b-units-head-4 (210 modules) at 3819630f9; pending.

## Independent review

## Test timings and optional modules
- `tests.core.test_applicability_tools`: about 5 s (login node); `tests.contracts.test_applicability_contracts`:
  about 0.5 s. Neither needs pyhf or ROOT.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| R6b-static-fork-1 | full | 6c25a9488 | static-fork | | | | | | |
| R6b-units-fork-2 | pilot | 6c25a9488 | units-fork | | | | | | |
| R6b-static-head-3 | full | 3819630f9 | static-head | | | | | | |
| R6b-units-head-4 | pilot | 3819630f9 | units-head | | | | | | |

## Open issues
- R1b conflict: R6b moved every fixture/template `contract_version` 3.31.0 → 3.32.0 (about 160 files, the same lines
  R1b moves to 3.33.0) and edited `contracts/__init__.py` history and `contracts/vocab/core.json`; integrate R6b first,
  then R1b re-runs its version move.
- D2 (shape-limit warn instead of calibrate) and D8 (hub instead of a Resources row) need the orchestrator's/user's
  acceptance; both are one-line switches.
- Committed example outputs that embed a gate report (`examples/stats-benchmarks/published-likelihood-sbottom`) now
  gain `gate.ledger_missing` in their reasons; the static-head campaign shows whether a regeneration is needed.
