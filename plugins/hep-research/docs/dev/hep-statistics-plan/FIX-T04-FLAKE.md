# FIX-T04-FLAKE Timing flake in t04 TimedOutIsIncomplete

- Spec: follow-up (user 2026-12-14 "do Follow-ups"); known flake listed in brief-common "Phase 3"
- Branch / FORK: hepstats/fix-t04-flake / 2ca4c7e09 (integration head)
- Status: in progress (ready for review)

## Current state check
- Failing test: `tests.adapters.test_t04_evaluation_tasks` `TimedOutIsIncomplete.test_a_script_past_the_deadline_is_stopped_and_incomplete`
  (tests/adapters/test_t04_evaluation_tasks.py:643 at FORK).
- Failing logs, all with the same message
  `AssertionError: 'started' not found in "\nTIMED OUT after 1 s (the task's deadline)\n"` (test line 653):
  - T2-F2 `$HUB/.hepstats/jobs/T2-F2/units-fork/records/c0020/run-_mlwuqga/` (FORK side);
  - T2-F4 `units-fork/records/c0004/run-07wlwmlz/` and `units-head/records/c0008/run-f2dez7ss/` (both sides);
  - T2-F5 `units-head/records/c0004/run-yto4bi1h/` (HEAD side, job 8374642_3, hpa-wn11).
  Each run of the module took about 4.5-5 s; the other 41 tests passed. Login-node reruns pass.
- Code under test: `tests/adapters/t04_evaluation_tasks.py:411` `run_script` runs the child with
  `subprocess.run(..., timeout=layout.subprocess_timeout())`; on `TimeoutExpired` it writes the partial output plus
  "TIMED OUT after N s" to the log and raises `DeadlineReached` (an `Incomplete`).
  `tests/adapters/t04_evaluation_layout.py:890` `subprocess_timeout` returns the time left to the task deadline, at
  least `MINIMUM_TIMEOUT_SECONDS = 1.0` (line 857), "so a child started past the deadline stops at once".
- Diagnosis: the test sets the deadline in the past, so the child gets exactly 1 s. Within that second the child
  interpreter (`/ceph/work/.../py313/bin/python3 -B -s -E`, on ceph) must start, run the script and print "started".
  On the login node start-up takes 0.02-0.04 s (5 timed starts). On a loaded worker node with cold ceph caches it took
  more than 1 s, so the child was killed before it printed anything and the log held only the TIMED OUT line.
  Reproduced: a child that waits 1.5 s before printing "started" (simulated slow start) loses "started" with the 1 s
  minimum and keeps it with a 10 s minimum; both raise `DeadlineReached`.
- Runner: no defect. Past the deadline, stopping the child after the minimum is the documented design (a child started
  late must stop at once). "started" missing from the log is the correct log of a child that printed nothing before it
  was stopped. No runner change is needed or made.

## Scope
Test only. Remove the race between the child's start-up and the 1 s minimum, keep every assertion of the test.

## Design
`tests/adapters/test_t04_evaluation_tasks.py`, only `test_a_script_past_the_deadline_is_stopped_and_incomplete`:
- Raise `layout.MINIMUM_TIMEOUT_SECONDS` to 10 s for this test only (restored with `addCleanup`, the same pattern as
  `tests/adapters/test_t07_evaluation_scoring.py:1439`). 10 s is far above any observed start-up and far below the
  child's 60 s sleep. The deadline is still in the past, so the runner takes the same past-deadline path.
- Kept assertions: `Incomplete` raised, elapsed < 30 s, "timed out" in the message, "started" in the log.
- Added assertions (stricter, not weaker): `subprocess_timeout()` equals the minimum before the run (the past-deadline
  path is the one tested); the message says "timed out after 10 s"; the log lacks "RESULT ok: never" (the child was
  stopped, it did not finish).
- The 1 s production value stays pinned by `tests/adapters/test_t04_evaluation_layout.py:668`.
- No CHANGELOG/VALIDATION entry: a test-only change, nothing shipped changes (tests/adapters is not shipped).

## Verification
- Baseline (FORK 2ca4c7e09, lrun): `tests.adapters.test_t04_evaluation_tasks tests.adapters.test_t04_evaluation_layout`
  97 tests OK (7.2 s), `$HUB/.hepstats/FIX-T04-FLAKE/baseline/units.txt`. Static static-check campaign not run at
  FORK yet (step-7/10 campaigns come after review).
- Tests (HEAD, lrun): the same two modules, 97 tests OK (15.5 s; the changed test now takes about 10 s).
- Load run (login node, 32 CPUs, load average about 3 at start): `$HUB/.hepstats/tmp/FIX-T04-FLAKE/load.sh 24 4`
  under one lrun, 24 parallel copies of the single test, 4 rounds: 96/96 OK, each 10.00-10.02 s, wall 52 s. Logs in
  `$HUB/.hepstats/tmp/FIX-T04-FLAKE/load/`.
- `tools/check_naming.py --base "$(cat $HUB/BASE_COMMIT)"` at 326ea536b: status pass, no new findings, no stale gaps
  (`$HUB/.hepstats/FIX-T04-FLAKE/naming.json`).
- `tests.adapters.test_e6_harness_carried` (the other class-1 reader; it imports test_t04_evaluation_tasks in
  `FailedT07CheckReachesTheOutcome.setUp` for `T07Markers` only, never `TimedOutIsIncomplete`) at HEAD with lrun: OK.
- Full checks: pending (after review). Proposed (see Batch runs).

## Independent review

## Test timings and optional modules
No new module. `tests.adapters.test_t04_evaluation_tasks` grows by about 9 s (about 5 s to about 15 s).

## Deferred metamorphic tests
None (test-only change).

## Batch runs
Proposed, not frozen (after review):
- Repeat campaign (pilot one chunk, then full): `WP=FIX-T04-FLAKE; K=repeat-head; COMMIT=<HEAD>; MODE=modules;
  WARGS="--list <tests:adapters:test_t04_evaluation_tasks repeated 40 times, joined by +>"; ITEMS=40; CHUNK=1;
  SEED=1`, throttle 10, exclude list via `add_exclude_wn11.sh`. One module run per chunk, because `hepstats_job.py`
  `run_modules` names each log after the module, so repeats inside one chunk would overwrite their logs; 40 chunks
  also spread the runs over many nodes. About 40 x 20 s, under 0.3 core-hours. Expected: 40/40 OK, and no
  "'started' not found" in any log.
- Step-7/10 readers. Module list (brief-common rule, the unmodified common `modlist2.py`, copied from
  `$HUB/.hepstats/FIX-GEANT4-ASYM/` with its `fixed.list`, empty extra and old lists, run on
  `git diff --name-only 2ca4c7e09 326ea536b`; files in `$HUB/.hepstats/FIX-T04-FLAKE/modlist/`): 333 modules in
  `modlist2.tsv`: 2 class 1 (tests.adapters.test_t04_evaluation_tasks, tests.adapters.test_e6_harness_carried),
  0 class 2 (no module imports the changed test file at module level; the e6 import is class 1), 272 class-3 whole-tree
  scanners/globs/loaders, 33 fixed brief-common modules (test_batch_privacy among them), 26 --help runners. Excluded
  597 (`modlist2.excluded.tsv`): 531 no edge, 66 test modules of registered profiles (static profile-tests check,
  ruling 2026-12-07). The rule's class 3 is what makes the set large: for a one-test change, the only modules that can
  change outcome are the two class-1 modules (the test file is not shipped, read as data, or imported by any tool), and
  the scanners only see one more test file with no new names, paths or literals. Recommendation for review: run the
  two class-1 modules plus the repeat campaign, and the full 333-module list only if the reviewer asks for it (FORK
  and HEAD, test_batch_privacy as its own single-chunk campaign).

## Open issues
None.
