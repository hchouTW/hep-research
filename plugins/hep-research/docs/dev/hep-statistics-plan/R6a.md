# R6a Schema design for applicability declarations, ledger and labels

- Spec: Part B §3.5, §3.6, §3.8, §4 R6, §8 (task edition v10.16)
- Branch / FORK: hepstats/r6a / 1e951bbe380072d70357782955d2e30d22c2a919
- Status: waiting for user (design-only package: done when the user confirms the design, A6.1; contract and
  cross-owner changes not pre-approved, A4 #2, #3)

## Current state check

- Search commands (in the worktree, plugin root):
  `grep -n 'STICKY_STATUSES\|UPGRADED\|publication_gate\|_v2_2\|_v2_6\|_FROM =' contracts/validate.py`;
  `grep -rn 'capability_statuses\|tested-in-declared-environment' --include=*.py --include=*.json .`;
  `grep -n 'Owns' skills/*/SKILL.md`; `grep -l '"Owner' contracts/schemas/*.json`;
  `grep -rn 'from contracts' core`; `grep -rln '"warnings"' skills/hep-statistics/scripts/*.py core/stats/*.py`;
  `grep -n 'SUPPORTED_KEYWORDS' contracts/schema.py`; a Python survey of the 21 files of `contracts/tool_contracts/`
  (contract version, design blocks, `assumptions`, `validity`); reads of `contracts/schemas/tool_contract.json`,
  `contracts/vocab/core.json`, `core/status.py`, `core/OWNERS.json`, `core/stats/_caps.py`,
  `skills/hep-statistics/scripts/result_artifact.py`, `contracts/design.py` (`condition_holds`, `validity_reasons`),
  `contracts/tool_contract.py`, `core/stats/toy_ensemble.py`, `contracts/registry.py`, the plugin `.gitattributes`,
  `hep_review_definitions.json`, `hep_review_record.json`, `decision_record.json`, `ext_theory_spec.json`,
  `skills/hep-computing/scripts/check_definitions.py`.
- Existing implementations found (confirming the spec):
  - `contracts/schemas/tool_contract.json`: 21 instances, none with a hep-statistics entry; 8 with
    `design.figures_of_merit[].assumptions`, 3 with `validity` (`charge_confusion_rate`, `design_estimates`,
    `tracker_resolution`); `$defs/condition` kinds `input`, `denominator`, `output_ge`, `upstream_bound`; evaluated by
    `contracts/design.py:673` `condition_holds`, `:804` `validity_reasons` (row 7, `domain.mismatch`).
  - `core/status.py`: `RUN_STATUSES` (exit 0–3), `ARTIFACT_LABELS` (10), `_NO_ARTIFACT`, `artifact_labels()`.
  - `contracts/vocab/core.json`: `artifact_statuses` (10, equal to `ARTIFACT_LABELS`), `check_results`
    (`pass`, `fail`, `inconclusive`), `capability_statuses` (5, descriptions empty strings); `contracts_version` 3.30.0.
  - `contracts/validate.py`: `STICKY_STATUSES` (line 96), `UPGRADED` (100), `publication_gate` (2709–2811), overlay
    dispatch by `STAT_SEMANTICS_FROM = "2.2.0"` / `STAT_HARDENING_FROM = "2.6.0"` (2963–2967), `theory.validity_empty` (1814).
  - `core/stats/_caps.py`: `exceed`, `--allow-outside-validated-range`, label `outside-validated-range`; non-overridable
    Poisson mean cap `MAX_MEAN = 1e5` in `core/stats/_poisson.py:13` (the "1e5 of ratio-cov").
  - Li–Ma `LOW_COUNT = 10` `[Proposal]`: `skills/hep-statistics/scripts/li_ma_significance.py:69`.
  - `core/stats/toy_ensemble.py:41` `ENSEMBLES`, `:81` `EnsembleSpec` (no default kind); `run()` records `ensemble.kind`.
  - `skills/hep-computing/scripts/check_definitions.py:64` `RESULTS` (four values, with `not-applicable`).
  - `hep_review_definitions.json`: obligation `assumptions` string array; `$defs/outcome` (`supported`, ...).
- Differences from the spec's "Current state" (the repository wins, A2 point 1):
  1. Base is plugin 0.77.0 (released 2026-12-06) with an empty Unreleased section, not "0.76.0 plus Unreleased";
     contracts 3.30.0 and `CORE_VERSION` 2.2.0 are released values, so R6b's bumps are 3.31.0 and 2.3.0.
  2. `STICKY_STATUSES` is in `contracts/validate.py`, not in `core/status.py` (§3.8 says the decision on
     `STICKY_STATUSES` is made with hep-computing; the file has no named owner).
  3. A further vocabulary §3.8 does not list: `tool_contract.json` `failure_states[].status` (`invalid-input`,
     `unsupported-range`, `failed`, `incomplete`, `unreadable`), and one exit code may map to only one failure state
     (`tool.ambiguous_exit`), so `refuse` and `fail` (both exit 1) share one entry.
  4. The publication gate has no rule for `user-supplied` (it passes the gate today); relevant to the R8/R6a choice of
     `component-unclosed` versus `user-supplied`.
  5. The gate's status is `passed` only when there is no reason at all; a non-blocking `warned` cannot be expressed as
     a reason (design §8.2: `ledger_summary`).
  6. `result_artifact.py` maps CLI `incomplete` to `fit_status: converged-with-warnings` and does not call
     `artifact_labels()` (no `unvalidated` added); §3.8's "incomplete → unvalidated label" path is not the one
     `result_artifact.py` uses (same gate outcome, `unresolved`).
  7. The stdout `warnings` list is not universal: 12 of the hep-statistics script and `core/stats` files have it.
  8. `core/` may not import `contracts` (`tools/check_layering.py`), which fixes where the run-time checker can live
     and means the core checker cannot call `contracts/lineage.py` (flip-flopping binding is re-verified at the gate).
  9. `contracts/schema.py` implements a subset of JSON Schema (`SUPPORTED_KEYWORDS`: no `allOf`, `if`/`then`,
     `uniqueItems`); cross-field rules of the declarations go into `contracts/tool_contract.py`.
  10. `capability_statuses` is also used outside hep-statistics: `profile.json` (`x-vocab`), `contracts/registry.py`
     `DEMONSTRATED`, adapter `status_rule` texts; changing the global meaning of `tested-in-declared-environment`
     would affect them.
  11. Ownership: `core/OWNERS.json` names hep-computing as steward of `core/status.py` (`modules.status`). No
     `Owns` line, OWNERS entry or `Owner:` schema note names an owner of `contracts/vocab/core.json`,
     `contracts/schemas/tool_contract.json`, `contracts/validate.py` or `contracts/registry.py`;
     `ext_statistical_result*.json` and `statistical_model.json` carry "Owner: hep-statistics".
  12. `decision_record.json` `category` has no value for an interval-sidedness choice (`other` exists).
- The R4 record ("Step 0 default tools") does not exist yet (R4 runs in parallel); the design does not depend on
  which 10 tools are frozen (design §11).

## Scope

As specified, design only: `docs/dev/hep-statistics-plan/R6a-design.md`. No change to `contracts/`, `core/`, any
code, `SKILL.md` or `core-stats-guide.md`. Coordination points not pre-approved: the record lists the drafts and stops
after step 5 for the user's confirmation (A5.1: design-only packages need the user's confirmation after step 8).

## Design

See `docs/dev/hep-statistics-plan/R6a-design.md`. Summary:
- `tool_contract.json` 1.2.0: optional per-operation `applicability` block (`method`, `conditions` with
  `check`/`on_fail`/`threshold`/`route_to`/`calibration_input`, `shared`, `validated_range` mirroring `_caps.py`,
  `validated_by` as provenance strings); static checks reuse `$defs/condition` unchanged; 12 new consistency checks.
- Run-time checker `core/stats/applicability.py` (hep-statistics, stdlib, no `contracts` import), one shared option
  `--applicability FILE` for overrides, declarations and decision records.
- Ledger: overlay `ext_statistical_result_v3_31.json` (`LEDGER_FROM = "3.31.0"`), item fields `name`, `source`,
  `result` (`check_results` + `not-checked`), `action` (new core vocabulary `ledger_actions`), with six semantic rules.
- Labels `optimization-biased`, `component-unclosed` (sticky, with one producer exemption); capability statuses
  `robust`, `benchmarked`; ten new gate reasons and an additive `ledger_summary` gate output.
- Schema diffs: design §3.1 (tool contract) and §5.1 (overlay); vocabulary diff: design §2, §6, §7.
- Applicability conditions, ledger items and the R6b test plan (T1–T14): design §3–§5, §11.

## Verification

- Baseline: `$HUB/.hepstats/R6a/baseline/check-run-2026-12-07T004417Z.json` (`run_all_checks.py --part static
  --no-cli --jobs 2` at FORK 1e951bbe3, run without the two new files): 30 pass, 0 fail, 2 skip
  (`claude-plugin-validate`, `codex-plugin-load`: `--no-cli`). Targeted unittest modules: none
  (`grep -rlE 'hep-statistics-plan|R6a' tests` finds no test of these files; A3 step 2: skipped, `units.txt` says so).
- Tests: none added (design only, no executable behavior).
- Full checks: `$HUB/.hepstats/R6a/after/` with the two files present: 30 pass, 0 fail, 2 skip, identical to the
  baseline. Step-7 checks: `check_wiring.py` (also `--since FORK`), `check_routing_static.py`, `check_layering.py`,
  `tests.tools.test_shipped_links` (5 tests OK), `check_instruction_text.py` (no findings), append-only check of
  `CHANGELOG.md`/`VALIDATION.md`: all pass. Not applicable (no file of that kind changed): capability map, reference
  inventory, skill scripts, sci-fix ledger, shipped-Python path-join check.

## Independent review

## Step 0 default tools

## Test timings and optional modules

None (no test modules added).

## Deferred metamorphic tests

None (no executable behavior).

## Batch runs

None.

## Open issues

Waiting for the user (A4 #2, #3, #8; A6.1 design confirmation). Questions Q0–Q10 with options and recommendations are
in design §12:
- Q0 approve the contract and cross-owner changes and name the owners of `core.json`, `tool_contract.json`,
  `validate.py`, `registry.py` (recommendation: approve; hep-computing for `core.json` and `core/status.py`, the
  maintainer for the unowned `contracts/` files).
- Q1 gate rollout of `gate.ledger_missing` (recommendation: all artifacts).
- Q2 pre-approval of behavior changes in the 10 migrated tools (recommendation: only fixes of §7.4 wrong-`ok` cases).
- Q3 stickiness of the two labels (recommendation: sticky, with the producer exemption).
- Q4 flip-flopping on existing tools (recommendation: record and hold the gate, no route).
- Q5 `--allow-plugin` labeling (recommendation: leave to R8).
- Q6 additive output changes (recommendation: approve).
- Q7 `inconclusive` + `warned` (recommendation: holds the gate).
- Q8 `validated_by` (recommendation: provenance strings).
- Q9 prediction `validity_domain` in the checker (recommendation: later).
- Q10 decision-record category (recommendation: use `other`).
