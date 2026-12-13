# FIX-HEPDATA-EXPORT-LONE HEPData export: refuse a lone "(+)" or "(-)" non-Gaussian component (R9 follow-up F2)

- Spec: R9 record (development record; source repository only), section "Q-R9-2" and its "Answers" (user,
  2026-12-10): F1 and F2 go to their owners as separate fix packages; this is F2. A3 eleven steps; brief-common.
- Branch / FORK: hepstats/fix-hepdata-export-lone / e7fcb957a (e7fcb957aa16d9cc579001cae625e0b21cc6cd2a, the
  integration head)
- Status: done-ready (step 10 campaigns collected and compared 2026-12-13; reviews r1 and r2 ACCEPT-CONDITIONAL, conditions handled)

## Current state check

- Search commands: `grep -rn hepdata_export --include=*.py --include=*.md --include=*.json .`,
  `grep -rln asymerror .`, `grep -n 'def asymmetric_pairs' -A25 skills/hep-statistics/scripts/hep_statistics/formats.py`,
  `grep -n _refuse_asymmetric_sides -A25 skills/hep-statistics/scripts/build_covariance.py`,
  `git log --diff-filter=A -- adapters/hepdata/assets/hepdata_export.py`.
- Defect confirmed at FORK: `adapters/hepdata/assets/hepdata_export.py` `_errors` (lines 98-134). The first loop
  puts every component named "<label> (+)"/"<label> (-)" with `gaussian: false` and `values` into `paired`. The
  second loop `continue`s for every component whose label is in `paired`. It writes an `asymerror` only at the "+"
  side, and only when "-" is also in `paired`. A lone side is therefore left out without a message, and the export
  reports `"status": "written"`, exit 0. Reproduced: the contract fixture `dataset_record.json` plus
  `jes (+)` (or `jes (-)`), `gaussian: false`, 4 values. The table holds only `stat`.
- The defect has existed since b41c2e80d (T21, 2026-10-08), where the file was added. Its first release is 0.5.0.
- Owner: `adapters/hepdata/adapter.json` `owner_skill: hep-theory`; `core/OWNERS.json` lists the folder only as a
  trace consumer. This is a coordination point (A4 #2). The user approved this fix as a package on 2026-12-10
  (Q-R9-2 answer, brief-common "R9 (user 2026-12-10)").
- Rule to follow: `hep_statistics.formats.asymmetric_pairs` and F3's `_refuse_asymmetric_sides` in
  `build_covariance.py`. A "(+)"/"(-)" pair is one asymmetric error, whatever its `gaussian` flag. A lone side counts
  only when it is marked `gaussian: false`.
- Docs that describe `_errors`: the module docstring of `hepdata_export.py` (written-errors list and exit codes).
  Other places name the writer only. `adapters/hepdata/adapter.json` and capability-matrix row `adapters/hepdata`
  do not describe pair handling. The `READERS` row of `hep_statistics/formats.py` says "a '(+)'/'(-)' pair written as
  asymerror"; it stays true and is not touched.
- Committed inputs: a scan of the source tree found 109 files with `artifact_type` `dataset-record` or `prediction`.
  None holds a lone `gaussian: false` side with a full-name match. The Geant4 records' component
  "statistical (+) replica spread, coverage 0.90" has "(+)" in the middle of its name. It is not a full-name match,
  so `_errors` writes it as a `symerror`, both before and after this fix. Fixing it belongs to F1.

## Scope

Narrowed to the user-approved outline: refuse (exit 1, `Refused`, naming the component) a lone "(+)" or "(-)"
non-Gaussian side that `_errors` drops today. Unchanged:
- the pair handling;
- a lone side without `gaussian: false` (still a `symerror`; by the record contract it is not an asymmetric error);
- a lone `gaussian: false` side given as a covariance only (still the covariance diagonal; it was never dropped);
- the mid-name "(+)" component (F1's).

Widened by the user's decision of 2026-12-13 on O1 (option a): a mixed-flag pair is also refused. That is a pair
where one side has `gaussian: false` with per-bin values and the other side is not marked `gaussian: false`.
- At FORK, with "(+)" flagged, both sides were dropped without a message, exit 0.
- At FORK, with "(-)" flagged, the export failed with exit 1 and `KeyError: '+'`, because the second loop read
  `paired[label]["+"]`.

Still not in scope (outside both user decisions; Open issues O3 and O4):
- a `gaussian: false` pair whose other side is given only as a covariance (`covariance_ref`, no per-bin values).
  Two outcomes, unchanged:
  - "(+)" has the per-bin values: both sides are still lost, exit 0;
  - "(-)" has the per-bin values and "(+)" only `covariance_ref`: exit 1 with `KeyError: '+'` (review r2 C1).
- a side given twice. Two outcomes, unchanged:
  - a doubled "(+)" writes two identical `asymerror` entries;
  - a doubled "(-)" writes one `asymerror` from the last "(-)", and the first is overwritten without a message
    (review r2 N3).
- Orchestrator ruling 2026-12-13 (review r2 N1): O3 stays out of scope. The user's decision, as relayed, was about
  the mixed-flag pair, and the narrower reading is right.

## Design

- `adapters/hepdata/assets/hepdata_export.py` `_errors`: after `paired` is built (the `gaussian: false` sides with
  per-bin values), check each label that has exactly one side in `paired`:
  - If no component has the other side's full name (lone side), raise `Refused`: `uncertainty '<label> (<side>)'
    is one side of a non-Gaussian asymmetric error without its '<label> (<other>)' side; it is neither written nor
    symmetrized: give both sides`.
  - If components with that name exist and none is marked `gaussian: false` (mixed-flag pair, review r1 round,
    user decision 2026-12-13), raise `Refused`: `uncertainties '<label> (<side>)' (gaussian false) and
    '<label> (<other>)' (not marked gaussian false) are the two sides of one asymmetric error with different
    gaussian flags; neither is written nor symmetrized: give both sides gaussian false with per-bin values`.
  - If the other side is marked `gaussian: false` but has no per-bin values (covariance only), the code does
    nothing new (O3).
  - `main` already maps `Refused` (a ValueError) to exit 1 with `{"status": "failed", "reason": "Refused: ..."}`.
    `build_tables` raises it before anything is written, so no output folder is created.
- The rule follows formats and F3:
  - lone means that the other full name is absent, and only for sides with `gaussian: false`;
  - a mixed-flag pair is a pair, and it is refused as F3 refuses pairs.
  Pairs of two `gaussian: false` per-bin sides are not touched.
- Module docstring (review r1 C2): the written-errors item says "a lone gaussian:false side with per-bin values
  ..., or such a side whose other side is not marked gaussian false, is refused, naming it"; exit 1 lists "a lone or
  mixed-flag asymmetric side". The usage and exit-code lines are rewrapped.
- No new script, CLI flag, contract, vocabulary, dependency, applicability condition or ledger item.
- Changed default behaviour: inputs accepted today are refused (A4 #8). The user approved it: the lone side on
  2026-12-10 (Q-R9-2, this package) and the mixed-flag pair on 2026-12-13 (O1, option a). Neither is a
  pre-approval under Q6.
- CHANGELOG: one Unreleased entry (appended under the heading; rewritten in the review r1 round, since it was added
  on this branch).
- Sci-fix registration (as R9 did for BUILD-COVARIANCE-ASYMMETRIC-PAIR-INDEPENDENT), in a second commit after the
  fix commit d4bf7cec9:
  - `docs/evidence/sci-fixes.json` entry HEPDATA-EXPORT-LONE-SIDE-DROPPED (the orchestrator accepted the id,
    2026-12-13): S2 (the export reported `written` for a table missing a component), C1 (behavioural assertions),
    D2 (parent record), parent e7fcb957a, fix d4bf7cec9, follow_up 6b2a8035d (mixed-flag pair). Evidence tests:
    `tests/adapters/test_hepdata_export.py::ExportTests::test_lone_non_gaussian_side_is_refused` and
    `::test_mixed_flag_pair_is_refused`, one parent record each. The `gaps` name O3 and O4 as not fixed. No
    `review`.
  - Advisory `docs/evidence/advisories/SFA-2026-081.json`, id allocated by the orchestrator on 2026-12-13
    (FIX-GEANT4-ASYM gets 082). Affected from 0.5.0, introduced_commit b41c2e80d (T21), fixed_commit d4bf7cec9.
    `applies_to.outputs` only, with no artifact type, because the affected output is a HEPData table and not a
    contract artifact. In the review r1 round, the summary, bias and trigger fields were widened to the mixed-flag
    pair, including the KeyError orientation. The remedy (review N4) is now only "give both sides, each marked
    gaussian false with per-bin values".
  - The advisory is registered in `tests/tools/test_scifix_advisories.py` (both id sets of
    `test_scripts_without_artifacts_are_listed_apart`) and `tests/tools/fixtures/advisory_matrix.json`
    (`outputs_only`), as R9 did for SFA-2026-079.
  - VALIDATION section HEPSTATS-FIX-HEPDATA-EXPORT-LONE.
  - C1 is below the S2 minimum C2 (listed by `scifix_ledger.py report` under below_minimum), as with R9 F3: a
    refusal has no independent oracle kind.
  - Merge note: like 079 and 080, the advisory id is added after the line `"SFA-2026-080"})` of
    `test_scifix_advisories.py` and after the last entry of `advisory_matrix.json`. FIX-GEANT4-ASYM (082) will edit
    the same lines, so block 3's resolver may need a hand merge (keep both ids).
- Tests (`tests/adapters/test_hepdata_export.py`, `ExportTests`):
  - `test_lone_non_gaussian_side_is_refused` checks both sides "(+)" and "(-)" (subTests): CLI exit 1, status
    failed, reason starts with `Refused: ` and names the component, no output folder. The API `build_tables`
    raises `hx.Refused` naming it.
  - `test_pair_and_flagless_lone_side_unchanged`: a `gaussian: false` pair gives one `asymerror` (plus 0.2,
    minus -0.3) in every bin. A lone side with no flag, and one with `gaussian: true`, each give a `symerror` with
    its own label.
  - `test_mixed_flag_pair_is_refused` (review r1 round) checks both orders ("(+)" flagged with "(-)" unflagged,
    and the reverse) in subTests: exit 1, status failed, a `Refused: ` reason naming both components and the
    remedy, no output folder.
  - Review N3: the lone-side test asserts that the reason ends with ": give both sides".
  - The existing `test_per_bin_and_asymmetric_errors` and `test_refusals` are unchanged.

## Verification

- Baseline (FORK e7fcb957a, worktree unmodified, login node with lrun):
  - static: `$HUB/.hepstats/FIX-HEPDATA-EXPORT-LONE/baseline/check-run-2026-12-13T131231Z.json`: 29 pass, 2 skip
    (claude-plugin-validate, codex-plugin-load: --no-cli), 1 fail (`naming`, timed out after 600 s under login
    load).
  - Rerun `tools/check_naming.py --base "$(cat $HUB/BASE_COMMIT)"` (`baseline/naming.txt`): status pass,
    new_findings [], exit 0.
  - units (`baseline/units.txt`): test_hepdata_export, test_hepdata_record, test_format_readers,
    test_doc_consistency, test_adapter_missing_dependency, test_numbers_from_artifacts,
    test_protected_entry_points, test_permits, test_analysis_to_paper, test_cli_robustness: 107 tests OK,
    7 skipped.
- Tests:
  - The new refusal test fails on the unfixed code (test file at HEAD, `hepdata_export.py` at FORK):
    `AssertionError: Tuples differ: (0, 'written') != (1, 'failed')`, for both subTests "+" and "-".
  - With the fix: test_hepdata_export 7 tests OK, 2 skipped (PyYAML and hepdata-validator are not installed; the
    same skips as at FORK).
- Byte identity (`$HUB/.hepstats/tmp/FIX-HEPDATA-EXPORT-LONE/bytes.py`, run at FORK and at HEAD, outputs in
  `fork/` and `head/`). Inputs: every source-tree JSON with `artifact_type` `dataset-record` or `prediction` (109
  files: examples, profiles, contract fixtures), plus 9 synthetic variants of the fixture (pair, pair with
  `gaussian: true`, lone side with no flag, lone side with `gaussian: true`, pair plus a flagless lone side,
  mid-name one-side, lone "+", lone "-", mixed pair). Result:
  - `diff -r` of the table folders differs only by the missing `synthetic__lone-plus` and `synthetic__lone-minus`
    folders at HEAD.
  - Exit code and stdout are equal for the other 116 inputs. Of the 109 committed files, 40 are written and 69
    refused, the same at FORK and at HEAD.
  - The two changed inputs go from exit 0 to exit 1 with the named refusal.
- After (`after/units.txt`): the same ten modules plus test_shipped_links and test_documented_output_claims:
  119 tests OK, 7 skipped (the baseline's skips).
- Step-7 checks (HEAD working tree), all exit 0: `insert_interpreter_guard.py --check`, `skill_scripts.py --check`,
  `reference_inventory.py --check`, `capability_map.py --check`, `check_wiring.py --since e7fcb957a`,
  `check_layering.py`, `check_instruction_text.py`. Append-only check: CHANGELOG 8 lines added, 0 deleted;
  VALIDATION unchanged.
- Sci-fix commit:
  - Parent record (`$HUB/.hepstats/tmp/FIX-HEPDATA-EXPORT-LONE/parent-record.txt`): full checkout of e7fcb957a
    (temporary index and checkout-index; a first try with `git archive` lacked `contracts/fixtures` because of
    export-ignore and errored, so it was discarded), plus the test file at d4bf7cec9. The test fails by assertion
    for both subTests and passes at d4bf7cec9 (`fix-record.txt`).
  - test_scifix_ledger, test_scifix_advisories and test_scifix_schemas: 58 OK. `scifix_advisories.py check`
    exit 0. test_run_required_backends, test_hepdata_export, test_shipped_links and test_doc_consistency: 51 OK,
    2 skipped.
- At HEAD 1bab4aba5: the signed-off sci-fix check prints none (exit 0); the path-join check finds no lines (exit 0);
  `check_naming.py --base "$(cat $HUB/BASE_COMMIT)"` (`after/naming.txt`) gives status pass and new_findings [].
- Review r1 round (follow-up 6b2a8035d, then the record, ledger, advisory and VALIDATION commit):
  - Parent record r2 (`$HUB/.hepstats/tmp/FIX-HEPDATA-EXPORT-LONE/parent-record-r2.txt`): a full checkout of
    e7fcb957a (temporary index and checkout-index, node-local TMPDIR, removed afterwards), plus the HEAD test file.
    8 tests, 4 subTest failures, all by assertion: lone "+" and "-", and mixed with "(+)" flagged, by `(0,
    'written') != (1, 'failed')`; mixed with "(-)" flagged by the `KeyError: '+'` reason. At HEAD: 8 tests OK, 2
    skipped.
  - Byte probe r2. The same script gains 5 synthetic inputs: the reverse mixed orientation, a pair whose other
    side is covariance only, a lone `gaussian: false` side given as a covariance only, a side given twice, and a
    second mixed variant. Results:
    - 123 inputs, 118 identical (exit code, stdout, table files), including all 109 committed files (40 written).
    - The 5 changed inputs are lone "+", lone "-", the mixed pair with "(+)" `gaussian: false` and "(-)"
      `gaussian: true`, the mixed pair with "(-)" flagged and "(+)" unflagged, and the reverse.
    - The covariance-only-other-side pair ("(+)" with values) still writes only `stat` (O3). The covariance-only
      lone side still writes its covariance diagonal. The duplicate "(+)" side still writes two `asymerror` "jes"
      (O4).
    - Review r2's independent probe (771 inputs; `$HUB/.hepstats/tmp/review-FIX-HEPDATA-EXPORT-LONE-r2/`) also
      names three more variants that are now refused, all inside the mixed-flag rule. In each, the other side is
      not marked `gaussian: false` and has only a `covariance_ref`: `mixed-gF+noflag-cov-`, `mixed-gF+gT-cov-` and
      `mixed-gF-noflag-cov+`. At FORK they were silent drops (exit 0) or `KeyError: '+'`; at HEAD they get the
      mixed-flag refusal.
    - Unchanged in that probe:
      - `lonecov-gF+-noflag-values-`: the flagged side has no per-bin values, so it is not a per-bin side;
      - O3 in both orientations (`pair-gF-other-cov-only`, exit 0; `pair-gF-other-cov-only-rev`, exit 1
        `KeyError: '+'`);
      - O4 in both forms (`dup-side-minus` included).
      All 745 committed artifact JSONs are identical.
  - Units r2 (`after-r2/units.txt`): the ten baseline modules plus test_shipped_links,
    test_documented_output_claims, test_scifix_ledger, test_scifix_advisories, test_scifix_schemas and
    test_run_required_backends: 184 tests OK, 7 skipped (the baseline's skips).
  - All exit 0: insert_interpreter_guard, skill_scripts, reference_inventory and capability_map `--check`,
    `check_wiring --since e7fcb957a`, check_layering, check_instruction_text, `scifix_advisories.py check`.
  - `check_naming.py --base BASE_COMMIT` (`after-r2/naming.txt`): status pass, new_findings [].
  - Append-only check against FORK: CHANGELOG +14/-0, VALIDATION +43/-0.
- Review r2 round (7039e4873, text only, no .py change since 6b2a8035d): the doc/scifix checks rerun and are all
  OK. test_scifix_ledger, test_scifix_advisories, test_scifix_schemas, test_run_required_backends,
  test_doc_consistency, test_shipped_links and test_documented_output_claims pass; `scifix_advisories.py check`,
  check_instruction_text and check_layering exit 0. CHANGELOG +14/-0 and VALIDATION +51/-0 against FORK.
- Full checks: the step-7/10 Slurm campaigns, prepared after review r2 as the orchestrator instructed (see Batch
  runs).
- Reader list (brief-common "Module lists"; `$HUB/.hepstats/FIX-HEPDATA-EXPORT-LONE/step10/`): FIX-GATE3's
  `modlist2.py` run over `git diff --name-only e7fcb957a 7039e4873`.
  - The fixed list (`fixed.txt`, 66) is FIX-GATE3's fixed list plus review r1's readers list. It covers the
    brief's whole-tree scanners, the VALIDATION path readers, test_extract_names, test_skill_scripts,
    test_theory_routing, test_cosmic_ray_flux and test_coupled_backgrounds_m4.
  - The earlier list (`old.list`) is review r1's `readers-run2.list`.
  - tests.adapters.test_hepdata_record is added by hand as the adapter sibling.
  - Two changes to the copy of `modlist2.py`, both commented in the script:
    - (1) a bare `import run` (likewise main, setup, conftest) resolves only against the importer's folder and
      the standard bases. It no longer resolves to every `run.py` in the tree; this follows the orchestrator rule
      of 2026-12-10 on dotless names. The first run linked 567 modules to `examples/bc-usine-reproduction/run.py`
      through that fallback.
    - (2) six files are not counted as VALIDATION.md readers: bc-usine `run.py`, `propagation_fit.py`, and four
      `tests/adapters/fixtures/cr_propagation/*` drivers. They name "VALIDATION.md <section>" only in label or
      message strings. A hand grep found no open, read_text, glob or path join of the file in any of them. With
      them counted, 577 modules entered through `propagation_fit.py`.
  - Result: 358 modules (34 class 1, the rest class 2 and class 3 with 25 `--help` runners). test_batch_privacy
    leaves the list for its own single-chunk campaigns, so 357 modules are in the readers list.
  - Excluded (`modlist2.excluded.tsv`, 568): 502 "no edge", and 66 test modules of registered profiles (covered
    by the static campaign's profile-tests checks, ruling 2026-12-07). Every excluded module was grepped for
    hepdata, VALIDATION, CHANGELOG, sci-fixes, advisories, bc-usine, propagation_fit and cr_propagation. The
    hits were checked by hand:
    - VALIDATION appears only in docstrings: test_g4sim_digi_assess, test_geant4_register,
      test_simulation_toys, test_design_b2, test_anisotropy_cl_range, the p2 and periodicity tests, th13;
    - hepdata names the importer side only: test_pyhf_*, test_advisory_signals, test_dependencies,
      test_import_published_table;
    - "advisory" means hep-review advisories, not `docs/evidence/advisories`;
    - propagation_fit and cr_propagation are not readers (see (2)).
    None reaches a changed file.
- Chunking (FIX-GATE3's `tmax.py` and `order.py`; the timing rule):
  - the per-module MAX over the 78 approver `tmax*.json` under `.hepstats/tmp` and the `.summ` files outside
    tmp, 866 modules;
  - the three killed:600 placeholders (test_acts_track_outputs, test_simcal_phase5_gates, test_calibration_solver)
    are dropped, and 13 modules fall back to `tools/module_timings.json`;
  - result: 30 chunks of 12 (the last has 9), each with at most one module over 300 s; largest chunk 964 s;
    27,136 s in all per side;
  - 1 CPU, 2 GB, 1 h, throttle 12.

## Independent review

## Step 0 default tools

Not applicable.

## Test timings and optional modules

No new test module. Two methods were added to `tests.adapters.test_hepdata_export` (whole module 0.13 s on the
login node). Nothing needs pyhf or ROOT.

## Deferred metamorphic tests

None (not a P1 item).

## Batch runs

Frozen 2026-12-13 after review r2; waiting for approval. Each plain block-5 request (-1, -3, -5, -7, -9) is
superseded by the `add_exclude_wn10.sh` re-freeze (8-node exclude list wn06-09, wn21, wn23, wn24, wn10).

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FIX-HEPDATA-EXPORT-LONE-static-head-2 | full, check | 7039e4873 | static-head: `--layout static --shards 1 --jobs 2`, 8 CPU, 16 GB, 2 h (config 2d01268f8932, bundle 09695f36057f) | s001 | 8373339 | COMPLETED (hpa-wn11, 15:23:46-15:31:17Z) | 1.00 | n/a | 30 pass, 2 skip, 0 fail; equal to the FORK baseline except naming (FORK timed out at 600 s; standalone rerun passes at FORK and HEAD) |
| FIX-HEPDATA-EXPORT-LONE-batch-privacy-fork-4 | pilot (single chunk, own pilot) | e7fcb957a | tests.adapters.test_batch_privacy, 1 CPU, 2 GB, 1 h (af5d9cc016f4) | s001 | 8373358 | COMPLETED (hpa-wn19, ended 15:41:56Z) | 0.06 | n/a | 4 OK |
| FIX-HEPDATA-EXPORT-LONE-batch-privacy-head-6 | pilot (single chunk, own pilot) | 7039e4873 | the same (521da2316ab0) | s001 | 8373452 | COMPLETED (hpa-wn20, ended 15:51:05Z) | 0.06 | n/a | 4 OK, same as FORK |
| FIX-HEPDATA-EXPORT-LONE-readers-fork-8 | pilot (c0000 of 30) | e7fcb957a | 357 reader modules, chunks of 12, 1 CPU, 2 GB, 1 h, throttle 12 (91ba067c2c83) | s001 | 8373474 | COMPLETED (hpa-wn11, 15:56:17-16:00:42Z) | 0.07 | n/a | 12/12 OK |
| FIX-HEPDATA-EXPORT-LONE-readers-head-10 | pilot (c0000 of 30) | 7039e4873 | the same list and order (3bbc1bd1358f) | s001 | 8373638 | COMPLETED (hpa-wn11, 16:08:54-16:12:57Z) | 0.07 | n/a | 12/12 OK, same as FORK |
| FIX-HEPDATA-EXPORT-LONE-readers-fork-12 (-11 superseded) | full (c0001-c0029) | e7fcb957a | as the pilot (config 91ba067c2c83, bundle 9eaa94578124) | s002 | 8373977 | 29 COMPLETED (hpa-wn19; last ended 17:04:14Z) | 1.48 | n/a | 344 OK, 1 FAILED: test_multiple_testing (known flake) |
| FIX-HEPDATA-EXPORT-LONE-readers-head-14 (-13 superseded) | full (c0001-c0029) | 7039e4873 | as the pilot (config 3bbc1bd1358f, bundle afb4d0281c74) | s002 | 8374085 | 29 COMPLETED (hpa-wn19; last ended 17:18:25Z) | 1.46 | n/a | 345 OK |

Pilots and checks were collected by the orchestrator (block 7) on 2026-12-13. Content scan (`step10/scan-pilots.txt`):
no NUL bytes, no bad or empty JSON, no font errors, no timeouts, and every module log has a unittest status line.
The only empty file is the static stderr.log. Every attempt exited 0. `sinfo -R` at 16:39:47Z shows no drain on
hpa-wn11, hpa-wn19 or hpa-wn20. The 2-h windows end at 18:12:57Z (wn11), 17:41:56Z (wn19) and 17:51:05Z (wn20).
The readers fulls use the pilots' configuration and resources: the pilot chunk took 4.5 min against 964 s predicted.
The static, privacy and pilot comparisons are done at step 10, after the fulls.

Total 4.2 core-hours. Step 10 results (`$HUB/.hepstats/FIX-HEPDATA-EXPORT-LONE/step10/scan-full.txt`,
`readers-results.json`):
- Content scan of every chunk of all five campaigns (61 attempts): no NUL bytes, no bad JSON, no font errors, no
  module timeouts. Every attempt exited 0, and every module log has a unittest status line.
- Readers, FORK against HEAD over all 357 modules (pilot plus full): per-module status and test count are identical
  except two expected differences:
  - `tests.adapters.test_hepdata_export`: 5 tests at FORK, 8 at HEAD (the three new tests), OK with 2 skips on both
    sides.
  - `tests.skills.hep_statistics.test_multiple_testing`: FAILED (failures=1) at FORK, OK at HEAD. This is
    `Properties.test_adjusted_bounds_and_nesting` (Hypothesis), the known Sidak tie flake (brief-common, Known
    flakes); this package does not touch it.
  No HEAD-only failure. HEAD: 357 of 357 OK.
- Static at HEAD equals the FORK baseline in all 32 statuses except `naming`: fail (timed out at 600 s under login
  load) at FORK, pass at HEAD. The standalone `check_naming.py --base BASE_COMMIT` passes at FORK
  (`baseline/naming.txt`) and at HEAD (`after-r2/naming.txt`).
- Batch privacy: 4 OK at FORK and at HEAD.
- Drains (suspect-chunk rule (a), 2 h after each chunk end). Nodes used: hpa-wn11, hpa-wn19, hpa-wn20. At
  17:52:43Z, `sinfo -R` shows no drain on any of them and `sacctmgr show event` lists no event since 15:00Z. The
  windows end at:
  - hpa-wn20: 17:51:05Z (closed, clean);
  - hpa-wn11: 18:12:57Z;
  - hpa-wn19: 19:18:25Z (the last readers-head chunk).
  The wn11 and wn19 windows were still open at the time of writing; their evidence holds once they close without a
  drain. The static check at
FORK is the login-node baseline (Verification).

## Open issues

- O1 (A4 #2/#8): the mixed-flag pair, a pair with exactly one side among the `gaussian: false` per-bin sides and
  the other side not marked `gaussian: false`. At FORK it fails in one of two ways, depending on which side has
  the flag:
  - "(+)" flagged: dropped with exit 0, the table holds only `stat`;
  - "(-)" flagged: exit 1 with `KeyError: '+'` (review r1 C1 corrected the first description, which named only the
    drop).
  Options were (a) refuse, (b) write as `asymerror`, (c) leave. **User decision 2026-12-13 (relayed by the
  orchestrator): option (a), in this package.** Done in 6b2a8035d.
- O2 (orchestrator), answered 2026-12-13: the id HEPDATA-EXPORT-LONE-SIDE-DROPPED with S2, C1, D2 is accepted,
  advisory SFA-2026-081 is allocated, and the affected range is from 0.5.0, introduced_commit b41c2e80d. Done (see
  Design).
- O3 (not fixed; outside the user's decisions; a candidate for its own decision, A4 #8; orchestrator ruling
  2026-12-13: stays open): a `gaussian: false` pair where one side has per-bin values and the other side has only
  `covariance_ref`. The same at FORK and at HEAD:
  - "(+)" has the values: both sides are lost with exit 0, and the table holds only `stat` (probe
    `synthetic__pair-gF-other-cov-only`; review r1 C1).
  - "(-)" has the values: exit 1 with `KeyError: '+'`, from the second loop's `paired[label]["+"]` read (review r2
    probe `pair-gF-other-cov-only-rev`; review r2 C1).
- O4 (not fixed; outside the user's decisions; review r1 N2, r2 N3): a side given twice, all `gaussian: false`,
  exit 0, the same at FORK and at HEAD:
  - a doubled "(+)" (two "a (+)", one "a (-)") writes two identical `asymerror` "a" entries;
  - a doubled "(-)" (one "a (+)", two "a (-)") writes one `asymerror` from the last "(-)" values; the first is
    overwritten without a message.
  `formats.asymmetric_pairs` refuses both forms.
