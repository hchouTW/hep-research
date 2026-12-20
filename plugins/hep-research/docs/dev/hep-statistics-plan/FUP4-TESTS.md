# FUP4-TESTS Load-sensitive tests, the t04 deadline and the packaging-scan race

- Spec: post-phase-4 follow-up (USER 2026-12-19 "fix Open items recorded at gate 4"); items from
  `gate4-eval-9a53e877a.md` "Open items" and progress.md GATE-4 items (t04 recurrence 2026-12-17; race 2026-12-17)
- Branch / FORK: hepstats/fup4-tests / faaeaa614 (integration after FUP4-LAYER and FUP4-REUSE; main 0.82.0 cb5eef14f)
- Status: in progress (step 7: suites collected and compared; module-timeout reruns to-fork-10 / to-head-12 requested)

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
   test_t12_runtime and test_tool_contract.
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

## Independent review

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
| FUP4-TESTS-to-fork-10 | pilot = whole campaign (modules, 1 chunk of 8 modules, `--module-timeout 2400`, 1 CPU, 2000 MB, 01:00:00 = S6 pilot values; exclude [hpa-wn07, hpa-wn23], throttle 1) | faaeaa614 | to-fork | requested 2026-12-20T23:51Z (config d4cc8d91, bundle 299aef85; -9 is the plain block-5 request, superseded); cap 3 core-h, 3 jobs | | | | | |
| FUP4-TESTS-to-head-12 | pilot = whole campaign (same list, timeout and resources) | fae41e8d8 | to-head | requested 2026-12-20T23:51Z (config fae956fd, bundle 0d69b9fc; -11 superseded); cap 3 core-h, 3 jobs | | | | | |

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
  1 error (an `intervals.py profile` child hit its in-test 120 s timeout, test_model_comparison). HEAD pass (819 s), all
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
    test_model_comparison (600 s at FORK; in-test 120 s at FORK ams-optional), test_simcal_vmodel_infer (600 s at FORK
    units, 1800 s at FORK ams-optional), test_cr_propagation (600 s at FORK), test_tool_contract (in-test 120 s deadline
    at FORK), test_g4sim_digi_assess and test_control_layer_model (timing-dependent assertions at FORK). None left out.
  - Sizing: 1-CPU times from gate-4 g2-to (tool_contract 219 s, cr_propagation 78, model_comparison 35, unbinned_fit 34,
    vmodel_infer 21) plus m1 (no 1-CPU time; up to 600 s taken) and about 50 s for the last two: about 1040 s, x 2.1 =
    about 36 min < 01:00:00. One chunk at exactly the S6 pilot values, so it is its own pilot (single-chunk ruling,
    as the 12-08 font reruns); no full request follows.
  - Note: the ams-optional FORK timeout ran in the no-AMS copy; MODE=modules reruns it in the normal tree (the harness
    has no no-AMS modules mode). HEAD ams-optional passed.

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
