# DOM-11 Connect the PDF and EFT tools to the general engines

- Spec: Part B §6.8 DOM-11 (A5.2 row 4.1, P3, layer L5, goal G; depends on R1b, R6b, MOD-2); builds on §3.3
  (model-spec), §3.5-§3.6 (applicability, ledger), §3.8, §5, §6.4 MOD-2 (morphing), §7.1; T3 depends on it (§7.7)
- Branch / FORK: hepstats/dom-11 / 49f2c40a0d01636cfde552c9b0c545a2eccc91de (main at the 0.81.0 release merge, PR #482)
- Status: DONE (ready for merge into integration): step 8 review round 1 handled, step 9 done, step 10 passed at
  3acfb97ac (units-final and static-final equal FORK apart from the new tests; Verification). Steps 2-7 done: static and targeted-module campaigns at FORK and
  HEAD compared (Verification); code and docs at 87bf97e36, plus the test registry fix d87a9d67f found by units-head.

## Current state check
- Search commands: `rg -n 'pdf_reweighting|hessian_profiling|eft_scan' -g '!release-manifests/*'`;
  `rg -n 'model_spec|register_adapter|MODEL_SPEC_ID' skills core`; `rg -n 'eft_scan_input|_eft_input|quadratic_basis'`;
  `rg -n 'eft_truncation|pdf_uncertainty' skills/*/references`; `rg -in 'kish' skills/hep-statistics/scripts`;
  `ls contracts/tool_contracts`; the R6 table `core/stats/applicability_table.json`; capability-matrix rows 187, 250,
  309 and the Applicability declarations table.
- Existing implementations found:
  - `skills/hep-statistics/scripts/pdf_reweighting.py` (hep-statistics; Step 0 fallback in SKILL.md line 33): already
    migrated by T2 (contract `pdf_reweighting.json`, operation `reweight`: `minimum-replicas`,
    `covariance-positive-definite` refuse, `effective-replicas` / `effective-replicas-user-threshold` warn), robust
    (capability-matrix Robust table #7, T2-F1 four-part set). Kish ESS is reported (`kish_ess`, line 159 at FORK)
    but never checked. Refused runs printed no ledger (the refusals are raised in `run()` before `_apply`).
  - `skills/hep-statistics/scripts/hessian_profiling.py`: no contract, no applicability, no ledger. The docstring says
    "a large value warns that the linear approximation may not hold", but the code only reports
    `linearity_max_relative_asymmetry` and never warns.
  - `skills/hep-statistics/scripts/eft_scan.py` (EXPERIMENTAL, capability-matrix row 187, `docs/evidence/statistics/
    capabilities.json` id eft-scans): no contract, no ledger, no core import; NumPy/SciPy missing is exit 2.
  - MOD-2 (`syst_templates.py morph --method quadratic`, lines 1062-1163 at FORK): `quadratic_basis` and `_eft_input`
    already print `eft_scan_input` = {b, I, Q} with the c1 c2 term split over Q_12 and Q_21; MOD-2.md line 53:
    "`eft_scan.py` is unchanged (DOM-11 owns the shared interface)".
  - hep-theory: `eft_truncation.py` (X = X_SM + sum (C/Lambda^2) A + sum_{i<=j} (C_i C_j / Lambda^4) B_ij, an
    off-diagonal B once) and `pdf_uncertainty.py` (member combination by error type). Neither is an inference tool.
  - model-spec adapter pattern (R1b): a tool registers `register_adapter(ID, factory)` at import
    (`covariance_fit.py`, `tail_extrapolation.py`, `modulation_series_fit.py`); `core/stats/model_adapters.py` holds
    the core ones and is imported by the `intervals.py` and `uncertainty_breakdown.py` loaders; at FORK
    `model_comparison.load_model` did not import it (review should-fix 1: an eft-quadratic document was rejected as
    "not registered"); DOM-11 adds the import (Design).
- Differences from the spec's "Current state":
  - "pdf_reweighting.py and hessian_profiling.py are tested": true for both; pdf_reweighting is already declared and
    robust (T2), so for it DOM-11 only adds the refused-run ledger.
  - Correctness condition "keep the existing N_eff, Kish ESS and linearity checks, moved into applicability
    declarations": N_eff is already declared (T2); the linearity check exists only as a reported number (moved into a
    declaration here, `linearity`); pdf_reweighting.py only reports `kish_ess` and never checks it (grepped at FORK),
    so there is no existing Kish check to move: the spec's premise is false for Kish. Kish ESS stays a reported
    quantity; a Kish warn condition is an open option for a later package (Open issues). Not a scope-changing premise
    (no A4 #6 stop). The acceptance "outputs identical apart from the new ledger fields" is judged with Q6 covering
    the `warnings` entries of the new warn conditions (§3.5: a fired warn is a ledger item and its warning).
  - The task message says the PDF and EFT tools belong to other skills: the three tools are hep-statistics scripts
    (skills/hep-statistics/scripts); the other-skill tools are hep-theory's `eft_truncation.py` and
    `pdf_uncertainty.py`. DOM-11 changes neither (no R5b move): it converts `eft_truncation.py` inputs in a
    hep-statistics helper and appends one paragraph to hep-theory's `smeft-and-eft.md` (Q4).

## Scope
Narrowed as follows (option (b) of A3 step 4):
- eft_scan.py and hessian_profiling.py: applicability declarations and ledger (new tool contracts), `--applicability`;
  model-spec adapters `eft-quadratic` and `hessian-profiling`.
- pdf_reweighting.py: declarations exist (T2); add the ledger to refused runs. No model-spec adapter: a replica set
  is a sample of predictions indexed by replica, not a parametric likelihood in continuous parameters, so there is
  nothing for the engines (intervals, model comparison, uncertainty breakdown) to bind; the per-replica chi2 is the
  tool's method and stays (no rewrite).
- Shared interface with MOD-2: the quadratic form is defined once in `core/stats/eft_quadratic.py`; syst_templates'
  producer `_eft_input` calls it, eft_scan.py reads the same form unchanged, the adapter binds it for the engines,
  and hep-theory `eft_truncation.py` inputs convert to it.
- eft_scan.py stays EXPERIMENTAL (the spec does not ask to change its grade). hessian_profiling.py gets a
  Capabilities row graded tested-in-declared-environment (four-part set below).
- Not done: a published-set PDF benchmark (T3, needs downloading a public set: A4 #10); NumPy/SciPy missing in
  eft_scan.py stays exit 2 (changing it to 3 would change an existing output, A4 #8; recorded under Open issues).

## Design
- Files added: `core/stats/eft_quadratic.py` (helper, no CLI, standard library: `validate`, `expected`, `nll`,
  `magnitude`, `from_morphing_basis`, `from_truncation_bins`, `model_spec_document`, adapter `eft-quadratic`
  registered at import); `contracts/tool_contracts/hessian_profiling.json` (operation `profile`),
  `contracts/tool_contracts/eft_scan.json` (operation `scan`); tests `tests/skills/hep_statistics/test_dom11_engines.py`,
  `dom11_cases.py` (30 fixed CLI cases), `dom11_golden.json` (their outputs written at FORK, before any tool edit).
- Files changed: `hessian_profiling.py` (`--applicability`, ledger, refusal conditions named on `ProfError`,
  `linearity_check_value`, adapter `hessian-profiling` + `model_spec_document`); `eft_scan.py` (`--applicability`,
  ledger, exit 3 when the declaration is missing; scan() unchanged); `pdf_reweighting.py` (refused-run ledger);
  `syst_templates.py` (`_eft_input` delegates; same values); `core/stats/model_adapters.py` (imports eft_quadratic);
  `core/stats/applicability_table.json` (regenerated); registries `HELPERS` (test_core_stats_guide), `NO_CLI`
  (test_cli_input_fuzz), `core/OWNERS.json` modules.stats.files; docs: CHANGELOG Unreleased, capability-matrix (two
  declaration rows, two Capabilities rows), `core-stats-commands.md` (adapters bullet), `pdf-fit-statistics.md`,
  hep-theory `smeft-and-eft.md` (append, Q4); generated `docs/reference-inventory.*`, `tools/skill_scripts.json`.
- Interfaces:
  - Quadratic form: {"b": [nbins], "I": [k][nbins], "Q": [k][k][nbins]}, k = 1 or 2,
    nu(c) = b + sum_k c_k I_k + sum_kl c_k c_l Q_kl over ordered pairs; a once-counted cross term B_kl enters as
    Q_kl = Q_lk = B_kl / 2. Domain: +inf when any nu <= 0 (eft_scan.py's rule, also for an empty bin).
  - Adapter `eft-quadratic`: family binned-poisson, form in `metadata.provenance.eft_quadratic`, data block
    `observed`, one poi per coefficient, constants theta-free-dropped (ln n!), generator plug-in, python-random.
  - Adapter `hessian-profiling`: family gaussian-chi2, input set in `metadata.provenance.hessian_profiling_input`,
    data block `data`, parameters w_1..w_K (nuisance), -ln L(w) = [chi2_new(w) + sum_k (tbar_k w_k)^2] / 2 (the
    tool's B and a); minimum w_min with -ln L = (chi2_after + P) / 2; no generator.
- Applicability conditions (on_fail):
  - hessian-profiling / `profile`: `hessian-set` (refuse), `covariance-positive-definite` (refuse),
    `eigenvector-pairs` (refuse) in the order profile() reaches them (a refused run's ledger passes the earlier ones
    and fails the one that refused); `linearity` (warn, threshold [Proposal] 0.1, overridable; value = the reported
    heuristic with asymmetries at <= 64 machine epsilons of the member magnitude set to zero, so rounding alone never
    fires it, CI lesson 1). Shared: none apply (no test, no toys, no sidedness choice).
  - quadratic-grid-scan / `scan`: `poisson-domain` (reject; the existing ValueError text is kept, the ledger records
    pass on success), `allowed-set-inside-grid` (warn), `wilks-regular-allowed-set` (warn: more than one Wilks
    interval (1D) or joint component (2D) without a toy belt; in 1D `--toys` makes it pass, the belt being the
    reference per the module docstring). No calibrate: making disconnected scans `incomplete` would change existing
    exit codes (A4 #8). Shared: davies no (every coefficient identified at every tested point), ensemble-consistency
    no (no nuisances: every ensemble kind draws the same toys), flip-flopping no (likelihood-ratio ordered sets).
  - pdf_reweighting / `reweight`: unchanged declarations; refused runs carry the ledger (`minimum-replicas`,
    `covariance-positive-definite`); the undeclared refusals (a Hessian set, Hessian replicas without the flag or
    with NNPDF weights) keep their old output.
- model_comparison.py (should-fix 1): `load_model` now imports `core.stats.model_adapters` (as `intervals.load_model`
  does), so `information-criteria`, `lrt`, `non-nested` and `cross-validation` bind the core adapters, eft-quadratic
  included. Previously valid inputs are unaffected: the 56 model_comparison invocations of test_model_comparison
  replayed as separate processes through the FORK script and the HEAD script give identical exit codes and stdout.
- Ledger items: as above, `source: applicability:<method>`; a fired warn adds a top-level `warnings` list (new in
  hessian_profiling.py and eft_scan.py outputs; additive output change, Q6, CHANGELOG).
- Test plan (four-part set §7.1, fast tier, ≤ 60 s module; no study, no prereg: no acceptance criterion needs toys):
  oracle (R1 adapter agreement with the tools; closed-form profile interval via `intervals.py`; conversions);
  coverage (Hessian profiled uncertainty under the prior ensemble, 3000 toys, δ of §7.1); negative (refusals with
  ledger, rejections without, non-overridable overrides rejected, rounding-level asymmetry); label and ledger
  (result_artifact → validate_artifact → publication gate summary; declarations equal the contracts; tool_contract
  check with the --help check). Acceptance (outputs identical) by the golden comparison.

## Verification
- Baseline (login node, lrun, at FORK before any edit): `$HUB/.hepstats/DOM-11/baseline/units-login.txt`: 9 modules
  (test_pdf_reweighting, test_hessian_profiling, test_eft_scan, test_syst_templates, test_model_spec,
  test_step0_robust, test_applicability_contracts, test_core_stats_guide, test_statistics_evidence): 142 tests OK,
  1 skip. The static check and the full targeted-module list run as campaigns (brief "Parallelism"): pending.
- Output identity (acceptance): the 30 cases of `dom11_cases.py` were run at FORK (worktree unchanged, 16:58 local)
  into `dom11_golden.json` (also `$HUB/.hepstats/DOM-11/fork-outputs.json`). At HEAD every case has the same exit
  code and, after removing the new `assumption_ledger` (where FORK had none) and the new `warnings` of a declared
  warn condition, the same JSON byte for byte on this host (`json.dumps(sort_keys=True)` equal for all 30; the
  committed test allows a relative 1e-9 for other BLAS builds). New warnings only in eft-1d-coarse, eft-2d
  (wilks-regular-allowed-set), eft-1d-domain, eft-1d-edge (allowed-set-inside-grid), eft-2d-edge (both) and
  hp-non-linear (linearity). The five pdf_reweighting ok cases keep their T2 ledger unchanged.
- Tests: `tests.skills.hep_statistics.test_dom11_engines` 22 OK (50 s under lrun; OutputsUnchanged 37 s,
  HessianCoverage 2 s, EftQuadraticForm 7 s). Measured values: intervals.py profile on the eft-quadratic model
  (b 10, I 2, Q 0.1, n 12, 68.27%): mu_hat and both ends within 3.1e-8 of the closed form; R1 ΔNLL agreement at every
  7th grid point of M1 and M2; Hessian prior-ensemble coverage within δ of 0.6827 and 0.95 (seed 20261216, not a
  study seed; fast tier, no acceptance claim).
- Targeted modules on the login node at HEAD (`$HUB/.hepstats/DOM-11/after/units-login.txt`): the baseline 9 plus
  test_dom11_engines, test_applicability_tools, test_shipped_links, test_reference_soft_budget,
  test_documented_output_claims, test_capability_map, test_model_spec_contract, test_check_ownership: 257 tests OK,
  1 skip (216 s).
- Step-7 checks (login node): ruff `core contracts` and mypy (lintenv, 223 files) clean; check_layering ok;
  check_wiring --since FORK pass; check_instruction_text 0 findings; check_routing_static ok; check_naming --base
  BASE_COMMIT no new findings; capability_map --check, reference_inventory --check (after regeneration; soft-budget
  warnings unchanged in kind: core-stats-commands.md was already over 24 KB at FORK, 183,284 → 184,204 B),
  skill_scripts --check (regenerated), build_applicability_table --check, insert_interpreter_guard --check ok;
  append-only CHANGELOG/VALIDATION ok; path-join check ok; sci-fixes.json untouched (no signed-off entry changed);
  `contracts/tool_contract.py` on both new contracts passes (in the test, with the --help check).
- Full checks: static-fork/static-head and units-fork/units-head campaigns (Batch runs). Module list rule (brief
  "Module lists"): `modlist2.py` (copy of the FIX-SHAPE-LIMIT-FIT approver version, `$HUB/.hepstats/tmp/DOM-11/`),
  class 1 names of changed files, class 2 import closures reaching a changed .py or a reader of a changed data file
  (applicability.py reads applicability_table.json: rule (a) of 2026-12-08, about 670 modules), class 3 whole-tree
  scanners and globs, help runners, the fixed list (brief class-3 list, UNC-4 valreaders.list, and
  tests.core.test_intervals_studies). Result: 770 modules at HEAD (51 class 1, 671 class 2, 35 globs, 9 help runners,
  4 fixed), 769 at FORK (test_dom11_engines does not exist there). Exclusions: 177 modules
  (`modlist2.excluded.tsv`): registered hyphenated profile tests (covered by the static profile-tests checks,
  ruling 2026-12-07) and "no edge"; every excluded module was grepped for the changed names, applicability,
  model_spec, intervals, `import_module(`, `run_path` and `spec_from_file_location`: the hits are pyhf's own
  `pyhf.infer.intervals` (test_nuisance_interpolation, test_pyhf_counting, test_pyhf_shape), a docstring
  (test_robust: imports core.stats.robust only), t08_scenarios via import_module (calo fixtures, no edge) and
  registered profiles. Chunks balanced by recorded timings (28 chunks of 28, estimated max 604 s).
- Static (2026-12-16, both on hpa-wn19; `records/c0000/*/check-run-*.json`): static-head equals static-fork check
  by check: 33 checks, 31 pass, 2 skip (claude-plugin-validate, codex-plugin-load: tool absent on the node) on both
  sides, no failure. `sinfo -R` at 19:30Z, within 2 h of the runs (18:13-18:34Z): no drain event on hpa-wn19
  (drained: hpa-wn05, hpa-wn17, hpa-wn10, all excluded or not used).
- Units pilots c0000 (hpa-wn19, 18:39Z and 18:50Z): 28/28 modules OK on both sides, 25 s and 24 s wall, max RSS 50
  and 52 MB. The chunk holds test_partial_pooling (601 s in the recorded timings, 11 s here), so recorded timings
  overstate this node's run time; for c0001-c0027 the recorded estimate is 531-604 s per chunk. RES kept at 1 CPU,
  2000 MB, 1 h (the S6 pilot resources). Correction: with the node factor 2.1 the 604 s estimate is about 1270 s,
  so the planned time headroom was about 2.8x (not 6x); memory had about 40x over the pilot's RSS for modules
  heavier than the pilot's (pyhf, torch); within the short partition. Actual (sacct): units-fork job 8465217,
  c0001-c0027 elapsed 26-545 s (sum 7894 s), max MaxRSS 806 MB; units-head job 8466404, 32-582 s (sum 7978 s), max
  MaxRSS 802 MB; all on hpa-wn19, one attempt per chunk.
- Units comparison (all 28 chunks per side; per-module logs under `records/c*/run-*/`): FORK 769 modules, 13,607
  tests; HEAD 770 modules, 13,629 tests. Same module set apart from test_dom11_engines (HEAD only, 22 OK, chunk
  c0009); every common module has the same test count on both sides. tests.core.test_intervals_studies: 11 OK at
  FORK and at HEAD (c0002). skills.hep-computing.assets.event-display.test_page runs 0 tests on both sides (the
  runner counts it as failed in c0007 on both; unchanged). Status differences, two modules, both OK at FORK:
  - tests.contracts.test_reconstruction_old_recipes (c0021) FAILED at HEAD: the two new tool contracts were not
    classified (18 != 16 old contracts). A DOM-11 omission, fixed in d87a9d67f (LATER_CONTRACTS, as every earlier
    hep-statistics contract); after the fix 4 OK (login node, lrun, 49 s). The fix touches only that test file, so
    no other module's result can change; not rerun in batch.
  - tests.skills.hep_computing.test_executor_b2 (c0024) FAILED at HEAD in one test:
    test_a_child_that_stops_short_of_its_acknowledgements_is_bounded ("acknowledged 0 of 2 within 2 s" where 1 of 2
    is expected): the patched 2-s spawn-acknowledgement bound expired before a child `python -c` printed its first
    line, a timing effect of node load; the child script imports nothing DOM-11 changed. Rerun at HEAD (login node,
    lrun): 31 OK, 2 skipped (144 s). Not a DOM-11 regression.
- Chunk records (both sides, all logs): no NUL bytes, none truncated (every module log ends with the unittest
  summary), no "Failed to find font".
- Drain ruling (2026-12-09, two hours): every chunk ran on hpa-wn19. `sinfo -R` and `sacctmgr show event` at
  23:07Z: no event on hpa-wn19 since the campaigns started (events on 2026-12-16: hpa-wn05 04:53Z, hpa-wn17 05:34Z,
  hpa-wn10 17:14Z and 19:21Z, all excluded). The window after the last chunk (22:50:12Z) closes
  2026-12-17T00:50:12Z: not yet closed at the time of writing; recheck before relying on the result.

## Independent review
Round 1 (step 8, 2026-12-16): fresh-context reviewer on FORK 49f2c40a0 .. a0ea0cb11 (findings saved by the
orchestrating agent at `$HUB/.hepstats/tmp/review-dom11/findings.md`): 0 blocking, 2 should-fix, 14 notes. The
reviewer reran test_dom11_engines, test_reconstruction_old_recipes, test_eft_scan, test_hessian_profiling and
test_pdf_reweighting (42 OK) and the 30 cases with the FORK scripts. Handling (orchestrator decisions of 2026-12-16):
- S1 (should-fix) model_comparison.py did not bind eft-quadratic although the record, the CHANGELOG and the
  eft_scan.py docstring said it did: fixed. `load_model` imports `core.stats.model_adapters`; new test
  `EftQuadraticForm.test_model_comparison_binds_the_adapter` (information-criteria on a quadratic and a linear-only
  eft-quadratic document, as a separate process; each -ln L minimum equals the bounded minimum of
  eft_quadratic.nll within 1e-7, k = 1, ΔAIC = 2 ΔNLL) fails before the fix ("adapter 'eft-quadratic' is not
  registered", exit 2) and passes after. No existing output changes: the 56 invocations of test_model_comparison
  replayed through the FORK and HEAD scripts give identical exit codes (0, 1, 2, 3 among them) and stdout. The four
  statements are now true; CHANGELOG has an added line for the fix.
- S2 (should-fix) Kish argued inconsistently with the new warnings: fixed in Current state check (only the valid
  justification kept: kish_ess is reported, never checked, so nothing to move; acceptance judged with Q6 covering the
  warn-condition warnings); a Kish warn condition is listed as an open option (Open issues), not added.
- N3, N5, N6 (confirmations: closed-form interval, coverage on further seeds, 30-case identity): no action.
- N4 (hessian adapter magnitude uses r^2): recorded as minor (Open issues).
- N7 from_truncation_bins accepted inputs eft_truncation.py refuses (an off-diagonal term without
  cross_term_convention): fixed; `_check_truncation_input` applies eft_truncation.evaluate's rules (required fields,
  convention strings, operator list, Lambda, x_sm, linear and quadratic keys and values, a pair given twice, the
  cross-term convention, the flag fraction, points); new test
  `test_truncation_conversion_refuses_what_eft_truncation_refuses` (15 inputs: each refused by both, exit 1 or 2 from
  eft_truncation.py; the base input accepted by both). The duplicated evaluation (NumPy in eft_scan.py, pure Python
  here) stays, tied by the R1 test.
- N8 the linearity reason named the reported value but the check uses the rounding-floored value: fixed (contract
  reason names `linearity_check_value` and the 64-epsilon floor); applicability table regenerated.
- N9 (pdf_reweighting's Hessian-set refusals without a declared condition, older): open item for a later package.
- N10 (targeted list missed test_reconstruction_old_recipes): it was missing from the login-node list; the batch
  list had it (units-head c0021 found the failure). The step-10 list is rebuilt at the new HEAD and checked to hold
  every test that names tool_contracts, the applicability table, model_comparison, eft_truncation, the edited
  references, the capability matrix, OWNERS.json or the generated registries (62 modules, all in the list).
- N11 (test_executor_b2 timing failure unrelated): agreed; no action.
- N12 pdf-fit-statistics.md "both scripts" after three bullets: fixed (names `pdf_reweighting.py` and
  `hessian_profiling.py`).
- N13 the hessian-profiling adapter is registered only by importing hessian_profiling.py: documented in its module
  docstring and core-stats-commands.md (not a core adapter; `model_spec.py check` and `intervals.py` report it as not
  registered; no poi, no generator).
- N14 silent clipping: the eft-quadratic generator now refuses a point with an expected count <= 0 (EnsembleError,
  new test `test_generator_refuses_counts_outside_the_domain`); eft_scan.py's older toy-belt `np.clip` is left and
  recorded (Open issues).
- N15 (2-D wilks condition counts only joint components): open item for a later package.
- N16 (scope and campaign evidence consistent; drain window to 00:50Z): no action; the window is rechecked below.

Review-fix verification (login node, lrun, uncommitted tree before the fix commit; `$HUB/.hepstats/DOM-11/after2/`):
test_dom11_engines, test_model_comparison, test_hessian_profiling, test_eft_scan, test_pdf_reweighting,
test_reconstruction_old_recipes, test_applicability_contracts, test_core_stats_guide, test_shipped_links,
test_reference_soft_budget, test_documented_output_claims, test_model_spec: 161 tests OK, 1 skip (430 s); ruff
`core contracts`, mypy (223 files) clean; reference_inventory, skill_scripts (regenerated), capability_map,
interpreter guard, build_applicability_table `--check`, check_layering, check_instruction_text,
check_routing_static, check_wiring --since FORK pass. Step 9 (A3.1): SKILL.md and references name every script
(no new script); `eft_quadratic.py` in core-stats-commands.md and HELPERS; registries (NO_CLI, OWNERS) done in the
first commit; capability-matrix rows added; `docs/capability-map.json` unchanged (`pdf-reweighting-and-profiling` is
already state tool, v1; `eft-global-fits` stays none); README counts unchanged (check_wiring); CHANGELOG entries
under Unreleased; VALIDATION section HEPSTATS-DOM11 appended; no sci-fix entry (no wrong published number: the
missing linearity warning and the missing model_comparison binding add output that was absent; recorded as Q6
additive changes). VALIDATION readers (the 33 test modules that read VALIDATION.md; login node, lrun): 889 + 4
modules' tests, one failure, `tests.adapters.test_g4sim_digi_assess` WithBinary (projected saving -0.85 core
minutes, measured on the loaded login node; the module passed in units-fork and units-head and reads no DOM-11
file's content that changed it); it is in the step-10 units list.

Step 10 at 3acfb97ac (`$HUB/.hepstats/DOM-11/final/step7.txt`, 00:11Z): ruff `core contracts`, mypy (223 files),
the generator `--check`s, check_layering, check_instruction_text, check_routing_static, check_wiring --since FORK,
check_naming --base BASE_COMMIT (no new findings) all exit 0; append-only CHANGELOG/VALIDATION (+32, +35, 0
deletions), path-join and sci-fixes unchanged. Module list rebuilt by modlist2.py at 3acfb97ac: the same 770
modules as units-head (none added, none removed; model_comparison readers test_model_comparison and
test_cli_robustness, test_reconstruction_old_recipes and the 62 registry scanners included), so the FORK list (769)
and its results (units-fork-12, static-fork-2) stay valid; only HEAD-side requests are new: static-final and
units-final (all 28 chunks as one full request: the same list, chunking and resources as units-head, whose pilot
and 27 full chunks ran at most 582 s and 806 MB).

## Step 0 default tools

Step-10 batch result (2026-12-17; per-module logs under `$HUB/.hepstats/jobs/DOM-11/units-final/records/`):
- units-final (770 modules, 13,632 tests) against units-fork (769, 13,607): the same modules apart from
  test_dom11_engines (HEAD only, 25 OK); every common module has the same status and test count (no difference).
  Against units-head: test_reconstruction_old_recipes FAILED -> 4 OK (the fix), test_executor_b2 FAILED -> 31 OK
  (the timing failure did not recur), test_dom11_engines 22 -> 25 tests; nothing else differs.
  test_model_comparison: 30 tests, as on both earlier sides (the new model_comparison test is in test_dom11_engines).
  test_intervals_studies 11 OK (c0002). test_g4sim_digi_assess (failed on the loaded login node): 29 OK (c0003).
  test_constant_literals (c0004, 3 OK) and test_g4sim_digi_packaging_scan (c0007, 3 OK) both passed, so no race.
  skills.hep-computing.assets.event-display.test_page runs 0 tests, as on both earlier sides.
- static-final: 31 pass, 2 skip (claude-plugin-validate, codex-plugin-load), 0 fail, equal check by check to
  static-fork and static-head.
- Records: no NUL bytes, every module log has its "Ran" line and a final OK/FAILED/NO TESTS RAN line, no "Failed to
  find font"; one attempt per chunk.
- Drain ruling (two hours): every chunk of every DOM-11 campaign ran on hpa-wn19. `sinfo -R` and `sacctmgr show
  event` at 2026-12-17T03:19Z: no event on hpa-wn19 (events: hpa-wn05, hpa-wn10, hpa-wn17, all excluded). Windows:
  units-fork closed 2026-12-17T00:31:12Z and units-head 00:50:12Z with no event; static-final closes 03:23:27Z and
  units-final 03:53:27Z (open at the time of writing; recheck hpa-wn19 after them).

## Test timings and optional modules
- tests.skills.hep_statistics.test_dom11_engines: 56 s after the review fixes (25 tests; 50 s for 22 before), login
  node, lrun. No pyhf or ROOT module.

## Deferred metamorphic tests
None (P3 item; no metamorphic test required).

## What DOM-11 provides for T3
- L5 PDF benchmark candidates on the shared engines: `hessian_profiling.py` (now declared, ledger, model-spec
  adapter, Capabilities row tested-in-declared-environment; T3 must still bring it to robust with §7.2-§7.4 tests
  before `benchmarked`) and `pdf_reweighting.py` (already robust, T2). §7.7 row "Nuclear physics and PDFs" asks for
  a reproduction of the reweighting of a public PDF set: T3 supplies the set (network download, A4 #10) and the
  pre-registered tolerances; `dom11_cases.py` shows the CLI shapes to feed.
- L5 EFT: `eft_scan.py` stays experimental; the `eft-quadratic` adapter lets T3 run intervals.py / model_comparison.py
  on an EFT model, and `from_truncation_bins` takes hep-theory `eft_truncation.py` inputs, but it is not a benchmark
  candidate until graded.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-11-static-fork-2 | full | 49f2c40a0 | static-fork (check, static layout, 8 CPU, 16000 MB, 2 h; 8-node exclusion; config a26641e4f700, bundle ab822dd9f1d8) | submitted | 8451273 | COMPLETED (436 s, max RSS 1836 MB; hpa-wn19) | 0.97 | yes | 31 pass, 2 skip, 0 fail |
| DOM-11-static-head-4 | full | 38e8b49ef | static-head (same; config 31c115dee062, bundle 117cff6680e0) | submitted | 8451863 | COMPLETED (430 s, max RSS 2339 MB; hpa-wn19) | 0.96 | yes | 31 pass, 2 skip, 0 fail; equal to static-fork check by check |
| DOM-11-units-fork-6 | pilot (c0000 of 28) | 49f2c40a0 | units-fork (769 modules, 28 chunks of 28 balanced by recorded timings, 1 CPU, 2000 MB, 1 h, throttle 12, 8-node exclusion; config 2f8d397b0348, bundle 6e5d68dac01e) | submitted | 8452372 | COMPLETED (28 s, max RSS 50 MB; hpa-wn19) | 0.01 | yes | 28/28 modules OK |
| DOM-11-units-head-8 | pilot (c0000 of 28) | 38e8b49ef | units-head (770 modules, same; config 93dd0d122933, bundle 2492094facf9) | submitted | 8452793 | COMPLETED (27 s, max RSS 52 MB; hpa-wn19) | 0.01 | yes | 28/28 modules OK |
| DOM-11-units-fork-12 | full (c0001-c0027) | 49f2c40a0 | units-fork (same config 2f8d397b0348, bundle 6e5d68dac01e; RES 1 CPU, 2000 MB, 1 h kept, see Full checks) | submitted | 8465217 | 27 COMPLETED (26-545 s, max RSS 806 MB; hpa-wn19) | 2.19 | yes | 741 modules: all OK apart from event-display test_page (0 tests, as at HEAD) |
| DOM-11-units-head-11 | full (c0001-c0027) | 38e8b49ef | units-head (same config 93dd0d122933, bundle 2492094facf9; same RES) | submitted | 8466404 | 27 COMPLETED (32-582 s, max RSS 802 MB; hpa-wn19) | 2.22 | yes | as FORK plus test_dom11_engines OK; test_reconstruction_old_recipes FAILED (fixed in d87a9d67f), test_executor_b2 timing failure (rerun OK) |
| DOM-11-static-final-14 | full | 3acfb97ac | static-final (check, static layout, 8 CPU, 16000 MB, 2 h; 8-node exclusion; config 28e508f87085, bundle 803aabdbd21a) | submitted | 8475974 | COMPLETED (473 s, max RSS 2395 MB; hpa-wn19) | 1.05 | yes | 31 pass, 2 skip, 0 fail; equal to static-fork and static-head check by check |
| DOM-11-units-final-16 | full (c0000-c0027) | 3acfb97ac | units-final (770 modules, the units-head order, 28 chunks of 28, 1 CPU, 2000 MB, 1 h, throttle 12, 8-node exclusion; config 059b72694a9d, bundle 1565ac9af205) | submitted | 8477446 | 28 COMPLETED (29-615 s, max RSS 691 MB; hpa-wn19) | 2.33 | yes | 769 OK + event-display test_page (0 tests, as at FORK); equal to units-fork apart from test_dom11_engines |

Superseded before submission: DOM-11-static-fork-1, -static-head-3, -units-fork-5, -units-head-7, -units-head-9, -units-fork-10, -static-final-13, -units-final-15 (written before the 8-node exclusion was reapplied; same bundles).

## Open issues
- Drain windows of static-final (03:23:27Z) and units-final (03:53:27Z) on 2026-12-17 were open when the record
  was written: recheck hpa-wn19 after them.
- eft_scan.py reports a missing NumPy/SciPy as exit 2 `rejected` (core/status.py says 3); unchanged (an existing
  output; A4 #8). Suggest a separate fix package if wanted.
- Open option for a later package: a Kish ESS warn condition in pdf_reweighting.py (it is only reported now).
- Later package (review note 9, older): pdf_reweighting.py's Hessian-set refusals (a Hessian set, Hessian replicas
  without the flag or with NNPDF weights) have no declared condition, so their refused output carries no ledger.
- Later package (review note 15): eft_scan.py's `wilks-regular-allowed-set` counts only the joint components in 2-D
  (not the 1-D profiles of the 2-D scan).
- Minor (review note 4): the hessian-profiling adapter's magnitude M uses r^2, small near the minimum; numerically
  irrelevant for the R1 tolerance (about 2e-14).
- eft_scan.py's toy belt still clips expected counts at zero (`np.clip`, older code, review note 14); the new
  eft-quadratic generator refuses instead.
