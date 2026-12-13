# FIX-GATE3 gate-3 fixes: Step 0 API entry point (F1) and the no-output copy of the T2-F1 grid test (F3)

- Spec: orchestrator fix package after the gate-3 run; user decision 2026-12-12 (gate 3, A4 #11): "fix 3, accept
  rest". F1 and F3 of the gate-3 findings; F2 (README packaging size) was fixed by the orchestrator at FORK.
- Branch / FORK: hepstats/fix-gate3 / ef83c055a (ef83c055a4375918cd707c55165c7f628ea48996, the integration head with
  all of phase 3 merged)
- Status: done-ready-for-review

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
| (planned) static-head | full, check | HEAD | `--layout static --shards 1 --jobs 2` | requested | | | | | |
| (planned) batch-privacy-fork | pilot (single chunk, own pilot) | ef83c055a | tests.adapters.test_batch_privacy | requested | | | | | |
| (planned) batch-privacy-head | pilot (single chunk, own pilot) | HEAD | the same | requested | | | | | |
| (planned) readers-fork | pilot (1 of 29 chunks) | ef83c055a | 348 reader modules, chunks of 12 | requested | | | | | |
| (planned) readers-head | pilot (1 of 29 chunks) | HEAD | the same list and order | requested | | | | | |

The FORK static baseline is the login-node run under Verification (30 pass, 2 skip). HEAD is the commit that holds
this table. Request ids are in `$HUB/.hepstats/jobs/FIX-GATE3/requests.jsonl` and `resume.json`.

## Open issues

None.
