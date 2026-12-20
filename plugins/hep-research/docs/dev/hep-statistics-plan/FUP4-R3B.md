# FUP4-R3B Move the remaining simulator-inference components out of core/simcal (gate-4 follow-up)

- Spec: Part B §4 R3 (Deliverables: extract "the domain-independent components of `core/simcal/`" into
  `core/simulator_inference/`); Appendix C (`core/simulator_inference/`, L4); A4 #6, #8; gate-4 open item "R3b spec
  deviation: only the engine interface moved to core/simulator_inference; six components stay in core/simcal"
  (`$HUB/.hepstats/tmp/gate4-eval/gate4-eval-9a53e877a.md`, Open items); R3b.md Open issues (options a, b', b, c).
- Progress row: "R3b option (b'): move the six remaining components from core/simcal to core/simulator_inference
  (admission recorded)".
- Branch / FORK: hepstats/fup4-r3b / faaeaa6149ca81abed0bc85e006909e581ceab05 (integration after FUP4-LAYER and
  FUP4-REUSE; main 0.82.0 cb5eef14f).
- Status: stopped at step 3, A4 #6 (the premise does not hold; the scope needs a design decision). No code changed, no
  campaign prepared.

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

## Open issues
- **A4 #6 (and #8 for options C and D): which components move?** Options:
  - **A. Move {likelihood, fit, closure}** to `core/simulator_inference/`, and keep a `sys.modules` alias at each
    `core/simcal` path. design, emulator and pooling stay in core/simcal as workflow modules, which is recorded as the
    remaining spec deviation (they are not domain-independent). This is the self-contained version of (b'): R3b.md's
    (b') leaves the reverse import closure -> core/simcal/fit. Every importer keeps working. Internal callers would be
    re-pointed (core/simcal/pooling.py, vmodel_infer.py, engine.py, sample_covariance.py, propagation_fit.py, tests
    where useful). Bit identity is checkable: the code is unchanged and only the module path moves. **Recommended.**
  - **B. Move all six unchanged.** `core/simulator_inference/{design,emulator,pooling}` would import
    `core.simcal.{chain,linear,identify,validate,use,toys_linear}`, which is a two-way dependency between the packages
    and contradicts the spec's "domain-independent". Not recommended.
  - **C. Move all six and split** their simcal-workflow functions (design's contract/plan functions, emulator's
    `design`/`_names`/`v_data_unc`, pooling's gate and segmented-linear helpers) into core/simcal modules. This
    rewrites simcal module contents (A4 #8, large-scale rename) and needs per-function shims. Bit identity can be
    shown, but the change and review are large (5145 lines across the six plus their 56+ readers).
  - **D. Keep R3b's state** (option a): close the gate-4 item as a confirmed spec deviation with no code change.
- **Shim policy (needed for A or C; there is no rule for module paths):** the proposal is a `sys.modules` alias, as
  R3b's `engine.py`. It keeps module identity, so patches and `is` checks still work, and it emits one
  `DeprecationWarning` naming the new path when imported by the old path. In-tree callers are re-pointed so normal
  runs give no warning. The alias stays for at least one release, as the skill-name rule. The proposal would be added
  to maintenance.md. The alternative, a plain re-export module, would break the old path's patch targets and identity.
- **CORE_VERSION (needed for A or C):** with aliases every old import path keeps working and new paths are added, so
  the change is additive: a minor bump (2.5.0 to 2.6.0, or the next free minor if FUP4-DOM1 takes 2.6.0 first)
  under CHANGELOG Unreleased and LATER_CONTRACTS. The brief's post-phase-4 section says a CORE_VERSION change still
  stops (A4), so this needs approval with the option. The tool contract `simcal_engine.json` is unchanged under A.
- **Admission of `core/simulator_inference/`** (R3b.md Open issues): not confirmed in any record I found. Options A-C
  enlarge the package, so confirm it with the option.
- Other skills' files: under A, none. The importers are hep-statistics' (core/simcal, core/simulator_inference,
  core/stats, skills/hep-statistics, tests). `tools/layering_handoffs.json` (FUP4-LAYER) would re-point the
  sample_covariance handoff. Under C, `adapters/geant4/assets/g4sim_simcal_eval.py` and `g4sim_map_patterns.py`
  (hep-computing adapter, core/simcal consumers) would need checking.

## Resume
- After the decision: under A, write tests first that pin the alias identity, the warning and the moved modules'
  symbols. Then do the git mv and aliases, re-point callers, and update OWNERS (both purposes), the layering handoff,
  references/simcal.md, the generated inventories, skill_scripts.json, CHANGELOG, VALIDATION and CORE_VERSION.
  Then run step 7: static-fork, units-fork, static-head and units-head in one WAITING_APPROVAL. The units list needs
  every module whose import closure reaches the three moved files, plus the brief's whole-tree scanners. Bit-identity
  evidence comes from the outputs of test_simcal_{fit,likelihood,closure,pooling,engine} and test_simulator_inference,
  and from the simcal scripts' outputs, compared FORK vs HEAD.
