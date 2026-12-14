# FIX-TAIL-ENVELOPE-FAILED tail_extrapolation.py: no envelope numbers on a failed run (T2-F5 review r1 C2, N2)

- Spec: follow-up of T2-F5 (its record and step-8 review r1, section 2, finding C2 and note N2). User 2026-12-14
  "do Follow-ups". A3 eleven steps; brief-common.
- Branch / FORK: hepstats/fix-tail-envelope-failed / 36878f9cf (36878f9cf9b45e87862fb41683f045e1a9652bcc, the
  integration head, T2-F5 merged)
- Status: done-ready-for-review (step 10 complete; review r2 ACCEPT; all campaigns closed)

## Current state check

- Search commands: `grep -n 'usable\|failed\|env\[' skills/hep-statistics/scripts/tail_extrapolation.py`,
  `grep -rlE 'tail_extrapolation' --include=*.py .`, `grep -n tail_extrapolation docs/capability-matrix.md`,
  `git log --follow -- skills/hep-statistics/scripts/tail_extrapolation.py`.
- Confirmed at FORK: `analyse()` builds `env` (low, high, interval, models, gaussian_sigma) over `usable`, the models
  that converged and passed validation (l.294-311), and decides `failed` only afterwards (l.313), from the nominal
  model alone. A failed run whose other models pass therefore prints an envelope over those models. `handover` is
  already null on a failed run, and the ledger fails `nominal-validated`.
- The defect has been in the code since the file was added by a73d421e8 (S8). The first tag containing it is
  hep-research--v0.14.0.
- Review figures (T2-F5 review r1 section 2): in exp_envelope, 127 failed runs. 46 had no interval and 81 printed one,
  covering 11/81 = 0.136 at cl 0.6827 and 19/81 = 0.235 at 0.95 (covered_any_status minus covered, from the merged
  chunk counts).
- Consumers of `envelope` on failed runs: no shipped code reads it (api.py only names the entry point). The tests
  that read `envelope` use ok runs, except `Oracles.test_envelope_covers_at_least_the_declared_rate`. That test
  counts every run's interval over all toys, and a failed run now counts as not covering (it still passes, see
  Verification). The T2-F5 study script `tail_coverage.py` counts `covered` only for exit 0.
- Contract `contracts/tool_contracts/tail_extrapolation.json`: output `envelope` (kind estimate), failure state exit 1
  "the nominal model's fit failed or it failed its validation". The contract names no envelope fields, so it is
  unchanged and stays consistent. The Capabilities row said "a failed run may still print an `envelope.interval`
  ..." (T2-F5 C2 clause).

## Scope

As instructed, the safe, simple option: on a failed run, set `envelope.low`, `high`, `interval` and
`gaussian_sigma` to null and replace `note` with a sentence saying why.
- Why null rather than a diagnostic key: the null form already exists (the "no model passed" envelope), so no new key
  or schema is needed and every reader already handles it. A moved copy under a diagnostic key would still be a
  number a careless reader could quote. The per-model predictions stay available under `models` as diagnostics.
- low, high and gaussian_sigma are nulled with interval because they are the same kind of number (the central range
  and its prescription width over the same models).
- The one-model zero-width warning ("low = high[, gaussian_sigma = 0]") is not given on a failed run, because it
  would contradict the null fields (review r1 C1, follow-up 2eee0a483).
- Unchanged: `envelope.models` (the names of the passing models), `envelope.cl`, the per-model fits, the other
  warnings, the ledger (model-uncertainty-assessed still records the passing count), `handover` (already null), exit
  code and status. Ok and rejected runs are unchanged byte for byte.
- Output-format change for failed inputs only (A4 #8), authorised by the user's "do Follow-ups" (2026-12-14).

## Design

- `skills/hep-statistics/scripts/tail_extrapolation.py` `analyse()`: after `failed` is decided,
  `env.update(low=None, high=None, interval=None, gaussian_sigma=None)` and a note: "the nominal model '<nominal>'
  failed its fit or its validation: no envelope is given (low, high, interval and gaussian_sigma are null), because a
  range over the other models that passed is not a background estimate; the per-model fits under models are
  diagnostics only". The key order is unchanged. Since 2eee0a483, `failed` is decided before the envelope block and
  the zero-width warning is added only when the run did not fail. The module docstring's failed-run sentence says
  the same.
- No new script, flag, contract, vocabulary, dependency or applicability condition.
- Test: `tests/skills/hep_statistics/test_tail_extrapolation.py` `Basics.test_failed_run_prints_no_envelope_over_the_other_models`.
  A power-law tail (seed 5) with an exponential nominal that fails while the power law passes, run without a
  prescription and with half-range. It checks exit 1, status failed, the four fields null, `models == ["power-law"]`,
  the note, no zero-width warning (since 2eee0a483), handover null, and the power law's own signal-region interval
  kept. Negative control: the same counts
  with the power law as nominal are ok with an envelope interval.
- Capabilities row (`docs/capability-matrix.md`, tail_extrapolation row): the C2 clause now says a failed run gives no
  envelope numbers since this package, and keeps the old 81-run figures as history.
- Sci-fix registration: new entry TAIL-EXTRAPOLATION-FAILED-RUN-ENVELOPE (S2, C1, D2) in
  `docs/evidence/sci-fixes.json`. Advisory `docs/evidence/advisories/SFA-2026-083.json` (id from main 2026-12-14;
  outputs only, no artifact type; affected from 0.14.0, a73d421e8). It is registered in
  `tests/tools/test_scifix_advisories.py` (both sets) and `tests/tools/fixtures/advisory_matrix.json`
  (`outputs_only`), as SFA-2026-081 is.
  - Severity S2: the output of a failed run carried a number in an estimate-kind field. It is not S1, because the run
    was marked failed (exit 1, ledger fail).
- CHANGELOG: new Unreleased bullet at the top. VALIDATION: new section HEPSTATS-FIX-TAIL-ENVELOPE-FAILED at the end.

## Verification

- Baseline (FORK 36878f9cf, worktree unmodified, login node, lrun):
  - static: reused FIX-HEPDATA-EXPORT-O3O4-static-fork-4 (36878f9cf, same config), as instructed; no new freeze.
  - units (`$HUB/.hepstats/FIX-TAIL-ENVELOPE-FAILED/baseline/units.txt`; list in `units.mods`): test_tail_extrapolation,
    test_properties_step0, test_fault_injection_step0, test_applicability_step0, test_step0_robust, test_metamorphic,
    test_scifix_ledger, test_scifix_advisories, test_scifix_schemas and test_run_required_backends. 191 tests OK, 164 s.
- Parent record (`$HUB/.hepstats/tmp/FIX-TAIL-ENVELOPE-FAILED/fork-file-tests.txt`): the test file at 24ab85478 was
  copied into a full checkout of 36878f9cf (temporary index and checkout-index, under `.hepstats/tmp`). The new test
  fails by assertion in both subTests, `[25718.42..., 25718.42..., [..], None] != [None, None, None, None]` (and
  `..., 0.0]` with half-range). It passes at 24ab85478.
- At 24ab85478 (`after/units-fix.txt`): the same 10 modules give 192 tests OK (the baseline plus the new test).
  test_envelope_covers_at_least_the_declared_rate still passes.
- Review r1 round (2eee0a483):
  - test_tail_extrapolation gives 10 OK (`after/tail-r2.txt`); the 10 targeted modules give 192 OK (`after/units-r2.txt`);
    the registration readers give 141 OK (`after/units-reg-r2.txt`); the step-7 checks and naming pass (`after/step7-r2.txt`).
  - Parent record r2 (`$HUB/.hepstats/tmp/FIX-TAIL-ENVELOPE-FAILED/parent-record-r2.txt`): the test file at 2eee0a483
    on the FORK checkout fails by assertion in both subTests, as before.
  - HEAD byte comparison rerun (`out-head-r2/`, `compare-r2.txt`, `fielddiff-r2.txt` with `warnings` allowed,
    `warnings-r2.txt`): 580 ok and 7 rejected identical. The 96 failed outputs changed only in the envelope fields and
    note, plus, in 2 (exp_envelope toy 72 at both cl), the zero-width warning removed. The ledger is identical.
- Byte comparison. Scripts and outputs are in `$HUB/.hepstats/tmp/FIX-TAIL-ENVELOPE-FAILED/`: `scripts/prep.py`,
  `bytes.py`, `compare.py`, `fielddiff.py`; `out-fork/`, `out-head/`, `compare.txt`, `fielddiff.txt`. main() of each
  tree was run on 683 inputs, comparing exit code and stdout.
  - 203 inputs were captured at FORK. A copy of the FORK checkout (`capture-tree`) had analyse() instrumented to dump
    its input, and its tail tests ran there (`unittest -k tail -k Tail -k extrapolat` over the 11 tail test modules:
    18 tests OK, `capture-run.txt`). This includes the CLI subprocess runs, the in-process analyse() calls and one
    --allow-plugin input.
  - 480 T2-F5 tail_coverage2 study runs: toys 0-79 of each configuration (exp_envelope, pow_pow, exp_exp) at cl 0.6827
    and 0.95, generated with the study's own `tool_input`/`expectations` from its preregistered seed stream
    (seed 202661301 + k, toy_seed). Disclosure: the study is concluded (verdict PASS, HEPSTATS-T2-F5), and its seeds
    were reused only for this comparison.
  - Result: all 580 ok and 7 rejected outputs are identical. All 96 failed outputs changed, and `fielddiff.py` shows
    the only differences are envelope low, high, interval, gaussian_sigma (now null) and note, with the same key order.
    4 of the 96 had an interval at FORK: exp_envelope toys 43 and 72 at both cl. No captured FORK test input had a
    failed run with another passing model; the new test adds that case. In the other 92, no model passed and only
    the note changed.
- T2-F5 evidence unaffected: its verdict counts covered runs with exit 0 only (ok outputs byte-identical), and its
  collected chunk outputs are fixed. Rerunning the study at HEAD would move the failed runs' intervals to
  `interval_missing`, so `coverage_any_status` would equal the ok-run coverage. The figures recorded in T2-F5 and
  VALIDATION stay valid as history.
- `check_naming.py --base "$(cat $HUB/BASE_COMMIT)"` (`after/naming.txt`): status pass, new_findings [].
- Full checks (step 7/10), frozen after review r2; see Batch runs. Reader list
  (`$HUB/.hepstats/FIX-TAIL-ENVELOPE-FAILED/step10/`):
  - Rule: the unmodified common `modlist2.py` (byte-identical to T2-F5's and to the copy review r1 used), run over
    `git diff --name-only 36878f9cf 791a6b57c`. That diff holds the 10 files of the package: the tool, its test, CHANGELOG,
    VALIDATION, capability-matrix, this record, sci-fixes.json, SFA-2026-083.json, advisory_matrix.json and
    test_scifix_advisories.py. The fixed list is T2-F5's; the earlier list and the extra list are empty.
  - Result: 744 modules (`modlist2.tsv`), the same set as review r1 section 6. Its classes and confirmed readers
    (tail-tool readers, capability-matrix, sci-fix and VALIDATION path readers, glob and tree-walk readers,
    test_intervals_studies) are listed there.
  - Left out: tests.adapters.test_batch_privacy (own single-chunk campaigns at FORK and HEAD), and the 5
    `profiles.experiments.eic.tests.*` modules (a registered profile, covered by the static campaigns'
    profile-tests checks; ruling 2026-12-07). `profiles.theory.cr-positron-phenomenology` is not registered, so it
    stays in by dotted name. That leaves 738 modules in `units.mods`. Exclusions by modlist2 are in
    `modlist2.excluded.tsv`. The record and the new advisory have no name readers; the hep-statistics-plan and
    advisories globs reach them (review r1 section 6).
  - Timing (`tmax.units.json`): FIX-HEPDATA-EXPORT-O3O4's `tmax_build.py` takes the per-module MAX over 79 files
    covering 866 modules, with the 12 killed:600 placeholders dropped. 16 modules fall back to
    `tools/module_timings.json`, and none to a default. `order_max.py` gives 33 chunks of 23 (the last of 2), at most
    one module over 300 s per chunk. The largest chunk is c0000 (1,424 s), which is the pilot. The estimate is
    45,870 s per side.

## Independent review

- r1 (`$HUB/.hepstats/tmp/review-FIX-TAIL-ENVELOPE-FAILED-r1/review-r1.md`): ACCEPT-CONDITIONAL.
  - C1, the zero-width warning contradicts the null fields on a failed run: fixed in 2eee0a483 (above). The
    CHANGELOG, VALIDATION, sci-fix entry (follow_up, note, title), advisory (fixed_basis, reference) and this record
    are updated; CHANGELOG and VALIDATION are still additions only against FORK.
  - N4: the CHANGELOG now says "Ok and rejected outputs unchanged".
  - N1-N3, N5: no change needed.
  - N6: the step-7/10 campaigns run after r2, with the reviewer's section 6 reader list (744 modules, unmodified
    modlist2 rule). The FORK static side reuses FIX-HEPDATA-EXPORT-O3O4-static-fork-4.

## Test timings and optional modules

No new test module. The new test adds about 13 s to test_tail_extrapolation. No pyhf or ROOT module.

## Deferred metamorphic tests

None.

## Batch runs

Frozen 2026-12-14 after review r2; waiting for approval. Each plain block-5 request (-1, -3, -5, -7, -9) is
superseded by the `add_exclude_wn11.sh` re-freeze (exclude wn06-09, wn23, wn24, wn10, wn11). The FORK static side
reuses FIX-HEPDATA-EXPORT-O3O4-static-fork-4 (36878f9cf, the same config 31c115dee062,
`$HUB/.hepstats/jobs/FIX-HEPDATA-EXPORT-O3O4/static-fork/outputs/c0000`: 30 pass, 2 skip, 0 fail). Freezing has
already given the units configs the same hashes as the sibling's (84a9e502e8fe, aa5af8c4579c): the same list,
order and resources.

The first units freeze failed with bundle.path_outside because it named the list file instead of its contents.
Nothing was requested. Its plan folders, which had no submissions, are kept in
`$HUB/.hepstats/tmp/FIX-TAIL-ENVELOPE-FAILED/stale-plan-units-*`.

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FIX-TAIL-ENVELOPE-FAILED-static-head-2 | full, check | 791a6b57c | `--layout static --shards 1 --jobs 2`, 8 CPU, 16 GB, 2 h (config 31c115dee062, bundle b7f1c5415c36) | s001 | 8377667 | COMPLETED (hpa-wn19, 07:00:11-07:07:59Z) | 1.04 | n/a | 30 pass, 2 skip, 0 fail; all 32 statuses equal to FIX-HEPDATA-EXPORT-O3O4-static-fork-4 |
| FIX-TAIL-ENVELOPE-FAILED-privacy-fork-4 | pilot (single chunk, own pilot) | 36878f9cf | tests.adapters.test_batch_privacy, 1 CPU, 2 GB, 1 h (14d91bf246d9, b783ab8e7dba) | s001 | 8377748 | COMPLETED (hpa-wn19, 07:12:22-07:16:06Z) | 0.06 | n/a | OK |
| FIX-TAIL-ENVELOPE-FAILED-privacy-head-6 | pilot (single chunk, own pilot) | 791a6b57c | the same (0310757baae6, 2ce6ac8dd6c3) | s001 | 8377763 | COMPLETED (hpa-wn19, 07:20:09-07:24:01Z) | 0.06 | n/a | OK, same as FORK |
| FIX-TAIL-ENVELOPE-FAILED-units-fork-8 | pilot (c0000 of 33) | 36878f9cf | 738 modules, chunks of 23, 1 CPU, 2 GB, 1 h, throttle 12 (84a9e502e8fe, 3732805ab484) | s001 | 8377770 | COMPLETED (hpa-wn19, 07:28:02-07:33:51Z) | 0.10 | n/a | 23/23 OK |
| FIX-TAIL-ENVELOPE-FAILED-units-head-10 | pilot (c0000 of 33) | 791a6b57c | the same list and order (aa5af8c4579c, 80fca04d11b7) | s001 | 8377810 | COMPLETED (hpa-wn19, 07:38:08-07:43:47Z) | 0.09 | n/a | 23/23 OK; per-module status and test count equal to FORK |
| FIX-TAIL-ENVELOPE-FAILED-units-fork-12 (-11 superseded) | full (c0001-c0032) | 36878f9cf | as the pilot (config 84a9e502e8fe, bundle 3732805ab484) | s002 | 8378338 | 32/32 COMPLETED (hpa-wn15 15, wn17 11, wn12 6; 08:55:51-09:08:03Z) | 2.06 | n/a | 738 modules with the pilot: 737 OK, 1 failed (c0003, test_page, NO TESTS RAN) |
| FIX-TAIL-ENVELOPE-FAILED-units-head-14 (-13 superseded) | full (c0001-c0032) | 791a6b57c | as the pilot (config aa5af8c4579c, bundle 80fca04d11b7) | s002 | 8378400 | 32/32 COMPLETED (hpa-wn12 23, wn15 9; 09:12:43-09:25:02Z) | 1.95 | n/a | 738 modules with the pilot: 737 OK, 1 failed (the same test_page); per module equal to FORK except the new test |

Upper bounds (max_core_hours): 48 for static, 3 per privacy, 67 per units campaign. Expected: about 1 core-hour for
static, 0.06 per privacy run, about 12.7 per units side. After the pilots: full requests for units c0001-c0032 with
the same resources. Resume file: `$HUB/.hepstats/jobs/FIX-TAIL-ENVELOPE-FAILED/resume.json`.

Pilots and checks were collected by the orchestrator (block 7) on 2026-12-14.
- Content scan (`step10/scan-pilots.txt`, `scan-pilots.json`): no NUL bytes, no bad or empty JSON, no font errors,
  no timeouts. Every module log has a unittest status line, and every attempt exited 0 with no runner error or
  signal. The only empty files are the Slurm stdout logs.
- Comparison (`step10/compare-pilots.txt`):
  - static-head against FIX-HEPDATA-EXPORT-O3O4-static-fork-4: 32 per-check statuses identical (30 pass, 2 skip:
    claude-plugin-validate and codex-plugin-load), the same as the login-node baseline;
  - batch privacy: OK at both FORK and HEAD;
  - units c0000: 23/23 OK on both sides, with equal status lines and test counts.
  The known non-package failures (the test_t04 flake, test_check_layering beside test_g4sim_digi_packaging_scan)
  did not appear.
- Sizing: the pilot c0000 is the largest chunk (1,424 s predicted). It took 5.8 min at FORK and 5.7 min at HEAD, so
  the fulls keep 1 CPU, 2 GB, 1 h and throttle 12. Full requests units-fork-12 and units-head-14 cover c0001-c0032.
- Drains: all five campaigns ran on hpa-wn19. At 08:39:46Z `sinfo -R` lists no drained node, and `sacctmgr show
  event` lists no hpa-wn19 event since 06:00Z. The 2-h windows end at 09:07:59Z (static-head), 09:16:06Z and
  09:24:01Z (privacy), and 09:33:51Z and 09:43:47Z (units pilots); recheck them at collection.

Units fulls, collected by the orchestrator (block 7) on 2026-12-14; step 10 results:
- Content scan (`step10/scan-full.txt`, `scan-full.json`): 33 attempts per side, every exit code 0, no runner error
  or signal. No NUL bytes, bad JSON, font errors or timeouts. The only empty files are the Slurm stdout logs.
- Per-module comparison over all 738 modules, pilot included (`step10/compare-full.txt`):
  - The chunk results sum to 738 modules per side: 737 ok and 1 failed, 0 timed out.
  - The failure is the same module at FORK and HEAD: chunk c0003,
    `skills.hep-computing.assets.event-display.test_page`, "Ran 0 tests / NO TESTS RAN". The scan's log-name filter
    does not catch it. FIX-HEPDATA-EXPORT-O3O4's run shows the same, so it predates this package and is not a
    package failure.
  - The other 737 have the same status line and test count at FORK and HEAD, except the expected one:
    test_tail_extrapolation, 9 -> 10 tests (the new test), OK on both sides.
  - No HEAD-only failure. Neither the test_t04 flake nor test_check_layering appeared, so no login-node rerun was
    needed.
- Drains (`step10/drains.txt`, checked at 09:38:56Z): `sinfo -R` lists only hp-rtx6kp01 ("Kill task failed",
  09:29:10Z), which ran none of these chunks. `sacctmgr show event` lists no event since 06:00Z for hpa-wn12, wn15,
  wn17 or wn19. 2-h windows by node, from the last chunk end:
  - wn19: 09:43:47Z;
  - wn17: 11:03:37Z;
  - wn12: 11:22:49Z;
  - wn15: 11:25:02Z, the last window end.
- Full checks result: static (HEAD against static-fork-4), batch privacy and 738 targeted modules show no new
  failure at HEAD against FORK. Every campaign of the package is closed. Total about 5.4 core-hours.

## Open issues

None.
