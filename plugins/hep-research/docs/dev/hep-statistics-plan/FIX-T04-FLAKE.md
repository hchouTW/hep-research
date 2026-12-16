# FIX-T04-FLAKE Timing flake in t04 TimedOutIsIncomplete

- Spec: follow-up (user 2026-12-14 "do Follow-ups"); known flake listed in brief-common "Phase 3"
- Branch / FORK: hepstats/fix-t04-flake / 2ca4c7e09 (integration head)
- Status: done, ready for merge (step 10 complete; review r1 ACCEPT-CONDITIONAL, C1-C4 met)

## Current state check
- Failing test: `tests.adapters.test_t04_evaluation_tasks` `TimedOutIsIncomplete.test_a_script_past_the_deadline_is_stopped_and_incomplete`
  (tests/adapters/test_t04_evaluation_tasks.py:643 at FORK).
- Failing logs, all with the same message
  `AssertionError: 'started' not found in "\nTIMED OUT after 1 s (the task's deadline)\n"` (test line 653):
  - T2-F2 `$HUB/.hepstats/jobs/T2-F2/units-fork/records/c0020/run-_mlwuqga/` (FORK side);
  - T2-F4 `units-fork/records/c0004/run-07wlwmlz/` and `units-head/records/c0008/run-f2dez7ss/` (both sides);
  - T2-F5 `units-head/records/c0004/run-yto4bi1h/` (HEAD side, job 8374642_3, hpa-wn11).
  Each run of the module took about 4.5-5 s; the other 41 tests passed. Login-node reruns pass.
  Real Slurm rate (review r1 C3, reviewer's scan `$HUB/.hepstats/tmp/review-FIX-T04-FLAKE-r1/t04-failing-logs.txt`):
  11 of the 105 Slurm runs of this module under `$HUB/.hepstats/jobs/` failed (10.5 %), all with "'started' not
  found"; the other 94 were OK. Packages: T2-F2, T2-F4 (2), T2-F5, INF-4, INF-5, MOD-1, MOD-7, R10b, R3a and R8, on
  both FORK and HEAD sides. All 11 ran mid-chunk (module positions 6 to 23), never as a chunk's first module; 4 came
  right after test_geant4_element (T2-F2/F4/F5, MOD-1: the same list close in time, so confounded).
- Code under test: `tests/adapters/t04_evaluation_tasks.py:411` `run_script` runs the child with
  `subprocess.run(..., timeout=layout.subprocess_timeout())`; on `TimeoutExpired` it writes the partial output plus
  "TIMED OUT after N s" to the log and raises `DeadlineReached` (an `Incomplete`).
  `tests/adapters/t04_evaluation_layout.py:890` `subprocess_timeout` returns the time left to the task deadline, at
  least `MINIMUM_TIMEOUT_SECONDS = 1.0` (line 857), "so a child started past the deadline stops at once".
- Diagnosis: the test sets the deadline in the past, so the child gets exactly 1 s. Two mechanisms give the same
  symptom (review r1 C1); the logs cannot tell which one acted in each failure:
  - (a) slow child start-up: the child interpreter (`/ceph/work/.../py313/bin/python3 -B -s -E`, on ceph) must start,
    run the script and print "started" within that second. On the login node start-up takes 0.02-0.04 s (5 timed
    starts); on a loaded worker node with cold ceph caches it can take longer.
  - (b) output printed but not yet read: CPython 3.13 `subprocess.run` on POSIX handles the timeout with
    `process.kill(); process.wait(); raise` and does not call `communicate()` after the kill, so
    `TimeoutExpired.stdout` holds only what the parent's select loop had read before the timeout. A busy parent can
    miss a "started" the child already wrote.
  The 10 s minimum covers both: start-up and the parent's next read both fit well inside 10 s.
  Reproduced: a child that waits 1.5 s before printing "started" (simulated slow start) loses "started" with the 1 s
  minimum and keeps it with a 10 s minimum; both raise `DeadlineReached`.
- Runner: no verdict defect. Past the deadline, stopping the child after the minimum is the documented design (a child
  started late must stop at once; the deadline already keeps RECORD_MARGIN_SECONDS = 120 s before Slurm's end), and
  the result is DeadlineReached / incomplete, never ok or failed. Under mechanism (b) the log can drop output the child
  wrote just before the kill, a fidelity gap in "what it printed is kept" (Open issues, N2). No runner change is made.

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
- No CHANGELOG entry: the package adds no file and nothing user-visible changes (tests/ is not shipped).
- VALIDATION.md: section HEPSTATS-FIX-T04-FLAKE (appended in step 9, review r1 C4), with the campaign job ids.

## Verification
- Baseline (FORK 2ca4c7e09, lrun): `tests.adapters.test_t04_evaluation_tasks tests.adapters.test_t04_evaluation_layout`
  97 tests OK (7.2 s), `$HUB/.hepstats/FIX-T04-FLAKE/baseline/units.txt`. Static static-check campaign not run at
  FORK yet (step-7/10 campaigns come after review).
- Tests (HEAD, lrun): the same two modules, 97 tests OK (15.5 s; the changed test now takes about 10 s).
- Load run (login node, 32 CPUs, load average about 3 at start): `$HUB/.hepstats/tmp/FIX-T04-FLAKE/load.sh 24 4`
  under one lrun, 24 parallel copies of the single test, 4 rounds: 96/96 OK, each 10.00-10.02 s, wall 52 s. Logs in
  `$HUB/.hepstats/tmp/FIX-T04-FLAKE/load/`. This does not separate FORK from HEAD (review r1 C2): the reviewer's
  FORK-condition rerun (1 s minimum, unchanged runner, 24 x 4 under the same kind of load, load average 3 to 21) was
  also 96/96 with "started" kept (`$HUB/.hepstats/tmp/review-FIX-T04-FLAKE-r1/probe/summary.txt`). The flake does not
  reproduce on the login node. The evidence that it is gone is the mechanism, the simulated slow start (reviewer's
  `probe/slow.txt`: delay 0.5 s at 1 s kept; 1.5 s at 1 s LOST with the Slurm message; 1.5 s and 5 s at 10 s kept), and
  the Slurm statistics (11/105 before; the repeat campaigns below).
- `tools/check_naming.py --base "$(cat $HUB/BASE_COMMIT)"` at 326ea536b: status pass, no new findings, no stale gaps
  (`$HUB/.hepstats/FIX-T04-FLAKE/naming.json`).
- `tests.adapters.test_e6_harness_carried` (the other class-1 reader; it imports test_t04_evaluation_tasks in
  `FailedT07CheckReachesTheOutcome.setUp` for `T07Markers` only, never `TimedOutIsIncomplete`) at HEAD with lrun: OK.
- Full checks (step 10, Slurm; see Batch runs): static check FORK and HEAD 30 pass, 2 skip, 0 fail, the same 32
  statuses; units2 57/57 OK at FORK and HEAD, no module differs; repeat t04 40/40 OK at FORK and at HEAD.

## Independent review

## Test timings and optional modules
No new module. `tests.adapters.test_t04_evaluation_tasks` grows by about 9 s (about 5 s to about 15 s).

## Deferred metamorphic tests
None (test-only change).

## Batch runs
Step 10 (after review r1; pilots first; every config gets `add_exclude_wn11.sh`). HEAD below is the step-9 commit
(the test code is unchanged since 326ea536b). Requests and job ids are filled in at collection.

Frozen 2026-12-14 (`$HUB/.hepstats/FIX-T04-FLAKE/prep_step10.sh`, 8-node exclude list via add_exclude_wn11.sh;
HEAD = 667f02049). Request | kind | commit | config hash | bundle | max core-hours (cap):
- FIX-T04-FLAKE-static-fork-2 | full | 2ca4c7e09 | a26641e4f700 | bad29ddd9b0e | 48
- FIX-T04-FLAKE-static-head-4 | full | 667f02049 | 31c115dee062 | 902c7ea1c405 | 48
- FIX-T04-FLAKE-units-fork-6 | pilot (single chunk, own pilot) | 2ca4c7e09 | fdc2883401fe | 69c1ea671add | 3
- FIX-T04-FLAKE-units-head-8 | pilot (single chunk, own pilot) | 667f02049 | 000a0cee24d5 | f31fd2311ecf | 3
- FIX-T04-FLAKE-repeat-fork-10 | pilot | 2ca4c7e09 | 1296ba8c5b31 | e93e4841e952 | 81
- FIX-T04-FLAKE-repeat-head-12 | pilot | 667f02049 | 6ef6da56e3d5 | a7ec794ed79e | 81
- FIX-T04-FLAKE-ctx-fork-14 | pilot | 2ca4c7e09 | 3e6fecaccc25 | 2d3d5048ca48 | 21
- FIX-T04-FLAKE-ctx-head-16 | pilot | 667f02049 | 3ba78d2ac9d7 | 1f17f48cca82 | 21
The caps come from the default 1 h time limit x 2 attempts per chunk; the expected use is about 3 core-hours.

| campaign | commit | items / chunk | purpose | pass rule |
|---|---|---|---|---|
| repeat-fork / repeat-head | 2ca4c7e09 / HEAD | 40 x tests.adapters.test_t04_evaluation_tasks, 1 per chunk (40 chunks), throttle 10 | real-node failure rate, fresh jobs | HEAD 0 failures; FORK count recorded beside it |
| units2-fork / units2-head | 2ca4c7e09 / HEAD | 57 modules, 1 chunk (own pilot) | step-10 readers (below) | no new failure at HEAD vs FORK |
| static-fork / static-head | 2ca4c7e09 / HEAD | check, `--layout static --shards 1 --jobs 2` | step-10 static check | no new failure at HEAD vs FORK |

- If FORK also has 0 failures in repeat, the campaigns could not tell the two apart; the mechanism and the
  slow-start probe then stay the main evidence.
- Step-10 readers (first freeze units-fork/-head, 18 modules; superseded by units2, see below): the 2 class-1 modules (tests.adapters.test_t04_evaluation_tasks,
  tests.adapters.test_e6_harness_carried) and the reviewer's 11 tests/-text scanners (tests.tools.test_subprocess_timeouts,
  tests.core.test_constant_literals, tests.tools.test_pyproject, tests.tools.test_check_packaging_size,
  tests.tools.test_check_instruction_text, tests.tools.test_check_retired_names, tests.tools.test_check_layering,
  tests.integration.test_handoffs, tests.tools.test_scifix_ledger, tests.tools.test_shipped_links,
  tests.adapters.test_batch_privacy). The reviewer ran the 11 at HEAD with lrun: 128 tests OK in 198 s.
- The VALIDATION.md readers (brief-common step-10 readers, because VALIDATION.md changed in step 9):
  tests.skills.test_doc_consistency, tests.skills.test_documented_output_claims, tests.adapters.test_calo_records,
  tests.adapters.test_photon_likelihood_records, docs.dev.cr-propagation.test_workflow_check. At the step-9 tree with
  lrun: 56 tests OK in 2.8 s (`$HUB/.hepstats/FIX-T04-FLAKE/valreaders-head.txt`). test_shipped_links and
  test_batch_privacy, also VALIDATION readers, are in the 11.
- Why the rest of the 333 (modlist2 output) is left out: the diff is assertions and comments in one test file, which is
  not shipped, not read as data by any tool and imported only by test_e6_harness_carried (class 1). The other
  modules can change outcome only by reading the text of `tests/**/*.py`; the scanners that do so are the 11 above,
  and they are run. The remaining class-3 modules glob skills, references, contracts, evidence, profiles or scripts,
  never tests/ text, and the 26 --help runners start skill scripts, none of which changed. Review r1 judged this
  reduced set justified for this change.
- Core-hours (1 CPU each): repeat about 40 x 20 s per side, ctx about 10 x 45 s per side, units about 250 s per side,
  static 8 CPUs about 10 min per side; about 3 core-hours in all, mostly the static checks.

### Approver round 1 of the step-10 requests (2026-12-14) and corrections
- Passed: static-fork-2, static-head-4, repeat-fork-10, repeat-head-12 (being submitted by the orchestrator).
- Rejected (first rejection; `$HUB/.hepstats/jobs/FIX-T04-FLAKE/approvals/`), campaigns closed by the orchestrator:
  - units-fork-6 / units-head-8: VALIDATION.md changed in step 9, but the list lacked VALIDATION readers the brief names
    (test_acts_tracking, tests.skills.test_reference_links) and test_validation_volumes, and gave no reason for the
    UNC-4 valreaders.list entries left out. Correction: new campaigns units2-fork / units2-head (below).
  - ctx-fork-14 / ctx-head-16: the record's claim was wrong. I took the 6 modules from the alphabetical log listing,
    not from the chunk's run order. In T2-F5 units-head c0004 the real order before t04 was test_unbinned_fit,
    test_cap_override_s7, test_cutflow, test_check_instruction_text, test_geant4_element, then t04 (FAILED);
    test_g4sim_translate and test_g4sim_card_extracts came later (positions 11 and 20). So the frozen ctx chunks did not
    copy the failing context. ctx is dropped (orchestrator ruling): it was optional under review C3 and has low power
    (10 chunks against a base rate of about 10 %).
- units2 list (`$HUB/.hepstats/FIX-T04-FLAKE/units2.mods`, 57 modules, same list and order at FORK and HEAD): the 18
  above, plus tests.adapters.test_acts_tracking, tests.skills.test_reference_links and tests.tools.test_validation_volumes,
  plus every remaining entry of `$HUB/.hepstats/UNC-4/valreaders.list` (51 modules; 15 were already in the list, the
  other 36 are added). No UNC-4 entry is left out, so no exclusion reason is needed; including all 36 (about 690 s
  recorded) was cheaper than tracing each one, as 24 of them mention VALIDATION. Recorded module timings sum to about
  780 s (2 modules without a timing); one chunk, 1 CPU, 2000 MB, 1 h limit.
- Repeat fulls (after the pilots): consider a 15 min time limit (approver's note), memory stays 2000 MB.
- Frozen 2026-12-14 (`$HUB/.hepstats/FIX-T04-FLAKE/prep_units2.sh`, add_exclude_wn11.sh, 8 exclude nodes):
  - FIX-T04-FLAKE-units2-fork-18 | pilot (single chunk, own pilot) | 2ca4c7e09 | cf7d5c85ddec | 4a18142db64c | 3
  - FIX-T04-FLAKE-units2-head-20 | pilot (single chunk, own pilot) | 667f02049 | 43fdf5aaebc7 | eff627d66007 | 3

### Step-10 results, first campaigns (collected 2026-12-14 06:49Z)
| campaign | Slurm job | node | window (UTC) | result |
|---|---|---|---|---|
| static-fork-2 | 8377379 | hpa-wn21 | 05:55-06:04 | 30 pass, 2 skip, 0 fail |
| static-head-4 | 8377500 | hpa-wn19 | 06:09-06:17 | 30 pass, 2 skip, 0 fail (same as FORK) |
| units2-fork-18 | 8377380 | hpa-wn19 | 06:02-06:14 | 57/57 modules OK |
| units2-head-20 | 8377532 | hpa-wn19 | 06:18-06:30 | 57/57 modules OK (same as FORK) |
| repeat-fork-10 pilot (c0000) | 8377542 | hpa-wn19 | 06:22-06:23 | t04 OK (42 tests, 5.8 s); no "'started' not found" |
| repeat-head-12 pilot (c0000) | 8377567 | hpa-wn18 | 06:28-06:29 | t04 OK (42 tests, 14.8 s); no "'started' not found" |

- Scans: 0 NUL bytes in every record and output file; no empty log; no "Failed to find font"; all sacct states
  COMPLETED, exit 0. `sinfo -R` at 06:49Z: no drained node. hpa-wn21's ceph_write_problem drain ended 02:20:12Z,
  before static-fork-2 started, so it is not a suspect under the 2-h rule; the 2-h windows of these chunks are still
  open at collection and are checked again at the final collection.
- Repeat fulls (c0001-c0039 each side), frozen with RES "1 2000 00:15:00" (approver's note; partition
  edr1-al9_short_serial), throttle 10, add_exclude_wn11.sh:
  - FIX-T04-FLAKE-repeat-fork-22 | full | 2ca4c7e09 | eb0b371ef89e | bundle e93e4841e952 (as pilot) | cap 21
  - FIX-T04-FLAKE-repeat-head-24 | full | 667f02049 | ec4872dfecd2 | bundle a7ec794ed79e (as pilot) | cap 21
  (repeat-fork-21 and repeat-head-23 are the plain b5 freezes superseded by the exclude helper.)

### Step-10 final results (block 7 closed all campaigns; scanned 2026-12-14 08:12Z)
| request | kind | commit | campaign | Slurm job ids | states | core-hours (cap) | merged | verdict |
|---|---|---|---|---|---|---|---|---|
| FIX-T04-FLAKE-static-fork-2 | full | 2ca4c7e09 | static-fork | 8377379 (hpa-wn21) | COMPLETED 0:0 | 48 | 30 pass, 2 skip, 0 fail | baseline |
| FIX-T04-FLAKE-static-head-4 | full | 667f02049 | static-head | 8377500 (hpa-wn19) | COMPLETED 0:0 | 48 | 30 pass, 2 skip, 0 fail | same as FORK |
| FIX-T04-FLAKE-units2-fork-18 | pilot (1 chunk) | 2ca4c7e09 | units2-fork | 8377380 (hpa-wn19) | COMPLETED 0:0 | 3 | 57/57 OK | baseline |
| FIX-T04-FLAKE-units2-head-20 | pilot (1 chunk) | 667f02049 | units2-head | 8377532 (hpa-wn19) | COMPLETED 0:0 | 3 | 57/57 OK | same as FORK |
| FIX-T04-FLAKE-repeat-fork-10 / -22 | pilot / full | 2ca4c7e09 | repeat-fork | 8377542 (c0000, wn19); 8377668_* (c0001-c0039: 33 wn19, 6 wn21) | 40 COMPLETED 0:0 | 81 / 21 | t04 40/40 OK | FORK count: 0 failures |
| FIX-T04-FLAKE-repeat-head-12 / -24 | pilot / full | 667f02049 | repeat-head | 8377567 (c0000, wn18); 8377707_* (c0001-c0039, wn19) | 40 COMPLETED 0:0 | 81 / 21 | t04 40/40 OK | PASS: HEAD 0 failures |

- t04 failure counts: repeat FORK 0/40, HEAD 0/40; units2 FORK 0/1, HEAD 0/1. No Slurm TIMEOUT chunk, no module
  timeout. Run time per t04 module: FORK 4.5-5.8 s, HEAD 14.2-15.3 s.
- Comparisons: static-head vs static-fork, all 32 check statuses equal (skips claude-plugin-validate and
  codex-plugin-load on both). units2 FORK vs HEAD: all 57 modules OK on both, no difference.
- FORK also had 0 failures, so the repeat campaigns could not tell FORK from HEAD (recorded per review C3).
  Fresh one-module jobs (t04 first in the job), even with up to 10 running at once on hpa-wn19, did not reproduce the
  mid-chunk failures (11/105 before, all at positions 6-23). The mechanism and the slow-start probe stay the main
  evidence.
- Scans: every record and output file of the 6 campaigns has 0 NUL bytes; no "Failed to find font", no "'started'
  not found", no empty module log (the one empty file per static run is its stderr.log); every merged.json is complete
  with no problems or provenance warnings; sacct `$HUB/.hepstats/FIX-T04-FLAKE/sacct-step10.txt`.
- Drains (2-h rule): nodes used hpa-wn18 (last end 06:28:51Z, window to 08:28:51Z), hpa-wn21 (last end 07:05:43Z,
  window to 09:05:43Z), hpa-wn19 (last end 07:09:03Z, window to 09:09:03Z). At 08:12Z `sinfo -R` lists no drained
  node and `sacctmgr show event Start=2026-12-14T05:00` has no event for these nodes. The last window ends at
  09:09:03Z; the orchestrator checks it once more after that time.

## Open issues
- N2 (review r1, note for the harness owner, not in this package's scope): `run_script` docstring and this test say
  "what it printed is kept", but on POSIX output still in the pipe at the kill is dropped (`subprocess.run` does
  `kill(); wait()`). Using `Popen` plus `communicate()` after `kill()`, as `subprocess.run` does on Windows, would keep
  everything the child wrote. Possible follow-up; no verdict changes.
- N4 (orchestrator, end of phase): tools/module_timings.json gives this module 8.7 s; it now takes about 15 s.
- N5/N6 (orchestrator): after merge, drop t04 TimedOutIsIncomplete from the brief-common known flakes; write the
  add_exclude_wn11.sh variant into brief-common.
