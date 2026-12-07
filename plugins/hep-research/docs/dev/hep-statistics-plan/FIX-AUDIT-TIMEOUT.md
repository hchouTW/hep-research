# FIX-AUDIT-TIMEOUT build_response.py exceeds the 60 s hang guard in test_hep_detector_audit

- Spec: orchestrator fix package (no Part B section); follows FIX-STATUSES (TIMEOUT_S = 60)
- Branch / FORK: hepstats/fix-audit-timeout / 4b061a209
- Status: in progress (user approved option 1 on 2026-12-07; batch evidence pending)

## Current state check
- Failure: `StatusLabelTests.test_f04_scripts_report_a_run_status_and_a_label`, subtest `build_response.py`,
  "did not finish within 60 s" in the T1 units-fork and units-head campaigns (and within 10 s in R1b units-head3).
- Measured on the login node, 2026-12-07, same arguments as the test (`python3 -I -B`):
  - fresh run worktree `run-T1-units-head`: 150 s wall, 5.0 s user (the process waits on I/O);
    the same command right after, warm cache: 1.7 s.
  - `FIX-AUDIT-TIMEOUT` worktree (warm): 1.0 s; the whole audit module 25 s.
- Profile (cProfile, warm): 1.95 s of 2.3 s are in `contracts.identity.plugin_release()` called from
  `build_response.envelope()` for `versions.plugin_release`. It finds `release-manifests/0.77.0.json` and runs
  `verify()`, which SHA-256 hashes every bundle file (5,756 files, 127 MB) before comparing.
- Phase timing on a cold run worktree (`run-R2-units-fork`): listing 1.5 s, lstat of all files 0.1 s, hashing 130 s,
  bytecode walk 0.04 s. Hashing a cold tree on the shared file system is the whole delay.
- The development tree can never match the recorded manifest: 0.77.0 lists 3,188 files while the tree has 5,751–5,862,
  so the result is always `{"release": "unreleased", "digest": "unknown"}`; the full hash only confirms that.

## Scope
Classification: (a) a performance defect, though not in the script itself: `core/protected/identity.py`
`_plugin_release()` hashes the whole bundle even when the file list, sizes or modes already show that the tree
differs from the manifest. build_response.py offers no option to skip the identity (no (b) route), and raising
TIMEOUT_S is excluded. The fix belongs to `core/protected/identity.py`, owned by hep-computing (core/OWNERS.json
"protected"). That file is outside the pre-approved Q2 outline (core/status.py, core/provider, core/blinding,
core/OWNERS.json, check_definitions.py), so this was A4 #2. The user approved option 1 on 2026-12-07 (see Open
issues); the change is now applied on the branch.

## Design
Patch `$HUB/.hepstats/FIX-AUDIT-TIMEOUT/identity-precheck.patch` (21 added lines), applied after the approval.
`_plugin_release()` first calls a new `_cheaply_different(root, recorded)`: list the bundle, compare the path set,
each file's size and mode (and regular-file type) with the recorded manifest; on any mismatch, or an
OSError/KeyError/TypeError, return UNKNOWN without hashing. Otherwise the existing `verify()` runs unchanged.
Whenever the pre-check says "different", `verify()` would have reported "different" or raised (both give UNKNOWN), so
the result of plugin_release() is unchanged; a matching installed release still gets the full hash. `verify()`,
`generate()` and the guard's use of them are untouched.

## Verification
- Output unchanged: build_response.py on the audit example, before vs after the patch, same `--out`: the artifact
  JSON is byte-identical; stdout differs only in the `--out` path.
- Equivalence of old (verify-based) and patched plugin_release() on synthetic plugin trees
  (`$HUB/.hepstats/FIX-AUDIT-TIMEOUT/identity-precheck-equiv.py`): identical, same-size content change, size change,
  mode change, added file, removed file, symlink, bad manifest digest, manifest `files` not a list, no manifest,
  `.pyc` present, and the real worktree: 12/12 equal (a matching tree keeps its release and digest).
- Cold-tree cost of the pre-check: 0.96 s (run-INF-2-units-head), 1.47 s (run-UNC-1-units-head), both "different"
  (vs about 130 s hashing).
- Tests with the patch applied (login node, warm): test_hep_detector_audit 51 OK (25 s); test_build_response 10 OK
  (8 s); tests.contracts.test_identity_and_versions 18 OK (0.2 s); test_mix_period_responses 4 OK (4 s).
- After the approval (2026-12-07, login node, warm): new class `ReleaseIdentityPrecheck` in
  `tests/contracts/test_identity_and_versions.py` (4 tests): a mismatching tree (size, mode, added, removed) returns
  unreleased/unknown with 0 calls of `entry()` (the per-file hash); a matching tree calls `entry()` once per file and
  keeps release and digest; a same-size content change is caught by the full hash; the 12 equivalence cases of the
  script above give the same result as `verify()` alone. Without the identity.py change the no-hash test fails
  (4 subtests), the others pass. Modules: test_identity_and_versions 22 OK (0.4 s), test_hep_detector_audit 51 OK
  (35 s), test_build_response 10 OK (8 s), test_mix_period_responses 4 OK (4 s).
- Static tools: `reference_inventory.py --check` pass (warnings only, pre-existing sizes); `check_wiring.py --since
  4b061a209` no new gaps; `check_layering.py` ok; `check_ownership.py` pass; `check_naming.py --base 4b061a209`
  pass (a first run flagged the local name `tmp` in the new test, renamed `tree_dir`).
- Registries: core/protected has no protected-file digest list. `release-manifests/*.json` record released trees
  only (regenerated at release, not in development); committed example outputs list `core/protected/identity.py`
  among loaded code paths without hashes; OWNERS.json needs no change (no new file). Nothing to update.

## Batch runs
Prepared 2026-12-07 with block 5 (not submitted); FORK 4b061a209, HEAD d8c70a620. Module list
`$HUB/.hepstats/FIX-AUDIT-TIMEOUT/units.list`: 23 modules (identity tests, the audit, build_response,
mix_period_responses and tests of other plugin_release() callers), chunks of 3; chunk c0000 holds
test_identity_and_versions, test_hep_detector_audit and test_build_response, so the pilots are the key evidence.

| request | kind | commit | campaign | resources | max core-hours |
|---|---|---|---|---|---|
| FIX-AUDIT-TIMEOUT-static-fork-1 | full (check) | 4b061a209 | static-fork | 8 CPU, 16 GB, 2 h | 48 |
| FIX-AUDIT-TIMEOUT-static-head-2 | full (check) | d8c70a620 | static-head | 8 CPU, 16 GB, 2 h | 48 |
| FIX-AUDIT-TIMEOUT-units-fork-3 | pilot | 4b061a209 | units-fork | 1 CPU, 2 GB, 1 h | 17 |
| FIX-AUDIT-TIMEOUT-units-head-4 | pilot | d8c70a620 | units-head | 1 CPU, 2 GB, 1 h | 17 |
| FIX-AUDIT-TIMEOUT-units-fork-5 | full c0001-c0007 | 4b061a209 | units-fork | 1 CPU, 1 GB, 45 min | 13 |
| FIX-AUDIT-TIMEOUT-units-head-6 | full c0001-c0007 | d8c70a620 | units-head | 1 CPU, 1 GB, 45 min | 13 |

Results (collected by the orchestrator, 2026-12-07):
- static-fork-1 (job 8224749, 7:23) vs static-head-2 (job 8224780, 7:39): identical, 29 pass / 1 fail / 2 skip,
  check by check the same status. The one failure is `packaging_scan` at both, with the same finding (VALIDATION.md
  large-file, 2,103,593 bytes); files scanned 5,870 vs 5,871 (the record added on the branch).
  `profile-tests:theory:qed-benchmark` took 28.9 s at FORK and 1.6 s at HEAD.
- units pilots, chunk c0000 (one cold run worktree each):

| module | FORK job 8225007 (host wn06) | HEAD job 8225013 (host wn23) |
|---|---|---|
| test_identity_and_versions | 18 OK, 0.26 s | 22 OK, 0.79 s |
| test_hep_detector_audit | FAILED 1/51 (build_response.py subtest did not finish within 60 s), 80.4 s | 51 OK, 24.5 s |
| test_build_response | 10 OK, 119.0 s | 10 OK, 5.0 s |
| chunk | 217 s elapsed, 20.4 s CPU, max RSS 259 MB | 35 s elapsed, 15.2 s CPU, max RSS 106 MB |

  unittest prints no per-subtest times; at FORK the build_response.py subtest used the full 60 s guard (module
  80 s, the other 50 tests about 20 s as at HEAD); at HEAD the whole module took 24.5 s.
- Sizing of the full requests: memory from the FORK pilot (217 s, well above the 15 s MaxRSS sampling interval; the
  35 s HEAD pilot is too short to rely on): 259 MB peak, 1000 MB requested (about 3.9x). Time: the FORK pilot was
  about 9x its recorded CI module times (24 s) from cold-cache hashing; the largest remaining chunk (c0005,
  test_evaluate_design, test_species_response, test_workflow_b1) has 81.5 s recorded, so about 12 min at FORK;
  45 min gives about 3.7x headroom. The same resources at FORK and HEAD.

## Independent review

## Open issues
- 2026-12-07 A4 #2 (cross-owner change). Options:
  1. Approve the patch above in hep-computing's `core/protected/identity.py` (plus a CHANGELOG Unreleased entry and a
     regression test that a mismatching tree returns UNKNOWN without calling `entry()`). Recommended: it removes
     the cold-cache cost for every `plugin_release()` caller (16 producers, e.g. result_artifact.py,
     mix_period_responses.py, write_ml_artifact.py) with unchanged results.
  2. Leave identity.py alone; have the test set up a warm cache or call build_response in-process with
     plugin_release patched. Hides the cost from the test only; batch users keep paying it.
  3. Accept the failure as a known site effect (fails identically at FORK and HEAD) and exclude this subtest from the
     batch comparisons.
- 2026-12-07 user answer (relayed by the orchestrator): option 1 approved; apply the patch with a regression test,
  the equivalence cases as tests, a CHANGELOG entry, then batch evidence (static-head, units at FORK and HEAD).
