# FIX-AUDIT-TIMEOUT build_response.py exceeds the 60 s hang guard in test_hep_detector_audit

- Spec: orchestrator fix package (no Part B section); follows FIX-STATUSES (TIMEOUT_S = 60)
- Branch / FORK: hepstats/fix-audit-timeout / 4b061a209
- Status: waiting for user (A4 #2)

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
core/OWNERS.json, check_definitions.py), so this is A4 #2: not committed.

## Design
Drafted patch (not applied on the branch): `$HUB/.hepstats/FIX-AUDIT-TIMEOUT/identity-precheck.patch`, 21 added lines.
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
- Not run: static checks, reference_inventory/check_wiring (nothing committed besides this record).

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
