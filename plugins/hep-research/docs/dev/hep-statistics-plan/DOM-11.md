# DOM-11 Connect the PDF and EFT tools to the general engines

- Spec: Part B §6.8 DOM-11 (A5.2 row 4.1, P3, layer L5, goal G; depends on R1b, R6b, MOD-2); builds on §3.3
  (model-spec), §3.5-§3.6 (applicability, ledger), §3.8, §5, §6.4 MOD-2 (morphing), §7.1; T3 depends on it (§7.7)
- Branch / FORK: hepstats/dom-11 / 49f2c40a0d01636cfde552c9b0c545a2eccc91de (main at the 0.81.0 release merge, PR #482)
- Status: ready for step 8 (independent review). Steps 2-7 done: static and targeted-module campaigns at FORK and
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
    the core ones and is imported by `intervals.py`, `model_comparison.py`, `uncertainty_breakdown.py` loaders.
- Differences from the spec's "Current state":
  - "pdf_reweighting.py and hessian_profiling.py are tested": true for both; pdf_reweighting is already declared and
    robust (T2), so for it DOM-11 only adds the refused-run ledger.
  - Correctness condition "keep the existing N_eff, Kish ESS and linearity checks, moved into applicability
    declarations": N_eff is already declared (T2); the linearity check exists only as a reported number (moved into a
    declaration here, `linearity`); Kish ESS is reported, not checked, in pdf_reweighting.py. There is no Kish check to
    move; adding one would add a warning to existing outputs, against the acceptance (outputs identical apart from the
    ledger). Recorded here; Kish ESS stays a reported quantity. Not a scope-changing premise (no A4 #6 stop).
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

## Step 0 default tools

## Test timings and optional modules
- tests.skills.hep_statistics.test_dom11_engines: 50 s (login node, lrun). No pyhf or ROOT module.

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

Superseded before submission: DOM-11-static-fork-1, -static-head-3, -units-fork-5, -units-head-7, -units-head-9, -units-fork-10 (written before the 8-node exclusion was reapplied; same bundles).

## Open issues
- eft_scan.py reports a missing NumPy/SciPy as exit 2 `rejected` (core/status.py says 3); unchanged (an existing
  output; A4 #8). Suggest a separate fix package if wanted.
- Kish ESS stays a reported quantity in pdf_reweighting.py (see Current state check); a declared Kish condition
  would add warnings to existing outputs.
- VALIDATION.md evidence section: step 9 (after the review).
