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
- Campaigns after the step-8 review (VALIDATION HEPSTATS-R6B-CAMPAIGNS): static-fork = static-head2 (30 pass, 0 fail,
  2 skip, no check differs); units-fork 208/208 modules OK (3750 tests); units-head2 209/210 (3804 tests): every module
  common to both agrees in test count and status except `tests.contracts.test_reconstruction_old_recipes` (3
  failures, HEAD only), and the two R6b modules pass (18 and 36 tests). Cause: the old-recipe comparison classifies
  every tool contract file and did not know the six new contracts. Fix acb946c64 names them in `LATER_CONTRACTS`
  (no re-recording; no old contract changed); the module passes on the login node. The only code change after
  ac1cd854a is that test file, so static-final (R6b-static-final-9) runs at acb946c64; the unit modules need no rerun
  beyond that module (login node).

## Independent review
Step 8, orchestrator review (fresh context; scratch cmp.py, indep.py, mut.py, gate.py; 15 code mutations, 8 survived
the tests at 3819630f9). Nothing blocking; D8 (hub) accepted, D2 not accepted. Findings and resolutions (fix commit
ac1cd854a):
1. D2 not accepted: `shape-limit` `asymptotic-counts` must be `calibrate`. Done: calibrate with
   `calibration_input: toys`; `--toys` (asymptotic_calibration at the limit) is the calibration (consistent or
   not-applicable: calibrated); `--cls-toys` (toy_cls) replaces the asymptotic limit whenever the calibration does not
   show it holds (method-switched to `toy_cls`); neither: incomplete, exit 3, `calibration-not-done`. D2 is withdrawn.
   Exit-code changes (CHANGELOG, bold): shape-limit below threshold without toys 0 → 3; shape-limit `--toys` with an
   unresolved (or inapplicable, without `--cls-toys`) calibration 0 → 3; profile-significance below threshold with an
   unresolved verdict 0 → 3 (item 5). Changed tests (intent kept): `test_result_artifact` (ok mapping now with
   `--toys 200`; uncalibrated run asserted incomplete; zero-exceedance case exit 3 `calibration-undecided`, typed
   bound still written), `test_cap_override_s7` (exit 3 accepted only with `calibration-not-done`),
   `test_applicability_tools.test_shape_limit`. Users: `core-stats-commands.md` and `applicability.md` say so.
2. Ensemble check circular (a resample, compared with itself). Done: `likelihood_limits.ToyRecord` is filled inside
   the real loops (`profile_significance`, `_cls_at` via `_cls_limit` for `profile_cls`, the `shape_limit` toy loop,
   `_toy_cls` when only `--cls-toys`); the first 50 toys at the first point a loop opens; the check compares them with
   the conditional point refitted independently (`_b_hat` for single-bin, `_shape_conditional` for shape; a failed
   refit gives no conditional point, so plug-in and conditional cannot be told apart there). `_toy_p1` feeds only
   `profile-limit`, which is not migrated (nothing recorded). `ensemble_sample_1` and `_shape_ensemble_sample` removed.
   Metamorphic test `test_the_real_toy_loops_are_checked`: removing the aux redraw inside the loop (`_aux1`,
   `_draw_aux` patched) or shifting the reported generation point fails the check through `main` (exit 1).
3. `gate.ledger_missing`: scope kept; the message names `skills/hep-statistics/references/applicability.md` and says
   `[]` is honest only for a tool without declared conditions; new end-to-end test: a 3.31 artifact without a ledger
   validates and is unresolved with only `gate.ledger_missing` (and passes with a ledger).
4. sbottom `artifact_validation.json` regenerated by re-running the validator and the gate over the committed
   artifacts (scratch `regen_sbottom.py`, the same calls as `run.py write_artifacts`); the pyhf run itself is not
   repeated (needs the pallet and 5000 toys; the artifacts do not change). Adds `gate.ledger_missing` and
   `ledger_summary`.
5. `_fire` calibrate: fails without a switch → result fail, action none, incomplete (`calibration-not-applied`);
   undecided → inconclusive, incomplete (`calibration-undecided`); `result_artifact.py` treats only these three
   calibration reasons as calibration-only (fit_status converged). A tool's own incomplete adds `run-incomplete` so
   failed toy fits are never hidden behind a calibration reason.
6. Checker edges: (a) `_RANK` includes refused; precedence refused > failed > incomplete > ok, tested over all 64
   orders; (b) NaN/inf fail true/false and threshold checks; (c) `ensemble_kinds` converts NumPy rows; (d) `holds:false`
   applied: the condition fails and its on_fail fires even when the check passes (documented in applicability.md).
7. covariance_fit: `CovFitError(message, condition=...)`; typed at the singular covariance, Hessian, EDM, active-set
   KKT, second-order boundary minimum, non-finite grid chi2 (`fit-converged`) and the grid edge (new refuse condition
   `grid-minimum-inside`); `REFUSAL_CONDITIONS` prefix matching removed. Other refusals (declared constraint not a
   null direction, ungated predictions, start outside the grid, model set) are input refusals without a declared
   condition: no ledger item, the error names them.
8. Tests for the surviving mutations: review `target_tier`, plan/record `context_id`, `plan_revision`, obligation key;
   label evidence without `sha256` or with an empty ref; shape-limit min(b) with mixed bins; threshold boundaries for
   the four ops and non-finite values; `_ledger_rules` version gate (3.31/3.30 get no `stats.ledger_*`); gof zero
   observed count; `test_profile_significance` asserts the seeded verdicts (consistent, inapplicable, unresolved).
9. T14: test constant `R4_FIRST_TEN` equals the R4.md list (parsed), the capability-matrix rows (two-way) and the
   declared operations; the matrix row is now `combine_measurements.py` as in R4 (a bare entry resolves to the script's
   single operation `combine`).
10. `sensitivity_and_gof.py`: no import-time `sys.path`/bytecode change (lazy `_applicability()`; test added).

## Test timings and optional modules
- `tests.core.test_applicability_tools`: about 5 s (login node); `tests.contracts.test_applicability_contracts`:
  about 0.5 s. Neither needs pyhf or ROOT.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| R6b-static-fork-1 | full | 6c25a9488 | static-fork | orchestrator | 8218416 | COMPLETED | | c0000 | 30 pass, 0 fail, 2 skip |
| R6b-units-fork-2 | pilot | 6c25a9488 | units-fork | orchestrator | 8218427_0 | COMPLETED | 0.2 | c0000 | 4/4 modules ok, 732 s, 175 MB RSS |
| R6b-static-head-3 | full | 3819630f9 | static-head | orchestrator | 8218487 | COMPLETED | | c0000 | 30 pass, 0 fail, 2 skip (pre-review commit, informational) |
| R6b-units-head-4 | pilot | 3819630f9 | units-head | closed before submission (superseded by units-head2) | | | | | |
| R6b-static-head2-5 | full | ac1cd854a | static-head2 | orchestrator | 8219190 | COMPLETED | | c0000 | 30 pass, 0 fail, 2 skip |
| R6b-units-head2-6 | pilot | ac1cd854a | units-head2 | orchestrator | 8219212 | COMPLETED | 0.2 | c0000 | 4/4 modules ok, 679 s, 157 MB RSS |
| R6b-units-fork-7 | full | 6c25a9488 | units-fork | orchestrator | 8219218 | COMPLETED (51/51) | | c0000-c0051 | with the pilot: 208/208 modules ok, 3750 tests, 0 failed or timed out |
| R6b-units-head2-8 | full | ac1cd854a | units-head2 | orchestrator | 8219425 | COMPLETED (52/52) | | c0000-c0052 (merged) | with the pilot: 209/210 modules ok, 3804 tests; test_reconstruction_old_recipes failed (fixed in acb946c64) |
| R6b-static-final-9 | full | acb946c64 | static-final | orchestrator | 8219569 | COMPLETED | | c0000 | 30 pass, 0 fail, 2 skip; no check differs from static-fork |

## Open issues
- R1b conflict: R6b moved every fixture/template `contract_version` 3.31.0 → 3.32.0 (about 160 files, the same lines
  R1b moves to 3.33.0) and edited `contracts/__init__.py` history and `contracts/vocab/core.json`; integrate R6b first,
  then R1b re-runs its version move.
- D2 (shape-limit warn instead of calibrate) and D8 (hub instead of a Resources row) need the orchestrator's/user's
  acceptance; both are one-line switches.
- Committed example outputs that embed a gate report (`examples/stats-benchmarks/published-likelihood-sbottom`) now
  gain `gate.ledger_missing` in their reasons; the static-head campaign shows whether a regeneration is needed.
- After the step-8 review: D2 withdrawn (item 1), D8 accepted; the sbottom example output is regenerated (item 4).
  static-head-3 and units-head-4 test 3819630f9, before the review fixes; static-head2 and units-head2 test the fix
  commit and supersede them for the verdict.
- Static comparison (A9.6): static-fork (6c25a9488, job 8218416) and static-head2 (ac1cd854a, job 8219190) agree
  check by check: 32 checks, 30 pass, 0 fail, 2 skip in both (skipped: `claude-plugin-validate`, `codex-plugin-load`,
  hosts not installed on the batch node); no check differs. static-head (3819630f9, pre-review, job 8218487) is the
  same, informational only. No static regression from R6b.
- units-fork pilot c0000 (the four longest modules): 4/4 ok, 732 s, 175 MB; the full request R6b-units-fork-7 keeps
  1 CPU, 2000 MB, 1 h for the remaining 51 chunks (the pilot chunk is the longest by construction).
- units-fork baseline (A9.6), 52 chunks (pilot 8218427, full 8219218), all done in one attempt: 208/208 modules ok,
  3750 tests, no failure, error or timeout (expected failures and skips only, as the module logs show); longest
  chunk 732 s, max RSS 179 MB. This is the per-module baseline for units-head2.
- units-head2 pilot c0000: 4/4 ok, 679 s, 157 MB; the full request R6b-units-head2-8 (c0001-c0052) keeps 1 CPU,
  2000 MB, 1 h, throttle 50.
- static-fork, static-head, static-head2 and units-head are closed in the ledger and their run worktrees removed by
  the orchestrator; the records stay in the campaign folders.
- Integration order (step 10): R6b integrates before R1b; R1b then re-runs its contract version move to 3.33.0.
- static-final (acb946c64, job 8219569) equals static-fork check by check (30 pass, 0 fail, 2 skip). Status:
  done-ready-for-review.
