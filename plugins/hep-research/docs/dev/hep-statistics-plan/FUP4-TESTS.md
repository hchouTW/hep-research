# FUP4-TESTS Load-sensitive tests, the t04 deadline and the packaging-scan race

- Spec: post-phase-4 follow-up (USER 2026-12-19 "fix Open items recorded at gate 4"); items from
  `gate4-eval-9a53e877a.md` "Open items" and progress.md GATE-4 items (t04 recurrence 2026-12-17; race 2026-12-17)
- Branch / FORK: hepstats/fup4-tests / faaeaa614 (integration after FUP4-LAYER and FUP4-REUSE; main 0.82.0 cb5eef14f)
- Status: in progress (step 7: Slurm campaigns requested)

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

## Open issues
- 2026-12-20, orchestrator relaying the USER DECISION:
  - (1) APPROVE the pins in hep-detector's test_momentum_scale_fit.py and test_t12_runtime.py;
  - (2) APPROVE the t04 fix (communicate() after kill; minimum max(10 s, 10x the measured start-up));
  - (3) APPROVE the test_cli_runs CPU-time bound of 120 s over the process tree, with a 480 s wall guard and the
    child pinned to one thread;
  - (4) APPROVE the packaging-scan temporary mirror root;
  - (5) the user chose ONE CENTRAL PIN in run_all_checks.py (harness change approved), covering test_robust,
    test_unbinned_fit, test_model_comparison, test_cr_propagation and future modules. The per-file pins stay.
- Site: at 09:45Z on 2026-12-20 hpa-wn12 was drained (ceph_write_problem), joining wn05 (07:32Z). `sinfo` shows no
  schedulable node outside the exclude list, so the campaigns wait for the site.
