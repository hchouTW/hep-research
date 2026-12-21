# FUP4-TESTS Load-sensitive tests, the t04 deadline and the packaging-scan race

- Spec: post-phase-4 follow-up (USER 2026-12-19 "fix Open items recorded at gate 4"); items from
  `gate4-eval-9a53e877a.md` "Open items" and progress.md GATE-4 items (t04 recurrence 2026-12-17; race 2026-12-17)
- Branch / FORK: hepstats/fup4-tests / faaeaa614 (integration after FUP4-LAYER and FUP4-REUSE; main 0.82.0 cb5eef14f)
- Status: done, ready for integration (step 8 ACCEPT-COND, findings handled at 9e4d135a7; step 10 readers-final-14 passed)

## Current state check
Where each item was recorded, with the observed failure:
- gate-4 g2 (request gate-4-g2-4, job 8579030, at 0f4aa6111, 8 CPUs per chunk, `--jobs 8`, four chunks at once on
  hpa-wn12), records `$HUB/.hepstats/jobs/gate-4/g2/records/c000N/run-*/check-run-*.json`:
  - c0001: test_nonparametric_background timed out at 600 s; test_tool_contract `test_cli_runs` hit its in-test
    120 s deadline (module 507.84 s). Also test_unbinned_fit and test_model_comparison.
  - c0003: test_simcal_vmodel_infer, test_t12_runtime, test_momentum_scale_fit and test_simcal_emulator timed out at
    600 s. Also test_cr_propagation.
  - c0000: test_robust timed out.
  - The whole chunk was slowed, not only these modules: c0001 summed 7251 module-seconds and c0003 8335.
  - All of them passed in the 1-CPU rerun g2-to (`--module-timeout 3300`): 7-251 s.
- gate-4 g3-ams c0005: `tests.core.test_simcal_vmodel_infer: timed out after 1800 s` in the no-AMS copy
  (`tools/check_ams_optional.py`). The same pattern appeared at gates 0-3.
- t04: progress.md 2026-12-17 RULING. DOM-6-units-head2-28 c0023 (hpa-wn22) failed TimedOutIsIncomplete: the child
  was killed at the 10 s minimum before it printed 'started'. FIX-T04-FLAKE.md describes the two mechanisms:
  (a) slow start-up; (b) on POSIX, `subprocess.run` does not read the pipes after the kill.
- Race: progress.md 2026-12-17 GATE-4 ITEM and brief-common 2026-12-14/12-18.
  `tests/tools/test_g4sim_digi_packaging_scan.py` `test_the_scan_sees_each_kind_of_problem` created and removed
  `core/simulation/_probe_scan_g4sim_digi.py` and `adapters/geant4/assets/g4sim_digi/_probe_scan.cc` in the tree.
  test_constant_literals and test_check_layering rglob the tree, so they opened a file that had just been removed
  (FileNotFoundError).

Diagnosis of the load timeouts: OpenBLAS thread oversubscription. The env's NumPy uses scipy-openblas 0.3.31,
MAX_THREADS=64, which sizes its pool from the CPU affinity: 32 threads on the login node, 2 under `taskset -c 4-5`
(queried with `scipy_openblas_get_num_threads64_`), so 8 in an 8-CPU job. `run_all_checks.py --jobs 8` runs 8 modules
at once, and each module process, and each script it starts, has its own pool of spinning threads. Login-node
measurements on 2026-12-20 (`$HUB/.hepstats/tmp/FUP4-TESTS/cpuwall.py`: wall time and child CPU time of one
`python3 -m unittest <module>`):

| module | default threads: wall / CPU s | one thread: wall / CPU s |
|---|---|---|
| test_nonparametric_background | 43.8 / 482 | 16.9 / 16.3 |
| test_simcal_emulator | 51.6 / 717 | 36.2 / 36.0 |
| test_simcal_vmodel_infer | 71.1 / 2107 | 51.8 / 51.2 |
| test_t12_runtime | 171.2 / 685 | 161.6 / 160.5 |
| test_tool_contract `test_cli_runs` | 64.3 / 372 | 54.9 / 53.7 |
| test_momentum_scale_fit | 229.6 / 395 | 223.2 / 386 |

- Reproduction under load: test_nonparametric_background ran on 4 CPUs (`taskset -c 8-11`) next to 4 busy loops on
  the same CPUs. It took 250.3 s with default threads and 50.3 s with one thread.
- test_simcal_vmodel_infer: 2107 CPU-s with 8 threads per process is already about 263 s on 8 CPUs when nothing else
  runs. With other modules spinning beside it, that explains both the 600 s and the 1800 s timeouts. The module needs
  no AMS input, so a skip is not justified.
- test_momentum_scale_fit: its CPU/wall ratio of 1.7 comes from its own 4-way ThreadPoolExecutor of subprocesses,
  not from BLAS. It does 386 CPU-s of real work, and in g2 it was starved by the other modules' spinning threads. The
  central pin removes that. Its own 120 s per-subprocess timeouts are hang guards and were not seen to fail.
- test_tool_contract `test_cli_runs`: even at one thread the checker needs about 54 CPU-s (82 contracts, one `--help`
  child per tool). A wall-clock 120 s budget therefore fails whenever the job gets less than about half a CPU. On 2
  CPUs next to 6 busy loops, the fixed test ran in 232.4 s: the old 120 s deadline would have failed, and the CPU
  bound passed.

Ownership: hep-statistics owns test_nonparametric_background (MOD-5) and test_simcal_emulator/test_simcal_vmodel_infer
(core/simcal steward). The other files belong to other owners and needed approval (see Open issues):
- test_momentum_scale_fit and test_t12_runtime: hep-detector;
- t04 files: hep-detector D4 evaluation;
- test_tool_contract: shared contracts;
- test_g4sim_digi_packaging_scan: g4sim-digi; it writes into hep-detector's core/simulation;
- tools/run_all_checks.py: harness.

## Scope
Test and harness files only, with no production-code change, because the cause is not in production code. No assertion
is relaxed.

## Design
1. Thread pin, per module. Before NumPy loads, `os.environ.setdefault(v, "1")` for OMP, OPENBLAS, MKL, NUMEXPR and
   VECLIB, which the scripts a module starts inherit. This follows the precedent in tests/core/test_toy_ensemble_model.py.
   Modules: test_nonparametric_background, test_simcal_emulator, test_simcal_vmodel_infer, test_momentum_scale_fit,
   test_t12_runtime and test_tool_contract. (Review F2, 2026-12-21: the module-level pin in test_tool_contract, a
   shared-contracts file, falls under the user's approved items (3), the `test_cli_runs` bound with the child pinned to
   one thread, and (5), "the per-file pins stay"; see Open issues 2026-12-20.)
2. Thread pin, central (user decision 2026-12-20). `tools/run_all_checks.py` sets the same five variables with
   setdefault at import, so every module subprocess and every check script inherits them:
   - this includes `check_ams_optional.py` and its per-module children;
   - CI, login and Slurm runs all go through it, and so do Slurm check campaigns: hepstats_job.py `check` runs
     `run_all_checks.py` as a subprocess with the job's environment;
   - hepstats_job.py `modules` mode runs `python -m unittest` directly, so it gets only the per-module pins. That file
     is the orchestrator's task harness under docs/dev and is not changed here: modules campaigns run 1 module per
     process, often at 1 CPU, and are not the oversubscribed case;
   - a caller's explicit value is kept;
   - its effect on Slurm runs: each module process uses one BLAS thread, and `--jobs` decides how many CPUs are used;
   - test_robust, test_unbinned_fit, test_model_comparison, test_cr_propagation and future modules are covered.
3. test_tool_contract `test_cli_runs`. The 120 s budget becomes CPU time of the checker's process tree: the
   `RUSAGE_CHILDREN` delta, which counts the checker and every waited-for `--help` child. The child is pinned to one
   thread, so the budget is for single-thread work. A 480 s wall-clock guard stops hangs.
   - Rationale: the work is constant, about 54 CPU-s, while the wall time scales with node load.
   - On native Windows (no `resource` module) the old 120 s wall deadline stays.
4. t04:
   - (a) The minimum timeout of TimedOutIsIncomplete is `max(10, ceil(10 * t_start))`, where t_start is a start-up of
     the same interpreter with `layout.SCRIPT_FLAGS` measured just before the test. The child's sleep (6x) and the
     "not waited for" bound (3x) scale with it. Every assertion is kept: the minimum is applied, the child is
     stopped, the message says "timed out after N s", the output printed before the kill is kept, and RESULT never
     appears.
   - (b) `tests/adapters/t04_evaluation_tasks.py` `run_script` uses Popen. After a deadline kill it calls
     `communicate()` again, with `DRAIN_SECONDS = 10` in case a grandchild holds the pipes, so the output a killed
     child wrote is kept (mechanism (b)).
5. Packaging scan. The probe files go under a `tempfile.TemporaryDirectory` root laid out like the plugin
   (`core/simulation/`, `adapters/geant4/assets/g4sim_digi/`), so `parents[k]` and `../` resolve as in the tree. The
   scan functions take `root` (default ROOT). The cases and assertions are unchanged, and nothing is written into the
   shared worktree any more, which removes the race at its source.
6. CHANGELOG Unreleased entry. VALIDATION is not changed: these are test and harness changes with no evidence claim.

## Verification
- Baseline: the FORK side of the campaigns below (gate layout: 4 unit shards, static, ams-optional; the same layout
  as gate-4 g2, so it is also the "before" timing).
- Targeted, login node with lrun, 2026-12-20, at the working tree of the HEAD commit:
  - test_nonparametric_background 20 OK, 17.2 s wall / 17.0 CPU-s;
  - test_simcal_emulator 28 OK, 37.4 / 36.9;
  - test_simcal_vmodel_infer 19 OK (2 skipped, slow tier), 54.6 / 53.9;
  - test_t04_evaluation_tasks 42 OK in 15.3 s; TimedOutIsIncomplete 4 OK in 11.7 s on 2 CPUs next to 6 busy loops;
  - test_tool_contract `test_cli_runs` OK in 232.4 s under that load;
  - test_g4sim_digi_packaging_scan 3 OK;
  - one run of test_run_all_checks, test_constant_literals, test_check_layering, test_g4sim_digi_packaging_scan,
    test_e6_harness_carried, test_t04_evaluation_layout, test_t04_evaluation_core and test_subprocess_timeouts:
    244 tests OK (5 skipped) in 181 s.
- Checks:
  - `check_naming.py --base BASE_COMMIT`: pass, 0 new findings (the 5 stale gaps are pre-existing);
  - `check_layering.py`: no violations;
  - `ruff check core contracts`: clean;
  - mypy: no issues in 226 files;
  - ruff on tools/run_all_checks.py (not CI-checked): the same pre-existing findings as at FORK, none new.
- Full checks: whole-suite gate-layout campaigns at FORK and HEAD (Batch runs). Expected: the same pass/fail outcomes
  apart from the load timeouts, and lower module times at HEAD.
  - Result: no module passes at FORK and fails at HEAD. FORK fails 5 checks (ams-optional, units 1/4, 2/4, 3/4, 4/4),
    HEAD fails 1 (units 3/4, test_propagation_fit_m1 at 600 s, identical at FORK). The module-timeout reruns
    (`--module-timeout 2400`, 1 CPU) pass all 8 rerun modules at both sides, so no failure reproduces and none counts
    (see "Rerun comparison" under Batch runs). Units module-seconds FORK 25412, HEAD 16672 (-34 %).
  - Step-7 local checks on 2026-12-21: see "Step-7 local checks (2026-12-21)" below.

### Step-7 local checks (2026-12-21)
On the working tree of the record commit (code unchanged since fae41e8d8; this commit adds only the record, the
VALIDATION section HEPSTATS-FUP4-TESTS and a count fix in the package's own CHANGELOG Unreleased entry, "seven" ->
"six" test modules with the pin: test_nonparametric_background, test_simcal_emulator, test_simcal_vmodel_infer,
test_momentum_scale_fit, test_t12_runtime, test_tool_contract). The static part and the whole suite at fae41e8d8 are
the Slurm campaigns (suite-head2); no code changed after them.
- Append-only CHANGELOG.md / VALIDATION.md vs FORK: ok (16/0 and 30/0 lines added/deleted; 16/0 and 36/0 after the step-9 correction).
- Signed-off sci-fix entries changed or newly signed since FORK: none. Path join into left-out folders: none.
- block-0 CHECKS: check_wiring, measure_entrypoints --no-cli, check_routing_static, check_layering (no violations),
  test_routing_tables 4 OK, test_core_stats_guide 15 OK, test_cap_override_s7 12 OK (2 skip),
  test_documented_output_claims 5 OK, test_shipped_links 5 OK: all exit 0.
- `check_wiring.py --since faaeaa614`: exit 0, no gaps. `check_naming.py --base BASE_COMMIT`: exit 0.
  `scifix_ledger.py report`: exit 0 (report only). `ruff check core contracts`: clean. mypy (lintenv): no issues in
  226 source files.
- Readers of CHANGELOG/VALIDATION and whole-tree doc scanners, one lrun: test_doc_consistency, test_reference_links,
  test_acts_tracking, test_calo_records, test_photon_likelihood_records, docs.dev.cr-propagation.test_workflow_check,
  test_validation_volumes, test_check_wiring, test_check_retired_names, test_check_instruction_text,
  test_scifix_ledger, test_ci_plan, tests.integration.test_handoffs, test_check_packaging_size,
  test_reference_inventory, test_reference_soft_budget: 330 tests OK (35 skipped) in 150 s
  (`$HUB/.hepstats/FUP4-TESTS/after/docreaders-20261221.txt`). Left for step 10 (they look up named VALIDATION
  sections, which an appended section does not change, and several are slow): the slow section readers of
  UNC-4's valreaders.list (e.g. test_cr_propagation, test_propagation_fit*, test_batch_privacy).

## Independent review
Step 8, 2026-12-21: a fresh-context reviewer (scripts in `$HUB/.hepstats/tmp/review-fup4-tests/`) recomputed all 12
check-run JSONs of suite-fork2 / suite-head2 (7 modules fail at FORK and pass at HEAD, none the other way; units
module-seconds 25412 -> 16672), the reruns and the cause; verdict ACCEPT-COND. Findings and handling (step 9):
- F1 (MEDIUM), the FORK ams-optional error was attributed to the wrong module (test_model_comparison instead of
  test_multi_era_fit). Checked here: the c0005 stderr tail of suite-fork2 shows the `intervals.py profile --model
  .../m.json --poi norm --cl 0.682689492137086` TimeoutExpired after 120 s and `Ran 30 tests ... FAILED (errors=1,
  skipped=1)`; test_multi_era_fit starts that command with timeout=120 (line 561) and has 30 tests;
  test_model_comparison has no subprocess call. Fixed: the Comparison bullet (marked) and the test_model_comparison row of the rerun table are corrected,
  a correction note is added under the A9.7 list, a test_multi_era_fit row is added to the rerun table, the item is
  added to Open issues, and VALIDATION section HEPSTATS-FUP4-TESTS gets an appended correction. Per the orchestrator's
  ruling no 2400 s rerun: the module passed under load in the gate layout at FORK (47.18 s) and HEAD (65.04 s).
- F2 (LOW), the module-level pin in test_tool_contract: stated in Design item 1 as covered by approved items (3)
  and (5).
- F3 (LOW), step 10: the readers-final campaign at the final HEAD (Batch runs, "Step 10: readers-final").

## Test timings and optional modules
No new test module. Measured one-thread login times are above. No module needs pyhf or ROOT.

## Deferred metamorphic tests
None (test-only and harness change).

## Batch runs
The module list is the whole suite: the central pin in run_all_checks.py changes the environment of every module, so a
targeted list cannot bound the change. The layout is the same as gate-4 g2, which makes FORK the "before" timing.
Total cap 416 core-h, within the 2000 share.
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FUP4-TESTS-suite-fork-1 | full (check) | faaeaa614 | suite-fork | superseded by -2 (plain block-5 request) | - | - | 0 | - | - |
| FUP4-TESTS-suite-fork-2 | full (check, gate layout: 4 unit shards + static + ams-optional, 8 CPU, 16 GB, 2 h, --jobs 8; exclude list add_exclude_wn11, throttle 6) | faaeaa614 | suite-fork | requested (config 617e9058, bundle 6366cc43); cap 208 core-h, 13 jobs | | | | | |
| FUP4-TESTS-suite-head-3 | full (check) | fae41e8d8 | suite-head | superseded by -4 (plain block-5 request) | - | - | 0 | - | - |
| FUP4-TESTS-suite-head-4 | full (check, same layout and resources) | fae41e8d8 | suite-head | requested (config 3d422a48, bundle 14f6a7e8); cap 208 core-h, 13 jobs | | | | | |
| FUP4-TESTS-suite-fork-2 / -head-4 (update) | - | - | suite-fork / suite-head | submitted, cancelled pending at the 2026-12-20 ~19:50Z site stop, 0 runs; closed in the ledger | - | cancelled | 0 | - | replaced (A9.8: attempt records exist, no reset) |
| FUP4-TESTS-suite-fork2-5 / -head2-7 | full (check) | - | suite-fork2 / suite-head2 | superseded by -6 / -8 (plain block-5 requests) | - | - | 0 | - | - |
| FUP4-TESTS-suite-fork2-6 | full (check, gate layout as suite-fork-2; exclude [hpa-wn07, hpa-wn23] via add_exclude_v3, throttle 6) | faaeaa614 | suite-fork2 | approved, submitted with -head2-8 (config f2496772, bundle 8f690df6) | 8636914_0-5 | 6 COMPLETED on hpa-wn06, 5:33-38:39 per chunk, ended 22:10:41Z-22:43:47Z | cap 208 | complete, 6/6 records | FORK baseline: 5 check failures (see Comparison) |
| FUP4-TESTS-suite-head2-8 | full (check, same layout, resources and exclude list) | fae41e8d8 | suite-head2 | approved, submitted with -fork2-6 (config 52b401d2) | 8636949_0-5 | 6 COMPLETED on hpa-wn06, 7:03-13:54 per chunk, ended 22:15:31Z-22:22:22Z | cap 208 | complete, 6/6 records | 1 check failure: test_propagation_fit_m1 600 s timeout, also at FORK |
| FUP4-TESTS-to-fork-10 | pilot = whole campaign (modules, 1 chunk of 8 modules, `--module-timeout 2400`, 1 CPU, 2000 MB, 01:00:00 = S6 pilot values; exclude [hpa-wn07, hpa-wn23], throttle 1) | faaeaa614 | to-fork | requested 2026-12-20T23:51Z (config d4cc8d91, bundle 299aef85; -9 is the plain block-5 request, superseded); approved, submitted with -head-12 at 00:00:53Z 12-21 (s001) | 8638562_0 | COMPLETED on hpa-wn24, 00:00:56Z-00:13:12Z (12:16), exit 0, MaxRSS 298 MB | 0.20 (cap 3) | complete, 1/1 chunk: 8 modules OK, 0 failed, 0 timed out | FORK: none of the 8 reproduces |
| FUP4-TESTS-to-head-12 | pilot = whole campaign (same list, timeout and resources) | fae41e8d8 | to-head | requested 2026-12-20T23:51Z (config fae956fd, bundle 0d69b9fc; -11 superseded); approved, submitted with -fork-10 at 00:01:07Z 12-21 (s001) | 8638565_0 | COMPLETED on hpa-wn24, 00:01:07Z-00:13:42Z (12:35), exit 0, MaxRSS 314 MB | 0.21 (cap 3) | complete, 1/1 chunk: 8 modules OK, 0 failed, 0 timed out | HEAD: none of the 8 reproduces; equal to FORK |
| (closure) suite-fork2, suite-head2, to-fork, to-head | - | - | - | closed in the ledger by block 7 (orchestrator) after the comparison; no job of the package is queued or running | - | - | - | - | - |
| FUP4-TESTS-readers-final-14 | full (modules, step 10: 1 chunk of the 58 readers-final modules, default --module-timeout 1800, 1 CPU, 2000 MB, 01:00:00 = S6 pilot values, so the single chunk is its own pilot; exclude [hpa-wn07, hpa-wn23] via add_exclude_v3, throttle 1) | 9e4d135a7 | readers-final | requested 2026-12-21T02:54:34Z (config e26985d0, bundle 197648a6; -13 is the plain block-5 request, superseded); approved, submitted through block 6 | 8643290_0 | COMPLETED on hpa-wn24, 03:20:20Z-03:32:38Z (12:18), exit 0, MaxRSS 473 MB | 0.21 (cap 3) | complete, 1/1 chunk: 58 modules OK, 0 failed, 0 timed out | equal to suite-head2 for all 58 modules (status, run and skip counts); step 10 passes |

### Content scan and site check (suite-fork2, suite-head2)
- `scan_campaign.py` on both: no NUL bytes in any record file; no "Failed to find font" in any log or record; every
  check-run JSON parses and has all its checks. The helper's TRUNC flag fires on all 12 stdout logs because a check
  campaign's log holds run_all_checks' JSON, not unittest's OK/FAILED line; each stdout log ends with the closing `}` of
  the JSON and each stderr log with complete output, so no log is truncated.
- All 12 chunks ran on hpa-wn06, at the same time (FORK and HEAD under the same node load). At 23:49Z on 2026-12-20
  `sinfo -R` shows no reason for wn06 and `sacctmgr show event nodes=hpa-wn06` shows no event since 12-20 00:00. The
  2-h window after the last chunk end (22:43:47Z) closes at 00:43:47Z on 12-21; recheck wn06 then (the earlier of the
  sinfo reason time and the event start) before the evidence is final.
- Exit 0 and state done for all 12; no fast failure.

### Comparison FORK (suite-fork2) vs HEAD (suite-head2), check by check
- static: all 31 checks pass at both, the same 2 skip (`--no-cli`); profile-tests counts identical (run/skip).
- ams-optional: FORK fail (2309 s): tests_core `test_simcal_vmodel_infer: timed out after 1800 s`, and tests_hep_statistics
  1 error (an `intervals.py profile` child hit its in-test 120 s timeout in test_multi_era_fit; corrected 2026-12-21,
  review F1: first recorded here as test_model_comparison, which starts no subprocess). HEAD pass (819 s), all
  sub-checks pass.
- units 1/4: FORK fail, test_g4sim_digi_assess `saving_core_minutes` -0.081 not > 0 (a measured-timing projection);
  HEAD pass. Same 3672 run / 179 skipped.
- units 2/4: FORK fail, test_unbinned_fit and test_model_comparison timed out at 600 s, test_tool_contract
  `test_cli_runs` 120 s wall deadline; HEAD pass. HEAD runs 39 more tests and 1 more skip: exactly the two modules that
  timed out at FORK (9 + 30 tests, 1 skip).
- units 3/4: both fail with the same single failure, test_propagation_fit_m1 timed out at 600 s (FORK 600.11, HEAD
  600.12); counts identical. Not one of the gate-4 items; it timed out the same way at gates 1, 2 (g4) and 3 and passed
  at 517-586 s at others, so it is a pre-existing load-sensitive module that the BLAS pin does not cure.
- units 4/4: FORK fail, test_simcal_vmodel_infer and test_cr_propagation timed out at 600 s, test_control_layer_model
  `t28_scale_linear` "derivation not linear" (a timing-scaling assertion); HEAD pass. HEAD runs 203 more tests and 19
  more skips: exactly the two timed-out modules (19 + 184 tests, 2 + 17 skips).
- Module by module (901 modules on each side, the same set): status or counts differ only for the 7 modules above, all
  fail at FORK and pass at HEAD. No module passes at FORK and fails at HEAD.
- Seconds: units module-seconds summed per shard FORK/HEAD 5097/3748, 7018/4102, 6271/4936, 7026/3886 (25412 vs 16672,
  -34 %). Gate-4 items FORK -> HEAD: test_nonparametric_background 73 -> 10 s, test_simcal_emulator 395 -> 24,
  test_simcal_vmodel_infer 600 (timeout) -> 20, test_t12_runtime 347 -> 143, test_momentum_scale_fit 562 -> 263,
  test_robust 85 -> 8, test_unbinned_fit 600 (timeout) -> 33, test_model_comparison 600 (timeout) -> 38,
  test_cr_propagation 600 (timeout) -> 113, test_tool_contract 483 (fail) -> 507 (pass: the CPU-time bound held; the
  module itself stays near 500 s in this layout, as at gate-4 g2, 507.84 s), test_t04_evaluation_tasks 19 -> 26 (pass),
  packaging scan and race trio pass at both. A few unrelated modules are slower at HEAD (largest +108 s,
  test_t12_reprocessing), none near its timeout.
- A9.7 / approver condition: every module that timed out (or failed on an in-test deadline or timing assertion) at
  either side is rerun as MODE=modules with `--module-timeout 2400` (above both 600 s and 1800 s), the same list at FORK
  and HEAD: to-fork-10 / to-head-12. Only failures that reproduce there count. Until they are collected, nothing is
  counted and nothing is dropped.
  - List (8, one chunk, in this order): test_propagation_fit_m1 (600 s at FORK and HEAD), test_unbinned_fit,
    test_model_comparison (600 s at FORK), test_simcal_vmodel_infer (600 s at FORK
    units, 1800 s at FORK ams-optional), test_cr_propagation (600 s at FORK), test_tool_contract (in-test 120 s deadline
    at FORK), test_g4sim_digi_assess and test_control_layer_model (timing-dependent assertions at FORK). None left out.
  - Correction 2026-12-21 (review F1): the FORK ams-optional error (`intervals.py profile --poi norm --cl
    0.682689492137086` timed out after 120 s; 30 tests, errors=1, skipped=1) is in test_multi_era_fit
    (`test_written_model_validates_and_intervals_py_reproduces_the_interval`, subprocess timeout=120 at line 561; the
    skip is the no-output example class at line 279), not in test_model_comparison. The list above was built on the
    wrong module (the approvals of to-fork-10 / to-head-12, item 2, carry the same attribution), so test_multi_era_fit
    was not rerun. Orchestrator ruling 2026-12-21: record non-reproduction without a 2400 s rerun, because
    test_multi_era_fit passed in the gate layout under load at both sides (units: FORK 47.18 s, HEAD 65.04 s, 30 run,
    0 errors; suite-head2's ams-optional passed). test_model_comparison stays on the list for its FORK 600 s units
    timeout.
  - Sizing: 1-CPU times from gate-4 g2-to (tool_contract 219 s, cr_propagation 78, model_comparison 35, unbinned_fit 34,
    vmodel_infer 21) plus m1 (no 1-CPU time; up to 600 s taken) and about 50 s for the last two: about 1040 s, x 2.1 =
    about 36 min < 01:00:00. One chunk at exactly the S6 pilot values, so it is its own pilot (single-chunk ruling,
    as the 12-08 font reruns); no full request follows.
  - Note: the ams-optional FORK timeout ran in the no-AMS copy; MODE=modules reruns it in the normal tree (the harness
    has no no-AMS modules mode). HEAD ams-optional passed.

### Step 10: readers-final (2026-12-21, review F3)
- Files changed after the code commit fae41e8d8 (whose whole suite is suite-head2): CHANGELOG.md, VALIDATION.md and
  this record only; no .py, JSON or test file. So the step-10 set is the readers of those files plus the whole-tree
  scanners, run once at the final HEAD as one MODE=modules chunk (campaign readers-final).
- List (58 modules, `$HUB/.hepstats/FUP4-TESTS/readers-final.list`): the whole of UNC-4's valreaders.list (51 modules:
  VALIDATION path and section readers, the three test_reference_links, test_doc_consistency,
  test_documented_output_claims, test_shipped_links, test_handoffs, test_check_packaging_size/_rules,
  test_reference_inventory, test_reference_soft_budget, test_check_wiring, test_check_retired_names,
  test_check_instruction_text, test_scifix_ledger, test_scifix_advisories, test_batch_privacy, test_check_layering,
  test_g4sim_digi_packaging_scan and the others), plus 7 found here: test_validation_volumes and test_ci_plan (named by
  the reviewer), and the remaining hits of `grep -rlE 'VALIDATION|CHANGELOG|docs/validation|validation-vol'` over the
  test modules: tests.core.test_noise_aware_verdicts, tests.core.test_step0_robust,
  tests.skills.hep_review.test_claim_statements, tests.skills.hep_statistics.test_cutflow_factorization,
  tests.skills.hep_statistics.test_propagation_fit_dom4. Checked: every valreaders.list module and every
  reviewer-named module is on the list.
- Left out, with reasons: readers of `docs/dev/hep-statistics-plan/` read only named records (R4.md, studies, preregs),
  none reads FUP4-TESTS.md or globs the folder's .md files (grep); test_pyproject and test_subprocess_timeouts scan test
  and .py files, none changed after fae41e8d8 (covered by suite-head2); test_coupled_backgrounds_m4 globs JSON files,
  none changed; test_constant_literals scans Python literals, no .py changed.
- Sizing (2026-12-17/18 rule): each module's own time from suite-head2 (max per module); tmax-full.json only for
  docs.dev.cr-propagation.test_workflow_check (0.25 s, not in the suite's units). Sum 987.8 s, x 2.1 = 2074 s, below
  3000 s (1.2x margin to 01:00:00), so one chunk at the S6 pilot values 1 CPU / 2000 MB / 01:00:00 (to-fork/to-head
  MaxRSS about 300 MB); largest: test_batch_privacy 139.9 s, test_cr_propagation 112.7, test_propagation_fit_n2
  103.3, test_propagation_fit 70.9 (`$HUB/.hepstats/FUP4-TESTS/readers-final.sizing.txt`). Exclude list via
  add_exclude_v3.sh, throttle 1.

### Step 10 result: readers-final (collected 2026-12-21)
- Content scan of the campaign folder (73 files, 58 module logs): no NUL bytes, no "Failed to find font", every JSON
  non-empty and parses, every module log ends with `Ran N tests` and `OK`.
- Site: c0000 ran on hpa-wn24, sacct end 03:32:38Z, so the 2-h window closes at 05:32:38Z on 12-21. At 04:47Z and at 05:33:13Z (after the window
  closed) `sinfo -R` gives no reason for wn24 and `sacctmgr show event nodes=hpa-wn24` gives no event since 12-20
  00:00, so the chunk is not suspect. Exit 0, 1 attempt, no fast failure.
- Comparison with suite-head2, module by module: all 58 OK, with the same run and skip counts as suite-head2 for each
  of the 57 modules that ran there (docs.dev.cr-propagation.test_workflow_check has no suite-head2 entry: 3 OK, as
  expected). No new failure, so no rerun is needed. The race pair test_check_layering (47 OK) and
  test_g4sim_digi_packaging_scan (3 OK) did not race, so no login-node rerun either. The largest time is
  test_batch_privacy at 308.9 s (its suite-head2 time is 139.9 s); the chunk took 738 s, well inside 01:00:00.
- Step 10 passes at 9e4d135a7. Since then only this record has changed, and no listed reader reads it (Step 10 list,
  "Left out"). readers-final can be closed in the ledger (orchestrator).

### Content scan and site check (to-fork, to-head; collected 2026-12-21)
- Content scan of both campaign folders (23 files each: records, outputs, chunks, submissions, state): no NUL bytes, no
  "Failed to find font", every JSON non-empty and parses, every module log ends with unittest's summary (`Ran N tests`
  then `OK`). The Slurm stdout/stderr logs are empty (0 bytes) on both sides: the modules runner writes its output to
  the records, so empty job logs are expected, not truncation.
- Both chunks ran on hpa-wn24 at the same time (same node conditions on both sides), 1 attempt each, exit 0, state
  done; no fast failure. sacct end times: to-fork 00:13:12Z, to-head 00:13:42Z, so the 2-h window closes at 02:13:42Z
  on 12-21. At 00:51Z, 01:07Z, 01:11Z and 02:14:38Z (after the window closed) `sinfo -R` gives no reason for wn24
  and `sacctmgr show event nodes=hpa-wn24` gives no event since 12-20 00:00 (the earlier of the two would count); no
  chunk is suspect under the 2-h rule.
- suite-fork2 / suite-head2 (hpa-wn06): the pending recheck is done. At 00:51Z, 01:07Z, 01:11Z and 02:14:38Z on 12-21 (after the
  window closed at 00:43:47Z) `sinfo -R` gives no reason for wn06 and `sacctmgr show event nodes=hpa-wn06` gives no
  event since 12-20 00:00, so no suite chunk is suspect and their evidence is final.

### Rerun comparison FORK (to-fork) vs HEAD (to-head), module by module
`--module-timeout 2400`, 1 CPU, one module process at a time (`hepstats_job.py modules`). Gate layout = suite-fork2 /
suite-head2 (8 CPUs, `--jobs 8`, 600 s module timeout).

| module | gate layout FORK | gate layout HEAD | rerun FORK | rerun HEAD | reproduces? |
|---|---|---|---|---|---|
| test_propagation_fit_m1 | timeout 600 s | timeout 600 s | 17 OK, 253.3 s | 17 OK, 265.4 s | no (both sides) |
| test_unbinned_fit | timeout 600 s | pass, 33 s | 9 OK (1 skip), 30.7 s | 9 OK (1 skip), 31.9 s | no |
| test_model_comparison | timeout 600 s | pass, 38 s | 30 OK, 37.5 s | 30 OK, 41.1 s | no |
| test_simcal_vmodel_infer | timeout 600 s; ams-optional 1800 s | pass, 20 s | 19 OK (2 skip), 15.3 s | 19 OK (2 skip), 16.4 s | no |
| test_cr_propagation | timeout 600 s | pass, 113 s | 184 OK (17 skip), 102.4 s | 184 OK (17 skip), 96.6 s | no |
| test_tool_contract | `test_cli_runs` 120 s wall deadline (483 s) | pass, 507 s | 34 OK, 245.7 s | 34 OK, 250.5 s | no |
| test_g4sim_digi_assess | `saving_core_minutes` timing assertion | pass | 29 OK, 18.7 s | 29 OK, 19.0 s | no |
| test_control_layer_model | `t28_scale_linear` timing assertion | pass | 8 OK, 16.3 s | 8 OK, 16.7 s | no |
| test_multi_era_fit (added 2026-12-21, review F1) | units pass, 47.18 s; ams-optional 1 error (`intervals.py profile` child, 120 s in-test timeout) | units pass, 65.04 s; ams-optional pass | not rerun | not rerun | no (passes under load at both sides in the gate layout; orchestrator ruling) |

- Test counts and skips are identical FORK vs HEAD for every module; the times differ by at most 12 s (m1, +4.8 %).
- No failure reproduces at 2400 s, at FORK or at HEAD: every FORK failure of the gate layout is a load symptom (module
  timeout, in-test deadline, timing assertion), and so is the shared m1 timeout. Nothing is counted against HEAD.
- No module needed more than 600 s in the rerun, so none "passes only above 600 s". This does not make any shipped
  check pass: the 2400 s value is diagnostic only. No threshold, in-test deadline or module timeout is relaxed
  (run_all_checks 600 s, ams-optional 1800 s, the `test_cli_runs` 120 s CPU bound stay). test_propagation_fit_m1 still
  times out at 600 s in the gate layout at HEAD and stays a recorded load-sensitive item (Open issues), as do
  test_tool_contract near its timeout and test_multi_era_fit (its 120 s wall deadlines; review F1).
- Disclosed limitations (approver conditions): the ams-optional FORK failures are rerun in the normal tree, not in the
  no-AMS copy (no modules mode for it), so the rerun answers only whether they reproduce without node load; HEAD's
  ams-optional passed in the no-AMS copy, so no HEAD result rests on the rerun. `MODE=modules` does not go through
  run_all_checks.py, so HEAD's central BLAS pin is not in effect in to-head (the per-file pins are); at 1 CPU the
  oversubscription mechanism is absent on both sides, so the comparison is like for like, and the pin's effect is
  evidenced by suite-head2.

### Verdict on the gate-4 items
| gate-4 item | evidence at HEAD fae41e8d8 | verdict |
|---|---|---|
| g2 c0000/c0001/c0003 load timeouts (test_robust, test_nonparametric_background, test_unbinned_fit, test_model_comparison, test_simcal_vmodel_infer, test_t12_runtime, test_momentum_scale_fit, test_simcal_emulator, test_cr_propagation) | suite-head2 in the gate-4 g2 layout: all pass; FORK -> HEAD 85 -> 8, 73 -> 10, 600 -> 33, 600 -> 38, 600 -> 20, 347 -> 143, 562 -> 263, 395 -> 24, 600 -> 113 s; reruns: no FORK failure reproduces without load | resolved (cause: OpenBLAS oversubscription; fixed by the pins) |
| g2 c0001 test_tool_contract `test_cli_runs` 120 s deadline | suite-head2 pass (CPU-time bound held under load, module 507 s); rerun 250.5 s at 1 CPU | resolved; module time near 600 s recorded (Open issues) |
| g3-ams test_simcal_vmodel_infer 1800 s in the no-AMS copy | suite-head2 ams-optional pass (819 s; FORK 2309 s, fail) | resolved |
| t04 TimedOutIsIncomplete (child killed before 'started') | test_t04_evaluation_tasks passes at HEAD in the gate layout (26 s); TimedOutIsIncomplete 4 OK on 2 CPUs next to 6 busy loops (login); both mechanisms (start-up, pipe drain) addressed | resolved (a flake cannot be shown absent by one run; the mechanisms are removed) |
| packaging-scan race (FileNotFoundError in test_constant_literals / test_check_layering) | probe files now under a temporary root; the race trio passes at FORK and HEAD; nothing is written into the tree | resolved at the source |

Out of scope and unchanged: test_propagation_fit_m1 (600 s in the gate layout at FORK and HEAD alike; not a gate-4 item).

## Open issues
- 2026-12-20, orchestrator relaying the USER DECISION:
  - (1) APPROVE the pins in hep-detector's test_momentum_scale_fit.py and test_t12_runtime.py;
  - (2) APPROVE the t04 fix (communicate() after kill; minimum max(10 s, 10x the measured start-up));
  - (3) APPROVE the test_cli_runs CPU-time bound of 120 s over the process tree, with a 480 s wall guard and the
    child pinned to one thread;
  - (4) APPROVE the packaging-scan temporary mirror root;
  - (5) the user chose ONE CENTRAL PIN in run_all_checks.py (harness change approved), covering test_robust,
    test_unbinned_fit, test_model_comparison, test_cr_propagation and future modules. The per-file pins stay.
- 2026-12-20 23:5xZ: test_propagation_fit_m1 times out at 600 s in the gate layout at FORK and at HEAD alike (and at
  gates 1, 2 g4 and 3). It is not one of the gate-4 items in scope and the BLAS pin does not cure it. If the to-fork /
  to-head reruns pass it, it stays a pre-existing, identical load timeout (noted, not counted); a fix (split by target,
  or its own cause) would be a separate follow-up. test_tool_contract stays near 500 s per module in the gate layout at
  HEAD (passes; the 120 s CPU bound holds), close to the 600 s module timeout: a candidate for a split, outside scope.
- Site: at 09:45Z on 2026-12-20 hpa-wn12 was drained (ceph_write_problem), joining wn05 (07:32Z). `sinfo` shows no
  schedulable node outside the exclude list, so the campaigns wait for the site.
- 2026-12-21 (after the reruns): test_propagation_fit_m1 passes at 1 CPU without load in 253 s (FORK) and 265 s (HEAD),
  but times out at 600 s in the gate layout (8 modules at once on 8 CPUs) at FORK and HEAD alike, and did so at gates
  1, 2 (g4) and 3. It stays a recorded load-sensitive item, pre-existing and identical at both sides, not counted, not
  a pass of the shipped check; the BLAS pin does not cure it. Recommendation: a separate follow-up (split the module by
  target as test_cli_input_fuzz*, or find the cause of its load sensitivity); the 600 s timeout stays.
- 2026-12-21: test_tool_contract passes at HEAD in the gate layout in about 507 s (85 % of the 600 s module timeout; the
  `test_cli_runs` 120 s CPU-time bound held) and in 250 s at 1 CPU without load. It is a recorded item near its
  timeout. Recommendation: split it in a follow-up (for example `test_cli_runs` into its own module); no timeout or
  bound is relaxed.
- 2026-12-21 (review F1): test_multi_era_fit is a recorded load-sensitive item. Its two subprocess calls with a 120 s
  wall-clock timeout (`mix_period_responses.py stack`, line 293; `intervals.py profile`, line 561) hit 120 s at FORK in
  the ams-optional copy under load, and nothing in the module pins BLAS threads: at HEAD they are covered only by the
  central pin in run_all_checks.py (a direct `python3 -m unittest` run on a loaded many-CPU node is not covered). It
  passed at HEAD in the gate layout (65.04 s) and in ams-optional. No deadline is relaxed; a per-file pin or a CPU-time
  bound would be a follow-up for its owner.
