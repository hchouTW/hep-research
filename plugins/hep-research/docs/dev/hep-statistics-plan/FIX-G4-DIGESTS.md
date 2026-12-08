# FIX-G4-DIGESTS geant4-thin-silicon replay fails on stale tool digests (FIX-STATUSES) and code paths (R6b)

- Spec: orchestrator fix package (no Part B section); follows FIX-STATUSES (c10f5c45d, a99687b6a, stale digests) and R6b
  (3819630f9, stale code_paths)
- Branch / FORK: hepstats/fix-g4-digests / fa7345440
- Status: done-ready-for-review of step 9 (step 8 ACCEPT 2026-12-08; its condition met: the full runs match FORK module
  by module except test_geant4_thin_silicon, and the flaky test_multiple_testing property case noted below)

## Current state check
- Found by R7b's FORK batch run: `$HUB/.hepstats/jobs/R7b/units-fork4`, chunk c0011,
  `tests.examples.test_geant4_thin_silicon`: 7 failures of `J14Replay.test_reproduces_the_committed_output`, one per
  study record. The log lists 3 differences per file (the AssertionError text is truncated, "[145 chars]"):
  `$.extension.tools[0].version`, `$.extension.tools[1].version` and `$.provenance.code_paths: length 35 != 34`.
  The same run's chunk c0000 also has `tests.adapters.test_batch_privacy` failing at FORK; that module reads no file
  this package changes (out of scope, noted for the orchestrator).
- Cause: FIX-STATUSES appended two statuses to the `STATUSES` tuples of
  `skills/hep-detector/scripts/check_geant4_study.py` and `geant4_benchmarks.py`, whose sha256[:16] the study records
  carry as `extension.tools[].version`; the example was not regenerated. At FORK the scripts hash to
  `bbc9a4e7ba067db9` and `9958f9dd1728a926` (sha256sum), the committed records hold `1cdfbb85dc3ef34e` and
  `0fce726f210282bf`.
- The code_paths difference has a different, older cause: `provenance.code_paths` (core/trace.py: the plugin .py
  files loaded when the envelope is written) now includes `core/stats/applicability.py`. R6b (3819630f9) added the
  module-level import at `core/stats/poisson_diagnostics.py:71`, which the study loads through check_geant4_study ->
  `core.stats.batch_means` -> `poisson_diagnostics` (step-8 review). So the 34-entry code_paths has been stale, and
  this test failing on integration, since R6b was integrated; R6b's checks did not catch it. Only the two digests go
  back to FIX-STATUSES. It is provenance metadata, not a result.
- Precedent: a8b116578 and 51977aa4d ("docs: geant4-thin-silicon: regenerate the study records (… tool hash)")
  changed only the `tools[].version` lines of the same 7 files (14 and 7 lines).
- Replay vs committed (login node, `python3 examples/geant4-thin-silicon/run.py --out <scratch>`, exit 0, all criteria
  pass; structured JSON diff of every file): beyond the two fields above, the only differences are of the kinds the
  test tolerates and that the precedent left as committed: writer versions (`contract_version`,
  `versions.contracts`, `versions.plugin`), sha256 of files the replay itself writes (`input_manifest[1]`), and
  last-bit floats (`detection_limit_relative` 0.06793162748330063 vs …62, 0.03940428593124131 vs …1304; relative
  difference about 1e-16, within the test's 1e-9). No decision, label, status, count or input hash differs.
- Ownership: `examples/geant4-thin-silicon/` is not a core module in `core/OWNERS.json` (`examples` appears only as a
  consumer of `repro`), lies under no skill folder and is not protected (`core/protected` holds code only; no
  protected-file list names example outputs). Not A4 #2. Other places holding the old digests:
  `release-manifests/0.71.0`–`0.77.0` (released trees; never edited) and
  `examples/design-minimal-spectrometer/output/artifacts/studies/*/study.computational-run.json` (9 files), whose
  test compares only `results.json` and passes at FORK (R7b units-fork4); left unchanged (out of scope).

## Scope
(a) as specified, narrowed to what the replay test reports: in the 7 study records under
`examples/geant4-thin-silicon/output/artifacts/` update `extension.tools[].version` (2 per file) and insert
`core/stats/applicability.py` into `provenance.code_paths` (1 per file). Everything else in `output/` stays as
committed, as in the precedent (a full rewrite of `output/` would also churn writer versions and last-bit floats).
No code, test, threshold, CHANGELOG or VALIDATION change in this commit; no sci-fix entry (the fix restores a
regeneration step, no wrong behaviour).

## Design
- Method (precedent): replay with run.py into a scratch folder, compare field by field, then edit only the
  differing fields in the committed files: the two digests by exact string replacement, the code path by inserting
  one line after `core/stats/_poisson.py` (a script asserted that each patched list equals the replay's list).
- Why hand-edited fields and not a full regeneration under `HEP_RESEARCH_REPRODUCIBLE=1` (A3.1,
  `docs/maintenance.md:380-383`): the switch has no effect on this example. Neither `run.py`, `check_geant4_study.py`
  nor `geant4_benchmarks.py` uses `core/repro`; the step-8 reviewer showed that a replay with the switch is
  byte-identical to one without (`diff -rq` empty), and that for all 7 records its `code_paths`, `extension.tools` and
  `code_tags` equal the committed HEAD values. A full rewrite would only have churned values the test tolerates:
  writer versions, last-bit floats from the full regeneration in 409251789 on another libm (`docs/maintenance.md`
  says not to commit last-digit float moves alone) and the input_manifest sha256 of `benchmarks-*.json`.
- Commit 4e1d0afa6: 7 files, 21 insertions, 14 deletions:
  14 × `"version"` (7 × check_geant4_study.py 1cdfbb85dc3ef34e → bbc9a4e7ba067db9, 7 × geant4_benchmarks.py
  0fce726f210282bf → 9958f9dd1728a926) and 7 × `+ "core/stats/applicability.py",`.
- Files that hash these records: only release manifests (unchanged by rule). `tests/contracts/gate_verdicts.json`
  holds ok/strict_ok flags only.

## Verification
- Baseline (FORK): R7b units-fork4 c0011: test_geant4_thin_silicon 7 failures (the digests and code_paths).
- After (login node, 2026-12-08, `$HUB/.hepstats/FIX-G4-DIGESTS/after/`):
  - `tests.examples.test_geant4_thin_silicon`: 7 tests, OK (1 skip: live Geant4 run), 11.6 s.
  - Block-0 CHECKS 0–8 (check_wiring, measure_entrypoints --no-cli, check_routing_static, check_layering,
    test_routing_tables, test_core_stats_guide, test_cap_override_s7, test_documented_output_claims,
    test_shipped_links): all exit 0.
  - `check_wiring.py --since fa7345440`, append-only check (CHANGELOG/VALIDATION unchanged), signed-off sci-fix
    check ("none"), path-join check (no .py changed), `contracts/validate.py` on the 7 records, `scifix_ledger.py
    report`, `reference_inventory.py --check`, `skill_scripts.py --check`, `capability_map.py --check`: all exit 0.
- Full checks: static check campaigns at FORK and HEAD and module pilots (Batch runs). Expected: static identical
  at FORK and HEAD, with the known `packaging_scan` VALIDATION.md large-file failure at both (FIX-VALIDATION-VOLUMES);
  units: test_geant4_thin_silicon fails at FORK and passes at HEAD, every other module the same.
- VALIDATION.md evidence section HEPSTATS-FIX-G4-DIGESTS appended at step 9 (append only).

units4-fork full run (units4-fork-11, FORK fa7345440, job 8242213, chunks c0001-c0013 all COMPLETED; nodes hpa-wn23
(c0001-c0004) and hpa-wn19 (c0005-c0013), 8:18-14:29 wall per chunk). Own scan with
`$HUB/.hepstats/FIX-G4-DIGESTS/scan.py` over c0000 (pilot) and c0001-c0013 (tabulation in `units4-fork.scan.json`):
791/791 module logs, none missing or extra, no NUL bytes, every summary present; 12,943 tests, sum of unittest times
8,316 s. 786 modules OK; 5 FAILED:
- tests.examples.test_geant4_thin_silicon (failures=7, skipped=1): the defect this package fixes;
- tests.tools.test_run_all_checks (1): `test_at_most_a_tenth_of_the_modules_lack_a_timing`, 85 > 78 modules without
  a timing (integration-wide; timings are added by the orchestrator per A3.1);
- tests.examples.test_published_comparison (1): `test_files_read_match_the_committed_output`, files-read list
  differs (`contracts/schemas/ext_statistical_result_v3_32.json` read vs committed list);
- tests.skills.hep_statistics.test_multiple_testing (1): property `test_adjusted_bounds_and_nesting`,
  falsifying example ('bonferroni', 'sidak', [0.25], 0.25);
- tests.adapters.test_batch_privacy (1): `test_planted_account_fails_the_packaging_check` (also failed at FORK in
  R7b units-fork4).
None of the four non-g4 failures reads a file this package changes.

units4-head full run (units4-head-12, HEAD 4e1d0afa6, job 8243546, c0001-c0013 all COMPLETED on hpa-wn23, 8:48-15:06
wall per chunk). Same scan (`units4-head.scan.json`): 791/791 logs, none missing or extra, no NUL bytes, every summary
present; 12,943 tests, sum of unittest times 8,967 s. 788 OK, 3 FAILED.

FORK vs HEAD, all 791 modules (test count and final status), c0000-c0013:
- identical for 789 modules, including the three failures common to both ends, whose FAIL lines and assertion
  messages are identical at FORK and HEAD (test_run_all_checks, test_published_comparison, test_batch_privacy);
- tests.examples.test_geant4_thin_silicon: FORK FAILED (failures=7, skipped=1) -> HEAD OK (skipped=1), 7 tests at
  both (the fix);
- tests.skills.hep_statistics.test_multiple_testing: FORK FAILED (failures=1) -> HEAD OK, 24 tests at both. Not a
  change of this package (neither `core/stats/multiplicity.py` nor the test changed; `git diff fa7345440 4e1d0afa6`
  touches only the 7 study records). The failing test is the Hypothesis property `test_adjusted_bounds_and_nesting`
  (random search, max_examples 200, no fixed seed), which found the case p = [0.25], level 0.25 at FORK only:
  "AssertionError: False is not true : ('bonferroni', 'sidak', [0.25], 0.25)". Reproduced deterministically on the
  login node: `mt.adjust([0.25], "sidak")` = 0.24999999999999997 but `mt.reject([0.25], "sidak", 0.25)` = [False],
  while Bonferroni rejects; a floating-point tie at p == level with m = 1. It passed at FORK and HEAD in R8's runs.
  So the module is flaky by search, and the case it finds is a real pre-existing boundary inconsistency in
  `core/stats/multiplicity.py` (see Open issues).
Step-8 condition: met.

A9.6 evidence (modules campaigns; no study): partition `edr1-al9_short_serial`; Python 3.13.18, NumPy 2.4.6, SciPy
1.17.1 (env.lock); nodes from `sacct -j <ids> --format=JobID,NodeList`.

| request | commit | Slurm job ids | nodes | core-h | merged | verdict |
|---|---|---|---|---|---|---|
| static-fork-1 (check) | fa7345440 | 8239765 | hpa-wn08 | 1.08 | 29/1/2 | baseline |
| static-head-2 (check) | 4e1d0afa6 | 8239948 | hpa-wn24 | 0.94 | 29/1/2 | same as FORK |
| units4-fork-9, -11 | fa7345440 | 8241053, 8242213 | hpa-wn23, wn19 | 2.48 | 786/791 OK, 12,943 tests | g4 defect + 4 pre-existing |
| units4-head-10, -12 | 4e1d0afa6 | 8241088, 8243546 | hpa-wn23 | 2.78 | 788/791 OK, 12,943 tests | fixed; else as FORK |

Config / bundle: units4-fork c59f1418b341 / ebfa56278824; units4-head fd73f01784c3 / e5a9a11b007e (static as above).
All chunks COMPLETED in one attempt; total about 7.3 core-hours. Run worktrees
`run-FIX-G4-DIGESTS-{static-fork,static-head,units-fork,units-head,units2-fork,units2-head,units3-fork,units3-head,units4-fork,units4-head}`
can be removed (units, units2 never ran; units3 closed invalid).

## Independent review
2026-12-08, fresh-context reviewer (run by the orchestrator; `$HUB/.hepstats/reviews/FIX-G4-DIGESTS-step8.md`):
ACCEPT, conditional on the full runs units4-fork-11 and units4-head-12 (c0001-c0013) matching FORK module by module
except test_geant4_thin_silicon. No blocking findings. Verified: only the 7 records' three fields changed (key-by-key
JSON over all 53 output files), digests recomputed from the git blobs, code_paths deterministic (snapshot in the
checker subprocess), test FORK 7 failures -> HEAD OK, campaigns as recorded. Non-blocking notes, handled in the
record only (no code or study record changed): (1) code_paths staleness dates from R6b: title, Spec line and Current
state corrected; (2) switch equivalence named in Design; (3) design-minimal-spectrometer follow-up recorded as
required, with the reviewer's scan, under Open issues; (4) the scan found no other unknown staleness; (5) Status line
fixed; VALIDATION.md section prepared, appended after the full-run comparison.

## Step 0 default tools

## Test timings and optional modules
No new test modules; none need pyhf or ROOT.

## Deferred metamorphic tests
None (no executable behaviour changed).

## Batch runs
Prepared 2026-12-08 with block 5 (not submitted); FORK fa7345440, HEAD 4e1d0afa6.

Module list `$HUB/.hepstats/FIX-G4-DIGESTS/units.list` (791 modules; same list at FORK and HEAD). Coverage rule
(brief, approver item 7), satisfied by the pre-approved simplest route:
- all 788 `tests/**/test_*.py` modules at FORK (`git ls-files`), which contain every class-1 reader of the changed
  files (test_geant4_thin_silicon and any test that scans `examples/`), the class-3 whole-tree scanners and earlier
  lists; class 2 is empty (no .py changed);
- out of tree, by dotted name: `docs:dev:cr-propagation:test_workflow_check`,
  `profiles:theory:cr-positron-phenomenology:tests:test_model` and `…:test_artifacts` (profile not in
  profiles/registry.json, so no static profile-tests check covers it).
- Left out, with reasons: the test modules of the 14 registered profiles (`profiles/*/*/tests/`, including
  ams-02 `test_docs_consistency`, the only out-of-tree module that mentions `examples`) are covered by the static
  campaigns' `profile-tests:<id>` checks at FORK and HEAD (user ruling 2026-12-07);
  `skills/hep-computing/assets/event-display/test_page.py` holds no unittest TestCase (a Playwright/Chromium CLI check
  of a built bundle; `python3 -m unittest` reports "NO TESTS RAN") and reads no example output.
- Order and chunks (superseded first attempt, `units.list`): 12 chunks of 66 balanced on `tools/module_timings.json`
  with the 88 untimed modules counted 15 s; the record called that "up to about 46 min per chunk worst case". That
  estimate was wrong: earlier campaigns measured some untimed modules far higher (test_momentum_scale_fit 525 s,
  test_cherenkov_time_imaging 134 s, test_t_align_alignment_solver 82 s, test_t_hadbench_response 79 s), which put
  c0011 at about 3200-4400 s. The approver rejected both pilots on item 5 (first rejection).
- Order and chunks (second attempt, superseded, `$HUB/.hepstats/FIX-G4-DIGESTS/units2.list`, the same 791 modules in a new order;
  estimates in `units2.estimates.json`): per module, the maximum `Ran ... in X s` over every module log under
  `$HUB/.hepstats/jobs/*/*/records/` (547 modules; `measured.json`), else 3x the recorded seconds (218), else 60 s
  (26 modules with neither: 22 hep_detector f_/h_/t_ modules, test_repro, test_simcal_chain_rule_oracle,
  test_numeric_comparator and the two cr-positron-phenomenology modules), plus 5 s start-up each. Total about
  23,800 s. 12 chunks would need about 1990 s each, above the 1800 s target, so the list is balanced
  (capacity-limited greedy) into 24 chunks of 33 (last 32): estimates 984-1009 s per chunk, max 1009 s (about 3.6x
  under the 1 h limit). Chunk c0000 starts with tests.examples.test_geant4_thin_silicon.
- Throttle: block 5 sets `throttle = min(throttle_campaign, chunks)`, so units2 had throttle 24. Block 6 counts each
  campaign's config throttle against the global limit of 200 (the binding constraint), so splitting the full request
  into CHUNKS halves would not lower it. The orchestrator chose 14 chunks of about 60 (2026-12-08); units2 was
  superseded before approval and never run.
- Order and chunks (current, `$HUB/.hepstats/FIX-G4-DIGESTS/units3.list`, the same 791 modules, same estimates as
  units2; `units3.estimates.json`): capacity-limited greedy balance into 14 chunks of 57 (last 50): estimates
  1667-1712 s per chunk, max 1712 s (about 2.1x under the 1 h limit); throttle 14. Chunk c0000 starts with
  tests.examples.test_geant4_thin_silicon. Same list at FORK and HEAD.

| request | kind | commit | campaign | resources | throttle | max core-hours |
|---|---|---|---|---|---|---|
| FIX-G4-DIGESTS-static-fork-1 | full (check) | fa7345440 | static-fork | 8 CPU, 16000 MB, 2 h; static, 1 shard, jobs 2 | 1 | 48 |
| FIX-G4-DIGESTS-static-head-2 | full (check) | 4e1d0afa6 | static-head | same | 1 | 48 |
| FIX-G4-DIGESTS-units-fork-3 | pilot (c0000) | fa7345440 | units-fork | rejected at approval (item 5, chunk timing), not run | - | - |
| FIX-G4-DIGESTS-units-head-4 | pilot (c0000) | 4e1d0afa6 | units-head | rejected at approval (item 5, chunk timing), not run | - | - |
| FIX-G4-DIGESTS-units2-fork-5 | pilot (c0000) | fa7345440 | units2-fork | superseded before approval (throttle 24), never run | - | - |
| FIX-G4-DIGESTS-units2-head-6 | pilot (c0000) | 4e1d0afa6 | units2-head | superseded before approval (throttle 24), never run | - | - |
| FIX-G4-DIGESTS-units3-fork-7 | pilot (c0000) | fa7345440 | units3-fork | ran (job 8240054, hpa-wn24); closed invalid (ceph fault) | 14 | 29 |
| FIX-G4-DIGESTS-units3-head-8 | pilot (c0000) | 4e1d0afa6 | units3-head | ran (job 8240190, hpa-wn24); closed invalid (ceph fault) | 14 | 29 |
| FIX-G4-DIGESTS-units4-fork-9 | pilot (c0000) | fa7345440 | units4-fork | 1 CPU, 2000 MB, 1 h | 14 | 29 |
| FIX-G4-DIGESTS-units4-head-10 | pilot (c0000) | 4e1d0afa6 | units4-head | same | 14 | 29 |
| FIX-G4-DIGESTS-units4-fork-11 | full c0001-c0013 | fa7345440 | units4-fork | 1 CPU, 2000 MB, 1 h | 14 | 29 |
| FIX-G4-DIGESTS-units4-head-12 | full c0001-c0013 | 4e1d0afa6 | units4-head | same | 14 | 29 |

Config / bundle: static-fork 1ce67ed61cea / ad0c4f601010; static-head e59964e1bb46 / 22162932ef40; units-fork
9131537f5e26 / 23dd6a3e9da5 (rejected); units-head b0fffc3659bb / a745affcca7c (rejected); units2-fork 3b1ddcfe3471 /
9550e622a127 (superseded); units2-head 16ac77593bcd / 0775c0b0a7d8 (superseded); units3-fork 8a23a36abec8 /
8c0e58a28179; units3-head bbf85e2314f2 / 3074b9ae7ec2 (both closed invalid); units4-fork c59f1418b341 /
ebfa56278824; units4-head fd73f01784c3 / e5a9a11b007e. static-fork-1 and static-head-2 approved (2026-12-08) and
queued by the orchestrator. Full requests for c0001-c0013 follow the units4 pilots (RES from the pilots' elapsed_s
and max_rss_mb).

Results, static campaigns (collected by the orchestrator, 2026-12-08; partition `edr1-al9_short_serial`):
- static-fork-1 (fa7345440, job 8239765, hpa-wn08, 8:04) vs static-head-2 (4e1d0afa6, job 8239948, hpa-wn24, 7:03):
  identical, 29 pass / 1 fail / 2 skip at both, every one of the 32 checks with the same status (all 14
  `profile-tests:<id>` checks pass at both). Merged outputs complete, no problems or provenance warnings.
- The one failure is `packaging_scan` at both with the same single finding (VALIDATION.md large-file, 2,143,662
  bytes; 5,896 files scanned at both): the known integration-wide condition at FORK fa7345440, fixed by
  FIX-VALIDATION-VOLUMES (merged into integration at aaee53c1b after this package's FORK; FORK stays fa7345440).
- Skips at both: claude-plugin-validate, codex-plugin-load (host CLIs absent). Largest time changes: naming 130 -> 98 s,
  tmd-gaussian-lo profile tests 53 -> 43 s (node load; no file they read changed).
- units3-fork-7 and units3-head-8 approved 2026-12-08 and both ran on hpa-wn24, inside the cluster's ceph fault
  (spread to hpa-wn22-24): units3-fork-7 (job 8240054) ended "completed" but its module log
  `tests.skills.test_documented_output_claims.log` contains NUL bytes (file-system corruption); units3-head-8 (job
  8240190) FAILED after 92 s with exit 120. User decision (relayed by the orchestrator, 2026-12-08): pause, cancel,
  redo. The orchestrator closed both campaigns as invalid in the ledger; their outputs are not used as evidence.
- Redo: new campaigns units4-fork (FORK) and units4-head (HEAD) frozen with the same `units3.list`, 14 chunks of 57,
  same resources (1 CPU, 2000 MB, 1 h) and throttle 14; c0000 pilot requests units4-fork-9 and units4-head-10.
  Submission waits until the cluster is healthy.

units4-fork-9 pilot (FORK fa7345440, chunk c0000, job 8241053, hpa-wn23, 13:54 wall; submitted after the user resumed
submissions with scanning, about 02:40Z 2026-12-08). Own scan of
`$HUB/.hepstats/jobs/FIX-G4-DIGESTS/units4-fork/records/c0000/`: 57 module logs for the 57 listed modules (none missing,
none extra), no NUL byte in any log, every log ends with a `Ran N tests` line and an OK/FAILED summary.
- 56/57 modules OK, 848 tests, sum of unittest-reported times 806 s; adapter status: elapsed 834 s, max RSS 255 MB
  (estimate for c0000 was 1697 s, so about 0.5x).
- The one failure is the expected baseline: tests.examples.test_geant4_thin_silicon FAILED (failures=7, skipped=1),
  one failure per study record (the 7 files of commit 4e1d0afa6), each with exactly the three differences
  `extension.tools[0].version` (bbc9a4e7ba067db9 vs 1cdfbb85dc3ef34e), `extension.tools[1].version`
  (9958f9dd1728a926 vs 0fce726f210282bf) and `provenance.code_paths: length 35 != 34`.

units4-head-10 pilot (HEAD 4e1d0afa6, chunk c0000, job 8241088, hpa-wn23, 8:05 wall). Own scan, same method: 57/57 logs,
no NUL bytes, every summary present; 57/57 modules OK, 848 tests, sum of unittest times 456 s; adapter status:
elapsed 485 s, max RSS 259 MB.

c0000 FORK vs HEAD, module by module (test count and final status): identical for 56 modules; the only difference
is tests.examples.test_geant4_thin_silicon, FORK FAILED (failures=7, skipped=1) -> HEAD OK (skipped=1), 7 tests at
both. Largest time changes (node load and cache, no file they read changed): test_design_minimal_spectrometer
254 -> 67 s, test_cherenkov_ring_reconstruction 89 -> 39 s, test_review_end_to_end 89 -> 67 s.

Font-cache note (orchestrator, 2026-12-08): the shared matplotlib font cache was empty from 01:32Z to about 05:00Z,
so modules that draw text errored identically at both ends; fixed with the user's approval. c0000 holds none of the
6 affected modules (tests.examples test_ams_flux_ratio, test_collider_angular,
test_detector_resolution_and_recasting, test_ml_classifier_to_inference; test_spectrum_plot_com5; test_ci_plan), so
both pilots are unaffected; the full runs start after the fix.

Full requests (block 5, 2026-12-08): units4-fork-11 and units4-head-12, chunks c0001-c0013, same configuration as
the pilots (config hashes unchanged: c59f1418b341, fd73f01784c3). Sizing: time stays 1 h: the pilots took 834 s
(FORK) and 485 s (HEAD) for a chunk estimated at 1697 s (0.49x and 0.29x); the largest remaining estimate is 1712 s,
so about 840 s expected at the FORK ratio, about 4.3x headroom (2.1x even at the full estimate). Memory stays
2000 MB: the pilots peaked at 255-259 MB, but other chunks hold modules that reached 1009 MB in R7b units-fork4
(one 20-module chunk), so the pilot peak alone would under-size them; 2000 MB is about 2x that observed maximum.

## Open issues
- 2026-12-08 orchestrator decision: the `core/stats/applicability.py` addition to `provenance.code_paths` is accepted
  as provenance metadata (not a physics value), alongside the two tool digests.
- Not in scope, for the orchestrator: `tests.adapters.test_batch_privacy` failed at FORK in R7b units-fork4 c0000.
- Pre-existing, for the orchestrator (found by this package's FORK run, not caused by it):
  `core/stats/multiplicity.py` Sidak at a tie p == level with m = 1: adjust gives 0.24999999999999997 but reject
  gives False for p = [0.25], level 0.25 (Bonferroni rejects), so the Hypothesis nesting property in
  test_multiple_testing fails whenever its random search hits that case. Owner: hep-statistics (TST-2 area).
- REQUIRED follow-up (not optional; step-8 review finding 3): `docs/maintenance.md:380-383` names
  design-minimal-spectrometer (with geant4-thin-silicon and design-search-j16) as an example to regenerate whenever
  `check_geant4_study.py` changes. Its 9 `output/artifacts/studies/*/` records carry the pre-FIX-STATUSES
  `1cdfbb85dc3ef34e` / `0fce726f210282bf`: N4-TRK1, N4-TRK100, N6-CAL10, N6-CC500, N6-TRK1 (study and
  study-notails), N6-TRK100, N8-TRK1, N8-TRK100; through the same import chain they probably also hold the 34-entry
  code_paths (not replayed). Its test compares only `results.json`, so it passes; left out of this package by the
  narrowed scope and the orchestrator's decision, to be done as a separate package.
- Reviewer's scan (step 8, every git-tracked JSON with `tools[]` entries named `*.py` and a 16-hex version, compared
  with sha256[:16] of the current file): no unknown staleness. Outside the 9 records above, every stale entry is in a
  `recorded/` folder or a byte copy of one, stale by design (`recorded/` is replayed, never re-recorded):
  design-minimal-spectrometer `recorded/` 11 study records (`dedc2c52621c0505` / `42dde9ff11e315fe`) and 6
  `geant4_verify.py` checks (`50cfe683fb8f1d58`); design-search-j16 `recorded/` 1 study record (`401158b903e87ec5` /
  `8f38f67dc6ef8d00`); design-minimal-spectrometer `output/` ladder and msref (copytree copies of `recorded/`,
  `run.py:358`). Release manifests 0.71.0-0.77.0 and VALIDATION.md line 17243 hold old values by rule.
