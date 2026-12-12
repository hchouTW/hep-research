# SEL-4 Statistics of cut optimization

- Spec: Part B §6.6 SEL-4 (A5.2 row 3.2, P1; dependencies R6b, R10b, INF-2, UNC-4, all merged; coordination
  `core/blinding` (hep-computing), pre-approved Q2)
- Branch / FORK: hepstats/sel-4 / 36fc8afc66af203268240c57014c9d06af26c0ae (hepstats/integration after R3a)
- Status: in progress (steps 2-7)

## Current state check
- Search commands (worktree at FORK): `rg -n -i 's/sqrt\(b\)|s/√b|s_over_sqrt|sqrt\(s ?\+ ?b\)|punzi|cut.optimi|optimization.bias|held.out|k.fold|plateau' --type py -g '!docs/dev/**' -g '!tests/**'`;
  `git grep -n optimization-biased`; `rg -n -i 'working.point|figure.of.merit' --type py skills`; `grep -n` of
  `global_significance.py`, `expected_bands.py`, `sensitivity_and_gof.py`, `core/blinding/*.py`, `contracts/cutflow.py`,
  `core/stats/applicability.py`, `contracts/validate.py` (`_label_evidenced`, `gate.optimization_biased`).
- Existing implementations found:
  - Rules: hep-measurement `references/analysis-design.md:50` "Selection optimization without bias" (s/sqrt(s+b),
    Asimov Z, Punzi, optimize on samples not measured, cross-fitting/k-fold, fix the outcome). As the spec says.
  - Full-procedure calibration: `skills/hep-statistics/scripts/global_significance.py:1-24` (choice among selection
    variants inside every toy; binomial thinning keeps nested variants correlated). As the spec says.
  - Figures of merit: `sensitivity_and_gof.py:111` `z_asimov` (eq. 97 and the Cowan 2012 Poisson-auxiliary form);
    `expected_bands.py:558` `punzi_fom`, `:207` `exact_band` (median expected CLs limit, known b), and
    `core/stats/poisson_diagnostics.py:418` `cls_limit` (with sigma_b). No cutflow-specific FOM or optimization tool
    anywhere; the "held-out"/"k-fold" hits are hep-ml training splits (`train_bdt.py`, `check_surrogate_domain.py`,
    `domain_shift_report.py`), not cut evaluation. As the spec says ("partial").
  - Label: R6b already registered `optimization-biased` (`contracts/vocab/core.json:54`, `core/status.py:50`,
    sticky in `STICKY_STATUSES`, gate rule `gate.optimization_biased` at `contracts/validate.py:3063`, dropped only
    with a ledger item `optimization-bias` with an `evidence_ref`, `_label_evidenced` at `:232`;
    `core/stats/applicability.py` accepts `--applicability` evidence `{"for": "optimization-bias"}`). Nothing produced
    the label yet (R6a-design §6: "Set by SEL-4 tools"), and `result_artifact.py build` carried only
    `component_label`, not this label.
  - Blinding: `core/blinding/blinding.py` (masks, seal, scans, `load_project_blinding`), `transforms.py`, `residual.py`;
    no check of which samples an optimization read.
  - Inputs: `cutflow/1` (R10b) `contracts/cutflow.py read_cutflow` (view with `entry`, `totals`; masked entries with
    reason `blinded`; event tables with predicate or cumulative flags, `weight_column`, `step_weight_columns`,
    `key_columns`); sample kinds data/mc/published and `process_role` signal/background/other.
- Differences from the spec's "Current state": none in substance. Repository facts that shape the design:
  `contracts/tool_contract.py` allows `route_to` only to another operation of the same contract and no route cycle,
  so the s/sqrt(b) route needs its own operation; the gate needs the evidence of `optimization-bias` to be a
  validating artifact (`_gate_ledger`, strict validation), so the evidence is the holdout or calibrate output written by
  `result_artifact.py`.

## Scope
As specified, with one placement deviation (coordination, not a change of content), as SEL-3 recorded:
- **Own script instead of the `optimize` subcommand of `cutflow_stats.py`.** SEL-2 creates `cutflow_stats.py`, its
  contract and `references/cutflow-statistics.md` in parallel from the same FORK; a second creation is an add/add
  conflict (A4 #9). SEL-4 ships `skills/hep-statistics/scripts/cutflow_optimize.py` (tool contract
  `cutflow_optimize.json`), and its command reference is a new section of `core-stats-commands.md`. Follow-up after
  integration (orchestrator): an `optimize` dispatch in `cutflow_stats.py` and a link from `cutflow-statistics.md`, if
  wanted. Recorded as a deviation from the spec's file layout (A6.1 #1).
- `core/blinding`: one new advisory module `core/blinding/optimization.py` (pre-approved Q2 outline "core/blinding
  (SEL-4)"); no change to existing blinding code.
- `result_artifact.py`: one additive line carrying the label (Q6: additive output change, CHANGELOG entry).
- hep-measurement `analysis-design.md`: one appended paragraph with a link (Q4).
- No contract schema or version change; no SKILL.md or core-stats-guide.md edit (quick load unchanged).

## Design
Files:
- `skills/hep-statistics/scripts/cutflow_optimize.py` (NumPy, lazy; `--help` without it). Candidates are steps of a
  `cutflow/1` document (`--candidates`, scan order); signal and background samples by `process_role` (mc) or
  `--signal`/`--background`; `--data-sample` adds data counts as a data-driven background.
  - `scan`: s, b (sum of `sumw`, MC variance sum of `sumw2`) per candidate; s/sqrt(b), s/sqrt(s+b), Z_A
    (`sensitivity_and_gof.z_asimov`, `--sigma-b-rel` gives sigma_b = rel b), Punzi (`expected_bands.punzi_fom`, eps =
    s / s at `--efficiency-denominator`, default root), median expected CLs limit on mu (`expected_bands.exact_band`
    median / s for known b; `poisson_diagnostics.cls_limit` with sigma_b; null with a reason above b = 200); MC errors by
    the delta method (central differences). Choice by `--fom` (default asimov-z), `--smooth W` running mean,
    plateau within `--plateau` (default 0.95), `--choose best|plateau`. Two or more candidates (or
    `--optimized-elsewhere`): `optimization_label: optimization-biased` unless an `optimization-bias` evidence item is
    attached.
  - `scan-s-over-sqrt-b`: choice by s/sqrt(b); routes in-process to `scan` with asimov-z.
  - `holdout`: folds = sha256(split_seed, event key)[:8] mod K; for each evaluated fold j, the choice on the other
    folds (yields x K/(K-1)) evaluated on fold j (x K). `--single-split` evaluates fold 0 only. Mean over folds;
    same-sample value beside.
  - `calibrate`: Poisson(1) bootstrap of the event tables (PCG64(seed)), the choice repeated per replicate; bias of
    Q = mean of Q_r(c_r) - Q(c_r) for the FOM, s and b, subtracted from the same-sample value; choice counts and the
    16/50/84% quantiles of the chosen index (location of the optimum).
  - Blinding: `core/blinding/optimization.py check_optimization_inputs(samples, blinded_steps, policy)`: data read in a
    step masked as blinded in any data sample (and below it) or listed in `--project`'s blinding block -> fail -> the
    tool's run status `refused`, exit 1 (advisory check honoured; not an applicability condition, §3.5); data without
    any policy information -> incomplete -> ledger warning.
- `contracts/tool_contracts/cutflow_optimize.json` (1.2.0): operations `scan`, `scan-s-over-sqrt-b`, `holdout`,
  `calibrate`; `core/stats/applicability_table.json` regenerated (`tools/build_applicability_table.py`).
- `skills/hep-statistics/scripts/result_artifact.py`: carries `optimization_label` as the artifact label.

Applicability conditions (all thresholds `[Proposal]`, overridable):

| Operation | Condition | Check | on_fail |
|---|---|---|---|
| scan, scan-s-over-sqrt-b | `optimization-samples` | only simulation, or data judged control-region | warn |
| scan, scan-s-over-sqrt-b | `fom-mc-precision` | relative MC error of the FOM at the choice <= 0.1 | warn |
| scan, scan-s-over-sqrt-b | `background-mc-events` | Kish effective background MC events at the choice >= 10 | warn |
| scan, scan-s-over-sqrt-b | `optimization-bias-calibrated` | evidence attached (only when a choice was made) | warn (+ label) |
| scan-s-over-sqrt-b | `s-over-sqrt-b-background` | min b over candidates >= 10 | route to scan |
| scan-s-over-sqrt-b | `s-over-sqrt-b-signal-fraction` | max s/b over candidates <= 0.1 | route to scan |
| holdout | `optimization-samples`, `fold-background-mc-events` (>= 10) | | warn |
| calibrate | `optimization-samples`, `bootstrap-replicates` (>= 1000), `replicates-defined` (undefined fraction <= 0) | | warn |

Shared conditions: none apply (reasons in the contract: no p-value, no model ensemble, no interval).
Ledger items: the conditions above; `optimization-bias` (user evidence with `evidence_ref`) lifts the label.

Test plan (§7.1): oracles (closed forms, UNC-4 backends, hand-computed folds), coverage of the acceptance (study
below; a small non-claiming toy check in the fast tier), negative benchmarks (rejected, refused, incomplete), label
and ledger propagation (`result_artifact.build` then `publication_gate`, sticky `status.not_propagated`, evidence
lifting the label, wrong hash fails); metamorphic (candidate order, luminosity scaling) and property tests (FOM
orderings, fold partition), in the package's own module (P1; T1 integrated; no §7.3 transformation key covers cut
choice, so no case module is registered in `tests/core/metamorphic.py`).

Acceptance and tiers (A9.6): the s/sqrt(b) overstatement is a committed fast test. "Bias of same-sample optimization
measured in toys, held-out has no bias" is the pre-registered study
`docs/dev/hep-statistics-plan/studies/SEL-4/optimization_bias.prereg.json` (4000 toys, seed 202647000, one chunk of
about 60 s from the login micro-benchmark: 50 toys in 0.73 s with seed 999, timing only): R1 agreement rule on the
relative differences of the held-out (K = 2) and K-fold (K = 5) signal efficiency and background yield against the
exact truth (m = 4, power tolerance 0.02 relative, beta = 0.2 — both rules of Part B R2, applied unchanged); same-sample
biases and every Z_A difference reported (Z_A keeps a plug-in bias of about +0.46% even at a fixed cut, so it is not
tested). Campaign: MODE=study, ITEMS=4000, CHUNK=4000, SEED=202647000, S6 pilot resources (its own pilot).

## Verification
- Baseline: (static campaign at FORK, see Batch runs)
- Tests: `tests/skills/hep_statistics/test_cutflow_optimize.py` (login node, lrun): Oracles, Operations,
  NegativeBenchmarks, LabelAndLedgerPropagation, MetamorphicAndProperties, BlindingCheck: 30 tests OK in 7.0 s.
- Local reader runs before freezing (login node, lrun, 2026-12-11): the full new module, 32 tests OK in 4.95 s
  (including SmallToyCheck, seeds 1001 and 2002, outside the study stream); test_reconstruction_old_recipes,
  test_applicability_contracts, test_applicability_tools, test_gate_adversarial, test_trace, the five blinding
  modules, test_routing_tables, test_capability_map, test_reference_inventory, test_reference_links: 221 tests OK in
  185.5 s; test_result_artifact, test_cli_contract, test_intervals_studies, test_skill_scripts, test_cosmic_ray_flux,
  test_input_inspector, test_documented_output_claims, test_doc_consistency, test_cli_robustness: 286 tests OK
  (1 skipped) in 429.9 s.
- Step-7 tool checks (login node, at the HEAD working tree): check_routing_static ok; reference_inventory --check
  pass (size warnings only, unchanged in kind); capability_map --check no errors, not stale; skill_scripts --check up
  to date; check_wiring --since FORK no new gaps; insert_interpreter_guard --check 245 scripts, 0 changed;
  check_naming no baseline growth. CHANGELOG numstat 19 added, 0 deleted; VALIDATION.md not changed yet (the study
  result is appended after the campaign); no sci-fix ledger change.
- Full checks: static-fork / static-head and units-fork / units-head campaigns (Batch runs).

## Independent review

## Step 0 default tools

## Test timings and optional modules
- `tests.skills.hep_statistics.test_cutflow_optimize`: (measured below). No pyhf or ROOT.

## Deferred metamorphic tests
None (added in the package's own test module).

## Batch runs
Targeted-modules list (approver item 7; same list at FORK and HEAD): `$HUB/.hepstats/SEL-4/modlist.final.tsv`, 701
modules, produced by `$HUB/.hepstats/SEL-4/modlist2.py` (SEL-2's v2 rule script with the folder-loader target
`contracts/tool_contracts/cutflow_optimize.json`) over `git diff --name-only FORK HEAD`:
- class 1 (54): path, file-name, stem, dotted and joined-path readers of a changed file (e.g. test_result_artifact,
  test_cli_robustness, test_cli_contract, test_no_bytecode, test_reconstruction_old_recipes, test_capability_map);
- class 2 (594): static import closure (AST imports, string `.py` and dotted literals, sys.path-added packages,
  package `__init__` files) reaching a changed .py or a reader of a changed data file; regenerating
  `applicability_table.json` makes every closure through `core/stats/applicability.py` class 1/2 (rule (a) of
  2026-12-08), and `tool_contracts` folder loaders (`contracts/design.py Registry()`, `recipe_semantics`) are readers;
- class 3 (51): whole-tree scanners and globs (36), skill-folder iterators (2), `--help` runners (9), the fixed
  brief-common list (4 not otherwise selected), the earlier list (`tests.core.test_intervals_studies`);
- added by hand: `tests.tools.test_measure_entrypoints_budget` (measures skill entry points; no static edge found).
Excluded (185, `$HUB/.hepstats/SEL-4/modlist2.excluded.tsv`): 66 test modules of registered profiles in hyphenated
folders (covered by the static campaigns' profile-tests checks at FORK and HEAD, ruling 2026-12-07) and 119 with no
edge. Every excluded module containing `sys.path.insert` or `import_module(` was read: their inserted paths (ROOT,
fixture folders, single skills' scripts folders) are resolved by the closure analysis, and none reaches a changed
file. `tests.skills.hep_statistics.test_cutflow_optimize` is new: it fails to import at FORK by construction.
Chunks: 35 modules (21 chunks; pessimistic per-module-max sum at most 1513 s per chunk from SEL-2's timing summary),
slow modules test_cli_robustness, test_tool_contract, test_no_bytecode, test_cr_propagation, test_model_comparison,
test_batch_privacy one per chunk (chunks 0-5); `--list` one `+`-joined token (`$HUB/.hepstats/SEL-4/list.token`),
dry-run argparse proof per chunk range (`argproof.py`).

Campaigns prepared 2026-12-11 (block 5, then `add_exclude_wn10.sh`: the 8-node exclude list; the plain block-5
requests are superseded): `static-fork` (FORK, check, request SEL-4-static-fork-2), `static-head` (f588dd214, check,
SEL-4-static-head-6), `units-fork` (FORK, 701 modules in 21 chunks of 35, 1 CPU, 2000 MB, 01:00:00, throttle 12,
pilot SEL-4-units-fork-4), `units-head` (f588dd214, same list token and resources, pilot SEL-4-units-head-8),
`optimization-bias` (f588dd214, study, 4000 toys in one chunk at the S6 pilot resources 1 CPU, 2000 MB, 01:00:00,
seed 202647000; its own pilot, SEL-4-optimization-bias-10). Superseded: SEL-4-static-fork-1, SEL-4-units-fork-3,
SEL-4-static-head-5, SEL-4-units-head-7, SEL-4-optimization-bias-9. Argparse dry-run proofs: 21 chunks, 701 modules
covered exactly once at FORK and HEAD, module timeout 1800 s (`$HUB/.hepstats/SEL-4/argproof.units-*.json`). Seed base
202647000 is used by no other prereg on the integration or any package branch (checked by `git grep` over the
branches' `*.prereg.json`).

Approver result (A9.5, 2026-12-11): static-fork-2, static-head-6 and optimization-bias-10 approved; units-fork-4 and
units-head-8 rejected on item 5 (timing: SEL-2's timing summary understated modules, so chunks c0000, c0001, c0003,
c0004 (model_comparison 600 s, unbinned_fit 600 s, simcal_pooling 541 s: 3180 s), c0013, c0017, c0018, c0019 held
more than one module over 300 s). Both withdrawn. Re-frozen with the same 701-module list: every module counted at its
maximum over all sources (the approver's `max.json`; the two modules absent from it at 30 s (test_cutflow_optimize,
measured 5 s) and 120 s (test_measure_entrypoints_budget)), 30 modules over 300 s placed one per chunk first, the rest
greedily (`$HUB/.hepstats/SEL-4/order3.py`, token `list2.token`): 31 chunks of 23, at most one module over 300 s per
chunk, estimated maximum chunk 1316 s. `units-fork2` (FORK, pilot SEL-4-units-fork2-12) and `units-head2` (f588dd214,
pilot SEL-4-units-head2-14), pilot chunk c0000, 1 CPU, 2000 MB, 01:00:00, throttle 12, 8-node exclude list;
superseded plain requests SEL-4-units-fork2-11 and SEL-4-units-head2-13. Argparse proofs: 31 chunks, 701 modules
covered exactly once at FORK and HEAD. Orchestrator on the rule-basis question: applying Part B R2 unchanged is not a
new rule (step 8 to confirm).

Orchestrator 2026-12-11: optimization-bias-10 (study, f588dd214) and units-fork2-12 (FORK) SUBMITTED; static-fork-2
submitted earlier. static-head-6 and units-head2-14 (pin f588dd214) withdrawn after the step-8 r1 fixes below; the
HEAD side is re-frozen at the fix commit (static-head2, units-head3; ids in resume.json and the next record commit).

## Step-8 r1 fixes (verdict ACCEPT-CONDITIONAL, no B findings; review in $HUB/.hepstats/tmp/review-SEL-4/review-r1.md)
None of them touches `_fom_vector`, `fold_ids` or `holdout_core`, which the submitted study uses (the study script
and prereg are unchanged).
- C0 calibrate: option (b). The plain bootstrap optimism is kept and called approximate and under-correcting in the
  docstring, command reference, README, skill-scripts, capability matrix, analysis-design link and CHANGELOG (new
  entry); output `evaluation: bootstrap-calibrated (approximate)` and `bias_estimator`. Its output is no longer
  accepted as evidence: `scan` now verifies an `optimization-bias` evidence ref (also N1): the file (relative to the
  `--applicability` file's folder, else the working directory) must match the sha256 and be a `holdout` output (raw
  or the artifact written from it, identified through its `optimization-samples` ledger evidence, which now carries
  `operation`, `cutflow_id` and `candidates`) of the same cutflow_id and candidates; otherwise exit 2. Test
  `test_only_a_matching_holdout_lifts_the_label` (calibrate artifact, raw calibrate, holdout of 3 candidates, junk:
  rejected; raw matching holdout: accepted).
- C1 blinding: `check_optimization_inputs` now judges a step only if it is in the step-level blinded list (from the
  cutflow's masking; a non-empty list judges the other steps not blinded, as before), or the policy's `blinded` IDs
  name it (then blinded). Policy IDs naming no step and `regions` judge nothing (`policy_unmatched`,
  `regions_not_evaluated`, NOT_CHECKED entry), so the reviewer's `blind-obsproj` probe is now incomplete (warned), not
  pass. Tests: `test_data_in_control_steps` (both policies warned; cutflow masking of later steps passes),
  `BlindingCheck.test_statuses`.
- C2: event-table read errors (OSError, decode, CSV, missing columns) are `event-table-unreadable` (incomplete, exit
  3); `punzi` with no positive signal at the denominator is `signal-efficiency-undefined` (exit 3) before the cores
  run; `main` maps any other exception to exit 3 (`incomplete_reasons: internal-error`). Tests
  `test_unreadable_event_table_is_incomplete`, `test_punzi_without_signal_is_incomplete`,
  `test_internal_error_is_never_exit_1`.
- C3: `efficiency_variance`: binomial form [(1-eps)^2 sumw2_pass + eps^2 sumw2_fail]/W^2 with sumw2_fail =
  sumw2(denominator) - sumw2(candidate); fixed-denominator fallback when that is negative (weights changed), named in
  `signal_efficiency_error_form`. Punzi error through eps. Test `test_efficiency_error_is_binomial` (eps 0.7, N 100:
  sqrt(0.21/100)).
- C4: noted for the verdict: report the same-sample biases with their z and the realized "no bias" bounds
  (z sigma_comb per test), not the 2% power tolerance; the prereg is not edited.
- N2, N3, N4: documented (fold_keys output; procedure performance at (K-1)/K training size; Z_A plug-in bias in the
  calibrate bias). N5: the LATER_CONTRACTS and MISSING_FILE_ARGS lines moved to the ends of their series. N6: left.

## Study optimization_bias: result (collected 2026-12-11 03:40Z)
Campaign optimization-bias, request SEL-4-optimization-bias-10 at f588dd214 (study files unchanged since 49e69e4b7),
one chunk c0000 = all 4000 toys, the whole pre-registered study (no further chunks). Ran on hpa-wn14 02:34:51Z to
02:35:21Z (30 s), exit 0. Content scan: no NUL bytes, valid JSON, no font error. 2-h ceph rule: `sacctmgr show event`
has no event for hpa-wn14 since 2026-12-11T00:00 as of 03:40Z (window closes 04:35:21Z; recheck before using it in
VALIDATION). Verdict (`optimization_bias.py verdict`, merged = the chunk's result): **pass**, z_{1-0.05/8} = 2.4977;
power condition holds for all four tests.

| test (agreement, m = 4) | mean r | sigma_comb | bound z sigma_comb | pass |
|---|---|---|---|---|
| held_out:eff | -0.00016 | 0.00101 | 0.00251 | yes |
| held_out:b | +0.00222 | 0.00171 | 0.00428 | yes |
| kfold:eff | -0.00040 | 0.00050 | 0.00126 | yes |
| kfold:b | +0.00001 | 0.00122 | 0.00305 | yes |

Reported (review r1 C4: the measured same-sample bias with its z, beside the realized held-out bounds):
same_sample eff +0.881% (sigma 0.047%, z 18.7), b -1.917% (0.117%, z -16.4), Z_A +2.028% (0.076%, z 26.7);
held_out Z_A +0.287% (0.129%, z 2.2); kfold Z_A +1.066% (0.083%, z 12.8); fixed_cut eff -0.086% (z -0.9), b +0.119%
(z 0.7), Z_A +0.249% (z 2.0). Same-sample choices: indices 8-13 (44, 1062, 1986, 835, 72, 1); the true optimum is 10.
No undefined Z_A. What the claim is: in this model, the held-out (K = 2) and K-fold (K = 5) signal efficiency and
background yield have no bias detectable at the realized bounds (0.25% and 0.43% for held-out eff and b, 0.13% and
0.31% for K-fold), while the same-sample values are biased by +0.88% (eff) and -1.92% (b) at 16-19 sigma. The claim is
not "no bias up to 2%" (the power tolerance only sized the toy count). The held-out and K-fold Z_A values are biased
upward by the plug-in bias of the non-linear figure (the fixed-cut value at the true optimum shows +0.25% for a half
fold; K-fold evaluates on a fifth, about 33 background MC events at c = 2.5, so 3/8 Var(b)/b^2 is about 1.1%,
matching +1.07%); Z_A was reported, not tested, as pre-registered.

## Campaigns after the r1 fixes (2026-12-11)
- units-fork2 pilot c0000 (SEL-4-units-fork2-12, submitted by the orchestrator) collected: hpa-wn14, 02:04:58Z to
  02:10:46Z, 23 modules ok, 0 failed, 0 timed out; content scan clean (no NUL, valid JSON, every log ends OK/FAILED,
  no font error); no drain event for hpa-wn14 as of 03:40Z (window closes 04:10:46Z). Full request for c0001-c0030 at
  the pilot resources (1 CPU, 2000 MB, 01:00:00), throttle 12, exclude list: SEL-4-units-fork2-16 (plain
  SEL-4-units-fork2-15 superseded).
- optimization-bias: the single chunk is the whole study; no full request is needed.
- HEAD side re-frozen at 5ba313269 (the files changed against FORK are the same set as at f588dd214, so the 701-module
  list is unchanged): static-head2 SEL-4-static-head2-18 (full) and units-head3 pilot SEL-4-units-head3-20 (31 chunks
  of 23, pilot c0000, throttle 12, exclude list; argparse proof exact cover). Superseded plain requests -17 and -19;
  withdrawn SEL-4-static-head-6 and SEL-4-units-head2-14.
- Local reader rerun after the fixes (the same 21 modules as before plus test_cutflow_optimize) was still queued for
  a site lrun slot when the campaigns were frozen; the new module itself passed locally (37 tests OK in 10.4 s), and
  units-head3 runs all 701 modules.
- VALIDATION.md and the capability-matrix grade are left for step 10, so that the HEAD module list stays valid.

## Step-8 r2 fixes (verdict ACCEPT-CONDITIONAL, no B findings; review in $HUB/.hepstats/tmp/review-SEL-4-r2/review-r2.md)
Commit 6725974d2; `_fom_vector`, `fold_ids`, `holdout_core` and the study files unchanged (the verdict stands).
- C5: `_verify_bias_evidence` now also requires status ok and a numeric `held_out_fom` (raw output, or the artifact's
  `extension.results`), the same cutflow document (`cutflow_sha256` in the `optimization-samples` evidence, from the
  bytes of `--cutflow`) and the same choice procedure (`procedure`: fom, sigma_b_rel, punzi_a, choice rule (holdout:
  best without smoothing; a scan with `--smooth` or `--choose plateau` therefore does not match), efficiency
  denominator, signal, background and data sample names). Test `test_holdout_evidence_must_match_the_run`
  (incomplete raw and artifact, refused, other document with the same cutflow_id, other fom, other sigma_b_rel, a
  plateau scan: exit 2), and the accepted artifact case in `test_only_a_matching_holdout_lifts_the_label`.
- C6: `Problem.binomial_ok`: binomial form only where the denominator is on the candidate's path and no signal
  sample declares `weight_change` after it; otherwise fixed denominator, `signal_efficiency_error_form`
  `denominator-fixed (weight-change-on-path | denominator-not-ancestor)`. Test
  `test_efficiency_error_form_follows_the_cutflow`.
- C7: `blinding_check` and the `optimization-samples` evidence carry `policy_unmatched`, `regions_not_evaluated` and
  `not_checked`; test in `test_data_in_control_steps` (step-level masking plus a policy with `m_bb` and one region:
  pass, `["m_bb"]`, 1).
- N7 traceback to stderr; N8 documented (guards against mistakes, not forgery); N9 label and operation in the
  internal-error JSON. N10 left.
- Module: 39 tests OK in 21.9 s (login node, lrun).
- 2-h window of the study chunk (hpa-wn14, ended 02:35:21Z) rechecked at 05:09Z: no event for hpa-wn14 since
  2026-12-11T00:00, window closed; the chunk is not suspect.

## Campaigns after the r2 fixes (2026-12-11)
- units-fork2-16 (FORK full): c0001-c0020 completed (c0001 on hpa-wn14, c0002-c0020 on hpa-wn11, ended 05:00:29Z to
  05:07:25Z); c0021-c0030 failed within seconds on hpa-wn16 (drained ceph_write_problem 05:03:10Z), no outputs.
  Content scan of c0000-c0020 clean (no NUL, valid JSON, no font error; five logs end with test stdout after "OK" or
  "NO TESTS RAN", read, not truncated). Module failures at FORK: test_cutflow_optimize (absent at FORK, by
  construction) and test_multiple_testing (known flake). No event for hpa-wn11 or hpa-wn14 as of 05:12Z; their 2-h
  windows close by 07:07:25Z (recheck before use).
- Redo of c0021-c0030 as a new campaign at FORK: `units-fork2-redo2`, the same 218 modules (list2.token [483, 701),
  token `list2.redo21-30.token`), chunks of 23 (10 chunks; same config except campaign_dir), pilot c0000, throttle
  10, exclude list: pilot SEL-4-units-fork2-redo2-24 (plain -23 superseded). A first redo, units-fork2-redo (-21/-22),
  was frozen for c0020-c0029 from the orchestrator's numbering; c0020 had in fact completed and c0030 failed, so it
  is withdrawn.
- HEAD side re-frozen at 6725974d2 (changed-file set against FORK unchanged, so the 701 list holds): static-head3
  SEL-4-static-head3-26 (full), units-head4 pilot SEL-4-units-head4-28 (31 chunks, throttle 12, exclude list,
  argparse proof exact cover). Withdrawn: SEL-4-static-head2-18, SEL-4-units-head3-20. Superseded plain: -25, -27.

## Step-8 r3 fixes (verdict ACCEPT-CONDITIONAL, no B findings; review in $HUB/.hepstats/tmp/review-SEL-4-r3/review-r3.md)
`_fom_vector`, `fold_ids`, `holdout_core` and the study files unchanged (the verdict stands).
- C8: both guards. `_verify_bias_evidence` rejects a holdout with fewer than two candidates (it makes no choice), and
  `run_scan` rejects any `optimization-bias` evidence when `--optimized-elsewhere` is set (exit 2; the label stays).
  Test in `test_holdout_evidence_must_match_the_run` (single-candidate holdout attached to an `--optimized-elsewhere`
  scan: exit 2; without evidence: labelled; direct call on the single-candidate evidence: "single candidate").
  One sentence in `core-stats-commands.md` section 25.
- N11: section 25 and the docstring list the scans that always keep `optimization-biased` (`--optimized-elsewhere`,
  `--smooth`, `--choose plateau`, `--fom expected-limit`, unrouted `scan-s-over-sqrt-b`). `holdout` and `calibrate`
  now reject `--smooth` and `--choose plateau` (exit 2), tested with subtests.
- N12: one clause in section 25 and the docstring (the fixed-denominator form can understate the error when a few
  heavy failing events dominate). N13 left.
- Module: 39 tests OK in 19.0 s (login node, lrun).

## Campaigns after the r3 fixes (2026-12-11)
- static-head3-26 and units-head4-28 superseded by the C8 fix (not used). Changed-file set against FORK unchanged at
  f6e341478 (the 701 list holds). Re-frozen at f6e341478: static-head4 SEL-4-static-head4-30 (full), units-head5
  pilot SEL-4-units-head5-32 (list2.token, 31 chunks of 23, throttle 12, exclude list; argparse proof exact cover
  701/701). Superseded plain: -29, -31.
- units-fork2-redo2-24 approved and submitted (orchestrator).
- units-fork2 c0001-c0020 (hpa-wn14, hpa-wn11): no event as of 06:22Z; the 2-h windows close at 07:07:25Z (recheck
  before use).

## Step-8 r4 (verdict ACCEPT, no B or C findings; review in $HUB/.hepstats/tmp/review-SEL-4-r4/review-r4.md)
Code review complete. Notes recorded, no code change:
- N14 (informational): the "at least two" rule counts list entries, not effective choices. A two-candidate holdout
  with one candidate dominated in every fold lifts the label of a scan without `--optimized-elsewhere`. That is
  correct: the scan's own choice is equally degenerate. The external-choice route is closed by the
  `--optimized-elsewhere` rule. The `<2` check is defence in depth, unreachable from the CLI, and unit-tested
  directly.
- N15 (cosmetic): `holdout`/`calibrate` still accept `--plateau` silently. It is harmless, because it matters only
  with `--choose plateau`, which is now rejected.
- N16 (cosmetic): one line of `core-stats-commands.md` section 25 is 163 characters. The file already has 67 lines
  over 120, and no check enforces the width.

## Campaigns after r4 (2026-12-11)
- static-head4-30 and units-head5-32 were approved and queued. static-head4 c0000 (job 8357953_0, hpa-wn13, ended
  07:05:02Z) is SUSPECT: hpa-wn13 was drained for ceph_write_problem at 07:32:58Z, within 2 h. It is not used. Per
  the standing redo ruling, it is re-frozen as static-head5 at f6e341478 (full check, same command, exclude list): SEL-4-static-head5-36, plain -35 superseded.
- units-head5: no attempt yet (queued), so no chunk is on hpa-wn01, wn13 or wn23. None of our jobs other than
  8357953_0 is in `suspect-wn01-13-23-0733.txt`.
- units-fork2-redo2 pilot c0000 (job 8357984_0, hpa-wn20, 07:05:25Z-07:10:15Z) was collected: 23/23 modules OK, no
  timeouts. Content scan clean: valid JSON, no NUL bytes, no font error, 23 logs each with an OK line, and the
  stdout/stderr logs are empty. sinfo -R and sacctmgr show no event for hpa-wn20 at 07:21Z; its 2-h window closes
  at 09:10:15Z (recheck before use). Full request for c0001-c0009: SEL-4-units-fork2-redo2-34. It reuses the
  pilot's bundle, list, chunking (23), config, throttle 10 and exclude list. Plain -33 is superseded.
- units-fork2 c0001-c0020 (hpa-wn14, hpa-wn11): the windows closed at 07:07:25Z. At 07:21Z, sinfo -R lists neither
  node and sacctmgr has no event for them since 00:00Z, so the chunks are usable. The orchestrator closed the old
  units-fork2 campaign; its c0021-c0030 are redone by redo2.

## Ceph incident check (2026-12-11 10:24Z)
Rule: a chunk is suspect if (a) its node was drained within 2 h of its end, (b) it overlapped the 07:20-07:50Z
stall, or (c) its content shows NULs, truncation or subprocess timeouts. Drains: wn01, wn12, wn13, wn21, wn23,
wn24, wn30.
- units-fork2-redo2 pilot c0000 (hpa-wn20, 07:05:34Z-07:10:15Z): (a) no sinfo -R entry or sacctmgr event for wn20,
  and the window closed 09:10:15Z; (b) ended before 07:20Z; (c) 23/23 OK, 23 logs with an OK line, no NUL, no
  timeout or font error. Clean.
- units-head5 pilot c0000 (job 8358514_0, hpa-wn11, 07:50:18Z-07:56:51Z, 397 s, max RSS 492 MB): (a) no event for
  wn11, and the window closed 09:56:51Z; (b) started 18 s after the nominal 07:50Z stall end (borderline: no overlap
  by the stated times); (c) 23/23 OK, 23 logs with an OK line, no NUL, no timeout or font error; stdout and stderr
  logs empty. Valid.
- No other SEL-4 chunk has ended (redo2 c0001-c0009 queued; static-head5 not started). No redo campaign needed.
- units-head5 full request (c0001-c0030) frozen with the pilot's bundle, list2.token, 31 chunks of 23, config,
  throttle 12, resources 1 cpu / 2000 MB / 1 h (pilot: 397 s for an estimated 1316 s, 492 MB), and the exclude list.
  Timing recheck: at most one module over 300 s in every chunk, maximum estimated chunk 1316 s. Request
  SEL-4-units-head5-38 (plain -37 superseded).

## Step 10: FORK/HEAD comparison, naming fix, VALIDATION (2026-12-11 13:35Z)
- Collected: units-head5 (31 chunks, jobs 8358514 and 8360170, all on hpa-wn11, last end 11:47:29Z), units-fork2-redo2
  (10 chunks, jobs 8357984 and 8359034, hpa-wn20 and hpa-wn11, last end 10:54:38Z), static-head5 (job 8360080,
  hpa-wn11, 11:11:39Z-11:20:17Z). Incident rule: (a) no sinfo -R entry and no sacctmgr event for hpa-wn11, hpa-wn14
  or hpa-wn20 since 00:00Z as of 13:34Z; (b) no chunk overlaps 07:20-07:50Z (units-head5 c0000 started 07:50:18Z);
  (c) no NUL bytes, bad JSON, missing unittest status line or subprocess timeout. Latest window end: 13:47:29Z
  (units-head5, ended 11:47:29Z).
- Units, FORK (units-fork2 c0000-c0020 plus redo2 c0000-c0009) against HEAD f6e341478 (units-head5), 701 modules:
  HEAD 700 OK, FORK 698 OK. FORK-only failures: test_cutflow_optimize (absent at FORK) and test_multiple_testing (known
  flake). event-display test_page is NO TESTS RAN on both sides (unittest exit 5: the chunk counts it as failed, as
  in units-fork2 c0003 and units-head5 c0003). No regression.
- Static: static-fork 30 pass, 2 skip, 0 fail. static-head5 29 pass, 2 skip, 1 fail: the naming gate, 12 new findings,
  all in SEL-4 files (`_root` declared twice; `data`, `tmp` forbidden; `cf`, `ra` not in a vocabulary). The local
  step-7 checks did not include `tools/check_naming.py`. Fixed in 5a412349a by renaming identifiers only
  (`_plugin_root`, `Problem.data_samples`; tests `data_counts`, `scratch`, `cutflow`, `result_artifact`,
  `data_entry`). check_naming passes; test_cutflow_optimize, test_cli_robustness and test_reconstruction_old_recipes
  53 OK (lrun); the AST of the study functions is unchanged. The changed-file set against FORK is unchanged.
- VALIDATION section HEPSTATS-SEL4-CUT-OPTIMIZATION appended; capability-matrix grade unverified -> tested
  (acceptance study pass, VALIDATION reference). These are shipped docs, so a readers run and a static check at the
  final head are frozen (single-chunk campaigns, below).
- Readers set (78 modules plus test_batch_privacy). The rule is the union of:
  - UNC-4 valreaders.list (51; VALIDATION path readers and whole-tree scanners);
  - readers of docs/capability-matrix.md (12, by grep);
  - modules naming VALIDATION (grep over tests, docs/dev, profiles);
  - modules naming hep-statistics-plan (the record's folder);
  - readers of cutflow_optimize.py (test_cutflow_optimize, plus test_cli_robustness and
    test_reconstruction_old_recipes, which run it);
  - scanners for changed test files (test_handoffs, test_subprocess_timeouts, test_constant_literals,
    test_no_bytecode, test_python_compat, test_pyproject, test_check_naming).
  Not in the import closure: result_artifact.py and core/blinding/optimization.py only mention cutflow_optimize in
  text and do not import it. Ordered with order3.py (MAX times) into 5 single-chunk campaigns of at most 16 modules,
  max estimate 1214 s, at most one module over 300 s each; test_batch_privacy (about 600 s) runs alone.
- Frozen at 688b042db (the final head; changed-file set against FORK = changed.head3.txt plus VALIDATION.md), with
  the exclude list:
  - static-head6: SEL-4-static-head6-40 (full check);
  - readers6-a to -e: SEL-4-readers6-a-42, -b-44, -c-46, -d-48, -e-50 (one chunk each, 1 cpu, 2000 MB, 1 h;
    argparse proof exact cover);
  - batch-privacy6: SEL-4-batch-privacy6-52.
  Plain requests -39, -41, -43, -45, -47, -49 and -51 are superseded.
- units-fork2, units-fork2-redo2, units-head5, static-fork and static-head5 are compared; they can be closed in the
  ledger.

## Step-8 r5 (verdict ACCEPT-CONDITIONAL; review in $HUB/.hepstats/tmp/review-SEL-4-r5/review-r5.md)
- C1: the VALIDATION section cited merged sha256 `3bf43924…`. That was the sha256 of the scratch copy
  $HUB/.hepstats/tmp/SEL-4/ob_merged.json, not of the campaign's merged file. A correction is appended to VALIDATION
  (the original line is kept): `optimization-bias.merged.json` `dbcafa7e…` (file), `output_hashes.merged`
  `5ebe8b5e…` (run record), `chunks/c0000.json` `9d4c53f5…`.
- N1: "fold_ids unchanged" in this record (study commit f588dd214 to HEAD) means unchanged in code: its docstring
  changed in f6e341478 (row-order wording). The AST without docstrings of `_fom_vector`, `fold_ids`, `holdout_core`
  and `_argbest` is identical, and the study script is byte-identical, so the study result stands for the final code.
- N2 (no CHANGELOG line for the renames) and N3 (re-freeze after C1) noted. The requests -40 to -52 at 688b042db are
  superseded (never submitted); re-frozen at the C1 head below.
- Re-frozen at 21d32ed0e (C1 head) under new names, with the same lists, layout and exclude list:
  - static-head7: SEL-4-static-head7-54;
  - readers7-a to -e: SEL-4-readers7-a-56, -b-58, -c-60, -d-62, -e-64 (lists readers6-a..e.token; argparse proof
    exact cover);
  - batch-privacy7: SEL-4-batch-privacy7-66.
  Plain requests -53 to -65 (odd numbers) are superseded.

## Final-head campaigns collected (2026-12-11 16:12Z)
At 21d32ed0e, all on hpa-wn11, 14:28:27Z to 14:55:17Z:
- static-head7 (job 8361119): 30 pass, 2 skip, 0 fail; every check has the same status as static-fork. The naming
  gate passes. The skips are `claude-plugin-validate` and `codex-plugin-load`.
- readers7-a to -e (jobs 8361123, 8361132, 8361152, 8361154, 8361160) and batch-privacy7 (job 8361164): 79 of 79
  modules OK, 0 failed, 0 timed out; one log per module.
- Incident rule: (a) no sinfo -R entry and no sacctmgr event for hpa-wn11 since 00:00Z as of 16:12Z; (b) all of these
  ran after 14:28Z, and none overlaps 07:20-07:50Z; (c) no NUL bytes, valid JSON, a status line in every log, no
  timeout or font error. Latest 2-h window end: 16:55:17Z (batch-privacy7, ended 14:55:17Z).
- Every SEL-4 campaign is compared and can be closed in the ledger (closing is a block 6/7 action, left to the
  orchestrator):
  - static-fork, static-head5, static-head7;
  - units-fork2, units-fork2-redo2, units-head5;
  - readers7-a to -e, batch-privacy7;
  - optimization-bias.
  Never submitted (superseded): static-head6, readers6-a to -e, batch-privacy6, and the earlier withdrawn campaigns.

## Open issues
- Shared files appended to (parallel SEL-2, SEL-3, SEL-6 from the same FORK): `CHANGELOG.md`, `VALIDATION.md`,
  `docs/capability-matrix.md`, `docs/capability-map.json` (items of `fits-and-limits`), `docs/capability-map.md`,
  `core/stats/applicability_table.json` (generated; regenerate after merge), `docs/reference-inventory.*`,
  `tools/skill_scripts.json` (generated), `skills/hep-statistics/README.md`, `references/core-stats-commands.md`
  (section 25), `references/skill-scripts.md` (line before `two_sample.py`), `references/applicability.md` (after the
  expected_bands paragraph), `tests/skills/test_cli_robustness.py` (after `two_sample.py`),
  `tests/contracts/test_reconstruction_old_recipes.py` (after the R10b line), `core/OWNERS.json`,
  `skills/hep-statistics/scripts/result_artifact.py` (one line plus docstring sentence),
  hep-measurement `references/analysis-design.md` (one paragraph).
- Spec file-layout deviation (own script, see Scope): for the orchestrator.
