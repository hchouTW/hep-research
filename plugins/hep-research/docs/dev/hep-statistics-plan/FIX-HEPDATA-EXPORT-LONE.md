# FIX-HEPDATA-EXPORT-LONE HEPData export: refuse a lone "(+)" or "(-)" non-Gaussian component (R9 follow-up F2)

- Spec: R9 record (development record; source repository only), section "Q-R9-2" and its "Answers" (user,
  2026-12-10): F1 and F2 go to their owners as separate fix packages; this is F2. A3 eleven steps; brief-common.
- Branch / FORK: hepstats/fix-hepdata-export-lone / e7fcb957a (e7fcb957aa16d9cc579001cae625e0b21cc6cd2a, the
  integration head)
- Status: in progress (steps 2-7 done; ready for review)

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

Not in scope, see Open issues O1: a mixed-flag pair, where one side has `gaussian: false` and the other side does
not. Today both of its sides are dropped.

## Design

- `adapters/hepdata/assets/hepdata_export.py` `_errors`: after `paired` is built, check each label that has
  exactly one side in `paired`. If no component with the other side's full name exists, raise `Refused`:
  `uncertainty '<label> (<side>)' is one side of a non-Gaussian asymmetric error without its '<label> (<other>)'
  side; it is neither written nor symmetrized: give both sides`.
  - `main` already maps `Refused` (a ValueError) to exit 1 with `{"status": "failed", "reason": "Refused: ..."}`.
    `build_tables` raises it before anything is written, so no output folder is created.
- The rule is the same as formats and F3: lone means that the other full name is absent, and only for sides with
  `gaussian: false`. Pairs are not touched.
- Module docstring: the written-errors item names the refusal, and exit 1 lists "a lone asymmetric side". The
  usage and exit-code lines are rewrapped.
- No new script, CLI flag, contract, vocabulary, dependency, applicability condition or ledger item.
- Changed default behaviour: an input accepted today is refused (A4 #8). This is approved by the user as this
  package (Q-R9-2, 2026-12-10), so it is not a pre-approval under Q6.
- CHANGELOG: one Unreleased entry (appended under the heading).
- Sci-fix registration (as R9 did for BUILD-COVARIANCE-ASYMMETRIC-PAIR-INDEPENDENT), in a second commit after the
  fix commit d4bf7cec9:
  - `docs/evidence/sci-fixes.json` entry HEPDATA-EXPORT-LONE-SIDE-DROPPED (the orchestrator accepted the id,
    2026-12-13): S2 (the export reported `written` for a table missing a component), C1 (behavioural assertions),
    D2 (parent record), parent e7fcb957a, fix d4bf7cec9, evidence test
    `tests/adapters/test_hepdata_export.py::ExportTests::test_lone_non_gaussian_side_is_refused`. No `review`.
  - Advisory `docs/evidence/advisories/SFA-2026-081.json`, id allocated by the orchestrator on 2026-12-13
    (FIX-GEANT4-ASYM gets 082). Affected from 0.5.0, introduced_commit b41c2e80d (T21), fixed_commit d4bf7cec9.
    `applies_to.outputs` only, with no artifact type, because the affected output is a HEPData table and not a
    contract artifact.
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
- Full checks: the step-7/10 Slurm campaigns (static, units at FORK and HEAD for the readers, batch-privacy) are
  prepared after review, as the orchestrator instructed.

## Independent review

## Step 0 default tools

Not applicable.

## Test timings and optional modules

No new test module. Two methods were added to `tests.adapters.test_hepdata_export` (whole module 0.13 s on the
login node). Nothing needs pyhf or ROOT.

## Deferred metamorphic tests

None (not a P1 item).

## Batch runs

None yet (step 7/10 campaigns after review).

## Open issues

- O1 (A4 #2/#8, not decided; recommendation only): mixed-flag pair. Example: "x (+)" with `gaussian: false` and
  "x (-)" without it.
  - Today `_errors` drops both sides without a message. Reproduced with input `synthetic__mixed-pair`: the table
    holds only `stat`. Under the formats/F3 rule this is a pair, not a lone side, so it is outside the approved
    outline. The fix leaves it unchanged (byte-identical).
  - Options: (a) refuse it as well, naming the pair (smallest change; as F3 refuses pairs); (b) write it as
    `asymerror` (formats calls it a pair whatever its flag; but then a both-`gaussian: true` pair, today two
    `symerror`s, would be inconsistent); (c) leave it.
  - Recommendation: (a), as a further user decision (refusing an input accepted today, A4 #8).
- O2 (orchestrator), answered 2026-12-13: the id HEPDATA-EXPORT-LONE-SIDE-DROPPED with S2, C1, D2 is accepted,
  advisory SFA-2026-081 is allocated, and the affected range is from 0.5.0, introduced_commit b41c2e80d. Done (see
  Design).
