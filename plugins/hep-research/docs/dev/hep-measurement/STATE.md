# State of the hep-measurement strengthening task

```yaml
task_file_sha256: 88f17a84e14dfc72767e14412f0e42c852930a33863c3e0cc06fcf6934460ded  # revised 2026-12-24 with the approval of the author; before: 2d78a830a8553b984170688586dc1604cc0072955badb21a801479d5a3736b3a
base: {ref: origin/main, commit: a696bad3b932796ce0fb60697b691fa2a0f1bb46, plugin_version: 0.86.0, contracts: 3.36.0, core: 2.6.0, catalog: 1.1.0}
integration: {branch: task/hep-measurement, worktree: .claude/worktrees/hep-measurement}
work_root: /ceph/sharedfs/work/AMS/hsinyichou/hep-measurement
main_checkout_t0: {head: a696bad3b932796ce0fb60697b691fa2a0f1bb46, porcelain_lines: 0}
preconditions: {P1: done, P2: done, P3: done, P4: done, P5: done}
slurm: {partition: "edr1-al9_short_serial, edr1-al9_moderate_serial", account: ams, qos: none, max_walltime: "02:00:00", budget_core_hours: 1000, job_settings: {HEP_MODULE_TIMEOUT: 1800, HEP_AMS_OPTIONAL_TIMEOUT: 2400, HEP_SLOW_TESTS: unset}}
open_questions: {OQ-1 to OQ-10: "default"}
steps:
  T0: {status: done, notes: "node check job 8920977"}
  T1: {status: done, baseline: {static: {pass: all, fail: 0, skip: 2 host checks}, units: {passed: 14973, failed: 0, errors: 0, skipped: 647, modules: 931}, ams_optional: pass, failing_ids_file: baseline/failing_ids.txt (empty), snapshot: baseline/snapshot.json, routing_part_bytes: {hep-measurement: 3347}, skill_md_bytes: {hep-measurement: 9386}}}
  T2: {status: done}
  T3: {status: done}
  T4: {status: done}
  T5: {status: done}
  T6: {status: done}
  T7: {status: done, review: {findings: {critical: 0, major: 3, minor: 7}, re_review: {critical: 0, major: 0, minor: 2}}, tested: 7a6f588ce, merge_commit: b1d363721}
  T8: {status: done}
  T9: {status: done, bundle: "<work root>/bundle/hep-measurement.bundle"}
  T10: {status: in-progress, notes: "checks and routing done; pull request and merge into main left", tested: 6a1076b3d}
packages:
  WP-0: {status: merged, branch: task/hep-measurement-wp-0, branch_point: 009bf3a06, card_sha256: fae1265eb0e28be0d2d2dfce6e93b1b7f9cfb62af1da3b06eb0c86bd316e52aa, head: 6744c64c5, review: {findings: {critical: 0, major: 0, minor: 5}, fixed: 4, not_fixed: [loose unresolved_inputs match]}, merge_commit: ffef94d25}
  WP-A: {status: merged, branch: task/hep-measurement-wp-a, branch_point: a26d31d9d, card_sha256: 0716809b3e05e1cbd7aa0ce38f69faa4e693cc188ca5538852b7386517738226, head: 7e2c32881, review: {findings: {critical: 0, major: 4, minor: 12}, fixed: 16, not_fixed: []}, merge_commit: 9da19ee2c}
  WP-B: {status: merged, branch: task/hep-measurement-wp-b, branch_point: c10dfd087, card_sha256: 0bd8c2cc964918e0bcf5259dee367c09c87f82213e317c7073be48f09c654552, head: 624634e6d, review: {findings: {critical: 0, major: 3, minor: 7}, fixed: 10, not_fixed: [pointer in a hep-detector page, follow-up]}, merge_commit: d2746a6a7}
  WP-D: {status: merged, branch: task/hep-measurement-wp-d, branch_point: c10dfd087, card_sha256: 8504f4d8393dab5a974942d3a39a0be085f156e963bb4d78035be7936a3fac46, head: 257c5ccb4, review: {findings: {critical: 0, major: 3, minor: 4}, fixed: 7, not_fixed: []}, notes: "registered coverage study: 50 of 156 results below the band, recorded; tool unchanged", merge_commit: ceaa27371}
  WP-E: {status: merged, branch: task/hep-measurement-wp-e, branch_point: 4812833d5, card_sha256: 483707aa0d2d89fe530a7496d905a873644ab30eb2202f33f407c5c0d4cd5e0e, head: 9351c1eca, review: {findings: {critical: 0, major: 5, minor: 8}, fixed: 13, not_fixed: []}, notes: "card registered again once (approximate readings of a figure), no threshold changed", merge_commit: be08317c8}
  WP-F: {status: merged, branch: task/hep-measurement-wp-f, branch_point: 6c096bff6, card_sha256: d2fda2b8572c421843cd993e470e76ef19ad9a65de4521e82a3a38d182b3505c, head: f3a1bc7f0, review: {findings: {critical: 0, major: 1, minor: 6}, fixed: 6, not_fixed: [Linsley mark in anisotropy.py and its contract, follow-up]}, notes: "two criteria not met as registered, replaced with the approval of the author; Linsley and Sullivan read as abstracts only", merge_commit: 118fcc295}
  WP-G: {status: merged, branch: task/hep-measurement-wp-g, branch_point: 4812833d5, card_sha256: 3a000ef5fdabe989e2f0bb6506e18fdc47979c9738ec1526d1cce40f89f0c7e9, head: 1f3bba571, review: {findings: {critical: 0, major: 2, minor: 8}, fixed: 9, not_fixed: [hep-detector page, follow-up]}, notes: "five differences from Part B, listed in wp-g-log.md for the final report", merge_commit: 96745aa0f}
  WP-I1: {status: merged, branch: task/hep-measurement-wp-i1, branch_point: a26d31d9d, card_sha256: 2d0416372d84979c93f13727d2318961d61908d302f153482973b1983a504d07, head: f4057ffab, review: {findings: {critical: 0, major: 6, minor: 9}, fixed: 14, not_fixed: [an accepted minor one]}, notes: "second fix round approved by the author; unseen openings: 15 of 96 right rejected, 10 of 78 wrong accepted", merge_commit: 6c0c4120b}
  WP-I2: {status: merged, branch: task/hep-measurement-wp-i2, branch_point: 076b34298, card_sha256: f36ac11ab0998d4498813094c55d87044ca323127c637f34f88435bb5ff70e49, head: 0ca60538e, review: {findings: {critical: 0, major: 4, minor: 8}, fixed: 10, not_fixed: ["pattern of the scale-factor case, known limit accepted by the author", "Hartlap text of hep-statistics, follow-up"]}, notes: "second fix round and one known limit approved by the author", merge_commit: 5b11e8339}
stops: []
exceptions: ["C2, test_recommends_g4sim_digi_and_apply_writes_a_plan_digi_jobs_passes: a failure of its timing check does not block (author, 2026-12-24)"]
next_action: "T10: pull request, merge when its checks are green; then release 0.89.0 (approved by the author)"
```

## Log

### T0, 2026-12-24

- **P1.** The hep-detector measurement-practice task merged as PR #496 (merge commit `b2c7f6aa`) and shipped in 0.86.0.
- **P2, item 1: present.** `skills/hep-detector/scripts/survival_feeddown.py` with `--points`; `dP_dscale` and `scale_variation` per point; `tests/skills/hep_detector/test_survival_feeddown_energy.py` and the regression file `survival_feeddown_before_tables.json`.
- **P2, item 2: present.** `skills/hep-detector/references/beam-test-measurements.md`, `beam_test_checks.py`; `test_beam_test_checks.py`, `test_beam_test_accuracy.py`.
- **P2, item 3: present.** `skills/hep-detector/scripts/efficiency_correction_factors.py`; `test_efficiency_correction_factors.py`. Output keys used here: `mode`, `variable`, `edges`, `x`, `bins[]` (`low`, `high`, `x`, `data`, `mc`, `factor`, `variance`, `flags`), `fit` (`model`, `x_reference`, `parameters`, `covariance`, `fitted_range`, `goodness_of_fit`), `covariance` (`bins`, `matrix`, `components`).
- **P3.** Of the files listed, only `sky_anisotropy.py` changed since `a68f200b` (39 lines, an upper limit on the dipole amplitude, FUP4-DOM1). WP-A and WP-B do not use it: no relevant change. WP-F reads it again.
- **P4.** The trigger-selection task has not merged.
- **P5.** In `approvals.md`.
- **Git identity.** Commits use `git -c user.name=Claude -c user.email=noreply@anthropic.com`.
- **Environment.** `/dicos_ui_home/hsinyichou/software/hep-practice-env/py313/bin/python3` on the login node and in every job.
- **Slow tier.** C2 runs the fast tier, as pull requests do. The slow-tier modules of changed tools run once more at T7.

### T1, baseline, 2026-12-24

- **Node check.** Job 8920977 (1 CPU, 5 s, hpa-wn11): paths, commit, git 2.43.5, Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1, work root writable, 1.7 TB free in `/var/tmp`. SymPy 1.14.0 and Hypothesis 6.155.7 are present; pyhf, iminuit, uproot, jsonschema, PyYAML and torch are absent.
- **Snapshot.** `baseline/snapshot.json`: 51 measurement-spec, 29 prediction, 80 dataset-record files, 0 unparsed, SHA-256 `d200aeef…`; a second run is identical. On a complete copy without `factor_of` in `MEASUREMENT_KEYS["corrections"]`, `compare` reports `different` and names the changed specs; an unaltered copy is identical. Removing `proposed_scheme`, `era_correlation` or `correlation_key` changes nothing, because no existing spec uses these keys: the snapshot cannot protect them.
- **C1.** Every static check passes except `naming`, which rejected an argument named `new` in the snapshot tool; renamed, and rerun before the commit.
- **C8.** hep-measurement `SKILL.md` 9,386 bytes, quick load 25,336 (headroom 264, at least 250 needed); hep-statistics quick load 19,140. Routing part of the hep-measurement guide 3,347 bytes.
- **Facts of Part B, all confirmed:** README words "twelve method references" and "twenty command-line helpers"; "stays under 8 KiB" in the README; `cosmic-ray-measurements.md` 24,193 bytes; 143 fixtures at 3.36.0; 63 behavior cases; 15 `BLOCKING` codes and 5 own review rules; `SHAPE_ERRORS` = `schema.type`, `schema.any_of`; difflib cutoff 0.85. **Drifted:** `CORE_VERSION` 2.5.0 → 2.6.0; plugin 0.83.0 → 0.86.0.
- **C2.** Commit `9e6a2c9f4`, tree `dd65d4d6…`, run worktree `run-integration-9e6a2c9-1`. Units: job 8923941 (array 1-4, 12 CPUs, 16 GB, 1 h requested, 3 to 5 min used); AMS-optional: job 8923942 (array 1-2, the same). 931 modules, 15,620 tests, 14,973 passed, 647 skipped, 0 failed; both AMS-optional shards pass. 4.9 core-hours. Partition `edr1-al9_short_serial`, script `jobs/checks.sh`, records read with `tools/collect_check_runs.py`.
- **Behavior-eval harness.** 55 tests pass; `run.py validate` and `coverage` report no error.

### T2, WP-0 merged, 2026-12-24

- Merge commit `ffef94d25`, the same tree as the tested package head `6744c64c5`. Gates in `tasks/wp-0-log.md`. Core-hours so far: 11 of 1,000.

### T3, WP-A merged, 2026-12-24

- Merge commit `9da19ee2c`, the same tree as the tested package head `7e2c32881`. Gates in `tasks/wp-a-log.md`. Three full runs (one failed): 16.6 core-hours; total so far 28 of 1,000.
- WP-I1: after the one fix round (OQ-1) two major findings are only partly resolved. A second round needs the author.

### T5, WP-E and WP-G merged, 2026-12-24

- WP-E merge commit `be08317c8`, WP-G merge commit `96745aa0f`; each has the same tree as its tested package head. Gates in `tasks/wp-e-log.md` and `tasks/wp-g-log.md`.
- hep-measurement quick load: 25,567 of 25,600 bytes. The remaining packages may not add to `SKILL.md` or the guide.
- A re-review was held for both packages; its minor points were fixed without another review.

### T4, WP-B and WP-D merged, 2026-12-24

- WP-B merge commit `d2746a6a7`, WP-D merge commit `ceaa27371`, the same trees as the tested package heads. Gates in `tasks/wp-b-log.md` and `tasks/wp-d-log.md`.

### T6, WP-F, WP-I1 and WP-I2 merged, 2026-12-24

- WP-F merge commit `118fcc295`, WP-I1 `6c0c4120b`, WP-I2 `5b11e8339`, the same trees as the tested package heads. Gates and logs in `tasks/`; decisions of the author in `approvals.md`.
- **WP-I2, full run of `0ca60538e`** (jobs 8947784 to 8947786, 5.11 core-hours): 16,534 tests, 1 failed, the timing test below. The version before, `a13653d2a`, had no failure; only the note of a case and three record files changed after it.
- **Timing test of g4sim-digi, exception to C2.** `test_recommends_g4sim_digi_and_apply_writes_a_plan_digi_jobs_passes` asserts that a time saving measured on the spot is above 0. It failed in the runs of `e10947f11` (WP-F) and `0ca60538e` (WP-I2), so C2 counts it as a failure. On the base commit `a696bad3b`, without this task's changes, it fails 4 of 96 times with 6 processes on 12 CPUs, and 24 of 96 times with 24 processes (job 8948026). This task changes no file of g4sim-digi. The author approved the exception.
- Core-hours so far, from the accounting: 125 of 1,000.

### T7, whole branch, 2026-12-24

- Merge commit `b1d363721`, the same tree as the tested head `7a6f588ce`. Review, fix round and re-review: `review-dispositions/t7.md`, `tasks/t7-log.md`.
- **Full run** (jobs 8948732 to 8948734, 5.19 core-hours): 16,543 tests, 0 failed; 31 static checks pass, 2 host checks skipped. **Slow tier** (job 8948743, 0.61 core-hours): 171 tests, 0 failed. Snapshot identical, 160 files.

### T8, records, 2026-12-24

- CHANGELOG entries per package; VALIDATION section `HEP-MEASUREMENT-STRENGTHENING`; size record in `docs/maintenance.md`; `follow-ups.md`. The WP-0 entry states for all packages that the contracts minor is pending.
- Core-hours so far, from the accounting: 131 of 1,000.

### T9, hand-over, 2026-12-24

- Bundle of `a696bad3b..task/hep-measurement` in `<work root>/bundle/hep-measurement.bundle`. The main checkout is at `a696bad3b` with 0 changed files, as at T0.

### T10, merge preparation, 2026-12-24

- `origin/main` merged twice: `50d7b9ea6` (0.87.0) as `a7d292f89`, `043bde7a4` as `c95331fda`. Conflicts only in CHANGELOG, VALIDATION and the inventories; both sides kept. Contracts minor 3.37.0 in one commit, `700cc930b`.
- **Full run of `700cc930b`** (jobs 8949047 to 8949049, 5.49 core-hours): 16,570 tests, 0 failed. Slow tier (job 8949052): 171 tests, 0 failed. Snapshot identical to that of `main` at `50d7b9ea6`.
- **Full run of `6ff8a8158`** (jobs 8989274 to 8989276, 4.88 core-hours): 16,576 tests, 1 failed, the timing check of the exception. Slow tier (job 8989281): 171 tests, 0 failed.
- **Paid routing check:** 67 of 72, details in `VALIDATION.md` and `evals/routing/README.md`.
- Core-hours so far, from the accounting: 143 of 1,000.
- Release 0.88.0 of the hep-statistics task (`35a8f7240`) merged as `6a1076b3d`; conflicts only in version lines, CHANGELOG and VALIDATION. **Full run of `6a1076b3d`** (jobs 8989636 to 8989638, 5.67 core-hours): 16,578 tests, 0 failed. Slow tier (job 8989643): 171 tests, 0 failed. Snapshot identical.
- Core-hours in the end: 149 of 1,000.
