# R6a Schema design for applicability declarations, ledger and labels

- Spec: Part B §3.5, §3.6, §3.8, §4 R6, §8 (task edition v10.16)
- Branch / FORK: hepstats/r6a / 1e951bbe380072d70357782955d2e30d22c2a919
- Status: in progress (design questions Q0–Q15 decided by recommendation, user 2026-12-07; coordination points
  pre-approved by the user 2026-12-07; the record's final status is set at step 10 by the orchestrating agent)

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
  `validated_by` as provenance strings); every operation addresses the three shared conditions; static checks reuse
  `$defs/condition` unchanged; 13 new consistency checks.
- Run-time checker `core/stats/applicability.py` (hep-statistics, stdlib); it reads only the generated table
  `core/stats/applicability_table.json` (built from the contracts by `tools/build_applicability_table.py`, kept equal
  by `--check`), so `core/` never reads `contracts/`; caps' limits move into the declarations; one shared option
  `--applicability FILE` for overrides (threshold or outcome), declarations, decision records and evidence.
- Ledger: overlay `ext_statistical_result_v3_31.json` (`LEDGER_FROM` = the contracts version R6b releases with), item
  fields `name`, `source`, `result` (`check_results` + `not-checked`), `action` (new core vocabulary `ledger_actions`,
  five values; a user override is the `override` attribute), `evidence_ref`, `review` (record and plan), `optional`;
  seven semantic rules.
- Labels `optimization-biased`, `component-unclosed` (sticky, appended to `STICKY_STATUSES`, with one producer
  exemption that needs a gate-verified evidence artifact); capability statuses `robust`, `benchmarked`; thirteen new
  gate reasons (hash mismatches `failed`) and an additive `ledger_summary` gate output.
- Schema diffs: design §3.1 (tool contract) and §5.1 (overlay); vocabulary diff: design §2, §6, §7.
- Applicability conditions, ledger items and the R6b test plan (T1–T14): design §3–§5, §11.

## Verification

- Baseline: `$HUB/.hepstats/R6a/baseline/check-run-2026-12-07T004417Z.json` (`run_all_checks.py --part static
  --no-cli --jobs 2` at FORK 1e951bbe3, run without the two new files): 30 pass, 0 fail, 2 skip
  (`claude-plugin-validate`, `codex-plugin-load`: `--no-cli`). Targeted unittest modules: none
  (`grep -rlE 'hep-statistics-plan|R6a' tests` finds no test of these files; A3 step 2: skipped, `units.txt` says so).
- Tests: none added (design only, no executable behavior).
- Full checks: `$HUB/.hepstats/R6a/after/` with the two files present: 30 pass, 0 fail, 2 skip, identical to the
  baseline. Final (step 10 scope, after the review fixes, at 5a302c5e3): `$HUB/.hepstats/R6a/final/`: 30 pass,
  0 fail, 2 skip; `check_wiring.py`, `check_wiring.py --since FORK`, `check_routing_static.py`, `check_layering.py`,
  `tests.tools.test_shipped_links` (5 OK), `check_instruction_text.py` and the append-only check all exit 0. Step-7 checks: `check_wiring.py` (also `--since FORK`), `check_routing_static.py`, `check_layering.py`,
  `tests.tools.test_shipped_links` (5 tests OK), `check_instruction_text.py` (no findings), append-only check of
  `CHANGELOG.md`/`VALIDATION.md`: all pass. Not applicable (no file of that kind changed): capability map, reference
  inventory, skill scripts, sci-fix ledger, shipped-Python path-join check.

## Independent review

Step 8 (orchestrator, 2026-12-07): a fresh-context reviewer checked every repository fact (all true) and validated the
schema proposals with the repository engine; verdict "not ready to confirm until 1–9 are fixed". Design revision 2
handles all 15 findings; both schema blocks of revision 2 were re-validated with `contracts/schema.py` (the overlay
accepts a full item and refuses `action: user-override`; the extended `tool_contract.json` validates the §3.1 example
inside an existing contract; no keyword outside `SUPPORTED_KEYWORDS`).

| # | Finding | Disposition |
|---|---|---|
| 1 | Override + justification not held; one `action` cannot record override and what followed | Fixed: `user-override` removed from `ledger_actions` (5 values); override is the `override` attribute (`kind` threshold/assumption, justification); gate `gate.ledger_fail_open` holds any `result: fail` unless `calibrated`/`method-switched`/`warned`; deviation from spec asked as Q12 (design §3.6, §5, §8.1) |
| 2 | Shared conditions opt-in, spec says all methods | Fixed: `shared` is a required object addressing all three (applies, or not with reason); `tool.shared_unaddressed`; T12 (§3.1, §3.4, §4) |
| 3 | `ensemble-consistency` circular | Fixed: checks the generated toys' auxiliary observables and generation point per kind (`toy_ensemble.run` generate callback extended); limitation stated; metamorphic test over the four kinds; `not-checked` for user generators (§4) |
| 4 | hep-review link unresolvable (obligations are in the plan) | Fixed: `review` binds record and plan (ref, SHA-256) and `answer_id`; approval rules stated (types submission/verification/adjudication, tier ≥ R1, verdict `supported`); Q15 (§8.3) |
| 5 | Core reading `contracts/` breaks layering; tool_id/file name mix-up | Fixed: generated core-side table `core/stats/applicability_table.json` from `tools/build_applicability_table.py` with `--check`; table keyed by entry path and operation; layering exception kept only as the rejected alternative; example names corrected (§3.1, §4) |
| 6 | `tool.cap_mismatch` not checkable; caps stay duplicated | Fixed: check dropped with the reasons; limits move into the declaration (`ctx.cap`) per operation; T13 tests each limit at limit and limit + 1 (§3.4, §4, §11) |
| 7 | §8 deviation without a question; four-part wording dropped; `experimental` not placed | Fixed: Q11 added; the hep-statistics rule quotes the four-part test set; `experimental` placed at or below grade 3 and excluded from grade 4+ (§7) |
| 8 | New sticky labels reach hep-detector imports | Fixed: side effects listed (four scripts), labels appended at the end of `STICKY_STATUSES` to keep the order, hep-detector label tests in T10, §10 row and Q13 (A4 #2) |
| 9 | D7 exemption trusts a self-declared item | Fixed: exemption needs `result: pass` and an `evidence_ref` (ref, SHA-256) the gate resolves; mismatch `failed`, unresolvable `unresolved` (§6, §8.1) |
| 10 | Hash mismatches should be `failed` | Fixed: `gate.ledger_review_hash_mismatch`, `gate.ledger_evidence_hash_mismatch` and the decision-record mismatch are `failed` (§8.1) |
| 11 | T8 disjointness from `RUN_STATUSES` cannot hold | Fixed: disjointness limited to the genuinely new values; `fail`/`pass` stated as exceptions (§2, T8) |
| 12 | Inconsistencies (a)–(d) | Fixed: (a) Davies `route_to` lives in `shared.davies`; (b) emptiness rule identical in §3.3 and §3.4; (c) calibrate-done row is `result: fail` only, `stats.ledger_calibrated` requires fail/inconclusive; (d) one reason `gate.ledger_fail_open` whose message names the case |
| 13 | Opaque NLL, L5 pitfalls, cross-tool routes, assumption overrides | Fixed: `optional` model-spec items (listed, not blocking; Q14); L5 tools get contracts, guidance-only pitfalls have no ledger; `route_to` restricted to the same entry, executed in-process (`tool.route_not_executable`); override `kind: assumption` with `holds` (§3.6, §4, §5) |
| 14 | Other `--allow-plugin` users; hard-coded 3.31.0; non-statistical-result tools | Fixed: hep-detector and hep-measurement users named (Q5); version stated as "the version R6b releases with" (header note); stdout-only ledger for other artifact types stated (§5.1) |
| 15 | Q1 user-visible impact | Fixed: §8.4 and Q1 state that every passing statistical-result in users' projects becomes `unresolved`; CHANGELOG announcement recommended |

Step 9 (documentation): design-only package; the A3.1 checklist items do not apply (no script, reference, schema,
capability-map row, registry entry or shipped file changed). The two files are development records under `docs/dev/`
(left out of the upload package); no CHANGELOG or VALIDATION entry, since nothing shipped changed. The shipped
documentation (`references/applicability.md`, `docs/capability-matrix.md` status words, CHANGELOG) is R6b's.

## Step 0 default tools

## Test timings and optional modules

None (no test modules added).

## Deferred metamorphic tests

None (no executable behavior).

## Batch runs

None.

## Open issues

Coordination (user, 2026-12-07, relayed by the orchestrating agent): "accept all coordination recommendations" —
pre-approves the contract outlines (`core.json`, `tool_contract.json` 1.2.0, the ledger overlay, `validate.py`,
`registry.py`), the contracts minor and `CORE_VERSION` bumps, hep-computing code `core/status.py` within the outline,
cross-skill appends and links, and additive output changes with a CHANGELOG entry. Then "auto continue with your
recommendation".

Decided by recommendation (user, 2026-12-07: auto continue with your recommendation); design §12, revision 2:
- Q0: approve the §10 changes as designed (pre-approved outline); owners to consult: hep-computing for `core.json` and
  `core/status.py`, the maintainer for `tool_contract.json`, `validate.py`, `registry.py` (no named owner).
- Q1: (a) `gate.ledger_missing` applies to all statistical-results; the user-visible change is announced in the
  CHANGELOG by R6b.
- Q2: pre-approved only the changes that turn a §7.4 wrong `ok` without warning into `failed`, `incomplete` or a
  warning; any other behavior change of the 10 tools is listed by R6b in step 5 and asked.
- Q3: both labels sticky, appended to `STICKY_STATUSES`, with the evidence-verified producer exemption.
- Q4: flip-flopping on existing tools records `not-checked` and holds the gate; no route to FC.
- Q5: `--allow-plugin` is not labeled in R6b; left to R8 (CRFLUX-R3 closure first).
- Q6: approve the additive output changes (`assumption_ledger`, `warnings`, `ledger_summary`, the `result_artifact.py`
  fit-status rule for calibrate-not-done), with a CHANGELOG entry.
- Q7: `inconclusive` + `warned` holds the gate.
- Q8: `validated_by` are provenance strings; no `.gitattributes` change.
- Q9: a prediction's `validity_domain` is not read in phase 2.
- Q10: decision-record category `other`; binding by ref and SHA-256.
- Q11: the R6 condition on `tested-in-declared-environment` is a hep-statistics rule (capability matrix and test);
  `robust`, `benchmarked` go into `core.json`.
- Q12: user override is the `override` attribute; `ledger_actions` has five values.
- Q13: approved under the pre-approved cross-skill outline as an additive label set: the two labels are appended to
  `STICKY_STATUSES`; the hep-detector scripts that import it (`calibration_solver.py`, `calorimeter_resolution.py`,
  `alignment_solver.py`, `calorimeter_cluster_shapes.py`) are not edited and carry the new labels as sticky; their
  label tests run in R6b (T10).
- Q14: which model-spec checks are `optional` in opaque mode is decided with R1a/R1b; only checks the method does not
  need; every applicability condition of a method blocks.
- Q15: approve the gate's hep-review approval rules (types submission/verification/adjudication, tier R1 or higher,
  verdict `supported`, record and plan hashes), using `contracts/hep_review.py` checks where they exist.

Not decided (flag): nothing in this design needs a new dependency package or a network install (the checker, the
table generator and all gate rules are standard library; hypothesis is already in `requirements-test.txt`).
