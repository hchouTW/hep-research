# STATE: hep-detector-practice

```yaml
task_file_version: 21
task_file_sha256: 987f58fe145bc1098b23cf3222175f1679e69e8cab8a5ba9fd1d0f5c6f924c6f
base: {ref: origin/main, commit: dd1a63f0272df91161fd1c752ecbe4424aa3a65d, plugin_version: 0.83.0}
branch: task/hep-detector-practice
worktrees: {integration: /dicos_ui_home/hsinyichou/hep-detector-practice/hep-research-practice-integration, WP-BT: /dicos_ui_home/hsinyichou/hep-detector-practice/hep-research-practice-wp-bt, WP-HQ: /dicos_ui_home/hsinyichou/hep-detector-practice/hep-research-practice-wp-hq, WP-FX: /dicos_ui_home/hsinyichou/hep-detector-practice/hep-research-practice-wp-fx, WP-OP: /dicos_ui_home/hsinyichou/hep-detector-practice/hep-research-practice-wp-op}
package_branches: {WP-BT: task/hep-detector-practice-wp-bt, WP-HQ: ..., WP-FX: ..., WP-OP: ...}
package_ranges: {WP-BT: <PKG_START..merged head>, WP-HQ: ..., WP-FX: ..., WP-OP: ...}
work_root: /dicos_ui_home/hsinyichou/hep-detector-practice/hep-research-practice-integration/.practice-work
clone: /dicos_ui_home/hsinyichou/hep-detector-practice/hep-research                 # shared-path clone, if one was made (OQ-12 part 1)
host: {os: AlmaLinux 9, python: 3.13.18, batch: slurm}   # no host name (C8)
slurm_site: {account: ams, qos: none, partition: edr1-al9_short_serial, long_partition: edr1-al9_moderate_serial, exclude: [hpa-wn06, hpa-wn07, hpa-wn08, hpa-wn09, hpa-wn23], units: {shards: 4, cpus: 8, mem_mb: 16000, time: "02:00:00"}, slow: {cpus: 1, mem_mb: 4000, time: "00:20:00"}, tmpdir: /var/tmp, HEP_MODULE_TIMEOUT: 1800}              # OQ-12 answers
slurm_jobs:   # {step, wp, job_id, array, resources, state, exit, resubmitted}
  - {step: T1, wp: baseline, job_id: 8835421, array: 1-4, resources: "8 CPU, 16000M, 2 h", state: CANCELLED by the run, exit: null, note: "storage fault: unreadable files in the first interpreter environment; no result used"}
  - {step: T1, wp: baseline, job_id: 8835574, array: 1-4, resources: "8 CPU, 16000M, 2 h", state: CANCELLED by the run, exit: null, note: "storage fault: metadata requests hung on the node; no result used"}
  - {step: T1, wp: baseline, job_id: 8835907, array: 1-4, resources: "8 CPU, 16000M, 2 h", state: CANCELLED by the run, exit: null, note: "main had moved; restarted on the new BASE"}
  - {step: T1, wp: baseline, job_id: 8835911, array: 1-4, resources: "8 CPU, 16000M, 2 h", state: COMPLETED, exit: "0:0", resubmitted: false}
  - {step: T7, wp: wp-bt, job_id: 8836839, array: 1-4, resources: "8 CPU, 16000M, 2 h", state: COMPLETED, exit: "0:0", note: "at 1ed3493d5; 4 one-sided test failures, fixed"}
  - {step: T7, wp: wp-bt, job_id: 8836840, array: 1-1, resources: "1 CPU, 4000M, 20 min", state: COMPLETED, exit: "0:0", note: "slow tier at 1ed3493d5: rc 0"}
main_checkout_t0: {head: dd1a63f0272df91161fd1c752ecbe4424aa3a65d, porcelain_lines: 0}
trigger_selection_on_base: false   # true / false, recorded in T0
open_questions: {OQ-1: "default", OQ-2: "default", OQ-3: "default", OQ-4: "default", OQ-5: "default", OQ-6: "default", OQ-7: "default", OQ-8: "decided in the task file", OQ-9: "default", OQ-10: "decided in the task file", OQ-11: "default", OQ-12: "answered, see slurm_site and the log"}
T0: {status: done}
T1: {status: done, commit: e60f2edc6c6d4269cb8d4e3761819791fecd812f, out: baseline/units-e60f2edc6-1, static: {pass: 31, fail: 0, skip: 2}, units: {modules: 906, failed: 0, skipped: 638, shards: 4, reconcile: ok}, failing_ids: {count: 0, file: baseline/failing_ids.txt}, routing_part_bytes: 3984, description_chars: 1006, readme_counts: {test_modules_stated: 36}, test_modules: 94, inventory_warnings: {count: 23, file: baseline/inventory_warnings.json}, page_sizes: {file: baseline/baseline.md}}
packages:
  WP-BT:
    T2: {status: done, counts: {C: 0, P: 6, M: 5}, reconciled_changes: [], found_not_written: []}
    T3: {status: done, markers: "13/13", check_rule: pass, sizes: {beam-test-measurements.md: 24212}, environment_cells: {environments_sourced: 5, none_found: GND}}
    T4: {status: done, verified: [1603.09669, 2005.00310, 1204.1266, 1506.00229, 1807.09328, 2011.12730, 2102.04025, 1908.10652, 2007.06722, 2609.10804, 2110.01561, 1810.10784, 2107.11276], corrected: [], not_reverifiable: [], claims: "30 rows: 27 supported as written, 1 supported after rewording, 2 unsupported wordings removed"}
    T5: {status: done, tests: {total: 34, gates_passed: "8 of 8 (K1-SYNC-FALSE-ALARM on its rerun R2)"}, slow_modules: [tests.skills.hep_detector.test_beam_test_checks]}
    T6: {status: done, hub: detector-simulation.md, cross_link: calibration-and-alignment.md, growth_bytes: {detector-simulation.md: 133, calibration-and-alignment.md: 123}, routing_cases: [pr-bt-1, pr-bt-nat-1, pr-bt-nb-1], routing_part_bytes: 3984, new_inventory_warnings: 0}
    T7: {status: "attempt 2 passed at 20023fdf9: 907 modules, 0 failures, static 31 pass, reconcile ok", out: wp-bt/units-20023fdf9-1, one_sided: [test_script_guards EdgeCaseCliTests, test_hep_detector_audit StatusLabelTests (2), test_documented_output_claims DetectorScriptCount], fix_attempts: 1, slow_rc: {1: 0}}
    T8: {status: "fix round 1 done, re-review next", content_head: 20023fdf9, fix_head: "this commit", findings: {critical: 1, major: 7, minor: 6, optional: 2}, fixed: 15, not_fixed: [R15 deferred], re_review: pending}
  WP-HQ: {}
  WP-FX: {}
  WP-OP: {}
T9: {status: pending, exports: {}}
hubs_registered: [detector-simulation.md]
stopped_packages: []        # {wp, branch (renamed -stopped), worktree, pkg_start, reason}
worktree_checks:            # {session, worktree, branch, toplevel_ok, branch_ok, list_ok}
  - {session: "2026-12-23 T1", worktree: integration, branch: task/hep-detector-practice, toplevel_ok: true, branch_ok: true, list_ok: true}
  - {session: "2026-12-23 WP-BT", worktree: WP-BT, branch: task/hep-detector-practice-wp-bt, toplevel_ok: true, branch_ok: true, list_ok: true}
registered_gates:           # {gate, thresholds, seeds, toys, false_fail, power_against, commit}; commit = the one adding the line, before the tool exists
  - {gate: K1-EFF-COVERAGE, thresholds: "coverage >= 0.95 - 0.010 and >= 0.6827 - 0.015 at eff 0.99, 0.999, 1; n = M = 3000, p = 0.01", seeds: [20261301], toys: 10000 per point, false_fail: "< 1 % (conservative interval)", power_against: "plain subtraction (biased by -eff p); profile likelihood (0.626 and 0.921 at 0.999)"}
  - {gate: K1-SPREAD-UL-COVERAGE, thresholds: "95 % limit covers >= 0.940 at sigma_det^2/sigma_beam^2 = 0, 0.01, 0.05, 0.25, 1; both widths known to 1 %", seeds: [20261302], toys: 10000 per point, false_fail: "< 1 %", power_against: "beam-spread uncertainty dropped from sigma_d"}
  - {gate: K1-PEAK-BOOTSTRAP-COVERAGE, thresholds: ">= 0.95 - 0.03 and >= 0.6827 - 0.04; Gaussian and Gumbel signals, 150 events, median, 300 resamples", seeds: [20261303], toys: "2000 per shape (slow tier); 200 with tolerance 0.08 and 0.13 (fast tier)", false_fail: "< 1 %", power_against: "interval half as wide"}
  - {gate: K1-QUENCH-RECOVERY, thresholds: "95 % interval of the quenching parameter covers in >= 180 of 200 experiments, injected 0 and 0.002", seeds: [20261304], toys: 200 per value, false_fail: "about 0.1 % at true coverage 0.95", power_against: "linear model on quenched data (goodness of fit p < 1e-3)"}
  - {gate: K1-SYNC-FALSE-ALARM, thresholds: "fraction of synchronized runs with any flagged segment <= 0.05 + 0.015; 10 segments of 100, alpha 0.05, Gaussian and uniform observable", seeds: [20261305], toys: 2000 per shape, false_fail: "< 1 %", power_against: "no correction over segments (about 0.4)"}
  - {gate: K1-SYNC-FALSE-ALARM-R2, thresholds: "as K1-SYNC-FALSE-ALARM, with a Laplace observable added", seeds: [20261315], toys: 2000 per shape, false_fail: "< 1 %", power_against: "no correction over segments; variance fixed at the Gaussian value (0.16 for the uniform observable)", reason: "first run failed (uniform 0.1645 > 0.065); statistic fixed, thresholds unchanged"}
  - {gate: K1-SYNC-LOCATION, thresholds: "event of an injected offset found within 2 events in >= 95 of 100 runs, offset value exact in all found", seeds: [20261306], toys: 100, false_fail: "< 1 %", power_against: "offset sign reversed"}
  - {gate: K1-PLAN-PROBABILITY, thresholds: "fraction with Clopper-Pearson half-width <= delta is >= 0.90 - 0.01 at the planned n; (eff, delta) = (0.9, 0.02), (0.99, 0.004), (0.999, 0.0005), level 0.6827", seeds: [20261307], toys: 10000 per point, false_fail: "< 0.1 %", power_against: "normal-approximation n at eff 0.999"}
  - {gate: K1-DUT-RECOVERY, thresholds: "|estimate - truth| <= 3.5 propagated sigma for sigma_DUT from 20000 simulated tracks with scattering; pointing prediction within 3.5 standard errors of the simulated width", seeds: [20261308], toys: 20000 tracks, false_fail: "0.05 % each", power_against: "scattering left out of the pointing model"}
  - {gate: K1-SPREAD-UL-COVERAGE-F1, thresholds: "95 % limit covers >= 0.940 at sigma_det^2/sigma_beam^2 = 0, 0.05, 0.25, 1, 4, 100 with both widths known to 1, 5 and 10 %", seeds: [20261321], toys: 10000 per point, false_fail: "< 1 %", power_against: "first-order limit d + z s_d (review R4: 0.91 to 0.93)"}
  - {gate: K1-SYNC-UNMATCHED, thresholds: "slip of one own row of the second stream with 5 % of the triggers missing in the first, the second or both streams: offset right and nothing excluded in >= 95 of 100 runs each", seeds: [20261322], toys: 100 per case, false_fail: "< 1 %", power_against: "offset applied to matched rows (review R2)"}
  - {gate: K1-SYNC-POWER, thresholds: "mean flagged fraction of uncorrelated segments >= mean reported power - 0.05 at correlation 0.4, 0.5 with segments of 100 and 0.4 with 200; refused in >= 95 % of runs at 0.3 with segments of 50", seeds: [20261323], toys: 200 per case, false_fail: "< 1 %", power_against: "guard on the reference only (review R3)"}
  - {gate: K1-POINTING-OPTIMAL, thresholds: "within 3.5 standard errors of the residual width of a regression of the true position on the simulated hits", seeds: [20261324], toys: 20000 tracks, false_fail: "0.05 %", power_against: "scattering left out of the covariance"}
  - {gate: K1-INTEGER-SIGNALS, thresholds: "integer signals of width 1, 3, 5, 1000 events per Z: no run rejected, 95 % interval of the slope covers in >= 90 of 100 runs each", seeds: [20261325], toys: 100 per width, false_fail: "about 1 % each at true coverage 0.95", power_against: "median without dithering (rejected, review R8)"}
  - {gate: K1-SYNC-LOCATION-RANGE, thresholds: "reported event range contains the true event in >= 90 of 100 runs at noise 0.1, 0.5, 0.8", seeds: [20261326], toys: 100 per case, false_fail: "about 1 % each at true coverage 0.95", power_against: "range of the best event only (review R13)"}
  - {gate: K1-EFF-COVERAGE-LOWSTAT, thresholds: "coverage >= 0.94 at eff 0.95, n = 300, M = 100, p = 0.2, level 0.95", seeds: [20261327], toys: 10000, false_fail: "< 1 % (conservative interval)", power_against: "uncertainty of p dropped (review R5)"}
  - {gate: K1-SYNC-REPAIR-UNMATCHED, thresholds: "same three cases as K1-SYNC-UNMATCHED: exactly one repair, offset right, start within 3 rows in >= 99 of 100 runs each", seeds: [20261328], toys: 100 per case, false_fail: "about 2 % per case (3 of 1500 misses in trial runs with other seeds)", power_against: "offset applied to matched rows (review R2)", reason: "replaces K1-SYNC-UNMATCHED with the next gate; approved by the user"}
  - {gate: K1-SYNC-EXCLUDED, thresholds: "same three cases: fraction of runs with any segment excluded <= 0.065 each (0.05 declared + 0.015, as K1-SYNC-FALSE-ALARM)", seeds: [20261329], toys: "2000 per case (slow tier); 200 with limit 0.10 (fast tier)", false_fail: "< 1 % (0.027 in 1500 trial runs with another seed)", power_against: "no correction over segments", reason: "as above"}
decisions:                  # {when, package, decision, reason, principle: F2|F3|...}
  - {when: 2026-12-23, package: WP-BT, decision: "upper limit from one-sided limits of both widths instead of d + z s_d of Appendix C", reason: "the first-order form covers 0.91 to 0.94 at 3 to 10 % width errors (review R4)", principle: C4}
  - {when: 2026-12-23, package: WP-BT, decision: "K1-SYNC-UNMATCHED (failed, kept on record) replaced by K1-SYNC-REPAIR-UNMATCHED and K1-SYNC-EXCLUDED", reason: "it asked for fewer chance exclusions than the declared false-alarm rate allows; approved by the user after the failure was reported", principle: "gate rule, user decision"}
fix_rounds_used: {WP-BT: 1}
gate_reruns: {K1-SYNC-FALSE-ALARM: 1}
gates_failing: []   # K1-SYNC-UNMATCHED failed and was replaced, see decisions
stops: []
next_action: "WP-BT T8: re-review of 20023fdf9..FIX_HEAD, rerun T6 gates and T7, merge"
```

## Log

2026-12-22 | T0 | user: v21 accepted, Slurm settings accepted, start; fresh clone on the shared file system (OQ-12 part 1); integration worktree created at BASE | none
2026-12-22 | T0 | changes bf9f6f7..BASE in the relied-on files: check_layering.py (file-path loads need tools/layering_handoffs.json), validate_covariance.py, OWNERS.json, maintenance.md; no anchor removed | none
2026-12-22 | T1 | user approved units.sh and slow.sh ("auto continue"); added to the templates: node exclusion, node-local TMPDIR, one BLAS thread, interpreter check | none
2026-12-23 | T1 | attempts 1 and 2 cancelled by the run (shared file-system faults, not test results); the static part of attempt 2 passed (31 of 31) | none
2026-12-23 | T1 | user approved a new pinned environment (python 3.13.18, numpy 2.4.6, scipy 1.17.1, matplotlib 3.11.2, sympy 1.14.0, hypothesis 6.155.7); used for every later command and job | none
2026-12-23 | T1 | clone, worktrees and work root moved to a healthy shared file system; same commits, same job scripts and resources; attempt 3 follows | none
2026-12-23 | all | user approved push, pull request and merge into main for this task after its gates and green CI; release not included | none
2026-12-23 | T0 | origin/main moved to dd1a63f02 (PR #490) before any package work: BASE moved to it, the two record commits rebased (unpushed); no hep-detector file changed between the two | none
2026-12-23 | T1 | baseline complete at e60f2edc6: static 31 pass, 906 unit modules, no failure, reconcile ok; slow tier not run in T1 | this commit
2026-12-23 | T2/WP-BT | audit: C 0, P 6, M 5, all rows as expected; write list BT1-BT11 | this commit
2026-12-23 | T3/WP-BT | page beam-test-measurements.md written (BT1-BT11); check_layering, check_instruction_text, check_ownership and the link test pass; check_wiring reports R1, R3, R4, to be closed in T6 | this commit
2026-12-23 | T5/WP-BT | eight K1 gates registered before any code of the tool | this commit
2026-12-23 | T5/WP-BT | K1-SYNC-FALSE-ALARM failed on its first run (uniform observable: 0.1645, limit 0.065): the Gaussian variance of Fisher z was wrong; variance now from the influence function; rerun registered as R2 with a new seed; the other seven gates passed on the first run | this commit
2026-12-23 | T5/WP-BT | beam_test_checks.py (K1) with 33 tests; fast tier about 54 s, slow bootstrap coverage 29 s; planner checked against direct sums (n = 7970 for 0.999 +- 0.0005; the task author's 7,974 came from a grid with step 9) | this commit
2026-12-23 | T4/WP-BT | claim-source table (30 rows, work root wp-bt/claim-source-table.md): the irradiated-sensor example now names the second hypothesis of the authors; "commonest error" and "begins without notice" removed, no source supports them | this commit
2026-12-23 | T6/WP-BT | wiring: hub and cross-link, README counts (75 references, 36 scripts, 95 test modules; 36 modules was out of date before this task), CHANGELOG, three routing cases, inventory; check_naming reported three new names in the tool and its test, renamed (no baseline entry added) | this commit
2026-12-23 | T7/WP-BT | attempt 1: static 31 pass; 4 one-sided failures, all caused by this package: the new script was missing from three per-script test tables (guards, status labels, script count). A probe of extreme inputs then found crashes, non-strict JSON and one endless computation (counter_bits) in the tool; fixed (exit 2, rejected), 1,260 probed inputs clean, one test added. The next packages must register their scripts in the same tables | this commit
2026-12-23 | T8/WP-BT | independent review of 20023fdf9: 1 critical (R1, linearity statement of the page), 7 major, 6 minor, 2 optional; report in the work root unedited; seven gates for the fixes registered before the code | this commit
2026-12-23 | T8/WP-BT | fix round 1: R1 to R14 and R16 fixed, R15 deferred; 11 of 11 mutants killed; six of the seven new gates pass. K1-SYNC-UNMATCHED FAILED (92, 92, 94 of 100 against 95): offset and place were right in every run, the misses are single segments flagged by chance at the declared 5 % rate, so the criterion was set at the tool's own false-alarm rate. No code defect to fix; the gate is not changed; the user decides | this commit
2026-12-23 | T8/WP-BT | correction: K1-SYNC-UNMATCHED gave 95, 92, 94 of 100, not 92, 92, 94; the first case passed, the gate failed on the other two. Trial runs with another seed (500 per case): 3 of 1500 repairs not right, 41 of 1500 runs with a segment excluded | this commit
2026-12-23 | T8/WP-BT | user approved replacing K1-SYNC-UNMATCHED; the two replacement gates registered with new seeds before the test is changed | this commit
2026-12-23 | T8/WP-BT | K1-SYNC-REPAIR-UNMATCHED and K1-SYNC-EXCLUDED passed on their first run (full count, 2000 per case). The faulty first version fails both when the first stream misses triggers (repairs right in 63 to 76 of 100, data excluded in 100 of 100); it gives the right answer when only the second stream does, as expected. Its check in the test first used the cut of the old combined gate (5 of 10) and failed; it now uses the limit of each gate | this commit
