# FUP4-R3B Move the remaining simulator-inference components out of core/simcal (gate-4 follow-up)

- Spec: Part B §4 R3 (Deliverables: extract "the domain-independent components of `core/simcal/`" into
  `core/simulator_inference/`); Appendix C (`core/simulator_inference/`, L4); A4 #6, #8; gate-4 open item "R3b spec
  deviation: only the engine interface moved to core/simulator_inference; six components stay in core/simcal"
  (`$HUB/.hepstats/tmp/gate4-eval/gate4-eval-9a53e877a.md`, Open items); R3b.md Open issues (options a, b', b, c).
- Progress row: "R3b option (b'): move the six remaining components from core/simcal to core/simulator_inference
  (admission recorded)".
- Branch / FORK: hepstats/fup4-r3b / faaeaa6149ca81abed0bc85e006909e581ceab05 (integration after FUP4-LAYER and
  FUP4-REUSE; main 0.82.0 cb5eef14f).
- Status: DONE, ready for integration (step 10 complete). Code 00ea9687b; final record at this commit. The step-8
  conditions R-4, R-10 and R-12 are met (Independent review). FUP4-DOM1 merges first: at this package's merge the
  orchestrator keeps CORE_VERSION 2.6.0 and both CHANGELOG bullets. One item is pending: the readers-final 2-h drain
  window closes at 10:03:38Z, and the orchestrator rechecks it (Batch runs). First stopped at step 3 (A4 #6, record
  f9c17192e); resumed after the user decisions of 2026-12-20 below.

## User decisions (2026-12-20, relayed by the orchestrator)
1. Option A: move {likelihood, fit, closure} to `core/simulator_inference/`, with aliases at the old `core/simcal`
   paths. design, emulator and pooling stay in `core/simcal`, recorded as the remaining spec deviation. The user
   confirms the admission of `core/simulator_inference/` (recorded in `core/OWNERS.json`, below).
2. Shim policy accepted: a `sys.modules` alias at each old path (the same module object), one `DeprecationWarning`
   naming the new path, kept for at least one release. In-tree callers are re-pointed so that normal runs show no
   warning. The rule is added to `docs/maintenance.md`.
3. CORE_VERSION: one minor bump, 2.5.0 to 2.6.0, for the next release, shared with FUP4-DOM1 (which also bumps to
   2.6.0; whichever merges second keeps 2.6.0 and adds only its CHANGELOG entry).
4. Re-point the sample_covariance handoff in `tools/layering_handoffs.json`; the MOD-5 and UNC-1 follow-ups stay open.

## Current state check
- Commands (plugin root, at FORK): `git log --oneline 9a53e877a..HEAD -- core/simcal core/simulator_inference`
  (empty: neither package changed since gate 4); `ls core/simcal core/simulator_inference` (simulator_inference holds
  `__init__.py` and `engine.py` only); `grep -n '^from \|import' core/simcal/{design,emulator,likelihood,fit,closure,
  pooling}.py`; `grep -n 'F\.' core/simcal/closure.py`; readers per component (`grep -rlE 'core\.simcal\.<c>\b|from
  core\.simcal import[^#]*\b<c>\b|core/simcal/<c>\.py'`, without docs/dev, CHANGELOG, VALIDATION); `core/OWNERS.json`
  entries simcal and simulator_inference; `tools/layering_handoffs.json`; `docs/maintenance.md` (deprecation rules).
- The progress row and R3b.md disagree. R3b.md's option (b') moves **two** components (closure and likelihood) with
  alias modules; moving **all six** is R3b.md's option (b), which R3b.md describes as "a large rename, A4 #8, and the
  simcal task's code" that needs the simcal-specific parts split out. No user decision picks either: the user's
  instruction of 2026-12-19 is "fix Open items recorded at gate 4", and R3b.md's recommendation was (a) keep, or (b').
- Dependencies at FORK (unchanged since R3b):
  - `likelihood.py` (755 lines): NumPy/SciPy only. Generic.
  - `fit.py` (975 lines): imports `likelihood` only. It carries simcal's sigma_mc / V_MC handling and gates G1-G7.
  - `closure.py` (261 lines): imports `core.stats.multiplicity` and **`fit` at module level** (`F.EPS_MAX`,
    `F.FitError`, `F.run_estimation_ensemble`, `F.k_star`). So R3b.md's (b') as written (closure and likelihood move,
    fit stays) would make `core/simulator_inference/closure.py` import `core/simcal/fit.py`. That is the same reverse
    dependency (interface package into core/simcal) that the move is meant to remove. The smallest self-contained set is
    {likelihood, fit, closure}.
  - `design.py` (472): imports `core.simcal.chain` and `linear` at module level; its functions take a simcal contract
    and plan (`linear.calibration_observables`, `linear.design`, `linear._exposure`, `chain.candidate_methods`) and it
    imports `emulator` lazily. It is bound to the simcal workflow, not domain-independent.
  - `emulator.py` (865): lazy imports of `design` and `linear` (in `design(cfg)`, `_names`, `v_data_unc`).
  - `pooling.py` (886): imports `fit` and `likelihood`; lazy imports of `design`, `identify`, `validate`, `closure`,
    `use` and `toys_linear` (its gate and segmented-linear helpers).
  - Readers (files): design 31, emulator 31, likelihood 43, fit 43, closure 35, pooling 22; {fit, likelihood, closure}
    together 56 .py files (mostly `tests/core/simcal_*` and `test_simcal_*`, plus `core/simcal/vmodel_infer.py`,
    `core/simulator_inference/engine.py`, `core/stats/sample_covariance.py`, `propagation_fit.py`). There are no
    `mock.patch('core.simcal.{fit,likelihood,closure}...')` targets in tests/.
- Admission: `core/OWNERS.json` simulator_inference purpose ends "the user confirms the new package at gate 4 (record
  R3b, Open issues)". The gate-4 evaluation lists the component deviation as an open item. I found no record that the
  user has confirmed the admission.
- Shim rule: `docs/maintenance.md` documents one deprecation rule, for skill names (an old name stays as a deprecated
  alias for at least one release). It has no rule for module paths. R3b's precedent `core/simcal/engine.py` is a
  `sys.modules` alias (the same module object, no warning).
- FUP4-LAYER follow-up items: **no option below resolves them.** `core/stats/sample_covariance.py` (L0) imports
  `bootstrap_report_factor` from `core/simcal/likelihood.py`; after a move it would import it from
  `core/simulator_inference/likelihood.py`, which is also L4, so it is still upward-layer and the handoff stays,
  re-pointed. `core/stats/nonparametric.py` loads `core/simcal/vmodel_infer.py`, which is not one of the six. Both
  need the function moved below L4, which is a separate change.


## Scope
Option A (user decision 1): `core/simcal/{likelihood,fit,closure}.py` move to `core/simulator_inference/` with their
code unchanged. Aliases stay at the old paths, all in-tree callers and registrations are updated, and CORE_VERSION goes
to 2.6.0. Not in scope:
- moving design, emulator or pooling (the remaining spec deviation: they depend on simcal workflow modules);
- the MOD-5 and UNC-1 upward-layer follow-ups (decision 4);
- editing the simcal task's gate and study harnesses `tests/core/simcal_phase*.py`. The phase-1..4 gates are protected
  (`tests/core/simcal_phase5_gates.py` PROTECTED), and the others record finished simcal studies (A71: an edit there
  needs the simcal author's approval). They keep their old import paths and their `FILES` provenance lists, and the
  aliases serve them.

## Design
- Shim rule (decision 2; `docs/maintenance.md`, new paragraph "Moved core modules"). `core/simcal/<name>.py` issues
  `warnings.warn(..., DeprecationWarning, stacklevel=2)` naming `core.simulator_inference.<name>`, then sets
  `sys.modules[__name__]` to the new module. Every import form (`import core.simcal.fit`, `from core.simcal import
  fit`, the package attribute) gives the same object. The warning comes once per interpreter, because the alias file
  runs only once.
- Moved files: `git mv`; the blobs are identical (FORK `core/simcal/X.py` = HEAD `core/simulator_inference/X.py`: likelihood
  e8e01f02b, fit 609ec1195, closure 0ac8097dc). Their relative imports (`from . import likelihood as L` in fit,
  `from . import fit as F` in closure) now resolve inside the new package. The package has no import back into
  core/simcal.
- Engine: `COMPONENT_PACKAGE` maps each component to its package; `__getattr__` imports from it; docstrings updated.
  `COMPONENTS`, `CLIENTS` and the tool contract `simcal_engine.json` are unchanged.
- Re-pointed importers:
  - core/simcal: cherenkov_standin, data_checks, design_noise, evaluator_problem, identify, interval, pooling,
    problems, shift, toy_problem, toys_linear, validate, vmodel_infer;
  - `core/stats/sample_covariance.py` (import and docstring); `core/stats/fit_diagnostics.py` (comments);
  - 20 test modules (tests/core/test_simcal_*, test_sample_covariance, test_mcmc_shared_kernel,
    test_simulator_inference, tests/skills/hep_statistics/test_multiple_testing and test_propagation_fit_closure).
  - `propagation_fit.py` is unchanged: it reaches the components through the engine, and its docstring mentions of
    `core.simcal.closure` name a valid alias path. Leaving it alone keeps its `--help` output byte-identical.
- Registrations:
  - `core/OWNERS.json`: simulator_inference `files` gains likelihood, fit and closure; `consumers` gains the 13
    core/simcal importers, the three aliases and `core/stats/sample_covariance.py`; `purpose` names the moved
    components, and its admission clause now reads "the user confirmed the new package on 2026-12-20 (gate-4
    follow-up FUP4-R3B; records R3b and FUP4-R3B)". This replaces "the user confirms the new package at gate 4"; the
    entry is R3b's own record of admission. `source` is appended. The simcal `purpose` gets a sentence on the
    aliases appended; simcal `files` keeps the three names (the aliases are core/simcal files).
  - `tools/layering_handoffs.json`: the sample_covariance handoff's `loaded` is now
    `core/simulator_inference/likelihood.py`, and a sentence is appended to its justification. check_layering still
    sees an upward-layer load (L0 to L4).
  - References: `skills/hep-statistics/references/simcal.md` (engine bullet) and `core-stats-commands.md` (two
    closure paths); `docs/reference-inventory.{json,md}` regenerated.
  - `tools/skill_scripts.json`, the capability map, the applicability table and the README counts are unchanged: their
    `--check` tools pass, because no script, contract or capability row changed.
- CORE_VERSION 2.6.0 (decision 3; additive). **The bump is shared with FUP4-DOM1**, which also bumps CORE_VERSION to
  2.6.0. Whichever of the two merges second keeps 2.6.0 and only adds its own CHANGELOG entry. CHANGELOG Unreleased has one bullet. No LATER_CONTRACTS entry, since no
  tool contract was added.
- VALIDATION.md is not changed: no capability, grade or statistical claim changes. The bit-identity evidence is here.

## Verification
- Tests written first. `tests/core/test_simulator_inference.py` gains class ComponentsMoved (5 tests). At FORK, before
  the move, they fail (7 failures). At HEAD they pass:
  - alias identity in a fresh interpreter: `import`, `from` and the package attribute give the same object, with
    `__name__` and `__file__` of the new module, and exactly one DeprecationWarning per old path naming the new path;
  - no warning naming core.simcal from the new paths, the engine's six components and 15 core/simcal and core/stats
    importers;
  - the engine's components resolve to their packages;
  - an AST scan of every plugin .py finds no import of an old path, outside the aliases, this test and
    `tests/core/simcal_phase*`;
  - the steward lists both packages' files.
  `tests/core/test_simcal_engine.py` now expects the new module names (1 assertion).
- Bit identity (A4 #8), probe `$HUB/.hepstats/tmp/FUP4-R3B/probe/bitid.py`. It runs on a FORK checkout and on the HEAD
  worktree and records:
  - every `simcal_*.py` call of `tests/skills/test_simcal_scripts.py` (37 tests, 175 script runs: arguments with the
    temp dir and tree root replaced, exit code, stdout JSON);
  - the R3b `engine_closure` study at seed 31, level standard (not a study seed; it runs propagation_fit's
    engine_closure through `closure.run_point`, `g8`, `fit.run_estimation_ensemble` and `k_star`);
  - `closure.n_c` (d 1-4, both levels), `fit.k_star`, `likelihood.bootstrap_report_factor`, and a pooled fit
    (`pooling.fit_pooled` on 4 segments, seed 12), floats as repr.
  Results:
  - FORK vs the move commit 55e0394d0: **byte-identical** (normalized sha256 5da9d18e4681… both sides).
  - FORK vs 00ea9687b (CORE_VERSION 2.6.0): two records differ, the `simcal_propagate.py map-basis` outputs: their
    `sampler` "core 2.5.0" -> "core 2.6.0" and, with it, their `id` (a hash over the record). Nothing else differs.
    This is the documented effect of the version bump (CHANGELOG).
  - The alias files change no output: in the move commit every in-tree caller uses the new path. The HEAD probe's
    stderr has no DeprecationWarning.
- Login node (lrun):
  - `$HUB/.hepstats/FUP4-R3B/dev/login1.txt`: test_simulator_inference, test_simcal_engine, test_simcal_fit,
    test_simcal_likelihood, test_simcal_closure, test_sample_covariance and test_multiple_testing; 141 tests, 1
    failure: the test_simcal_engine expectation, fixed. The test_check_ownership name was wrong in that run and is
    rerun in login2.
  - `$HUB/.hepstats/FUP4-R3B/dev/login2.txt`: test_simcal_engine, tests.tools.test_check_ownership,
    test_check_layering, test_simcal_pooling, test_propagation_fit_closure and test_simulator_inference; 122 tests
    OK.
  - `$HUB/.hepstats/FUP4-R3B/dev/login3.txt` (readers of the changed data files, class 1 of modlist2, plus scanners):
    25 modules (test_contracts, test_partition, test_anisotropy_weighted_covariance, test_claim_statements,
    test_cap_override_s7, test_reference_links, test_check_instruction_text, test_check_retired_names,
    test_check_wiring, test_ci_plan, test_pyproject, test_reference_overlap_error, test_scifix_ledger,
    test_reference_inventory, test_skill_scripts, test_python_compat, test_subprocess_timeouts, test_doc_consistency,
    test_documented_output_claims, test_shipped_links, test_identity_and_versions, test_registry_keys_and_semver,
    test_simcal_g4sim_eval_base (the bit-for-bit g4sim evaluator check of §4 R3), test_simcal_phase3_gates,
    test_sample_covariance): 281 tests OK (4 skipped), 1006 s.
  - Expected warnings: modules that import the simcal harnesses (for example `tests/core/simcal_phase5_tv.py`) print
    the DeprecationWarning of the old path they use (scope).
- Login-node checks on the final code, all exit 0:
  - `check_layering.py` (no violations);
  - `check_naming.py --base $(cat $HUB/BASE_COMMIT)` (pass, no new finding);
  - `check_wiring.py --since FORK` (pass);
  - `skill_scripts.py --check`, `capability_map.py --check`, `build_applicability_table.py --check` (not stale),
    `check_instruction_text.py`, `insert_interpreter_guard.py --check`;
  - `reference_inventory.py --check` (pass after regeneration);
  - lintenv `ruff check core contracts` (all checks passed) and mypy (no issues in 229 source files).
- A3.1 step-7 checks: CHANGELOG append-only (one new Unreleased bullet), VALIDATION unchanged,
  `docs/evidence/sci-fixes.json` unchanged (no sci-fix: no released output was wrong).
- FUP4-LAYER follow-ups (MOD-5 nonparametric -> core/simcal/vmodel_infer.py; UNC-1 sample_covariance ->
  likelihood): not resolved. The UNC-1 handoff is re-pointed to the new path and still declared (decision 4).

### Full checks (step 7, 2026-12-21 06:2xZ, HEAD 361d460f7; code unchanged since 00ea9687b)
- Same scope and placement as step 2. The static check ran as campaigns static-fork2 and static-head2: 31 pass and 2
  skip on both sides. The units ran as the targeted-modules campaigns: all 908 modules at FORK and at HEAD. Both are
  compared under Batch runs: no new failure.
- Login-node checks, with the py313 interpreter (`/ceph/work/AMS/hsinyichou/hep-detector-reco/env/py313/bin/python3`,
  Python 3.13.18; not miniconda). Script `$HUB/.hepstats/FUP4-R3B/step7.sh`, output
  `$HUB/.hepstats/FUP4-R3B/after/step7.txt`. Every check exited 0:
  - check_layering; check_naming `--base BASE_COMMIT`; check_wiring `--since FORK`; check_routing_static;
  - reference_inventory, capability_map, skill_scripts, build_applicability_table and insert_interpreter_guard, each
    with `--check`; check_instruction_text; measure_entrypoints `--no-cli`;
  - check_packaging (6442 files, 0 findings); scifix_ledger report: passed. unsigned_s1 lists the same entries as at
    FORK, because `docs/evidence/` is unchanged.
  - `lrun` unittest: test_routing_tables, test_shipped_links, test_simulator_inference, test_simcal_engine and
    test_check_ownership: 49 tests OK.
  - A3.1 step-7 checks: append-only (CHANGELOG/VALIDATION, no deleted lines); signed-off sci-fix entries since FORK:
    none; no path join into left-out subtrees.
  - lintenv `ruff check core contracts`: all checks passed. mypy (`--python-executable` py313): no issues in 229
    source files.
  - The worktree is clean afterwards.
- These checks name the py313 interpreter explicitly. On 2026-12-21 the block-0 `python3` also resolves to it. The
  earlier login runs (login1-3) are not relied on for step 7: these checks replace them.

## Batch runs
Module-list rule (brief "Module lists"): the union of modlist2's classes, plus all remaining test modules, as R3b's
all-modules rule. modlist2 is DOM-5's copy via FUP4-LAYER (`$HUB/.hepstats/FUP4-R3B/modlist2.py`, under lrun,
FORK..582b9e952, earlier list empty, fixed list = FUP4-LAYER's fixed.list of 74 modules). It lists 880 modules,
because `core/__init__.py` (CORE_VERSION) and the core/simcal modules reach almost every module. The 28 modules it
marks "no edge" are added anyway. `units.list` has 908 modules. Left out: the 68 registered-profile test modules
(`modlist2.excluded.tsv`), covered by the static campaigns' profile-tests checks (ruling 2026-12-07); the eic profile's
5 modules are listed by modlist2 and kept. The last commit 00ea9687b changes only CHANGELOG.md, whose readers are
listed.
Chunks: built by `mkchunks.py`, 29 contiguous slices of 32 (the last has 28). The slices are balanced by R3b's
measured "Ran ... in" times (`r3b-times.json`: 884 modules, R3b units-fork, -head, -head2 of 2026-12-17), then
`$HUB/.hepstats/DOM-6/tmax.json`, then 60 s for the 24 untimed modules, with the fuzz floors 181 s and 132 s. The
race trio (test_constant_literals, test_check_layering, test_g4sim_digi_packaging_scan) is in c0028. Estimate 372.8 s
per slice (x 2.1 = 783 s, under 01:00:00), total 10,773 s per side.
Resources:
- pilots c0000 at the S6 pilot values (1 CPU, 2000 MB, 01:00:00), throttle 12;
- static campaigns at the S6 check values (`--layout static --shards 1 --jobs 2`; 8 CPU, 16000 MB, 02:00:00, full,
  1 chunk), throttle 1;
- every config carries the 8-node exclude list (`add_exclude_wn11.sh`). The plain block-5 requests -1, -3, -5 and -7
  are superseded.
`sinfo -R` at freezing (2026-12-20 ~09:4xZ): hpa-wn05 drained with ceph_write_problem since 07:32:55Z (state drng), so
only hpa-wn12 of the two schedulable nodes takes new work; also wn01 and wn13-19 (ceph, 12-19) and hp-rtx6kp01. A fast
failure on a node drained within 2 h is a site fault (2026-12-09 ruling). Reserved core-hours (max): static 48 + 48,
units 59 + 59 = 214 (package share 2000). The fulls (c0001-c0028) are written only after the pilots complete
(phase-4 lesson), with b5_request_part.sh from the existing freezes, sized by the 2026-12-18 ruling. Resume file:
`$HUB/.hepstats/jobs/FUP4-R3B/resume.json`.

| request | kind | commit | campaign | config | bundle | max core-h | state |
|---|---|---|---|---|---|---|---|
| FUP4-R3B-static-fork-1 | full | faaeaa614 | static-fork | | | | superseded by -2 (exclude list) |
| FUP4-R3B-static-fork-2 | full | faaeaa614 | static-fork | a26641e4f700 | 246e2e079d2e | 48 | WAITING_APPROVAL |
| FUP4-R3B-static-head-3 | full | 00ea9687b | static-head | | | | superseded by -4 |
| FUP4-R3B-static-head-4 | full | 00ea9687b | static-head | 31c115dee062 | 50646a065ee1 | 48 | WAITING_APPROVAL |
| FUP4-R3B-units-fork-5 | pilot c0000 | faaeaa614 | units-fork | | | | superseded by -6 |
| FUP4-R3B-units-fork-6 | pilot c0000 | faaeaa614 | units-fork | 8150009baa8a | 0459d5a5248f | 59 (campaign) | WAITING_APPROVAL |
| FUP4-R3B-units-head-7 | pilot c0000 | 00ea9687b | units-head | | | | superseded by -8 |
| FUP4-R3B-units-head-8 | pilot c0000 | 00ea9687b | units-head | 40736e473014 | 48ad4f6b7620 | 59 (campaign) | WAITING_APPROVAL |
| FUP4-R3B-units-fork-9 | pilot c0000 | faaeaa614 | units-fork | 18e0f4ac9a8a | 0459d5a5248f | 59 (campaign) | approved, ran 8637055, compared |
| FUP4-R3B-units-head-10 | pilot c0000 | 00ea9687b | units-head | 6b222443eabf | 48ad4f6b7620 | 59 (campaign) | approved, ran 8637110, compared |
| FUP4-R3B-static-fork2-11 | full | faaeaa614 | static-fork2 | | | | superseded by -12 |
| FUP4-R3B-static-fork2-12 | full | faaeaa614 | static-fork2 | 34b6c3c2318b | 261448e3cd9a | 48 | approved, ran 8636998, compared |
| FUP4-R3B-static-head2-13 | full | 00ea9687b | static-head2 | | | | superseded by -14 |
| FUP4-R3B-static-head2-14 | full | 00ea9687b | static-head2 | 961c1fc23adc | cddf096ce6b5 | 48 | approved, ran 8637028, compared |

Re-freeze (2026-12-20 ~20:00Z). static-fork-2 failed on hpa-wn12 (site fault), and static-fork-2/static-head-4 (submitted,
then cancelled or failed) have attempt records, so they were replaced by the new campaigns static-fork2 and static-head2
(A9.8; same commit, items, chunk size, seed, resources and limits) and closed in the ledger. units-fork and units-head
(never submitted) were re-frozen in place (-6 -> -9, -8 -> -10). The only config change is
`slurm.exclude_nodes [hpa-wn07, hpa-wn23]` (`add_exclude_v3.sh`, user's node probes nodeprobe-20261220T1949). Approvals:
`$HUB/.hepstats/jobs/FUP4-R3B/approvals/`.
Correction: the units chunks are 28 slices of 32 and a last slice c0028 of **12** modules (908 = 28 x 32 + 12), not
"the last has 28" as written above and in resume.json; the manifest (n_items 908, chunk_size 32, 29 chunks) is right.

### Collection and comparison (2026-12-20 23:30Z)
- All four ran on hpa-wn06, exit 0, sacct COMPLETED: static-fork2 8636998 (629 s, MaxRSS 2059 MB of 16000), static-head2
  8637028 (584 s, 2005 MB), units-fork c0000 8637055 (326 s, 335 MB of 2000), units-head c0000 8637110 (288 s, 346 MB).
- Content scan (every file under records/, outputs/ and the Slurm logs of the four campaigns): no NUL bytes, no
  "Failed to find font", every JSON parses, every module log ends with its unittest status line (no truncation); Slurm
  stdout/stderr empty. Script: `$HUB/.hepstats/tmp/FUP4-R3B/cmp/` (units_c0000.py, static.py).
- Drain rule: at 23:30:49Z hpa-wn06 is idle, `sinfo -R` has no reason for it and `sacctmgr show event` has no event for
  it since 2026-12-20 00:00. The 2-h window of the last chunk (ended 22:29:45Z) closes at 00:29:45Z; recheck at the
  next collection.
- static-fork2 vs static-head2: 33 checks, 31 pass and 2 skip (claude-plugin-validate, codex-plugin-load) on both
  sides; every check has the same status. The details differ in three checks, all explained by the diff:
  reference_inventory (one existing size warning: core-stats-commands.md 238926 B -> 238952 B, the two re-pointed
  closure paths), packaging_scan (6438 -> 6442 files: the 3 moved modules plus this record; 0 findings both sides),
  naming (N1 entities 289656 -> 289691, satisfied +151, not_applicable +59; violated 985 = known gaps 985 on both
  sides). check_layering, ownership, wiring, retired_names, instruction_text and the 15 profile-tests checks: pass on
  both sides with identical details.
- units c0000, module by module (32 modules, same set and same manifest slices on both sides): 32/32 identical in
  test count and status line (e.g. test_momentum_scale_fit 61 OK, test_simcal_design_noise 11 OK, test_simcal_toy 13
  OK; skips identical). 0 differences.

### Full sizing (rulings 2026-12-17 and 2026-12-18) -- does not fit the frozen limit
Script `$HUB/.hepstats/tmp/FUP4-R3B/cmp/size_full.py`. Per module: own time (max "Ran ... in" of units-fork and
units-head c0000) replaces tmax.json; tmax.json for modules without an own time; 60 s for the 63 modules with neither;
fuzz floors 181/132 s. Own times exist only for c0000's 32 modules, so c0001-c0028 are sized from tmax.json alone.
Result: worst full chunk c0004 3302 s x 2.1 = 6934 s, against the frozen 01:00:00 (3600 s); 27 of the 28 full chunks
exceed 3600 s after the factor (range 2491-6934 s), total 52,523 s. 6934 s is also within 1.2x of 02:00:00.
Calibration on c0000: tmax.json (60 s for missing) estimates 1495 s, R3b's measured times (used for the balancing)
372.8 s, own measured 311.4 s (FORK 316 s wall 326 s; HEAD wall 288 s). tmax.json overestimates c0000 4.8x
(test_momentum_scale_fit tmax 610 s, own 287 s); R3b's times overestimate it by 1.2x. With R3b's times every slice is
<= 372.8 s, x 2.1 = 783 s.
The frozen time limit cannot change in the existing campaigns (lesson 2026-12-18), so no full request is written.

### Ruling and new units campaigns (2026-12-20 ~23:35Z)
Coordinator ruling: option (b). Only this package's own times replace tmax.json (rulings 2026-12-18, R3b and DOM-7;
DOM-7's request for (a) was refused). So:
- units-fork and units-head are finished after c0000 (32/32 identical, evidence valid). The coordinator appends their
  ledger close rows; this package does not write the ledger. Their c0001-c0028 never run.
- New campaigns units-fork2 (FORK faaeaa614) and units-head2 (00ea9687b), frozen through block 5 (`prep-all2.sh`,
  `prep2.sh`: block 5, then `add_exclude_v3.sh` with THROTTLE=12). Module set: the 876 modules of units.list after its
  first 32 (i.e. c0001-c0028 of the old campaigns; the c0000 modules are already compared, so the freeze does not need
  them). Same set at FORK and HEAD; checked equal to the frozen `--list` of both spec.json files and disjoint from the
  old c0000.
- Re-chunked by `mkchunks2.py` (`units2.list`, `units2.estimates.json`) under the 2026-12-18 rule: own time (none of
  the 876 has one) else tmax.json, else 60 s (63 modules), fuzz floors 181/132 s; R3b's times not used; race trio in
  the last slice. 44 contiguous slices of 20 (the last has 16). Worst slice 1211 s x 2.1 = 2543 s, under 01:00:00
  with 1.42x margin (>= 1.2x), total 52,523 s. Chunk sizes tried: 16 (worst x2.1 2081 s), 18 (2295), 20 (2543), 22
  (2783), 24 (3016, within 1.2x); 20 chosen for the fewest chunks with margin.
- Resources: the S6 pilot values (1 CPU, 2000 MB, 01:00:00, edr1-al9_short_serial), the same config for the pilot and
  the later full, so the full needs no other frozen setting. Memory: the old c0000 peaked at 346 MB. Throttle 12;
  exclude_nodes [hpa-wn07, hpa-wn23]; max_attempts 2; max_total_jobs 89, max_core_hours 89 per campaign (package
  total 310 + 178 = 488 of 2000).
- The fulls (c0001-c0043) are sized later from the new pilots' own times, through b5_request_part.sh KIND=full from
  these freezes.

| request | kind | commit | campaign | config | bundle | max core-h | state |
|---|---|---|---|---|---|---|---|
| FUP4-R3B-units-fork2-15 | pilot c0000 | faaeaa614 | units-fork2 | | | | superseded by -16 (exclude list) |
| FUP4-R3B-units-fork2-16 | pilot c0000 | faaeaa614 | units-fork2 | 34ca5c73a9ab | 214a6a69b039 | 89 (campaign) | approved, ran 8638405, compared |
| FUP4-R3B-units-head2-17 | pilot c0000 | 00ea9687b | units-head2 | | | | superseded by -18 (exclude list) |
| FUP4-R3B-units-head2-18 | pilot c0000 | 00ea9687b | units-head2 | 351dd885df20 | fa7b018c53df | 89 (campaign) | approved, ran 8638448, compared |
| FUP4-R3B-units-fork2-19 | full c0001-c0043 | faaeaa614 | units-fork2 | 34ca5c73a9ab | 214a6a69b039 | 89 (campaign) | approved, ran 8641497, 44/44 done, compared |
| FUP4-R3B-units-head2-20 | full c0001-c0043 | 00ea9687b | units-head2 | 351dd885df20 | fa7b018c53df | 89 (campaign) | approved, ran 8641669, 42 done, c0041/c0043 failed (site fault) |
| FUP4-R3B-units-head2-redo-21 | pilot (1 chunk) | 00ea9687b | units-head2-redo | | | | superseded by -22 (exclude list) |
| FUP4-R3B-units-head2-redo-22 | pilot (1 chunk) | 00ea9687b | units-head2-redo | 05a9a00f57a9 | 6d4a3f5c434f | 3 | approved, ran 8645933, compared |

### units-fork2/units-head2 fulls (collected 2026-12-21)
- 8641497 (units-fork2) finished 44/44 chunks done. 8641669 (units-head2) finished 42 done; c0041 (8641669_40) and
  c0043 (8641669_42) failed on hpa-wn08. They exited 1 after 4 s and 2 s with `PermissionError [Errno 13]` on
  `os.stat('/ceph/sharedfs/work/AMS/hsinyichou/hep-research.project.json')`. The coordinator's probe at 03:23Z
  (8643313 on wn08, 8643314 on wn24) got a normal ENOENT on both nodes, so this was a transient ceph fault on wn08: a
  site fault. The exclude list is unchanged.
- Nodes and end times come from sacct (`cmp/sacct-fulls.txt`). The last chunk ends were wn05 03:01:49Z, wn24
  03:01:30Z, wn08 02:58:50Z and wn06 02:45:49Z. At 03:52Z there was no `sinfo -R` reason for wn05, wn06, wn08 or wn24,
  and no `sacctmgr show event` after 2026-12-17; the query was checked to work on wn12's 12-20 event. The 2-h windows
  close at 05:01:49Z at the latest: recheck at the redo's collection.
- Content scan (`cmp/scan.py`: NUL bytes, "Failed to find font", JSON parse, every module log has a "Ran ... in" line
  followed by its status line): 0 problems in units-fork2 (876 module logs), units-head2 (840), units-fork and
  units-head. The first version of the scan flagged 22 logs on each side as truncated. These were false positives:
  modules that print their own output after the status line, or that end "NO TESTS RAN" (the event-display test_page
  has no tests). The check was corrected to look at the line after the last "Ran".
- FORK vs HEAD, module by module (`cmp/compare_all.py`: test count, status line, failing test ids), over the 840
  modules collected on both sides. The 36 modules of units-head2 c0041/c0043 are left out until the redo. 838 are
  identical. Two differ:
  - tests.core.test_simulator_inference: 12 OK at FORK, 17 OK at HEAD. These are the 5 new ComponentsMoved tests, as
    expected.
  - tests.contracts.test_tool_contract: FAILED (errors=1) at FORK (c0026 on hpa-wn24, module 568.6 s, chunk 770 s),
    OK at HEAD (c0026 on hpa-wn05, 264.0 s). The error is `ShippedContractTests.test_cli_runs`: its subprocess
    `contracts/tool_contract.py` passed the test's 120 s wall-clock timeout (TimeoutExpired). That is a load timeout
    on the FORK side, not a HEAD regression; FUP4-TESTS (user 2026-12-20) changes this bound to CPU time. On the
    login node (lrun, clean temporary checkouts of FORK and HEAD) the single test passed on both sides: FORK 99.4 s,
    HEAD 80.2 s (`$HUB/.hepstats/FUP4-R3B/dev/tool_contract_cli_runs.txt`).
- Redo (A9.8; resets are forbidden). New campaign units-head2-redo at 00ea9687b: ONE chunk of the 36 modules of
  units-head2 c0041 (items 820-839) and c0043 (items 860-875), in their order (`units-head2-redo.list`). The map from
  the redo's chunk to the original chunks is in `$HUB/.hepstats/FUP4-R3B/units-head2-redo.map.json` (c0000 ->
  [c0041, c0043], with item ranges). Sizing: all 36 have own times (units-fork2), totalling 353.8 s; x 2.1 = 743 s,
  under 01:00:00 with 4.85x margin (tmax-based it would be 2327 s, but own times replace tmax). So it is a single
  chunk at the S6 pilot values (1 CPU, 2000 MB, 01:00:00), its own pilot under the 2026-12-07 ruling. Throttle 1,
  exclude [hpa-wn07, hpa-wn23] (add_exclude_v3.sh), max_total_jobs 3 and max_core_hours 3. Frozen with
  `prep-redo.sh`; the frozen `--list` equals the redo list. The run worktree is clean at 00ea9687b. The plain
  block-5 request -21 is superseded by -22.
- units-head2's c0041/c0043 attempts stay failed (no reset). The coordinator writes any ledger rows.

### units-fork2/units-head2 pilots (collected 2026-12-21)
- 8638405 (units-fork2 c0000) and 8638448 (units-head2 c0000). From sacct (state.json): both on hpa-wn24, COMPLETED,
  exit 0. units-fork2 ran 289 s with MaxRSS 272 MB and ended 23:49:31Z. units-head2 ran 273 s with 132 MB and ended
  23:53:14Z. 20/20 modules OK on each, 0 timed out.
- Old c0000 evidence: the coordinator reports no sinfo -R reason and no sacctmgr event for hpa-wn06 at 00:51Z, 01:07Z
  and 02:14Z on 12-21, so the old c0000 evidence is final.
- 2-h drain rule for the new pilots: the windows close at 01:49:31Z and 01:53:14Z. The coordinator's checks of
  hpa-wn24 at 00:51Z, 01:07Z and 02:14Z found no reason and no event. My own check at 02:15Z found no `sinfo -R` reason
  and no `sacctmgr show event` since 12-20 00:00. The pilots are not suspect.
- Content scan: no NUL bytes, no "Failed to find font", all JSON parses. All 20 module logs on each side end with
  their unittest status line. The Slurm stdout/stderr are empty.
- c0000 module by module (`cmp/units_c0000_any.py`): 20/20 identical in test count and status line, 0 differences.
  test_propagation_fit_m1 has 17 tests OK on both sides, in 239.8 s (FORK) and 229.6 s (HEAD), with no timeout.
- Full sizing (`cmp/size_full2.py`; ruling 2026-12-18). The own time (max over units-fork, -head, -fork2, -head2)
  replaces tmax.json. Only c0000's 20 modules have own times; the rest use tmax.json, 60 s for the 63 untimed modules,
  and the fuzz floors. The worst full chunk is c0001: 1203 s x 2.1 = 2526 s, under 01:00:00 with 1.43x margin. The
  full total is 51,312 s per side. c0000 by own times is 277.9 s, against a tmax-based estimate of 1211 s.
- The full requests come from the existing freezes through `b5_request_part.sh` KIND=full, chunks c0001-c0043 (43).
  Their config hashes and bundles equal the approved pilots'. Resources are as frozen: 1 CPU, 2000 MB, 01:00:00,
  max_core_hours 89 per campaign. I did not re-run block 5.

### units-head2-redo (collected 2026-12-21) and the complete comparison
- 8645933 (one chunk; sacct): hpa-wn24, 04:56:14Z to 05:05:42Z, COMPLETED, exit 0. Elapsed 568 s, MaxRSS 301 MB.
  36/36 modules OK, 0 timed out.
- Content scan (`cmp/scan.py`): 0 problems (36 module logs, 2 JSON files, empty Slurm logs).
- Drain rule. Every units-fork2 and units-head2 chunk node (wn05, wn06, wn08, wn24) and the redo node (wn24) had no
  `sinfo -R` reason and no `sacctmgr show event` since 2026-12-18 at 06:14Z and 06:27Z. That covers the fulls'
  windows, which closed by 05:01:49Z.
  The redo's window (chunk end 05:05:42Z) closed at 07:05:42Z. The recheck at 07:06:00Z found no reason and no event
  on wn05, wn06, wn08 or wn24, all in state mix. No chunk is suspect.
- Redo vs units-fork2, through `units-head2-redo.map.json` (`cmp/compare_redo.py`; it asserts the map's item ranges
  against the units-head2 manifest and units2.list). c0041 is redo items 0-19 and c0043 is items 20-35. All 36
  modules are identical in test count and status line. The race trio (test_constant_literals, test_check_layering,
  test_g4sim_digi_packaging_scan) passed on both sides: 3, 47 and 3 tests OK. No one-sided timeout.
- **Complete FORK vs HEAD comparison, all 908 modules.** This is the old c0000 (32; units-fork vs units-head)
  together with units-fork2 (876) against units-head2 (840 clean) plus units-head2-redo (36). 906 modules are
  identical in test count, status line and failing test ids. 2 differ, both explained:
  - tests.core.test_simulator_inference: 12 tests at FORK, 17 at HEAD. These are the 5 new ComponentsMoved tests.
  - tests.contracts.test_tool_contract: test_cli_runs hit its 120 s wall-clock timeout at FORK only (wn24 under load).
    The login-node rerun passed on both sides (FORK 99.4 s, HEAD 80.2 s).
  The HEAD side has no failure. The static checks match except for the three detail differences the diff explains.
- The coordinator closes units-head2 and units-head2-redo, and the other compared campaigns, in the ledger.

### Step 10: readers-final (step-8 review R-12, 2026-12-21)
- After 1f25ec314 only this record changes (`git diff --name-only 00ea9687b HEAD` gives only
  docs/dev/hep-statistics-plan/FUP4-R3B.md). So the step-10 readers are the readers of this record, plus the
  whole-tree scanners.
- Grep before freezing:
  - `grep -rnE 'hep-statistics-plan'` over every .py in the plugin, outside `studies/` and `jobs/`: the only file
    reads are of R4.md (test_python_api, test_step0_decision_tree, test_applicability_contracts, test_step0_robust).
    The other hits are docstrings or comments. No module reads FUP4-R3B.md by name.
  - Every test module with a `glob`/`rglob`/`os.walk`/`git ls-files` over .md or `*`: their roots are skills/,
    references, docs/*.md (not recursive), examples, temporary folders or adapter folders. The exceptions are the
    whole-tree scanners already on UNC-4's valreaders.list: test_batch_privacy, test_handoffs,
    test_check_packaging_size, test_identity_and_versions, test_cr_propagation, test_scifix_advisories and the
    reference_links modules. test_coupled_backgrounds_m4 globs only **/*.json, and the record is .md.
- List (`$HUB/.hepstats/FUP4-R3B/readers-final.list`, 43 modules, ONE chunk): test_batch_privacy, plus the rest of
  UNC-4's valreaders.list. It includes every module the reviewer named to keep: test_acts_tracking,
  test_calo_records, test_photon_likelihood_records, docs.dev.cr-propagation.test_workflow_check,
  test_check_layering, test_check_instruction_text, test_g4sim_digi_packaging_scan, test_reference_inventory and
  test_reference_soft_budget. The race trio (test_constant_literals, test_check_layering,
  test_g4sim_digi_packaging_scan) is together at the end of the chunk; test_constant_literals is added for that.
- Left out, with reasons:
  - Run on the login node at 1f25ec314 by the step-8 reviewer, 78 tests OK
    (`$HUB/.hepstats/tmp/review-fup4-r3b/step10_readers.txt`). The final commit has the same files as 1f25ec314
    apart from this record, so these results stand: test_handoffs, test_check_packaging_size, the three
    reference_links modules (skills, hep_detector, hep_measurement), test_check_retired_names, test_doc_consistency,
    test_documented_output_claims and test_shipped_links. check_packaging (0 findings), test_simulator_inference and
    test_simcal_engine (30 OK) were also run there.
  - test_pyproject and test_subprocess_timeouts: they read test files, and no test file changes after 1f25ec314
    (reviewer: may exclude).
  - test_run_required_backends: `docs/evidence/sci-fixes.json` is unchanged since FORK (reviewer: may exclude).
- Sizing (`readers-final.sizing.txt`): every module has an own time (max over this package's units campaigns), so
  tmax.json is not used. Total 1197.1 s; x 2.1 = 2514 s, under 01:00:00 with 1.43x margin. It is a single chunk at
  the S6 pilot values (1 CPU, 2000 MB, 01:00:00), so it is its own pilot (2026-12-07 ruling), KIND=full, throttle 1.
- Freeze: block 5 with MODE=modules at this record commit (the final one), then add_exclude_v3.sh (hpa-wn07,
  hpa-wn23), using `prep-readers.sh`. Requests: FUP4-R3B-readers-final-23 is the plain block-5 request and is
  superseded; FUP4-R3B-readers-final-24 is the request to approve. Their hashes are in `requests.jsonl` and
  `resume.json`.
- Result (collected 2026-12-21). 8653582_0 (sacct): hpa-wn24, 07:43:18Z to 08:03:38Z, COMPLETED, exit 0. Elapsed
  1220 s, MaxRSS 393 MB. 43/43 modules OK, 0 timed out.
- Content scan (`cmp/scan.py`): 0 problems.
- Drain rule. At 09:29Z hpa-wn24 had no `sinfo -R` reason and no `sacctmgr show event` since 2026-12-18. The window
  closes at **10:03:38Z** and is PENDING until then; the orchestrator rechecks it. A ceph drain of wn24 before
  10:03:38Z would make the chunk suspect, and it would then be redone as a new campaign.
- Comparison (`cmp/compare_readers.py`). Each of the 43 modules was compared with its HEAD-side units result at
  00ea9687b: units-head2 for 33, units-head2-redo for 9, the old units-head c0000 for 4. All 43 are identical in test
  count, status line and failing test ids: no new failure. The race trio ran together and passed with no race:
  test_constant_literals 3 OK, test_check_layering 47 OK, test_g4sim_digi_packaging_scan 3 OK.
- Step 10 is complete. readers-final, together with the reviewer's login-node results at 1f25ec314, covers the
  readers of the only file changed after the code (this record).

## Independent review
- Step 8 (orchestrator's fresh-context reviewer, at 1f25ec314): ACCEPT-COND. Findings:
  `$HUB/.hepstats/tmp/review-fup4-r3b/findings.md`. R-1 to R-3, R-6 to R-9 and R-11 are INFO; R-5 is LOW and already
  recorded.
- Conditions handled:
  - R-4: recorded under Open issues, no code change.
  - R-10: recorded under Open issues and Design.
  - R-12: the readers-final campaign above. 43/43 OK and identical to the HEAD units results. Met; only the drain
    window is pending until 10:03:38Z.
- All three conditions (R-4, R-10, R-12) are met.

## Open issues
- (Recorded, step-8 review R-4, LOW; no code change) Stale docstrings and comments still name the old core/simcal
  paths. Correct them when the aliases are removed:
  1. `core/simulator_inference/__init__.py` line 2: "the components design, emulator, likelihood, fit, closure and
     pooling (implemented in core/simcal, ...". likelihood, fit and closure are now implemented in
     core/simulator_inference.
  2. `skills/hep-statistics/scripts/propagation_fit.py` lines 144, 148 and 3295 name `core.simcal.closure`. This is a
     valid alias path, and it was left unchanged on purpose so that the script's `--help` output stays byte-identical
     (Design).
  3. `tests/core/test_sample_covariance.py` line 4: "the Hartlap factor equal to core/simcal/likelihood.py
     bootstrap_report_factor". The file is now `core/simulator_inference/likelihood.py`; the test imports the new path.
- (Recorded, step-8 review R-10, LOW) CORE_VERSION 2.6.0 is **shared with FUP4-DOM1**: both packages bump 2.5.0 to
  2.6.0 for the next release (user decision 3). At merge, keep 2.6.0 and both CHANGELOG bullets. The orchestrator
  does this at block 3.
- (Decided, A4 #14, 2026-12-20) Full sizing of units-fork/units-head c0001-c0028. Under the 2026-12-18 ruling the worst
  chunk needs 6934 s against the frozen 01:00:00 (Full sizing above). Options:
  (a) RECOMMENDED: allow R3b's measured times (r3b-times.json: the same 908 modules on R3b's units campaigns,
      2026-12-17; they balanced the approved freeze) for modules without an own time, as a recorded exception for this
      package. c0000 calibrates them (own 311.4 s vs 372.8 s estimated); worst slice 372.8 x 2.1 = 783 s, 4.6x margin
      under 01:00:00. Then write FUP4-R3B-units-fork-15 and -units-head-16 (KIND=full, c0001-c0028) with
      b5_request_part.sh from the existing freezes; resources and max_core_hours (59 each) as frozen.
  (b) Follow the ruling as written: close units-fork/units-head after c0000 (its evidence stays valid), freeze new
      campaigns with a re-chunked list (about 2x the chunks, so that the tmax-based worst chunk x 2.1 is under
      02:00:00/1.2) at 02:00:00, pilot then full. About 2 more approval rounds, and the requested core-hours roughly
      double.
  (c) Full at 01:00:00 against the tmax-based estimate: not allowed (the worst chunk does not fit).
  DECIDED 2026-12-20 by the coordinator: option (b) (Ruling and new units campaigns, above).
- (Recorded, user decision 1) Remaining spec deviation: §4 R3 asks to extract all six components. design, emulator
  and pooling stay in `core/simcal/`, because they depend on simcal workflow modules (Current state check).
- (Recorded) The simcal harnesses `tests/core/simcal_phase*.py` keep the old import paths. They print the
  DeprecationWarning when they run, and their `FILES` provenance lists hash the alias files, not the moved code. When
  the aliases are removed (a later, announced change), they need the simcal author's approval for an edit (A71 kind).
- (Recorded) MOD-5 (`core/stats/nonparametric.py` -> `core/simcal/vmodel_infer.py`) and UNC-1
  (`core/stats/sample_covariance.py` -> `core/simulator_inference/likelihood.py`) upward-layer follow-ups stay open
  (decision 4).
- (Recorded) CORE_VERSION 2.6.0 is shared with FUP4-DOM1 (decision 3): at block 3, the second merge keeps 2.6.0 and
  keeps both CHANGELOG bullets.

## Resume
- Done: steps 3-10 (code 55e0394d0, 582b9e952, 00ea9687b). Every campaign is compared, the step-7 checks pass, the
  step-8 conditions are met, and the step-10 readers-final is 43/43 OK.
- Remaining for the orchestrator: recheck the hpa-wn24 drain window after 10:03:38Z; close readers-final and the
  other compared campaigns in the ledger; integration (FUP4-DOM1 first; keep CORE_VERSION 2.6.0 and both CHANGELOG
  bullets).
