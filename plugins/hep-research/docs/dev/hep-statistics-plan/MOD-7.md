# MOD-7 Statistical treatment of data-driven backgrounds

- Spec: Part B §6.4 MOD-7 (A5.2 row 3.3, P1, goals C; dependencies R1b, TST-1, SEL-3, all merged); rules: §3.5-§3.8
  (applicability, ledger, guards, vocabularies), §4 R2 (R1 approximation rule), §7.1-§7.3
- Branch / FORK: hepstats/mod-7 / aa2455991ea60a27bce8a5ca19b59a936102668f (hepstats/integration; the branch was
  created at 4fb4f67f7 and fast-forwarded to aa2455991 before any commit, FORK file updated)
- Status: in progress (step 7: the seven approved requests ran 2026-12-12 05:22-05:56Z, pilots valid; WAITING_APPROVAL
  of the full requests MOD-7-units-fork-38, -units-head4-40 and -bias-coverage3-42)

## Current state check
- Search commands (worktree at FORK): `rg -n -i -l 'abcd|fake.factor|matrix.method|sideband.subtract|transfer.factor|non-?closure|kappa'`
  over the plugin (docs/dev, CHANGELOG, VALIDATION, routing cases excluded); `rg -n -i 'abcd|fake.factor|matrix.method|sideband'`
  over skills, core, adapters, examples and the capability matrix; `rg -n 'on.off|li_ma' skills/hep-statistics/scripts`.
- Existing implementations found:
  - hep-measurement `references/backgrounds.md` (65 lines at FORK): "ABCD" (A = BC/D under independence, kappa =
    AD/(BC) "when justified", "A small or zero D invalidates simple ratio propagation", subtracted estimates are not
    Poisson), "Fake factors and matrix methods" (f/(1-f), conditioning of the inversion), "Sidebands and data-driven
    shapes" (propagate covariance and finite control statistics). As the spec says.
  - SR/CR joint likelihoods: `statistical_model.json`, `adapters/pyhf-combine/assets/model_card.py`,
    `backend_comparison.py` (with `signal_contamination`). Not ABCD-specific. As the spec says.
  - Sideband plus transfer factor in examples only: `examples/collider-angular/run.py` (TF x sideband, closure and toy
    closure), `examples/ams-flux-ratio/run.py` (charge sideband, TF, validation band). No tool.
  - ON/OFF: `skills/hep-statistics/scripts/li_ma_significance.py` (Li & Ma eq. 17, exact conditional and toy
    p-values; no interval for s, no alpha uncertainty). Reused as the oracle of `on-off`.
  - SEL-3 `cutflow_factorization.py`: the 2x2 odds ratio of two cuts is kappa when the cuts are the ABCD axes; its
    `load`, `Selection` and `table_of` are reused by `kappa --cutflow` (import by path, as it loads efficiency.py).
  - No ABCD, kappa, matrix-method or fake-factor tool anywhere (the "kappa" hits are simcal/geant4 identifiers).
- Differences from the spec's "Current state": none.

## Scope
(a) As specified, in one new skill script `skills/hep-statistics/scripts/data_driven_background.py` (standard library;
`kappa --cutflow` needs NumPy and SciPy through `cutflow_factorization.py`) with tool contract
`contracts/tool_contracts/data_driven_background.json` (1.2.0, applicability on all six operations; no schema,
vocabulary, CONTRACTS_VERSION or CORE_VERSION change). The statistical practice goes into hep-measurement's
`backgrounds.md` as an appended section (pre-approved Q4: appends and links in other skills' references);
hep-statistics only links to it (command reference section, skill-scripts line, README line).
- Narrowed: one signal region and one set of four ABCD regions per run (no binned ABCD, no extra non-ABCD background
  components with their own nuisances in the regions); single-object matrix method and fake factor (multi-object
  inclusion-exclusion is described in backgrounds.md, not implemented); the two-sideband shape term is the
  linear-minus-flat difference. Intervals are profile-likelihood (Wilks); their coverage at the study's counts is
  evidence from the study, and below 10 counts the tool warns (asymptotic-counts).

## Design
Operations of `data_driven_background.py` (likelihoods: Poisson terms, log-normal constraints for kappa, alpha,
fake factor and prompt yield, binomial for efficiency counts; every interval is -2 Delta ln L = z^2 at --cl, default
0.6827, found by a one-dimensional search over the target (bracketing, Brent, Illinois root finding) with every
nuisance profiled by `core/stats/fit_diagnostics.py newton_fit`; the verdicts of the nuisance fits at the estimate and
at both endpoints are reported and decide `fit-converged`):
- `abcd`: lambda_X = mu s_X + b_X, b_A = kappa b_B b_C / b_D, kappa = K exp(R theta), theta ~ N(0, 1); nuisances ln
  b_B, ln b_C, ln b_D, theta. Output mu (estimate, interval, sqrt(q0) with sign, profiled yields) and the
  region-by-region subtraction (n_A - K n_B n_C / n_D) / s_A with its delta-method error, for comparison. Blinded
  (`--counts blind,nB,nC,nD`): target b_A with b_D = kappa b_B b_C / b_A at the assumed `--blind-mu` (default 0).
- `kappa`: from a yields file (counts or sumw/sumw2) or a cutflow/1 event table (`--pair X:Y`, A = both pass):
  kappa, Var(ln kappa) = sum S_c / W_c^2, interval exp(+-z sigma); Fisher exact (stdlib, scipy's relative tolerance)
  for counts, Wald on ln kappa for weights; `detectable_deviation` = exp((z_(1-level/2) + z_0.8) sigma_log); output
  `for_abcd` and `extra_systematic_indicated` with the statement that the test only decides the extra systematic.
- `transfer`: alpha given, geometric (w_SR / w_CR), from two sidebands (linear density fitted exactly to the two counts,
  coefficients c_L, c_R; flat alternative; |linear - flat| is the shape term) or MC (W_SR / W_CR with its MC statistics);
  variance alpha^2 n_CR (or c_L^2 n_L + c_R^2 n_R) plus components; Garwood statistical interval up to 500 counts;
  with `--n-sr` the Gaussian signal or, below 10 counts, the routed `on-off` with alpha = b_SR / n_CR and the total
  relative transfer uncertainty as its log-normal width.
- `on-off`: n_on ~ Poisson(s + alpha b), n_off ~ Poisson(b), alpha exact or log-normal; s with its interval and
  sqrt(q0) (equals Li & Ma eq. 17 for exact alpha).
- `matrix-method`: traditional f ((r - 1) N_T + r N_L) / (r - f) with event weights and the delta-method error;
  likelihood with nu_r maximized in closed form (largest root of a quadratic, clamped at 0), r and f on logit scale
  with Gaussian (value, sigma) or binomial (K/N) constraints; target f nu_f >= 0 (primary estimate).
- `fake-factor`: traditional F (N - p); likelihood N ~ Poisson(t / F + p) with F log-normal or from counts T, A
  (Poisson T ~ F a, A ~ a), p log-normal; target t >= 0 (primary estimate).
- Applicability (contract; thresholds `[Proposal]`, overridable, never code constants): `abcd` kappa-uncertainty
  (reject), signal-contamination (declared check `no-signal-contamination`, warn; does not apply when contamination is
  in the model), control-regions-nonempty (refuse), asymptotic-counts (10, warn), estimate-nonnegative (warn),
  fit-converged (fail); `kappa` kappa-defined (fail), independence-test-power (1.25, warn); `transfer` shape-term
  (warn), estimate-nonnegative (warn), gaussian-counts (10, route to on-off), signal-nonnegative (warn); `on-off`
  asymptotic-counts, estimate-nonnegative, fit-converged; `matrix-method` efficiencies-ordered (reject),
  efficiency-separation (0.1, warn), estimate-nonnegative, asymptotic-counts, fit-converged; `fake-factor`
  fake-factor-uncertainty (reject), estimate-nonnegative, asymptotic-counts, fit-converged. Shared conditions: none
  applies (no extremum over a parameter undefined under H0, no toys, no sidedness choice). Validated range: counts
  1e9 (not overridable). The remaining code constants are numerical-search tolerances (REL_TOL, Q_TOL, MAX_EXPAND,
  FISHER_RTOL), the 80% power at which `detectable_deviation` is stated (a definition, reported with the value) and
  GARWOOD_MAX (where the exact interval is summed), not decision thresholds.
- Ledger: every condition through `core.stats.applicability.Context`; the routed transfer run carries the origin's
  ledger (with the method-switched item) followed by on-off's.
- Shared-file appends (one block or line each): `core/stats/applicability_table.json` (regenerated, one entry block),
  `docs/capability-matrix.md` (one Capabilities row after the last row; six rows at the end of "Applicability
  declarations"), `docs/capability-map.json` (MOD-7 at the end of fits-and-limits items; `capability-map.md`
  regenerated), `CHANGELOG.md` (entry under Unreleased), `tests/contracts/test_reconstruction_old_recipes.py` (one
  LATER_CONTRACTS line), `tests/skills/test_cli_robustness.py` (one MISSING_FILE_ARGS line),
  `skills/hep-statistics/references/skill-scripts.md` (one line before the last bullet), `core-stats-commands.md`
  (Contents item 37 and a section at the end), `skills/hep-statistics/README.md` (one script line; the count
  sixty-three -> sixty-four is an edit of an existing line), `skills/hep-measurement/references/backgrounds.md` (a
  section at the end), `tools/skill_scripts.json` and `docs/reference-inventory.*` (regenerated).
- Not edited: SKILL.md, core-stats-guide.md (no load-budget use), `core/OWNERS.json` (no new core module),
  `tools/module_timings.json`, `tools/optional_modules.json`.

## Verification
- Baseline: static and units campaigns at FORK (below, `## Batch runs`).
- Tests (`tests/skills/hep_statistics/test_data_driven_background.py`, 33 tests, about 1.5 s on the login node):
  oracles (saturated ABCD solution; endpoints at -2 Delta ln L = z^2; blinded interval half-width = z sigma_delta
  within 1% at 4e4 counts; ON/OFF significance = `li_ma_significance.py` to 1e-6 and interval against a closed-form
  profile; matrix-method likelihood = inversion = direct 2x2 solve inside the physical region; nu_r maximizer;
  fake factor F (N - p); kappa and sigma_log from counts and weights; Fisher exact = SciPy for four tables; kappa =
  `cutflow_factorization.py` odds ratio on the synthetic cutflow asset; linear sidebands exact on a linear density;
  MC transfer factor; Garwood = chi2 quantiles), negative benchmarks (kappa without uncertainty rejected; empty
  control refused; negative mu reported negative with a warning; low counts warned; missing contamination warned;
  zero kappa cell failed; low-power kappa test warned; r <= f rejected; close efficiencies warned with a negative
  inversion and the likelihood on its bound 0; fake factor without uncertainty rejected and a negative traditional
  estimate kept negative; low counts routed to on-off; ten malformed inputs rejected), ledger (threshold override
  recorded; ledger through `result_artifact.py`, `validate_artifact` and the publication gate summary; contract =
  generated table, `tool_contract.check` pass), metamorphic (ABCD axis swap B <-> C with their signal yields leaves
  mu and the interval unchanged; kappa invariant under the axis swap and inverted under a pass/fail flip with the same
  Fisher p-value). `tests/skills/hep_statistics/test_data_driven_background_study.py` (fast tier of the study script,
  seed 999).
- Login node (lrun, 2026-12-12, before the code commit 01486eed2): the two new modules OK (33 and 4 tests); targeted
  set `test_core_stats_guide`, `test_reconstruction_old_recipes`, `test_applicability_contracts`, `test_capability_map`,
  `test_shipped_links`, `test_documented_output_claims`, `test_reference_links`, `test_skill_resources`,
  `test_doc_consistency`, `test_routing_tables`, `test_python_compat`, `tests.core.test_applicability_tools`,
  `tests.core.test_intervals_studies`: 178 tests OK (1 skip). Static: check_naming --base BASE_COMMIT pass (four new
  findings DDB, `test`, li/ma fixed before the commit), check_wiring --since FORK, check_layering,
  check_instruction_text, reference_inventory --check, capability_map --check, build_applicability_table --check,
  skill_scripts --check, insert_interpreter_guard --check, measure_entrypoints --no-cli, check_routing_static,
  tool_contract.py on the new contract, append-only CHANGELOG/VALIDATION and path-join checks: all pass.
- Targeted modules (brief rule, `$HUB/.hepstats/T2/modlist2.py` copied to `$HUB/.hepstats/MOD-7/`, FORK..3f4d314a9,
  fixed list `$HUB/.hepstats/T2/fixed.list`): 738 modules (`modlist2.tsv`: class1 36, class2 654, class3 glob 33,
  iterates-skills 2, fixed 4, help-runner 9; class 2 includes the about 270 closures of applicability.py because the
  table was regenerated, and `tests.core.test_intervals_studies`). `tests.adapters.test_batch_privacy` runs alone
  (batch-privacy campaigns). units-head 737, units-fork 735 (without the two new modules). 176 excluded
  (`modlist2.excluded.tsv`): 66 registered-profile tests (static campaigns' profile-tests check) and 110 "no edge";
  every excluded module was grepped for the changed names and for sys.path.insert/import_module/run_path/
  spec_from_file_location (`excluded_dyn.txt`, 121 hits): the hits are generic sys.path insertions of the plugin root
  (resolved by the list rule), profile `test_missing_dependency` run_path of their own scripts, the geometry-cases gate
  scripts and `tests.adapters.test_calo_scenarios` (calo assets), and `tests.core.test_robust` (the word
  "applicability" in its docstring; robust.py does not import applicability.py); none reaches a changed file.
- Chunking (orchestrator rule): per-module MAX over approver-SEL-3c, -SEL-2b, -SEL-3d, -UNC-2-final tmax.json,
  approver-multi-0611/tmax_corrected.json, approver-SEL-4-e/tmax.json, every .summ under `$HUB/.hepstats` outside
  tmp and module_timings.json (`$HUB/.hepstats/MOD-7/tmax.json`, 868 modules, built by MOD-2's `tmax_build.py`);
  modules absent from it estimated at 30 s (the four poisson_bootstrap/cutflow_compare modules and the new ones,
  measured 2 s); `order_max.py` (MOD-2): 23 modules per chunk, at most one module over 300 s per chunk (31 such
  modules), worst chunk 1431 s (head) / 1437 s (fork), 1 CPU, 2000 MB, 1 h, throttle 12.
- Collection 2026-12-12 08:30Z (A9.6, suspect-chunk rule): all seven chunks COMPLETED, exit 0 (sacct): static-fork
  8362568_0 (hpa-wn05, 05:31:52-05:39:43, 471 s, 2591 MB), static-head4 8363253_0 (hpa-wn15, -05:55:32, 445 s),
  batch-privacy-fork 8362563_0 and -head4 8362561_0 (hpa-wn15, 183 s and 164 s), units-fork c0000 8363252_0 (hpa-wn15,
  360 s, 130 MB), units-head4 c0000 8362564_0 (hpa-wn15, 417 s, 268 MB), bias-coverage3 c0000 8363250_0 (hpa-wn05,
  166 s, 45 MB). Scan (`scan_campaign.py` plus a grep for timeouts): no NUL byte, no truncated log, no timeout, no
  font error. `sacctmgr show event` for hpa-wn05 and hpa-wn15 since 2026-12-12 00:00Z: none; `sinfo -R` lists only the
  earlier drains (wn01, 12, 13, 16, 17, 21, 22, 24, 30, 32); every 2-h window closed by 07:55:32Z; none overlaps 12-11
  07:20-07:50Z. No chunk is suspect.
  - static-head4 equals static-fork check by check (29 pass, 2 skip, 1 fail): the fail is `packaging_scan`,
    size-statement-drift of the plugin README (62.3 MB stated, 70.5 MB at FORK, 70.6 MB at HEAD), the known
    integration-wide condition (the orchestrator updates that line).
  - batch-privacy fork and head fail identically: `test_planted_account_fails_the_packaging_check` asserts a clean
    packaging check first and meets the same README drift (6145 vs 6155 files scanned); equal on both sides, closed.
  - units pilots: 23 of 23 modules OK on each side.
  - Study pilot (only run and failure counts and timing read): 500 runs per coverage test, 0 failed in every test,
    bias tests 0 failed; 166 s for 500 items (0.33 CPU-s per item).
- Full requests frozen as the latest request of each campaign, with the pilot's list, chunking, configuration and
  bundle (configuration hash equal to the pilot's: the plain block-5 requests -37, -39, -41 are superseded by the
  8-node exclusion requests), resources 1 CPU, 2000 MB, 1 h kept (pilots 417 s and 268 MB at most for units, 166 s and
  45 MB for the study; worst estimated units chunk 1437 s): units-fork-38 (c0001-c0031, throttle 12, config
  ff0bc7ba2e7e, bundle e64d32d79834), units-head4-40 (c0001-c0032, throttle 12, config 4ee5fd1242a4, bundle
  7e187da9a58e), bias-coverage3-42 (c0001-c0007, throttle 7, config f06bd18a0184, bundle 1c43496aca81).
- Collection 2026-12-12 11:04Z of the full runs (closed by block 7): units-fork-38 (job 8365021, hpa-wn14 and wn15),
  units-head4-40 (job 8365034, wn11, 14, 15, 18, 20), bias-coverage3-42 (job 8365056, wn18, wn20): 70 array tasks
  COMPLETED. Scan: no NUL; the only "truncated" flags are the event-display `test_page` ("NO TESTS RAN", both sides);
  the timeout text in `test_t04_evaluation_tasks` is that test's own subject (TimedOutIsIncomplete flake). No drain
  event on wn05, 11, 14, 15, 18, 20 since 2026-12-12 00:00Z; last ends 10:01:28Z, so the 2-h windows close by
  12:01:28Z (rechecked before the readers campaign; recheck at its collection).
- FORK/HEAD (`$HUB/.hepstats/MOD-7/compare_units.txt`): FORK 735 modules, 731 OK; HEAD 737, 731 OK; the two new
  modules OK. Not OK alike: test_python_api (same failing test), test_run_all_checks, test_check_packaging_size
  (README size drift), test_page. HEAD only, known flakes outside MOD-7: test_t04_evaluation_tasks TimedOutIsIncomplete,
  test_g4sim_digi_assess saving_core_minutes -0.047 (timing). Static and batch-privacy equal (above).
- Study verdict (committed script at ca8c0b57f in the run worktree, prereg v3, merged sha256 9550eea8ac96): **pass**,
  no inconclusive reason. Coverage 0.6857, 0.6807, 0.6860, 0.6805, 0.6757, 0.6827 (main), 0.6865, 0.6693 (low count)
  against 0.6527; bias A0 -0.0285 (bound 0.1226), A1 -0.1042 (bound 0.1350), control -0.3598 rejected (requirement
  0.157); 0 failed in every test. Details: VALIDATION HEPSTATS-MOD7. Grade raised to tested.
- Review r4 (ACCEPT-CONDITIONAL, no B; `$HUB/.hepstats/tmp/review-MOD-7-r4/review-r4.md`): C1 the A1 bias statement
  corrected (within tau + z sigma_comb, -0.104 slightly beyond tau 0.1) in CHANGELOG, matrix row and VALIDATION; N3 study
  environment; N4 grid wording; N5 duplicates named; C2/N1/N2 below. Docs commit 6a01f6fff; append-only against
  aa2455991 and 4fb4f67f7 (CHANGELOG 42/0 and 182/0, VALIDATION 85/0 and 472/0).
- Full checks: step-10 campaigns at the docs commit 6a01f6fff (first prepared at 3b24c1779 (changed since ca8c0b57f: CHANGELOG, VALIDATION,
  capability-matrix, reference-inventory, backgrounds.md, core-stats-commands.md and this record; no code):
  static-final (check, static layout), batch-privacy-final (test_batch_privacy alone) and readers-final.
  - Readers rule (real readers only, core-hour budget): modlist2 FORK=ca8c0b57f..3b24c1779 class 1 (36 modules that
    name a changed file), the step-10 fixed set (handoffs, packaging size, reference inventory and soft budget,
    pyproject, subprocess timeouts, documented claims, shipped links, doc consistency, reference links, the VALIDATION
    readers acts_tracking, calo_records, photon_likelihood_records and docs.dev.cr-propagation.test_workflow_check,
    validation volumes, skill resources, capability map, routing tables, hep-measurement reference links, no-bytecode,
    the two MOD-7 modules), UNC-4's `valreaders.list`, and (review r4 C2) three readers the first list missed:
    `tests.routing.test_theory_routing` and `tests.tools.test_skill_scripts` (whole-tree readers of skill references and
    scripts) and `tests.skills.hep_measurement.test_cosmic_ray_flux` (reads hep-measurement references): 74 modules
    (`$HUB/.hepstats/MOD-7/readers.list`). Left out with reasons: 612 of modlist2's 638 class-2 modules (26 are in the
    set through the fixed list; the rest reach a changed file only through modules that mention its name in a
    docstring or constant, for example bc-usine `run.py` and `extract_names.py`, which read none of them), the class-3
    globs over `spec_from_file_location`, `run_path` and `tool_contracts` (no script or contract changed) and the help
    runners (no script changed).
  - Approver rejection of readers-final2-54 (2026-12-12): `tests.skills.hep_computing.test_extract_names` was missing:
    its `test_n16_reads_the_plugin_vocabulary` calls `extract_n16(ROOT, ["."])`, and `core/naming/extract.py`
    (`walk()`, `TextIndex`) reads every .md, .json and .py of the plugin, the changed docs included. Added (MAX 155 s):
    75 modules (`$HUB/.hepstats/MOD-7/readers2.list`), new campaign readers-final3. Exclusion reasoning extended:
    besides the static readers, a module is a reader when it calls a helper that walks the plugin tree
    (`walk()`, `files_of()`, `extract_n*(ROOT, ...)`, `copytree(ROOT)`, `TextIndex` and the like) and opens what it
    finds; such helpers read every changed file whatever its name. The approver's tree-walk survey
    (`$HUB/.hepstats/tmp/approver-MOD-7-final/treewalk.txt`) found no other gap: the other tree walkers in it are
    either already in the set or walk only .py files or folders without a changed file. Chunks of 19 (4 chunks):
    1392, 1387, 1386 and 1381 s estimated, at most one module over 300 s per chunk; argparse proof
    `$HUB/.hepstats/MOD-7/argparse_proof_final3.txt` (75 unique modules equal to the list, test_extract_names
    included, nothing unparsed).
  - Collection 2026-12-12 13:21Z: static-final2 (8365379), batch-privacy-final2 (8365380) and the readers-final3 pilot
    (8365413) COMPLETED on hpa-wn15, ended 12:24:31, 12:27:09 and 12:49:41Z. Scan: no NUL, truncation or timeout. No
    drain event on wn15 since 12-12 00:00Z (windows close by 14:49:41Z; recheck at the next collection). static-final2
    equals static-fork check by check; batch-privacy-final2 fails exactly as at FORK (README size drift); readers pilot
    19 of 19 OK.
  - Collection 2026-12-12 15:01Z: readers-final3-58 (job 8365480, c0001-c0003, hpa-wn15, ended 13:50:20-13:54:28Z, max
    419 s, 1113 MB) COMPLETED; scan clean (no NUL, truncation or timeout). No drain event on wn15 since 12-12 00:00Z and
    none in `sinfo -R`: the pilot window (to 14:49:41Z) closed clean; the full windows close by 15:54:28Z (recheck at
    integration). readers-final3 against units-head4 module by module: 75 modules, 74 OK; the one not OK,
    `test_check_packaging_size`, fails alike in units-fork and units-head4 (README size drift); the only status
    difference is `test_g4sim_digi_assess`, failed in units-head4 (timing flake) and OK here. No new failure.
  - At the run worktree of 6a01f6fff: `tools/skill_scripts.py --check` up to date, `tools/reference_inventory.py
    --check` pass.
  - Block-3 notes (integration 43a575292, MOD-3 merged): files touched on both sides: CHANGELOG.md, VALIDATION.md,
    core/stats/applicability_table.json (regenerate), docs/capability-map.json and .md (MOD-7 and MOD-3 both append
    to fits-and-limits items; regenerate the .md), docs/capability-matrix.md, docs/reference-inventory.* (regenerate),
    skills/hep-statistics/README.md (script count: integration says sixty-four after MOD-3, MOD-7 also changed
    sixty-three to sixty-four, so the merged count is sixty-five), core-stats-commands.md (Contents 37 is MOD-3's
    background_functions; MOD-7's entry becomes 38), skill-scripts.md, test_reconstruction_old_recipes.py,
    test_cli_robustness.py, tools/skill_scripts.json (regenerate).
  - Timing: per-module MAX over every `tmax*.json` under `$HUB/.hepstats/tmp` (44 files, the newest approver-SEL-5-fulls
    and approver-MOD-3-final2 included), every `.summ` outside tmp and module_timings.json, with the three killed:600 s
    placeholders dropped, also their copies in derived tables (review r4 N1, `tmax_all.py` fixed): test_acts_track_outputs
    235, test_simcal_phase5_gates 25, test_calibration_solver 87 s, as the reviewer's table; otherwise identical
    (`$HUB/.hepstats/MOD-7/tmax.final.json`, 866 modules). The two MOD-7 modules are absent, estimated at 30 s (measured
    4.4 and 6.2 s). Chunks of 19 (4 chunks): 1354, 1350, 1350 and 1337 s estimated, at most one module over 300 s per
    chunk (test_cr_propagation 602, test_no_bytecode 358, test_modulation_series_fit_t2 328 s), each under 1 h.

## Independent review
- r1 (2026-12-12, `$HUB/.hepstats/tmp/review-MOD-7-r1/review-r1.md`): REJECT, two B findings in the profile engine.
  Fixed after r1 (code commit in the step after 3f4d314a9; regression tests in `ReviewR1Regressions` of
  `test_data_driven_background.py`, 45 tests with the study module, OK):
  - B1 (wrong ok endpoints): `_endpoint` is a true Illinois regula falsi (the value of an end kept twice is halved),
    returns the best point and `converged`; `profile_estimate` re-evaluates -2 Delta ln L at each crossing endpoint and
    fails `fit-converged` unless it equals z^2 within ENDPOINT_Q_TOL 1e-3 (numerical, not a decision threshold), and
    when a profile point lies below the minimum by more than 1e-4; `Profile.fit` always tries the warm and the cold
    start and keeps the lowest converged fit. An endpoint whose profile stays below z^2 / 2 down to the lower bound 0
    of a non-negative target is reported `at_bound` (`limit`). Regressions: on-off 1, 0, 2 (lower -0.189, r1 -0.594);
    abcd 30,6,25,10 / 10,1,1,0.2 / 1.1 +- 15% (upper 3.0736 against a SciPy Nelder-Mead profile, r1 3.0176); the four
    matrix-method cases against an independent profile (q = z^2 within 5e-3, or below z^2 at the bound).
  - B2 (failed at low counts): ABCD cold starts are feasible (b_D lowered so lambda_A > 0 at negative mu); the ON/OFF b
    is profiled in closed form (larger root of the quadratic, which is the boundary s + alpha b = 0 when n_on = 0); for
    n_A = 0 the nuisance minimum on lambda_A = 0 (b_A = -mu s_A, the blinded three-region fit) is a candidate and,
    when used, the ledger item `boundary-minimum` (numerical guard, pass) is written; the matrix-method cold start
    keeps (1 - f) t / f >= N_L. Regressions: abcd 1,20,20,40, 3,20,20,40, 2,3,4,5 and 0,20,20,40 (boundary-minimum)
    ok; on-off n_on 0 ok; transfer --n-cr 5 --n-sr 0 routed and ok.
  - C1: `transfer` routes with the known alpha (also n_CR = 0, equal to on-off); on the two-sideband route a
    non-positive estimate is refused (new condition `routable-transfer`, refuse, exit 1). C2: the direction of the
    subtraction bias is stated with its condition (backgrounds.md, contract reason). C3: a weighted kappa region with
    sumw != 0 and sumw2 = 0 is rejected.
  - N1 "approximate (Wald)" in `detectable_deviation_definition`; N3 `contamination_note` in blinded mode at
    --blind-mu 0; N4 the MC route of `shape-term` explained in the contract reason, and the routed note warns when the
    linear coefficients have opposite signs; N5 CHANGELOG names the study test, README line has its link. N2 (any
    R > 0 accepted) recorded, not changed (within the spec). N6 (pull widths, family structure) goes into the new
    preregistration if the user approves it (Open issues). N7 needs nothing.
  - Re-run of the r1 probes on the fixed code (`$HUB/.hepstats/tmp/MOD-7/endpoint_scan.fix.out`,
    `wrong_ok_scan.fix.out`): endpoint self-consistency 0 status-ok endpoints off z^2 (abcd 109 ok / 11 failed, on-off
    329 / 7, matrix-method 174 / 6, fake-factor 45 / 0; r1: 12 + 1 wrong). The independent-profile scan flags 26
    endpoints, all with n_A = 0 (abcd) or n_on = 0 (on-off), i.e. on the boundary lambda = 0: there the tool's value
    is the boundary minimum, which interior points approach (checked: counts 0,1,1,2, mu -0.751, boundary 3.113771,
    interior with b_D lowered by 1e-3, 1e-6, 1e-9: 3.116719, 3.113774, 3.113771), while the probe's Nelder-Mead stops
    at its 1e30 wall (3.630, and 2e30 for on-off): probe limitation, not a tool error. Remaining failed runs are
    `failed` (exit 1), never ok.

## Test timings and optional modules
- `tests.skills.hep_statistics.test_data_driven_background` about 2 s and
  `tests.skills.hep_statistics.test_data_driven_background_study` about 2 s (login node). Neither needs pyhf or ROOT;
  four tests skip without SciPy, the cutflow-route test without NumPy, the study test without NumPy. Not added to
  `tools/module_timings.json` or `tools/optional_modules.json` (brief).

## Deferred metamorphic tests
- None deferred: the ABCD axis swap and the kappa relabelling are in `test_data_driven_background.py` (T1 is
  integrated; no case module registered in `tests/core/metamorphic.py`, so that shared registry is not touched).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| MOD-7-static-fork-2 | full | aa2455991 | static-fork (check, static layout; 8 CPU, 16000 MB, 2 h; 8-node exclusion; config cce849fcad50, bundle b1d9d9868ff1) | submitted | 8362568 | COMPLETED (471 s, 2591 MB) | 1.05 (hpa-wn05) | complete (1/1) | 29 pass, 2 skip, 1 fail (packaging_scan README size drift, known) |
| MOD-7-batch-privacy-fork-6 | pilot (single chunk, own pilot) | aa2455991 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; S6 pilot resources; config af5d9cc016f4) | submitted | 8362563 | COMPLETED (183 s, 372 MB) | 0.05 (hpa-wn15) | complete (1/1) | 1 module failed: README size drift (known), equal to head; closed |
| MOD-7-units-fork-10 | pilot (c0000 of 32) | aa2455991 | units-fork (735 modules, 32 chunks of 23, throttle 12; config ff0bc7ba2e7e, bundle e64d32d79834) | submitted (c0000) | 8363252 | COMPLETED (360 s, 130 MB) | 0.10 (hpa-wn15) | 1/32 | 23 modules ok |
| MOD-7-static-head4-30 | full | ca8c0b57f | static-head4 (after review r2; config a68cc17f7fb5, bundle 30bf10665119) | submitted | 8363253 | COMPLETED (445 s, 2375 MB) | 0.99 (hpa-wn15) | complete (1/1) | equal to static-fork check by check |
| MOD-7-batch-privacy-head4-32 | pilot (single chunk, own pilot) | ca8c0b57f | batch-privacy-head4 (config 452a602eccfe, bundle 8fef0a9ec5c2) | submitted | 8362561 | COMPLETED (164 s, 366 MB) | 0.05 (hpa-wn15) | complete (1/1) | same failure as fork (README drift); closed |
| MOD-7-units-head4-34 | pilot (c0000 of 33) | ca8c0b57f | units-head4 (modlist2 rerun FORK..ca8c0b57f: the same 738 modules, 737 without test_batch_privacy; re-chunked with the rebuilt per-module MAX table `$HUB/.hepstats/MOD-7/tmax.r3.json` (868 modules, the six approver tables, every .summ outside tmp, module_timings.json): 23 per chunk, at most one module over 300 s, worst chunk 1431 s; config 4ee5fd1242a4, bundle 7e187da9a58e; throttle 12) | submitted (c0000) | 8362564 | COMPLETED (417 s, 268 MB) | 0.12 (hpa-wn15) | 1/33 | 23 modules ok |
| MOD-7-bias-coverage3-36 | pilot (c0000 of 8) | ca8c0b57f | bias-coverage3 (study abcd_bias_coverage3 with the abcd_bias_coverage2 script, 4000 items, 8 chunks of 500 (about 5 min each), seed 202653201, S6 pilot resources 1 CPU, 2000 MB, 1 h, throttle 7, 8-node exclusion; config f06bd18a0184, bundle 1c43496aca81) | submitted (c0000) | 8363250 | COMPLETED (166 s, 45 MB) | 0.05 (hpa-wn05) | 1/8 | 500 runs per test, 0 failed (outcome counts not read) |
| MOD-7-units-fork-38 | full | aa2455991 | units-fork c0001-c0031 (same list, config ff0bc7ba2e7e, bundle e64d32d79834; 1 CPU, 2000 MB, 1 h; throttle 12; 8-node exclusion) | submitted | 8365021 | all COMPLETED (max 745 s, 933 MB) | hpa-wn14, wn15 | complete (32/32) | compared with HEAD, closed |
| MOD-7-units-head4-40 | full | ca8c0b57f | units-head4 c0001-c0032 (config 4ee5fd1242a4, bundle 7e187da9a58e; same resources, throttle 12) | submitted | 8365034 | all COMPLETED (max 619 s, 704 MB) | hpa-wn11, 14, 15, 18, 20 | complete (33/33) | 731 of 737 OK, as FORK plus two known flakes |
| MOD-7-bias-coverage3-42 | full | ca8c0b57f | bias-coverage3 c0001-c0007 (config f06bd18a0184, bundle 1c43496aca81; 1 CPU, 2000 MB, 1 h; throttle 7) | submitted | 8365056 | all COMPLETED (max 201 s, 45 MB) | hpa-wn18, wn20 | complete (8/8), merged sha256 9550eea8ac96 | pass (VALIDATION HEPSTATS-MOD7) |
| MOD-7-static-final2-50 | full | 6a01f6fff | static-final2 (check, static layout; config a4f82019d7e3, bundle 961aa07d0f62) | submitted | 8365379 | COMPLETED (463 s, 2324 MB) | 1.03 (hpa-wn15) | complete (1/1) | equal to static-fork check by check (29 pass, 2 skip, packaging_scan README drift) |
| MOD-7-batch-privacy-final2-52 | pilot (single chunk, own pilot) | 6a01f6fff | batch-privacy-final2 (config bfa469cb4f71, bundle c0c312098b2e) | submitted | 8365380 | COMPLETED (225 s, 368 MB) | 0.06 (hpa-wn15) | complete (1/1) | the same failure as at FORK (README size drift), closed |
| MOD-7-readers-final2-54 | pilot (c0000 of 4) | 6a01f6fff | readers-final2 (74 modules, 4 chunks of 19, throttle 4, 8-node exclusion; config c3979e20d196, bundle 03f12d3bbd69; argparse proof: the parsed --list token holds 74 unique modules equal to readers.list, `$HUB/.hepstats/MOD-7/argparse_proof_final2.txt`) | REJECTED by the approver (missed reader test_extract_names); closed in the ledger, never submitted | | | | | |
| MOD-7-readers-final3-56 | pilot (c0000 of 4) | 6a01f6fff | readers-final3 (75 modules: readers-final2 plus test_extract_names; 4 chunks of 19, throttle 4, 8-node exclusion; config f3f1fbf16e00, bundle 4681f10217a8) | submitted (c0000) | 8365413 | COMPLETED (313 s, 197 MB) | 0.09 (hpa-wn15) | 1/4 | 19 modules ok |
| MOD-7-readers-final3-58 | full | 6a01f6fff | readers-final3 c0001-c0003 (same list, config f3f1fbf16e00, bundle 4681f10217a8; 1 CPU, 2000 MB, 1 h kept: pilot 313 s, 197 MB; throttle 4, 8-node exclusion) | submitted | 8365480 | all COMPLETED (max 419 s, 1113 MB) | 0.22 incl. pilot (hpa-wn15) | complete (4/4) | 74 of 75 OK; the one failure as at FORK and HEAD (README drift); closed |
| MOD-7-readers-final3-57 | | | (plain block-5 request) | superseded by the 8-node exclusion request -58 | | | | | |
| MOD-7-readers-final3-55 | | | (plain block-5 request) | superseded by the 8-node exclusion request -56 | | | | | |
| MOD-7-static-final-44, -batch-privacy-final-46, -readers-final-48 | | 3b24c1779 | | superseded after review r4 (docs fixed in 6a01f6fff, readers extended); never submitted | | | | | |
| MOD-7-static-final2-49, -batch-privacy-final2-51, -readers-final2-53 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-7-static-final-43, -batch-privacy-final-45, -readers-final-47 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-7-units-fork-37, -units-head4-39, -bias-coverage3-41 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-7-static-head3-22, -batch-privacy-head3-24, -units-head3-26 | | aa6800df5 | | superseded after review r2 (code fixed in c970a3e94); never submitted | | | | | |
| MOD-7-bias-coverage2-28 | | aa6800df5 | | withdrawn: abcd_bias_coverage2 superseded unrun after review r2; never submitted | | | | | |
| MOD-7-bias-coverage-14 | | 3f4d314a9 | | withdrawn: abcd_bias_coverage superseded unrun after review r1; never submitted | | | | | |
| MOD-7-static-head4-29, -batch-privacy-head4-31, -units-head4-33, -bias-coverage3-35 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-7-static-head2-16, -batch-privacy-head2-18, -units-head2-20 | | dcd562867 | | superseded: the study script, prereg and fast-tier test changed after them (tool code identical); never submitted | | | | | |
| MOD-7-static-head3-21, -batch-privacy-head3-23, -units-head3-25, -bias-coverage2-27 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-7-static-head-4, -batch-privacy-head-8, -units-head-12 | | 3f4d314a9 | | superseded after review r1 (code fixed in dcd562867); never submitted | | | | | |
| MOD-7-static-head2-15, -batch-privacy-head2-17, -units-head2-19 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-7-static-fork-1, -static-head-3, -batch-privacy-fork-5, -batch-privacy-head-7, -units-fork-9, -units-head-11, -bias-coverage-13 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests above | | | | | |

## Open issues
- **Study question (A4 #5, asked by the orchestrator 2026-12-12, waiting for the user):** the prereg
  `abcd_bias_coverage.prereg.json` names code 01486eed2 and its campaign bias-coverage-14 is frozen at 3f4d314a9,
  before the r1 fixes of the profile engine; nothing of the study stream has run (no submission). Options: (a) a new
  prereg file with the same design at the fixed code commit (request -14 superseded, the reason recorded),
  recommended by r1 with a low-count configuration added (ABCD at b_A about 5-10, ON/OFF with n_on about 3) and pull
  widths (N6); (b) the same design only; (c) run the old prereg (not recommended: it would test unfixed code).
  Recommendation: (a). No new prereg is written until the user answers.
  - **User decision 2026-12-12 (relayed by the orchestrator): option (a)**, a new preregistration at the fixed code
    with the same design plus a low-count configuration. Carried out: `studies/MOD-7/abcd_bias_coverage2.py` (code
    commit 47ac1b0e5; the tool is unchanged since dcd562867) and `abcd_bias_coverage2.prereg.json` (committed after
    it): the same rules, families, m, toy count (4000, 8 chunks of 500) and negative control; a separate low-count
    coverage family (L: ABCD b_A = 8 from 20, 20, 50, s_A = 6; Q: ON/OFF s = 2, b = 10, alpha = 0.1, E[n_on] = 3; m 2,
    N_min 925); descriptive half-width pulls for every coverage test (N6); a new seed stream 202653101 (rescanned on
    all 59 branches). The superseded file and its request MOD-7-bias-coverage-14 are recorded as unrun.
- **Review r2 (2026-12-12, `$HUB/.hepstats/tmp/review-MOD-7-r2/review-r2.md`): REJECT.** The r1 fixes hold and the 26 r1
  scan flags are confirmed probe artefacts. Fixed in c970a3e94, regression tests in `ReviewR2Regressions`:
  - B1-r2 (matrix-method wrong ok at 0-2 tight, 30 loose-not-tight, r 0.6, f 0.45; pre-existing): a grid post-check
    in every profile operation (13 points over the interval plus one beyond each end; a point below the minimum
    restarts the minimization up to MAX_RESTARTS 2, else `fit-converged` fails; numerical, not decision thresholds)
    and a multi-start in r and f. Now estimate 10.11, interval [7.98, 12.61], checked against an independent
    Nelder-Mead profile (minimum -57.1527 at 10.1, q 1.004 and 0.997 at the ends).
  - B2-r2 (on-off n_on = 0 with an uncertain alpha failed): the n_on = 0 roots in closed form and lambda_on = 0 exactly
    on the boundary root. The reviewer's grid now 434/434 ok (`$HUB/.hepstats/tmp/MOD-7/r2/onoff_zero_grid.fix.out`).
  - C1 on-off writes `boundary-minimum`; C2 transfer `control-counts` (warn, 10 [Proposal]) without --n-sr,
    `sideband-extrapolation` (warn) with the excess linear variance folded into alpha's width, the routed Gaussian
    signal marked not valid, a refused route records gaussian-counts without a switch; C3 documented (only the
    lambda = 0 face of an empty region is recorded; very small control counts can end failed).
  - N1 Batch runs table cleaned (one status per request); N2 and N3 in the new prereg; N4 done; N5 test counts.
  - Independent single-fit scan on c970a3e94 (`r2/indep_scan_mo.fix.out`): on-off 504/504 ok, 0 discrepancies;
    matrix-method 144/144 ok, 6 flags, all t -> 0+ limit cases (lower end `at_bound`/`limit` with q below z^2 approaching 0;
    the probe evaluates the discontinuous t = 0 branch), the class r2 already resolved in the tool's favour.
  - Probes rerun on c970a3e94: endpoint scan abcd 110 ok / 10 failed, on-off 336 / 0, matrix-method 180 / 0,
    fake-factor 45 / 0, 0 ok endpoints off z^2 (`$HUB/.hepstats/tmp/MOD-7/r2/endpoint_scan.fix.out`).
- **Study after r2 (orchestrator decision 2026-12-12, under the user's "auto continue with your recommendation",
  extending the user's A4 #5 approval of option a):** abcd_bias_coverage2 (aa6800df5) superseded unrun, request
  -bias-coverage2-28 withdrawn; `abcd_bias_coverage3.prereg.json` at code c970a3e94 with the same design (the v2 script
  unchanged, L/Q family and pulls), new seed stream 202653201 (rescanned on all 59 branches; MOD-1's 202654001 now on
  a branch, disjoint).
- **Review r3 (2026-12-12, `$HUB/.hepstats/tmp/review-MOD-7-r3/review-r3.md`): ACCEPT, no B findings**; prereg v3
  passes every check. Per the orchestrator, no code change now (the prereg pins c970a3e94); these items go into the
  step-10 docs commit after the study:
  - C1: the 13-point grid post-check (15 points with the two margins) is a heuristic: it detects a missed minimum only
    where the profile lies below it at one of those points; narrow dips between points or a basin beyond the margins
    are not seen (adversarial probe). State this in the command reference.
  - C2: the routed two-sideband interval with a large folded relative width R is wide and asymmetric (r2's case: R about
    2.5, [-45.7, 3.7] against a linear half-width of about 10); conservative and approximate at large R. Document it in
    backgrounds.md and the command reference; a refusal above a stated R (for example 0.5 [Proposal]) is for a later
    package.
  - C3: the fit verdict at the reported points can depend on the warm start left by the grid scan (2 of 576 ABCD inputs
    newly failed, 3 newly ok; values bit-identical, never a wrong ok; outside every study configuration). Record and
    document; a later package may refit from the estimate's stored nuisances and keep the best converged fit.
  - N1: `sideband-extrapolation` also warns with `--shape flat`, where no excess is folded (check c_l c_r only with
    `--shape linear`; later code package). N2: in sideband mode the `control-counts` message names a null
    `stat_interval_exact` and the linear sigma_stat (reword in a later package). N3: current test count 58 in the two
    MOD-7 modules (`test_data_driven_background` and `_study`); the `[Proposal]` list adds `control-counts` 10. N4:
    the prereg v3 `fit` field (copied from v2) does not mention the r2 grid post-check (the `script_note` and `timing`
    fields and the code do); note it when the study is reported. N5: the seed scan covered study files only;
    202650999 also appears in the T2-F1 tests, no study base, no effect on 202653201.
- Study prereg committed at 3f4d314a9 (code 01486eed2): `studies/MOD-7/abcd_bias_coverage.prereg.json`; seed
  disjointness scanned on all 58 branches just before the commit (none in 202653xxx).
- `[Proposal]` values: asymptotic-counts 10, gaussian-counts 10, control-counts 10, independence-test-power 1.25,
  efficiency-separation 0.1 (all overridable contract thresholds); study tau_approx 0.1.
- Merge notes: README count line (sixty-four), `core-stats-commands.md` Contents number 37, capability-map
  fits-and-limits items (MOD-2 and MOD-3 also append there), capability-matrix rows, `applicability_table.json`
  (regenerate after merging siblings), CHANGELOG, LATER_CONTRACTS and MISSING_FILE_ARGS lines may meet sibling edits.
