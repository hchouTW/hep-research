# FIX-GATE3 gate-3 fixes: Step 0 API entry point (F1) and the no-output copy of the T2-F1 grid test (F3)

- Spec: orchestrator fix package after the gate-3 run; user decision 2026-12-12 (gate 3, A4 #11): "fix 3, accept
  rest". F1 and F3 of the gate-3 findings; F2 (README packaging size) was fixed by the orchestrator at FORK.
- Branch / FORK: hepstats/fix-gate3 / ef83c055a (ef83c055a4375918cd707c55165c7f628ea48996, the integration head with
  all of phase 3 merged)
- Status: done-ready-for-review (step 10 campaigns collected 2026-12-13)

## Current state check

- Search commands: `grep -rn look_elsewhere_2d --include=*.py --include=*.md --include=*.json .`,
  `grep -n EntryPoint skills/hep-statistics/scripts/hep_statistics/api.py`,
  `grep -rn '"output"' tests/core tests/contracts tests/skills/hep_statistics tests/skills/hep_computing`,
  `grep -rn 'skipUnless(.*output' tests`.
- F1: `tests.skills.hep_statistics.test_python_api` `test_default_column_of_the_step0_table` fails at FORK
  (baseline units.txt): the SKILL.md Step 0 row "Scan look-elsewhere" names `sc/look_elsewhere_2d.py euler` (TST-5,
  SKILL.md:40), but `ENTRY_POINTS` in `skills/hep-statistics/scripts/hep_statistics/api.py:72-107` has no entry for
  it. The Default-column tools added after the R4 freeze (efficiency_interval, bayes_posterior, model_comparison_lrt)
  each have one entry (`EntryPoint(tool, subcommand, input_option)`, step0 True) and one row in the Entry points table
  of `references/python-api.md`. ROUTES of `test_core_stats_guide.py:302` already holds a tiny input for
  `look_elsewhere_2d.py euler` (`--input @IN`), so the API-equals-CLI oracle (`ApiEqualsCli.test_every_entry_point`)
  needs no EXTRA input.
- F3: `tests/core/test_four_part_t2f1.py:181` reads
  `examples/stats-benchmarks/coverage-grid/output/results.json` unconditionally; `tools/check_ams_optional.py:171`
  copies the plugin without folders named `output` and reruns the core suite there, so the test errors with
  FileNotFoundError (reproduced at FORK in a copy without `output` folders: 17 tests, 1 error).
- Precedents for committed example outputs in a copy without them: `tests/examples/test_published_comparison.py:65`
  and `tests/examples/test_qed_prediction.py:78` use
  `@unittest.skipUnless(<output>/results.json.is_file(), "no committed output in this copy")`; in the suites the
  AMS-optional check reruns, `tests/contracts/test_measurement_contract.py:208` (continue when absent) and
  `tests/contracts/test_input_inspector.py:115` (assert only when the folder exists). The same file is read
  unconditionally by `tests/examples/test_stats_benchmarks.py:55` (not in the AMS-optional suites), so the full tree
  still fails loudly if the committed output went missing.

## Scope

As specified, minimal. Not changed: `tools/check_ams_optional.py`, the oracle of the T2-F1 test when the file is
present, any frozen Step 0 tool, VALIDATION.md (no new evidence beyond this record).

## Design

- `skills/hep-statistics/scripts/hep_statistics/api.py`: entry `look_elsewhere_2d_euler` =
  `EntryPoint("skills/hep-statistics/scripts/look_elsewhere_2d.py", "euler", "--input")`, step0 True, after
  model_comparison_lrt; module docstring names it among the Default-column tools added later. The function
  `hs.look_elsewhere_2d_euler` comes from NAMES automatically.
- `skills/hep-statistics/references/python-api.md`: one row in the Entry points table.
- `tests/core/test_four_part_t2f1.py`: constant `COVERAGE_GRID_RESULTS`; the test is skipped with the precedent's
  reason "no committed output in this copy" when the file is absent; the assertions are unchanged.
- `CHANGELOG.md` (Unreleased, appended); regenerated `docs/reference-inventory.json` and `.md` (python-api.md size).
- No applicability conditions, ledger items, contract or schema changes; no sci-fix entry (test and API coverage
  gaps, no wrong tool output).

## Verification

- Baseline (FORK ef83c055a, worktree unmodified):
  - static: `$HUB/.hepstats/FIX-GATE3/baseline/check-run-2026-12-12T233657Z.json`, 30 pass, 2 skip
    (claude-plugin-validate, codex-plugin-load: --no-cli), login node with lrun.
  - units (`baseline/units.txt`): test_python_api, test_format_readers, test_core_stats_guide, test_four_part_t2f1,
    test_doc_consistency, test_step0_decision_tree: 86 tests, 1 failure (F1, test_default_column_of_the_step0_table),
    3 skipped.
  - no-output copy (rsync of the worktree without `output/`, `__pycache__/` and `.git` under the node-local TMPDIR;
    `baseline/noout-t2f1.txt`): test_four_part_t2f1 17 tests, 1 error (F3, FileNotFoundError).
- After (uncommitted HEAD, then the commit below):
  - units (`after/units.txt`): the same six modules plus test_shipped_links and test_reference_links: 97 tests OK,
    3 skipped (the baseline's skips). The new entry point runs in `ApiEqualsCli.test_every_entry_point` (API and CLI
    exit code and stdout bytes equal; ROUTES input).
  - no-output copy (`after/noout-t2f1.txt`): 17 tests OK, 1 skipped (the grid test, "no committed output in this
    copy").
  - `tools/reference_inventory.py --check`, `skill_scripts.py --check`, `capability_map.py --check`,
    `insert_interpreter_guard.py --check`, `check_wiring.py --since ef83c055a`: exit 0.
  - `tools/check_naming.py --base "$(cat $HUB/BASE_COMMIT)"`: status pass, exit 0; `check_instruction_text.py`,
    `check_layering.py`: exit 0; append-only check: CHANGELOG 5 added, 0 deleted, VALIDATION unchanged.
- Step-7/10 Slurm campaigns, prepared after review r1 and its C1 fix (orchestrator instruction): see Batch runs.
- Reader list (brief-common "Module lists"; `$HUB/.hepstats/FIX-GATE3/step10/`): `modlist2.py` (INF-3's v2 rule:
  class 1 names a changed file, class 2 import or string-literal closure reaches a changed .py or a reader .py,
  class 3 whole-tree globs, tree walks, loaders and `--help` runners) over `git diff --name-only ef83c055a HEAD`,
  plus a fixed list (`fixed.txt`): the brief's whole-tree scanners, the step-10 VALIDATION-path readers, the
  capability-matrix readers, and the review r1 item-5 readers (test_extract_names of hep_statistics and
  hep_computing, test_skill_scripts, test_theory_routing, test_cosmic_ray_flux, test_coupled_backgrounds_m4,
  test_reconstruction_reader, test_four_part_t2f1_toys, test_step0_robust, test_stats_benchmarks, test_ci_plan,
  test_python_compat and the rest). 349 modules: 23 class 1, 85 class 2, 215 class 3 (glob), 21 `--help` runners,
  5 fixed-only. test_batch_privacy leaves the units list for its own single-chunk campaigns: 348 in the units list.
- Excluded (`modlist2.excluded.tsv`): 510 "no edge"; 66 test modules of registered profiles (covered by the static
  campaign's profile-tests checks, ruling 2026-12-07). Each excluded module was grepped for `import_module(`, the
  hep_statistics package, test_four_part_t2f1, python-api, capability-matrix, CHANGELOG and reference-inventory. Hits:
  importlib loads of unchanged study and asset modules (test_intervals_studies, test_calo_scenarios,
  test_toy_ensemble_model `run` of coverage-grid, test_pyroot_floor, test_communication, test_simcal_compat), and a
  CHANGELOG mention in a comment of test_modulation_series_fit_t2. None reaches a changed file.
- Chunking (`tmax.py`, `order.py`): the per-module MAX over the 52 approver `tmax*.json` under `.hepstats/tmp` and
  the 25 `.summ` files outside tmp, 866 modules. The three killed:600 placeholders (test_acts_track_outputs,
  test_simcal_phase5_gates, test_calibration_solver) are dropped, leaving 235, 25 and 87 s. The 13 modules without
  a MAX fall back to `tools/module_timings.json`. Result: 29 chunks of 12, each with at most one module over 300 s
  (24 such modules); largest chunk 964 s; 26,232 s in all per side. 1 CPU, 2 GB, 1 h, throttle 12.

## Independent review

Review r1 (2026-12-12, fresh-context reviewer, `$HUB/.hepstats/tmp/review-FIX-GATE3-r1/review-r1.md`):
ACCEPT-CONDITIONAL, no B findings.
- C1 (stale count in the shipped capability matrix): the R9 row of `docs/capability-matrix.md` said "all 30 entry
  points (26 frozen, 3 Default-column tools added since, the RooFitResult reader)". Fixed: "31 entry points (26 frozen,
  4 Default-column tools added since, the RooFitResult reader)", and `look_elsewhere_2d.json` added to the row's tool
  contract list (both of its operations have applicability blocks, so the R6a row test holds). VALIDATION.md is left
  unchanged (HEPSTATS-R9-API is dated historical evidence; orchestrator instruction).
- N1 (noted, out of scope): `tests/core/test_toy_ensemble_model.py:267`
  (`test_committed_coverage_grid_reproduced_through_run_model`) also reads `coverage-grid/output/results.json`
  without a guard; it runs only under HEP_SLOW_TESTS=1, so a no-output copy breaks only with slow tests on. It
  predates this package and is not changed (scope: "fix 3, accept rest").
- N2 (noted): in the full tree a missing results.json would make the T2-F1 grid test skip, but
  `tests/examples/test_stats_benchmarks.py:55` (`CoverageGrid.setUpClass`, no skip) reads the same file
  unconditionally and would fail; the comment above the test says so. No change.
- N3: the step-7/10 campaigns follow (Batch runs).

## Test timings and optional modules

No new test modules. test_four_part_t2f1 about 25 s, test_python_api about 100 s on the login node.

## Batch runs

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FIX-GATE3-static-head-2 (-1 superseded) | full, check | 722e480f4 | static-head: `--layout static --shards 1 --jobs 2`, 8 CPU | s001 | 8368607 | COMPLETED (hpa-wn19, ended 00:50:13Z) | 1.16 | n/a | 30 pass, 2 skip; all 32 statuses equal to the FORK baseline |
| FIX-GATE3-batch-privacy-fork-4 (-3 superseded) | pilot (single chunk, own pilot) | ef83c055a | tests.adapters.test_batch_privacy | s001 | 8368610 | COMPLETED (hpa-wn19, ended 00:47:54Z) | 0.06 | n/a | 4 OK |
| FIX-GATE3-batch-privacy-head-6 (-5 superseded) | pilot (single chunk, own pilot) | 722e480f4 | the same | s001 | 8368613 | COMPLETED (hpa-wn19, ended 00:51:07Z) | 0.07 | n/a | 4 OK, same as FORK |
| FIX-GATE3-readers-fork-8 (-7 superseded) | pilot (c0000 of 29) | ef83c055a | 348 reader modules, chunks of 12, 1 CPU, 2 GB, 1 h | s001 | 8368717 | COMPLETED (hpa-wn19, ended 00:54:46Z; MaxRSS 147 MB) | 0.08 | n/a | 12/12 OK |
| FIX-GATE3-readers-head-10 (-9 superseded) | pilot (c0000 of 29) | 722e480f4 | the same list and order | s001 | 8368719 | COMPLETED (hpa-wn19, ended 00:55:27Z; MaxRSS 138 MB) | 0.08 | n/a | 12/12 OK, identical to FORK |
| FIX-GATE3-readers-fork-12 (-11 superseded) | full (c0001-c0028) | ef83c055a | as the pilot (config c0730ef48aaf, bundle 36985767abf5) | s001 | 8368765 | 28 COMPLETED (hpa-wn14, hpa-wn15; last ended 01:38:33Z; max MaxRSS 813 MB) | 1.51 | n/a | 335 OK, 1 FAILED: test_python_api (F1) |
| FIX-GATE3-readers-head-14 (-13 superseded) | full (c0001-c0028) | 722e480f4 | as the pilot (config 0b2908dc34ce, bundle 579afb758650) | s001 | 8368738 | 28 COMPLETED (hpa-wn14, hpa-wn15; last ended 01:34:14Z; max MaxRSS 883 MB) | 1.54 | n/a | 336 OK |

Total 4.5 core-hours. Superseded requests are the plain block-5 freezes, re-frozen by `add_exclude_wn10.sh` (8-node
exclude list).

Results (`$HUB/.hepstats/FIX-GATE3/step10/readers-results.json`, `scan-pilots.txt`):
- Readers, FORK against HEAD over all 348 modules (pilot plus full): the per-module status and the test count are
  identical except `tests.skills.hep_statistics.test_python_api`. That module is FAILED (failures=1) at FORK, in
  test_default_column_of_the_step0_table with `look_elsewhere_2d.py euler` missing (F1), and OK at HEAD with the
  same 14 tests. HEAD: 348 of 348 OK. FORK: 347 OK. No other new failure.
- F3 does not show in these runs: the full tree has the committed output, so `test_four_part_t2f1` is OK on both
  sides. Its evidence is the copy without output folders under Verification: 1 error at FORK, OK with 1 skip at HEAD.
- Content scan of every record and output file: no NUL bytes, no font errors, no module timeouts, every attempt
  exit 0. Every module log has a unittest status line. In 9 modules, test output was printed after the summary,
  identically on both sides; the scan used the last status line in those logs.
- Suspect-chunk rule (a), node drained within 2 h after a chunk ended: no drain or event on hpa-wn14, hpa-wn15 or
  hpa-wn19 when checked at 01:50Z (`sinfo -R`, `sacctmgr show event`). The windows close at about 02:56Z for the
  hpa-wn19 pilots and 03:38:33Z for the last full chunk; recheck at that time.
- Static at HEAD equals the FORK baseline, and batch privacy at HEAD equals FORK.

## Open issues

None.
