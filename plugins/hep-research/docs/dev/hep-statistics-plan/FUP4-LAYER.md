# FUP4-LAYER Layering follow-ups of gate 4 (check_layering file-path loads, N1-N4, F5)

- Spec: Part B 3.1 (layers), 2.1 G4, Appendix A and C; A6.2 row 4 (phase-4 gate). Source of the items: gate-4
  condition 1 "MET WITH NOTES" (orchestrator evaluation `gate4-conditions-0f4aa6111.md`, section 1 and "Notes for the
  orchestrator"; development notes outside the repository). User 2026-12-19: "fix Open items recorded at gate 4".
- Branch / FORK: hepstats/fup4-layer / cb5eef14f (hepstats/integration = main 0.82.0)
- Status: ready for integration (step-8 review r2 ACCEPT at f3b7435bb; step-7/10 campaigns done: static-fork and
  static-head equal, units-fork and units-head 379/379 modules OK on both sides, no regression)

## Current state check
- Search commands (worktree, plugins/hep-research):
  - `grep -rnE 'spec_from_file_location|run_path|runpy|SourceFileLoader' --include=*.py core contracts skills adapters profiles`
    (24 files outside tests/);
  - `grep -rnE 'change_point|core\.simcal|simulator_inference|unfolding_diagnostics' --include=*.py core contracts skills adapters profiles | grep import`;
  - `grep -n 'qmc' -r core --include=*.py` (scipy.stats.qmc is already used in core/stats/fit_diagnostics.py:1222,
    1320, core/simcal/design.py:42, fit.py:535, learned.py:255, core/simulator_inference/engine.py:449);
  - a prototype of the new scan run on the whole tree (below).
- tools/check_layering.py at FORK: import scan of static, relative and constant-string `importlib.import_module` /
  `__import__` imports, text, schema and steward scans. It has no notion of layers L0-L5 and does not see loads by
  file path or calls of import helpers (`_import("core.stats.change_point")` in state_space.py:870,
  `_plugin_import(...)` in model_comparison.py, matrix_element_likelihood.py). Confirmed: exit 0 at FORK although the
  gate-4 flags exist.
- Gate-4 flags, checked at FORK:
  - N1 skills/hep-statistics/scripts/state_space.py:870 `_import("core.stats.change_point")`, weighted_fit as the
    zero-noise reference (spec DOM-3 Deliverables "reuses change_point.py"; Appendix A row L5).
  - N2 oscillation_stats.py:109 `THEORY_TOOL = Path(__file__).resolve().parents[2] / "hep-theory" / ...`, loaded at 147.
  - N3 amplitude_and_angular.py:123 `UNBINNED = ROOT / "adapters" / "unbinned-fit" / ...`, loaded at 145.
  - N4 core/stats/matrix_element.py:466 `from core.simcal import design` (integration_points, Sobol points).
  - F1 point_source.py:194-195 loads sky_anisotropy.py by `Path(__file__).with_name(...)` (declared DOM-7 dependency).
  - F5 propagation_fit.py: `PLUGIN / MODULATION_TOOL_REL` subprocess at 894, 1076, 3735 (solar_modulation_models.py)
    and `FORCE_FIELD_TOOL` at 4700 (solar_modulation_force_field.py), pre-existing.
- Found by the new scan beyond the gate-4 list (pre-existing at FORK; the gate-4 evaluation looked only at phase-4
  packages):
  - upward-layer: core/stats/nonparametric.py:297, 377 (MOD-5, 37a02d3bf) imports core.simcal.vmodel_infer (L4);
    core/stats/sample_covariance.py:83 (UNC-1, f67181ce1) imports core.simcal.likelihood (L4).
  - domain-reuse: time_structure.py:61 imports core/stats/change_point.py (both L5 in Appendix A; its own core module).
  - path-load in other owners' code (10 pairs): adapters cr-propagation (dragon2_run.py:95, usine_translate.py:809 ->
    hep-theory transport_conventions.py), detector-simulation (detsim_backend_allpix.py:65 -> geant4 adapter
    geant4_build.py; detsim_run.py:736 -> hep-computing environment_manifest.py), geomagnetic-backtracing
    (otso_cutoff.py:73 -> hep-measurement geomagnetic_cutoff.py); profile heliospheric-modulation predict.py:35 ->
    hep-measurement force field; hep-authoring spectrum_plot.py:58 -> hep-measurement spectrum_transform.py;
    hep-detector design_search_lib/geant4_values.py:30 and kit_values.py:21 -> geant4 adapter geant4_run.py;
    hep-measurement solar_modulation_models.py:100 -> hep-theory bartels_rotation.py. All are subprocess runs.
- Ownership (A2 point 3, A4 #2): core/stats and core/simcal have steward hep-statistics in core/OWNERS.json.
  tools/check_layering.py and tools/*.json are plugin infrastructure: no OWNERS.json entry and no skill's Owns line
  names them; earlier hep-statistics packages edited tools/ (DOM-1 build_applicability_table.py). No file of another
  skill is changed: the other owners' loads are only declared in tools/layering_handoffs.json, with an open owner
  review (Open issues).

## Scope
As specified, with three narrowings recorded here:
- (a) check_layering learns loads by file path and two layer rules, with a reviewed declaration file. The layer rules
  check only what the spec's layer table maps (Appendix A, Appendix C, 3.2), at the resolution needed for gate 4:
  every core/stats module is one bucket L0-L3 (Appendix A: all are L0-L3 or cross-cutting) except change_point (L5),
  unfolding_diagnostics (L4) and poisson_bootstrap (L0-L4). L1 versus L2 versus L3 inside the bucket is not checked
  (the gate-4 evaluation accepted those, e.g. eft_quadratic L1 -> toy_ensemble L3 "minor"); checking them would flag
  model modules that use the engines (syst_templates, matrix_element's own fit helpers) and needs a spec decision
  first.
- (b) N1: declared handoff (recommended), not reclassification (Design).
- (c) Pre-existing loads in other owners' code and the two pre-existing upward imports of MOD-5 and UNC-1 are
  declared, not changed (cross-owner, or outside the gate-4 items; numbers would need their own evidence).

## Design
- tools/check_layering.py (module docstring updated):
  - path_loads(): an existing plugin .py named by a path expression is a load: `Path(__file__)` / `__file__` with
    `.parent`, `.parents[n]`, `.resolve()`, `.absolute()`, `.with_name()`, `.joinpath()`, `/` joins,
    `os.path.dirname` / `os.path.join`, also through module-level names bound to a path or a string
    (`PLUGIN / MODULATION_TOOL_REL`); and a plugin-relative string passed directly or in a list to
    spec_from_file_location, run_path, SourceFileLoader or a subprocess call (run, Popen, call, check_call,
    check_output). A path in text (docstring, message) or a string that only names a file (the R9 reader registry
    entry of formats.py:86, core/simcal/migrate.py:41 TOOL in provenance records, EIC number_rules.py:53) is not a
    load: a first prototype that flagged every path constant gave these three false positives and was narrowed.
    Test code (any tests/ folder) and docs/ are not scanned for loads (tests may import anything; docs/ has no
    import rule).
  - Rules, each failing unless declared: `path-load` (target outside the components the import rules allow, function
    target_allowed: own component, core, contracts except from core, a declared profile dependency); `upward-layer`
    (the target's lowest layer is above the loader's highest layer; imports and path loads); `domain-reuse` (an L5
    file loads another L5 file; gate 4). Import helpers: a call of a function whose name ends in `_import` with a
    plugin-internal dotted constant is an import (direction rule and layer rules). import_targets() resolves
    `from pkg import mod` to the submodule file.
  - tools/layering_handoffs.json: `layers` (path or folder prefix, layer L0-L5 or a range, source citing Appendix
    A/C or 3.2; longest prefix wins; unmapped files get no layer check) and `handoffs` (loader, loaded, rule, owner,
    justification). `handoff-entry` fails on bad JSON, a missing field or blank justification, an unknown rule, a
    duplicate, a bad layer; `stale-handoff` fails on an entry that matches no found load (file gone, load gone or
    another rule). `check(root, declarations=...)` lets a test scan without the declarations.
  - Declared handoffs: 19 at r1 (N1, F1, N2, N3, F5 (2 pairs), time_structure -> change_point, MOD-5 and UNC-1
    upward imports, 10 other-owner path loads marked "Owner review open"; the r1 record said 20 in error, review
    N1), 23 after the step-9 fixes (B1: modulation_series_fit -> solar_modulation_models (path-load) and ->
    propagation_fit (domain-reuse), covariance_fit -> degeneracy (upward-layer); B2: geant4_run ->
    geant4_benchmarks (path-load, other owner, "Owner review open")).
  - Step 9 (review r1 B1, B2, N3): bare imports (a name that is neither plugin-dotted nor stdlib nor the mandatory
    environment) are resolved through the file's own folder and the folders added by sys.path.insert / append
    (resolved through the path evaluator, which now also passes through str() and os.fspath()); module-level names
    include those bound in module-level if / try blocks and path names imported from another plugin module
    (class Module, depth 3, `from g4common import PLUGIN`). Files of one adapter are one tool (Appendix A maps
    adapters/cr-propagation as one L5 item): loads inside one adapter are exempt from the layer rules unless upward;
    a skill holds many tools (DOM-1 and DOM-7 are both hep-statistics), so point_source -> sky_anisotropy stays
    declared.
  - covariance_fit -> degeneracy (B1): declared, not fixed. Appendix A maps only covariance_fit's model part to L1;
    the import serves its Fisher screen and profile scans (L3 diagnostics of the same tool, cr-propagation A3).
    A fix would move those diagnostics out of covariance_fit.py, which is not small and changes a tool's layout.
- N1 decision. Options: (i) declare state_space -> change_point as an allowed, spec-required L5 reuse; (ii)
  reclassify change_point's weighted fits (L2-like) by moving weighted_fit / piecewise_constant to an L1/L2 module
  or remapping the file. Recommendation and implementation: (i). Appendix A maps change_point.py to L5 explicitly
  next to time_structure.py, the module also holds toy-calibrated change-point tests (L3-like) and is used by
  hep-detector's stability_monitor.py, so a remap is a spec decision, and a move changes a shared module's API; the
  DOM-3 Deliverables require the reuse. (ii) stays an option for a spec revision.
- N2, N3, F1, F5: declared with the spec or record reason. N3 component direction: skills -> adapters is outside
  the import rule; the layer direction L5 -> L1 (unbinned adapter, spec 3.2 row L1) is allowed. Moving the sPlot
  helpers into core/stats would remove the load (not done: MOD-1 code, outside the gate-4 note).
- N4: core/stats/matrix_element.py gets `_sobol_unit(points, seed)` (scipy.stats.qmc, already used in core/stats),
  which reproduces `core.simcal.design.sobol_points({"u": [0.0, 1.0]}, points, seed)` exactly: same Sobol(d=1,
  scramble=True, seed=int(seed)), random_base2(m) for a power of two else random(n), and 0 + u * 1 = u exactly. The
  import of core.simcal is gone; docstrings updated. No dependency added.
- Applicability conditions, ledger items, labels: none changed (a check tool and an internal helper).

## Verification
- Baseline:
  - static: FORK campaign `static-fork` (FUP4-LAYER-static-fork-2, block 5 plus add_exclude_wn11.sh; -1
    superseded): job 8600439_0 on hpa-wn12, done in 788 s, MaxRSS 2.6 GB; merged complete, 31 pass, 0 fail,
    2 skip (claude-plugin-validate, codex-plugin-load: CLIs absent on the node, as in earlier campaigns), no NUL
    bytes. Also reused as the FORK static side by FUP4-REUSE and FUP4-DOM9.
  - units (login node, lrun): tests.tools.test_check_layering, tests.core.test_matrix_element,
    tests.skills.hep_statistics.test_matrix_element_likelihood: 57 tests OK in 140.9 s
    (`$HUB/.hepstats/FUP4-LAYER/baseline/units.txt`).
- Tests (written first; at the FORK code the new layering tests gave 17 failures and 1 error, the N4 tests 9 errors
  and 1 failure):
  - tests/tools/test_check_layering.py, class PathLoadAndLayerTests (10 tests) and ShippedHandoffs (3):
    - oracle: fixture trees with known loader, line and target for six path forms (parents join, module-level root
      name, subprocess with a joined literal, plugin-relative string to check_output, runpy.run_path, joinpath);
      upward-layer through `from pkg import mod` and through a path; domain-reuse through an `_import` helper and
      with_name; on the shipped tree the scan without declarations finds exactly the declared (loader, loaded,
      rule) set (within the patterns the scan resolves; see Limitations);
    - step 9, class SysPathAndImportedRootTests (6): a bare import through an inserted folder of another skill
      (path-load), bare sibling imports under the layer rules (upward-layer, domain-reuse), stdlib / third-party /
      unresolved bare imports clean, a path root imported from another module, a root bound in a module-level try
      block, one adapter versus two adapters; 5 of the 6 fail with the r1 code (the clean case passes there too);
      ShippedHandoffs also asserts the four B1/B2 pairs;
    - negatives: undeclared loads of another skill / adapter, core -> skills and adapter -> skills by path, L0-L3 ->
      L4 and L0-L3 -> L5, L5 -> L5; stale entries (load gone, file gone, wrong rule); malformed entries (blank
      justification, unknown rule, duplicate, missing key, bad JSON, bad layer); a helper import of another skill;
    - clean cases: own-component with_name loads, loads of core, L4 -> L0-L3 and L5 -> L4, docstrings, messages,
      registry strings, missing files, docs/ and tests/ code, tools/;
    - the gate-4 flags N1, N2, N3, F1, F5 are declared with a justification; matrix_element has no upward load.
  - tests/core/test_matrix_element.py, class SobolPointsWithoutTheEngine (3): `_sobol_unit` equals
    design.sobol_points bit for bit for 8 (points, seed) pairs including 0, 1, non-powers of two and seed 2^31 - 1;
    integration_points is the rotated construction bit for bit; the module imports neither core.simcal nor
    core.simulator_inference.
  - Label and ledger propagation: not applicable (no artifact, label or ledger changes).
  - N4 bit-identity: `$HUB/.hepstats/FUP4-LAYER/me_digest.py` (outside the repository) hashes integration_points for
    7 argument sets and the JSON outputs of matrix_element_likelihood.py fit (fast, default, with closure toys) and
    closure on the test fixtures; FORK (run twice, identical) and HEAD outputs are byte-identical (file sha256
    366124400c30... for both me_digest_fork_1.json and me_digest_head.json).
  - `python3 tools/check_layering.py`: exit 0, no violations, at HEAD.
- Full checks, Slurm (step 7/10): static-head at 57c25dd63 (FUP4-LAYER-static-head-4): 31 pass, 0 fail, 2 skip, the
  same 33 checks with the same status as static-fork (no check differs; no NUL bytes). Targeted units: pilots c0000
  equal (16 modules OK on both sides). Fulls c0001-c0023 (units-fork-9, units-head-10): both merged complete,
  24/24 chunks, 379 modules, 379 OK, 0 failed, 0 timed out, every chunk done on its first attempt. Content scan of
  all 379 logs per side: no NUL bytes, no truncated log (each has its "Ran" and OK/FAILED line), no "Failed to find
  font". Nodes: FORK hpa-wn12 16 / hpa-wn05 8 chunks, HEAD wn12 20 / wn05 4; `sinfo -R` and `sacctmgr show event`
  show no drain of wn05 or wn12 since 2026-12-19 20:00Z, so no chunk is suspect (2026-12-09 ruling). FORK vs HEAD:
  the same 379 modules with the same status; test counts differ only in the two modules this package extends,
  tests.tools.test_check_layering 28 -> 47 and tests.core.test_matrix_element 16 -> 19 (the new tests in Tests); skip
  counts equal. No module reached the 600 s module timeout (slowest test_propagation_fit_m1 472.6 s FORK, 297.0 s
  HEAD); the race trio (test_constant_literals, test_check_layering, test_g4sim_digi_packaging_scan, c0023) is OK
  on both sides, so no login-node rerun was needed. Slowest chunk 474 s (HEAD c0001), 2 % above the 465 s
  sizing estimate and far under 01:00:00.
- Full checks (login node, before review; the step-7 static and targeted-modules campaigns follow the review):
  - `tools/check_layering.py`: exit 0; `tools/check_naming.py --base "$(cat $HUB/BASE_COMMIT)"`: pass, no new
    finding (5 stale known-gap entries, all from other files, unchanged by this package); a first version of the new
    test class aliased `assertViolation` (a new N1 finding) and now defines `has_violation`;
  - `ruff check core contracts` (plus the three changed tools/tests files): clean after one fix (B007);
    `mypy` (lintenv, CI pins): no issues in 226 source files;
  - append-only (CHANGELOG, VALIDATION untouched), signed-off sci-fix entries (sci-fixes.json untouched) and the
    path-join check on the diff: pass;
  - units (lrun): tests.tools.test_check_layering, tests.core.test_matrix_element,
    tests.skills.hep_statistics.test_matrix_element_likelihood, tests.adapters.test_crdb_query (imports
    EXPERIMENT_NAMES), tests.skills.hep_statistics.test_core_stats_guide, tests.contracts.test_reconstruction_old_recipes,
    tests.skills.hep_measurement.test_coupled_backgrounds_m4 (whole-tree JSON scanner; new JSON file),
    tests.tools.test_shipped_links: 127 tests OK in 102.9 s; tests.core.test_constant_literals with
    test_check_layering after the rename: 44 tests OK (`$HUB/.hepstats/FUP4-LAYER/after/units-login.txt`).
  - After the step-9 fixes (login node, lrun): tests.tools.test_check_layering (47), tests.core.test_matrix_element,
    tests.core.test_constant_literals, tests.adapters.test_crdb_query, tests.skills.hep_measurement.test_coupled_backgrounds_m4,
    tests.tools.test_shipped_links, tests.skills.test_doc_consistency (CHANGELOG reader): 113 tests OK in 90.9 s
    (`$HUB/.hepstats/FUP4-LAYER/after/units-login-r2.txt`); check_layering exit 0; check_naming --base pass, no new
    finding; ruff and mypy clean; CHANGELOG +14/-0 (append-only).

## Independent review
- r1 (2026-12-19, fresh-context reviewer, `$HUB/.hepstats/FUP4-LAYER/review-r1.md`): ACCEPT conditional on B1, B2.
  - B1 (blocking) bare imports after sys.path.insert invisible: fixed (Design, step 9); the three real loads
    declared (modulation_series_fit x2, covariance_fit; reasons above).
  - B2 (blocking) path root imported from another module (geant4_run.py:103/164/1457): resolved by the scan and
    declared with "Owner review open"; pattern in the history of Limitations.
  - N1 handoff count (19, not 20) corrected; "exactly the declared set" qualified. N2 missed patterns added to
    Limitations. N3 same-adapter loads: exemption rule (Design). N5 look_elsewhere_2d citation fixed; pyhf 3.2 vs
    Appendix A noted. N4, N6, N7: no change needed (N4: the gate-4 owner should accept the N1 exception explicitly).
  - Step 9: CHANGELOG Unreleased entry (check_layering rules, tools/layering_handoffs.json, matrix_element).
- r2 (2026-12-19, fresh-context reviewer, `$HUB/.hepstats/FUP4-LAYER/review-r2.md`, range 63a631376..f3b7435bb):
  ACCEPT. B1, B2 and N3 resolved (synthetic cases, real-tree oracle: 23 pairs found with an empty handoff list, equal
  to the declared set within the supported patterns). Non-blocking R2-N1 and R2-N2 are recorded under Limitations,
  R2-N3 under Open issues.

## Step 0 default tools

## Test timings and optional modules
- No new test module. tests.tools.test_check_layering: 41 tests in 28.1 s (login node, lrun; was 8.0 s in
  module_timings.json with 28 tests); tests.core.test_matrix_element gains 3 tests (< 0.1 s).
- No module needs pyhf or ROOT.

## Deferred metamorphic tests
None (not a P1 item).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FUP4-LAYER-static-fork-2 | full (check) | cb5eef14f | static-fork | s001 | 8600439_0 | done (hpa-wn12, 788 s) | 1.75 | complete, 1/1 | 31 pass, 0 fail, 2 skip |
| FUP4-LAYER-static-head-4 | full (check) | 57c25dd63 | static-head | s001 | 8601312_0 | done (hpa-wn12, 633 s) | 1.41 | complete, 1/1 | 31 pass, 0 fail, 2 skip; same as FORK |
| FUP4-LAYER-units-fork-6 | pilot (c0000) | cb5eef14f | units-fork | s001 | 8601982_0 | done (hpa-wn12, 495 s, MaxRSS 176 MB) | 0.14 | c0000 | 16 modules OK |
| FUP4-LAYER-units-head-8 | pilot (c0000) | 57c25dd63 | units-head | s001 | 8602676_0 | done (hpa-wn12, 313 s, MaxRSS 136 MB) | 0.09 | c0000 | 16 modules OK; same as FORK |
| FUP4-LAYER-units-fork-9 | full (c0001-c0023) | cb5eef14f | units-fork | s002 | 8611200_1-23 | 23 done (wn12/wn05; max 436 s, MaxRSS 788 MB) | 2.08 | complete, 24/24 | 379/379 modules OK; closed 2026-12-20T02:09:52Z |
| FUP4-LAYER-units-head-10 | full (c0001-c0023) | 57c25dd63 | units-head | s002 | 8612388_1-23 | 23 done (wn12/wn05; max 474 s, MaxRSS 1000 MB) | 2.42 | complete, 24/24 | 379/379 modules OK, equal to FORK; closed 2026-12-20T02:38:25Z |

Superseded plain block-5 requests: static-fork-1, static-head-3, units-fork-5, units-head-7 (replaced by the
add_exclude_wn11 requests; throttle 12 for the units campaigns).

Targeted-modules list (step 7/10, brief-common rule): the union of (1) named readers of every file changed since FORK,
(2) modules whose static import closure reaches a changed .py, (3) whole-tree scanners, --help runners and the fixed
brief-common list (R5b's fixed.list, 74 modules), built by modlist2.py (R5b v3 copy) at 57c25dd63: 379 modules
(class1 19, class2 50, class3-fixed 27, class3/glob 259, help-runner 24), the same list at FORK and HEAD; each
of the 597 excluded modules has its reason in `$HUB/.hepstats/FUP4-LAYER/modlist2.excluded.tsv` (registered-profile
tests are covered by the static campaigns' profile-tests checks, ruling 2026-12-07). Chunks: 24 of 16, ordered by
R5b's order3.py with tmax-full.json (5 untimed modules at 60 s); the race trio test_constant_literals,
test_check_layering and test_g4sim_digi_packaging_scan shares c0023; estimated worst chunk 242 s x 2.1 well under
the 01:00:00 limit; total about 5,300 s per side. tests.adapters.test_batch_privacy (152 s in tmax) runs in its chunk.

Pilot results and full sizing (2026-12-20). Both pilots ran on hpa-wn12, which shows no ceph_write_problem drain in
`sinfo -R` at the time of writing. Content scan of both c0000 record sets: 16 logs each, no NUL bytes, no "Failed to
find font", every log ends in OK; FORK and HEAD give the same test counts and skip counts per module (skips are the
modules' own optional-backend skips, identical on both sides). test_propagation_fit_m1 dominated: 472.6 s at FORK,
297.0 s at HEAD, against 242.1 s in tmax-full.json (ratio 1.95, consistent with the 2.1 node factor); it stays under
the 600 s module timeout. The fulls are written with b5_request_part.sh (KIND=full, CHUNKS c0001-c0023) from the
existing freezes, no re-freeze: units-fork-9 has config hash 9c752bab4555 and bundle b012e8251378, units-head-10 has
8e8855f4e38e and d3068ed88c7e, the same as the approved pilots -6 and -8. Sizing per the 2026-12-18 ruling: own pilot
times (max FORK/HEAD) replace tmax for the 16 c0000 modules; tmax-full.json for the rest; fuzz floors 181 s and 132 s;
the 5 modules without any time (test_resonance_search c0017, test_point_source c0018,
test_matrix_element_likelihood c0019, test_matrix_element c0020, test_build_covariance_robust c0021) at 60 s. Worst
full chunk c0001 221.3 s x 2.1 = 465 s; all of c0001-c0022 are 221.3 s (465 s) and c0023 213.8 s (449 s); total
5,082 s per side. 1-h limit check: the slowest chunk needs 465 s of 3,600 s (7.7x margin). With a bound of 141 s for
an untimed module (the login-node baseline of test_matrix_element_likelihood together with two other modules was
140.9 s) its chunk is 302 s x 2.1 = 635 s; even one module of a chunk running into the 600 s module timeout gives at
most (221 + 600) x 2.1 = 1,724 s. The 01:00:00 limit is enough; no 1:30:00 step needed. Core-hours: at most
23 x 1 h = 23 per side at the time limit, expected about 3 per side (5,082 s x 2.1); within the campaign limit 49.

## Open issues
- Owner review of the 10 declared other-owner path loads (hep-computing cr-propagation adapter, hep-detector
  detector-simulation and geomagnetic-backtracing adapters and design_search_lib, hep-authoring spectrum_plot,
  hep-measurement solar_modulation_models, profile heliospheric-modulation). They are pre-existing subprocess runs
  across components; declaring them changes no behaviour. Recommendation: keep them declared; each owner may later
  replace a load by a core helper.
- Gate-4 owner acceptance (review r1 N4, r2 R2-N3), needed explicitly at the gate: N1 (state_space -> change_point) and, like it, the declared exceptions
  covariance_fit -> degeneracy (upward-layer, L0-L1 -> L3) and modulation_series_fit -> propagation_fit
  (domain-reuse, L5 -> L5) should be accepted explicitly at the gate.
- Follow-ups recommended (hep-statistics, not gate-4 items): MOD-5 nonparametric.py and UNC-1 sample_covariance.py
  depend on core/simcal (L4) from L0/L1, as N4 did; the same kind of fix (move the helper below L4 with bit-identity
  evidence) would remove two declarations.
- Limitations of the scan (recorded, not hidden): paths built at run time (f-strings, loop variables, values read
  from files, e.g. evaluate_design.py:1053 `PLUGIN / entry`, rare_event_limits.py:153 f"{name}.py" inside its own
  folder) are not resolved; nor are path roots bound only inside functions, a bare `join(...)` imported from
  os.path, string concatenation (`str(root) + "/x.py"`) and subprocess `args=` given as a keyword (review r1 N2; none
  occurs in the tree today per the reviewer's scan); imported path roots are followed 3 modules deep; layers are
  checked only for mapped files and only at the L0-L3 / L4 / L5 resolution. Two parts over-approximate and err
  on the side of failing (review r2 R2-N1; no false positive in the tree today): a file's own folder always counts
  as on sys.path (true for a script run directly, not for a module imported as a package), and sys.path changes
  inside functions apply to the whole file. Module._cache is keyed by root and file, not by depth (R2-N2): a module
  first parsed at depth 3 keeps truncated imported roots for later lookups; this does not matter today. Until step 9, imported path roots
  (B2, geant4_run.py) and bare imports through sys.path (B1) were limitations too; both are resolved now.
- Layer table note (review r1 N5): spec 3.2 puts the pyhf adapter in L1, Appendix A puts adapters/pyhf-combine/assets
  in L5 except model_card.py and pyhf_nuisance_diagnostics.py; the table follows Appendix A (the mapping table of
  record). look_elsewhere_2d.py now cites the 6.1 master table (TST-5, L3); Appendix C names the tool without a
  file name.
