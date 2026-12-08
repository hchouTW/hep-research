# FIX-G4-DIGESTS geant4-thin-silicon replay fails on stale tool digests after FIX-STATUSES

- Spec: orchestrator fix package (no Part B section); follows FIX-STATUSES (c10f5c45d, a99687b6a)
- Branch / FORK: hepstats/fix-g4-digests / fa7345440
- Status: in progress (waiting for jobs: FIX-G4-DIGESTS-static-fork-1, -static-head-2, -units-fork-3, -units-head-4)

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
- The code_paths difference: `provenance.code_paths` (core/trace.py: the plugin .py files loaded when the envelope
  is written) now includes `core/stats/applicability.py` (added by R6b, 3819630f9), which the replay loads. It is
  provenance metadata, not a result.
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
- VALIDATION.md evidence section: to be appended after the campaigns have merged (as FIX-AUDIT-TIMEOUT did).

## Independent review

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
- Order and chunks: modules ordered by a capacity-limited greedy balance of `tools/module_timings.json` seconds
  (unknown modules counted 15 s) into 12 chunks of 66 (last 65): about 921 recorded seconds per chunk. R7b units-fork4
  ran at 0.5–3.0× recorded times, so up to about 46 min per chunk worst case, under the 1 h limit. Throttle 12
  (= chunk count). Chunk c0000 starts with tests.examples.test_geant4_thin_silicon, so the pilots carry the key
  evidence.

| request | kind | commit | campaign | resources | throttle | max core-hours |
|---|---|---|---|---|---|---|
| FIX-G4-DIGESTS-static-fork-1 | full (check) | fa7345440 | static-fork | 8 CPU, 16000 MB, 2 h; static, 1 shard, jobs 2 | 1 | 48 |
| FIX-G4-DIGESTS-static-head-2 | full (check) | 4e1d0afa6 | static-head | same | 1 | 48 |
| FIX-G4-DIGESTS-units-fork-3 | pilot (c0000) | fa7345440 | units-fork | 1 CPU, 2000 MB, 1 h | 12 | 25 |
| FIX-G4-DIGESTS-units-head-4 | pilot (c0000) | 4e1d0afa6 | units-head | same | 12 | 25 |

Config / bundle: static-fork 1ce67ed61cea / ad0c4f601010; static-head e59964e1bb46 / 22162932ef40; units-fork
9131537f5e26 / 23dd6a3e9da5; units-head b0fffc3659bb / a745affcca7c. Full requests for c0001–c0011 follow the
pilots (RES from the pilots' elapsed_s and max_rss_mb).

## Open issues
- Not in scope, for the orchestrator: `tests.adapters.test_batch_privacy` failed at FORK in R7b units-fork4 c0000;
  the 9 design-minimal-spectrometer study records still carry the pre-FIX-STATUSES digests (their test does not
  compare them).
