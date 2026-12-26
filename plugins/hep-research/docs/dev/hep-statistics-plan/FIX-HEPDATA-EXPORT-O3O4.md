# FIX-HEPDATA-EXPORT-O3O4 HEPData export: refuse a mixed-form or doubled asymmetric side (FIX-HEPDATA-EXPORT-LONE O3, O4)

- Spec: follow-up of FIX-HEPDATA-EXPORT-LONE (its record, Open issues O3 and O4; sci-fix entry
  HEPDATA-EXPORT-LONE-SIDE-DROPPED; advisory SFA-2026-081; reviews r1 and r2). User 2026-12-14 "do Follow-ups".
  A3 eleven steps; brief-common.
- Branch / FORK: hepstats/fix-hepdata-export-o3o4 / 36878f9cf (36878f9cf9b45e87862fb41683f045e1a9652bcc, the
  integration head, FIX-HEPDATA-EXPORT-LONE and FIX-GEANT4-ASYM merged)
- Status: done-ready (review r1 ACCEPT-CONDITIONAL, conditions handled; step 10 campaigns collected and compared 2026-12-14; last drain window ends 08:48:48Z)

## Current state check

- Search commands: `grep -n '_errors' -A60 adapters/hepdata/assets/hepdata_export.py`,
  `grep -n 'def asymmetric_pairs' -A25 skills/hep-statistics/scripts/hep_statistics/formats.py`,
  `grep -n HEPDATA-EXPORT-LONE docs/evidence/sci-fixes.json CHANGELOG.md VALIDATION.md`.
- Both defects confirmed at FORK with the sibling's byte probe (`$HUB/.hepstats/tmp/FIX-HEPDATA-EXPORT-LONE/bytes.py`,
  extended copy `$HUB/.hepstats/tmp/FIX-HEPDATA-EXPORT-O3O4/bytes.py`, output `fork/`):
  - O3: `paired` holds only `gaussian: false` sides with per-bin values. When the other side is `gaussian: false`
    but has no `values` (a `covariance_ref` only, or nothing), the label has one side in `paired`, the
    FIX-HEPDATA-EXPORT-LONE check finds a flagged other side and does nothing, and the second loop `continue`s
    for both names. Values on "(+)": the table holds only `stat`, exit 0 (`pair-gF-other-cov-only`, and
    `pair-gF-other-neither` for an other side with neither values nor covariance). Values on "(-)": exit 1,
    reason `KeyError: '+'` (`pair-gF-other-cov-only-rev`).
  - O4: a label with both sides in `paired` and one name given twice. A doubled "(+)" writes the `asymerror` once
    per "(+)" component (two identical entries); a doubled "(-)" overwrites `paired[label]["-"]` and writes one
    `asymerror` from the last values. A non-flagged or covariance-only copy of a side of such a pair is also
    skipped and an extra `asymerror` written (`dup-side-plus-noflag-copy`, `dup-side-plus-cov-copy`). All exit 0.
  - `hep_statistics.formats.asymmetric_pairs` refuses any side given twice (`ReaderError`), whatever its flag.
- Committed inputs: the probe's 109 committed dataset-record and prediction files hold neither case (40 written,
  69 refused at FORK). Since FIX-GEANT4-ASYM the 19 Geant4 tables hold a full `gaussian: false` per-bin pair; they
  are among the 40 written and unchanged.
- Owner: `adapters/hepdata` is hep-theory's (A4 #2); approved as a package by the user's "do Follow-ups"
  (2026-12-14), as FIX-HEPDATA-EXPORT-LONE was on 2026-12-10.

## Scope

As instructed, the safe, simple option for both: refuse with a named `Refused` (exit 1), nothing written.
- O3, refuse rather than handle: there is no clear correct output. An `asymerror` needs per-bin values of both
  sides; taking the square root of the covariance diagonal of one side would symmetrize a non-Gaussian side and
  mix two forms in one error, which is what the lone and mixed-flag rules refuse. Covered: other side
  `gaussian: false` with no per-bin values, whether it has a `covariance_ref` or nothing.
- Remedy, O3: "give both sides gaussian false with per-bin values" (the same as the mixed-flag remedy). The
  suggested alternative "or both as a covariance" is not offered: a pair of two covariance-only sides is written
  today as two symmetric covariance diagonals and only the last covariance table, not as an asymmetric error, so it
  is not a remedy that keeps the asymmetric error. That input itself is unchanged (out of scope).
- O4: refuse when a label has both sides among the `gaussian: false` per-bin sides and either full side name is
  given more than once (any flag or form for the extra copy). Remedy: "give each side once".
- Unchanged (byte for byte): sides given twice where no side of that label is `gaussian: false` with per-bin
  values (each copy is still written on its own, as `symerror` or covariance diagonal; no value is lost, though
  `formats` refuses them; widening would refuse more accepted input than the user's scope); a doubled lone side
  (already refused by the lone rule, same message); the lone and mixed-flag refusals (same messages); everything
  else.
- Changed default behaviour (A4 #8): accepted inputs (exit 0) are now refused; authorised by the user's "do
  Follow-ups" (2026-12-14).

## Design

- `adapters/hepdata/assets/hepdata_export.py` `_errors`, in the existing loop over `paired`:
  - label with two sides: count the components named `<label> (+)` and `<label> (-)`; more than one raises
    `Refused: uncertainty '<label> (<s>)' is given <k> times; an asymmetric error has one '(+)' and one '(-)' side,
    and neither is written nor symmetrized: give each side once`.
  - label with one side: after the unchanged lone and mixed-flag checks, the remaining case (an other side marked
    `gaussian: false` but not in `paired`, so without per-bin values) raises `Refused: uncertainties '<label>
    (<side>)' (gaussian false, per-bin values) and '<label> (<other>)' (gaussian false, no per-bin values) are the
    two sides of one asymmetric error given in different forms; neither is written nor symmetrized: give both sides
    gaussian false with per-bin values`.
  - `build_tables` calls `_errors` before anything is written; `main` maps `Refused` to exit 1, status failed.
- Module docstring: the written-errors item and the exit-1 list name the two new refusals.
- No new script, flag, contract, vocabulary, dependency, applicability condition.
- Tests (`tests/adapters/test_hepdata_export.py`, `ExportTests`):
  - `test_pair_with_covariance_only_side_is_refused`: subTests values on "(+)" and on "(-)", the other side
    `gaussian: false` with a `covariance_ref` to a 4 x 4 diagonal file; CLI exit 1, status failed, `Refused: `
    reason naming both sides and ending with the remedy, no output folder; `build_tables` raises `hx.Refused`.
  - `test_side_given_twice_is_refused`: subTests doubled "(+)" and doubled "(-)"; exit 1, status failed, reason
    names `'jes (<s>)' is given 2 times` and ends with ": give each side once", no output folder.
- CHANGELOG: one new Unreleased bullet after the FIX-HEPDATA-EXPORT-LONE bullet (additions only).
- Sci-fix registration: a follow-up on the existing entry HEPDATA-EXPORT-LONE-SIDE-DROPPED (as the sibling did for
  the mixed-flag pair, 6b2a8035d), so no new SFA id is needed; the entry and its advisory are unreleased.
  - `docs/evidence/sci-fixes.json`: title widened; the two new evidence tests; `commits.follow_up` +
    707d09625; two parent records (parent e7fcb957a, failure assertion, env E6, validation
    HEPSTATS-FIX-HEPDATA-EXPORT-O3O4); the O3/O4 "not fixed" gap replaced by a "not covered (by design)" gap for
    flagless duplicates; branch gap names this branch too; note appended. S2, C1, D2 unchanged (C1 below the S2
    minimum, behavioral evidence, as before).
  - `docs/evidence/advisories/SFA-2026-081.json`: modified 2026-12-14; summary, fixed_basis, bias, trigger,
    how_to_recognize and remedy widened; reference to 707d09625 added. Affected range unchanged (from 0.5.0,
    b41c2e80d: the pairing and both defects are in the file since it was added).
  - VALIDATION: new section HEPSTATS-FIX-HEPDATA-EXPORT-O3O4 appended at the end.

## Verification

- Baseline (FORK 36878f9cf, worktree unmodified, login node with lrun):
  - static: `$HUB/.hepstats/FIX-HEPDATA-EXPORT-O3O4/baseline/check-run-2026-12-14T015533Z.json`: 30 pass, 2 skip
    (claude-plugin-validate, codex-plugin-load: --no-cli), 0 fail.
  - units (`baseline/units.txt`): test_hepdata_export, test_hepdata_record, test_format_readers,
    test_doc_consistency, test_adapter_missing_dependency, test_numbers_from_artifacts,
    test_protected_entry_points, test_permits, test_analysis_to_paper, test_cli_robustness, test_shipped_links,
    test_documented_output_claims, test_scifix_ledger, test_scifix_advisories, test_scifix_schemas,
    test_run_required_backends: 185 tests OK, 7 skipped.
- Tests:
  - FORK code with the HEAD test file (`$HUB/.hepstats/tmp/FIX-HEPDATA-EXPORT-O3O4/fork-file-tests.txt`): both new
    tests fail by assertion in all 4 subTests (`(0, 'written') != (1, 'failed')` for values on "(+)" and both
    doubled sides; `False is not true : KeyError: '+'` for values on "(-)").
  - Parent record (`parent-record.txt`): full checkout of e7fcb957a (temporary index, checkout-index, removed
    afterwards) plus the test file at 707d09625: the same 4 subTest failures by assertion (and the sibling's 4).
  - At 707d09625: test_hepdata_export 10 tests OK, 2 skipped (PyYAML, hepdata-validator absent; as at FORK).
- Byte identity (`bytes.py` extended by 11 synthetic inputs, run at FORK and at 707d09625, outputs `fork/`,
  `head/`): 134 inputs (109 committed, 25 synthetic). 126 identical in exit code, stdout and table files, incl.
  all 109 committed (40 written). The 8 changed inputs are all synthetic O3/O4 cases: `pair-gF-other-cov-only`,
  `pair-gF-other-neither` (exit 0 -> 1), `pair-gF-other-cov-only-rev` (KeyError -> named refusal),
  `duplicate-side`, `dup-side-minus`, `dup-side-plus-identical`, `dup-side-plus-cov-copy`,
  `dup-side-plus-noflag-copy` (exit 0 -> 1). Unchanged synthetic include `pair-both-cov`, `lone-gF-cov-only`,
  `dup-noflag-pair`, `dup-noflag-plain`, `dup-lone-plus` (lone refusal), `two-pairs`, and the sibling's cases.
- Step-7 checks (`after/step7.txt`), all exit 0: insert_interpreter_guard, skill_scripts, reference_inventory,
  capability_map `--check`, `check_wiring --since 36878f9cf`, check_layering, check_instruction_text.
  `check_naming.py --base "$(cat $HUB/BASE_COMMIT)"` (`after/naming.txt`): status pass, new_findings [].
- After the registration (`after/units.txt`, `after/step7.txt`): the same 16 modules, 187 tests OK, 7 skipped
  (the baseline's 185 plus the 2 new tests; the same skips). `scifix_advisories.py check`: passed, 76 advisories,
  no problems or warnings. `scifix_ledger.py report`: exit 0; HEPDATA-EXPORT-LONE-SIDE-DROPPED graded C1D2 against
  the S2 minimum C2D2 (below_minimum, as before). Append-only against FORK: CHANGELOG +14/-0, VALIDATION +38/-0.
- Review r1 round (ACCEPT-CONDITIONAL; step 9, text and tests only, `hepdata_export.py` unchanged since 707d09625):
  - C1: SFA-2026-081 `how_to_recognize` adds the doubled "(-)" case (one `asymerror` with the minus values of the
    last copy; compare the table with the artifact).
  - C2: recorded under Open issues (O5).
  - N1: the O3 test also covers an other side with neither values nor covariance (4 subTests). N2: the O4 test
    also covers a copy without a flag, `gaussian: true` or covariance only, and checks `build_tables` (8 subTests).
  - Parent record r1 (`$HUB/.hepstats/tmp/FIX-HEPDATA-EXPORT-O3O4/parent-record-r1.txt`; full checkout of
    e7fcb957a in node-local TMPDIR, removed): all 12 subTests fail by assertion (10 `(0, 'written') != (1,
    'failed')`, 2 on the reason `KeyError: '+'`). At HEAD: test_hepdata_export 10 OK, 2 skipped.
  - Ledger note updated to the 12 subTests; VALIDATION section HEPSTATS-FIX-HEPDATA-EXPORT-O3O4-R1 appended.
- Full checks (step 7/10 campaigns, frozen after review r1; see Batch runs). Reader list
  (`$HUB/.hepstats/FIX-HEPDATA-EXPORT-O3O4/step10/`):
  - Rule: the unmodified common `modlist2.py` (byte-identical copy of FIX-GEANT4-ASYM's) over
    `git diff --name-only 36878f9cf 0c8b4f3a4` (hepdata_export.py, test_hepdata_export.py, sci-fixes.json,
    SFA-2026-081.json, CHANGELOG.md, VALIDATION.md, this record). Earlier list (`old.list`, 740): the sibling's
    step-10 `readers.mods` and review r1's `unmod.mods`. Fixed list (`fixed.list`, 107): FIX-GEANT4-ASYM's
    `fixed.list` and the sibling's `fixed.txt`.
  - Result: 744 modules (`modlist2.tsv`), including test_simreco, test_analysis_to_paper, test_python_api and
    hep_measurement.test_coupled_backgrounds_m4 (review r1 item 6). Left out: tests.adapters.test_batch_privacy (own
    single-chunk campaigns) and the 5 `profiles.experiments.eic.tests.*` modules (registered profile, covered by
    the static campaigns' profile-tests checks, ruling 2026-12-07). `profiles.theory.cr-positron-phenomenology`
    is not registered and stays (dotted name). 738 modules in `units.mods`.
  - Excluded by modlist2 (`modlist2.excluded.tsv`, 184): 118 "no edge" and 66 registered-profile modules. Glob and
    tree-walk check: the 118 were grepped for `rglob(`, `.glob(`, `glob.glob(`, `os.walk(` and `iterdir(`. Two
    hits, neither a reader: test_recasting_templates iterates `adapters/recasting/assets`, test_calo_zdcsim_root
    a temporary folder.
  - Timing (`tmax.units.json`): FIX-GEANT4-ASYM's `tmax_build.py` (per-module MAX over the 79 `tmax*.json`
    under `.hepstats/tmp` and the `.summ` files outside it, 866 modules, the three killed:600 placeholders
    dropped); 16 modules fall back to `tools/module_timings.json`, none to a default. `order_max.py`: 33 chunks of
    23 (last 2), at most one module over 300 s per chunk, largest 1424 s (c0000, the pilot), 45,870 s per side.

## Independent review

## Step 0 default tools

Not applicable.

## Test timings and optional modules

No new test module. Two methods added to `tests.adapters.test_hepdata_export` (whole module about 0.2 s). Nothing
needs pyhf or ROOT.

## Deferred metamorphic tests

None.

## Batch runs

Frozen 2026-12-14 after review r1; all collected and compared (step 10). Each plain block-5 request (-1, -3, -5, -7, -9, -11) is
superseded by the `add_exclude_wn11.sh` re-freeze (exclude wn06-09, wn23, wn24, wn10, wn11). static-fork is run
because the earlier FORK static (gate-3 g2 c0004) ran at e7fcb957a, not at this FORK.

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FIX-HEPDATA-EXPORT-O3O4-static-head-2 | full, check | 0c8b4f3a4 | `--layout static --shards 1 --jobs 2`, 8 CPU, 16 GB, 2 h (config 31c115dee062, bundle 15c40bc01dbc) | s001 | 8376077 | COMPLETED (hpa-wn19, 04:02:31-04:10:15Z) | 1.03 | n/a | 30 pass, 2 skip, 0 fail; all 32 statuses equal to static-fork-4 and to the login-node baseline |
| FIX-HEPDATA-EXPORT-O3O4-static-fork-4 | full, check | 36878f9cf | the same (a26641e4f700, fb72ef13fa0a) | s001 | 8376109 | COMPLETED (hpa-wn19, 04:16:46-04:25:14Z) | 1.13 | n/a | 30 pass, 2 skip, 0 fail |
| FIX-HEPDATA-EXPORT-O3O4-privacy-fork-6 | pilot (single chunk, own pilot) | 36878f9cf | tests.adapters.test_batch_privacy, 1 CPU, 2 GB, 1 h (14d91bf246d9, f352022de4a8) | s001 | 8376140 | COMPLETED (hpa-wn19, 04:31:44-04:35:11Z) | 0.06 | n/a | OK |
| FIX-HEPDATA-EXPORT-O3O4-privacy-head-8 | pilot (single chunk, own pilot) | 0c8b4f3a4 | the same (0310757baae6, e5ca5e1036d3) | s001 | 8376162 | COMPLETED (hpa-wn19, 04:40:57-04:44:35Z) | 0.06 | n/a | OK, same as FORK |
| FIX-HEPDATA-EXPORT-O3O4-units-fork-10 | pilot (c0000 of 33) | 36878f9cf | 738 modules, chunks of 23, 1 CPU, 2 GB, 1 h, throttle 12 (84a9e502e8fe, 60ada8d32f24) | s001 | 8376172 | COMPLETED (hpa-wn19, 04:49:58-04:55:33Z) | 0.09 | n/a | 23/23 OK |
| FIX-HEPDATA-EXPORT-O3O4-units-head-12 | pilot (c0000 of 33) | 0c8b4f3a4 | the same list and order (aa5af8c4579c, a5340aa98c27) | s001 | 8376798 | COMPLETED (hpa-wn19, 05:03:33-05:09:24Z) | 0.10 | n/a | 23/23 OK; per-module status and test count equal to FORK |
| FIX-HEPDATA-EXPORT-O3O4-units-fork-14 (-13 superseded) | full (c0001-c0032) | 36878f9cf | as the pilot (config 84a9e502e8fe, bundle 60ada8d32f24) | s002 | 8377510 | 32 COMPLETED (hpa-wn19 19, hpa-wn18 13; 06:13:14-06:28:13Z) | 2.48 | n/a | with the pilot: 737 modules OK, 1 NO TESTS RAN (event-display test_page, see Verification) |
| FIX-HEPDATA-EXPORT-O3O4-units-head-16 (-15 superseded) | full (c0001-c0032) | 0c8b4f3a4 | as the pilot (config aa5af8c4579c, bundle a5340aa98c27) | s002 | 8377568 | 32 COMPLETED (hpa-wn19 19, hpa-wn18 13; 06:34:00-06:48:48Z) | 2.42 | n/a | the same as FORK; only test_hepdata_export differs (8 -> 10 tests, both OK) |

Upper bounds (max_core_hours): 48 per static, 3 per privacy, 67 per units campaign. Expected: about 1 core-hour per
static run, 0.06 per privacy run, about 12.7 per units side (45,870 s estimated). After the pilots: full requests for
units c0001-c0032 (same resources). Resume file: `$HUB/.hepstats/jobs/FIX-HEPDATA-EXPORT-O3O4/resume.json`.

Pilots and checks collected by the orchestrator (block 7) on 2026-12-14. Content scan (`step10/scan-pilots.txt`,
`scan-pilots.json`): no NUL bytes, no bad or empty JSON, no font errors, no timeouts; every module log has a
unittest status line; every attempt exited 0 with no runner error or signal. The only empty files are the Slurm
stdout logs. Comparison (`step10/compare-pilots.txt`): static 32 statuses identical at FORK and HEAD (30 pass,
2 skip), the same as the login-node baseline; batch privacy OK on both; units c0000 23/23 OK on both, with equal
status lines and test counts. Pilot sizing: c0000 (the largest chunk, 1,424 s predicted) took 5.7 min (FORK) and
5.9 min (HEAD), MaxRSS about 155 MB; the fulls keep 1 CPU, 2 GB, 1 h and throttle 12. Drains: all six ran on
hpa-wn19; at 05:54Z `sinfo -R` lists no drained node and `sacctmgr show event` lists no hpa-wn19 event since 03:00Z.
The 2-h window of the last chunk ends at 07:09:24Z. static-fork-4 is also the FORK static side of
FIX-SHAPE-FACTOR-OVERFLOW and FIX-TAIL-ENVELOPE-FAILED (orchestrator).

Step 10 (fulls collected by the orchestrator, block 7; `step10/scan-full.txt`, `scan-ALL.json`,
`compare-full.txt`). Total 7.4 core-hours (static 2.16, privacy 0.12, units pilots 0.19, units fulls 4.90).
- Content scan of all 33 chunks per side (pilot plus full): no NUL bytes, no bad or empty JSON, no font errors, no
  timeouts; every attempt exited 0 with no runner error or signal; every unittest module log has a status line.
  The only empty files are the Slurm stdout logs. No chunk ran on hpa-wn21 or hpa-wn22.
- Units, FORK against HEAD over all 738 modules: status lines and test counts identical except
  `tests.adapters.test_hepdata_export` (8 tests at FORK, 10 at HEAD, the two new ones; OK, 2 skipped, on both). No
  module fails or times out on either side; no HEAD-only failure. The known test_t04 and test_check_layering
  failures did not appear.
- One module per side counts as failed in the chunk result: `skills.hep-computing.assets.event-display.test_page`
  prints "NO TESTS RAN" (byte-identical log at FORK and HEAD, chunk c0003). It is a Playwright browser script
  (`test_page.py BUNDLE_DIR`), not a unittest module; modlist2 lists it by name. A login-node run at HEAD gives the
  same "NO TESTS RAN" (`step10/test_page-login-head.txt`). This package does not touch it.
- Static and batch privacy: see the pilot paragraph above (identical at FORK and HEAD).
- Drains (rule (a), 2 h after each chunk end). Nodes used: hpa-wn19 (all checks, pilots and 19+19 full chunks) and
  hpa-wn18 (13+13 full chunks). At 07:14:12Z `sinfo -R` lists no drained node and `sacctmgr show event` lists no
  hpa-wn18 or hpa-wn19 event since 04:00Z. Window ends:
  - the six check and pilot jobs (hpa-wn19): 06:10:15Z to 07:09:24Z, closed clean at 07:14:12Z;
  - units-fork-14: hpa-wn19 08:27:23Z, hpa-wn18 08:28:13Z;
  - units-head-16: hpa-wn19 08:48:17Z, hpa-wn18 08:48:48Z (the last).
  The evidence holds once these windows close without a drain on hpa-wn18 or hpa-wn19.

## Open issues

- O5 (**done 2026-12-26**, option (b), by sci-fix HEPDATA-EXPORT-COVARIANCES-DROPPED, which also covers a covariance beside
  per-bin values and a file shared by components; pre-existing, not caused by this package; review r1 C2; a follow-up candidate for the owner, hep-theory,
  needing a user decision, A4 #8): `_errors` keeps a single `cov` and overwrites it for every component with a
  `covariance_ref`. With two or more covariance-only components, only the last reaches `<table>-covariance.yaml`;
  the earlier ones keep only their diagonal (as a `symerror`) and their off-diagonal correlations are dropped
  without a message, at exit 0. Same at FORK and HEAD (reviewer's probe `ok-both-cov-gF`,
  `dupok-gF-cov-both-twice`; `extra-checks.txt` with two plain components). Probable framing S2: the correlations
  are understated for a reader who takes the covariance file as complete. Options: (a) refuse more than one
  covariance-only component, (b) write one covariance table per component, (c) leave. Recommendation: (b) if
  HEPData readers accept several covariance tables, else (a).
- Not covered by design: "(+)"/"(-)" sides given twice where no side of the label is
  `gaussian: false` with per-bin values (written one by one, unchanged; `formats` refuses them). A candidate for a
  later decision if consistency with `formats` is wanted (A4 #8).
