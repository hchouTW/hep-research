# MOD-1 Finite MC statistics and weighted data

- Spec: Part B §6.4 MOD-1 (A5.2 row 3.2); rules: §4 R2 acceptance (R1 approximation rule, MOD-1 negative control),
  §3.5-§3.8 (applicability, ledger, guards), §5, §7.1-§7.4
- Branch / FORK: hepstats/mod-1 / aa2455991ea60a27bce8a5ca19b59a936102668f (hepstats/integration)
- Status: DONE_READY (step-10 checks complete at 411e33b1c; study verdict fail, recorded)

## Current state check
- Search commands: `rg -n -il 'weighted_unbinned|weighted unbinned|effective.likelihood|arg[uü]elles|L_?eff|wbb'`,
  `rg -n 'mc_stat|bb-lite|BB-lite|template-bb'`, `rg -n 'sweight'`, `rg -n 'weighted_events'`, over the plugin
  (docs/dev/hep-statistics-plan and release-manifests excluded); `core/OWNERS.json`; `contracts/tool_contracts/`.
- Existing implementations found (all as the spec says):
  - BB-lite: `core/stats/likelihood_limits.py` `mc_stat` (multibin-limit, shape-limit, contour, shape-significance;
    Gaussian factor profiled in closed form); `statistical_toys.py template-bb`; tests `test_stats_mc_statistics.py`,
    `test_stats_weighted_mc.py` (signed weights with BB-lite).
  - Full BB and effective-count BB: `core/stats/template_fit.py` `bb-fit`, `bb-toys`, `wbb-fit`, `wbb-toys` (scaled
    Poisson toys; signed weights refused in `_load_w`).
  - sWeights: `skills/hep-statistics/scripts/sweighted_fit.py` (fixed model: Gaussian/flat discriminant, exponential
    lifetime; naive, SumW2, sandwich, asymptotic, bootstrap) and its walkthrough
    `tests/skills/hep_statistics/test_weighted_unbinned_fit.py`.
  - Unweighted unbinned fitter `adapters/unbinned-fit/assets/unbinned_fit.py` (fit, coverage, model-spec adapter
    `unbinned-gauss-exp`), no tool contract.
  - Negative weights elsewhere: hep-ml `hep_metrics.py` (`signed_weight_out_of_range`, `cell_resample`), hep-theory
    `event_weights.py`, hep-measurement `weights-normalization.md` "Negative weights".
  - UNC-2 `core/stats/poisson_bootstrap.py`: `normalize_scheme`, `event_hash`, `poisson_weight` (standard library).
  - Model spec: `PROPERTY_NAMES` has `weighted_events`; no adapter reads a weight block.
- Differences from the spec's "Current state": none material. Two facts the spec does not state: `template_fit.py` has
  no tool contract (no applicability declarations) and `tools/build_applicability_table.py` only reads contracts whose
  entry is under core/stats, core/simcal, skills/hep-statistics/scripts or contracts/cutflow.py (not adapters/).

## Scope
As specified, narrowed in three recorded ways:
- The effective likelihood is added to `template_fit.py` as the new operations `eff-fit` and `eff-toys` (an option of
  the MC-statistics term "alongside wbb-fit"); `bb-fit`, `bb-toys`, `wbb-fit`, `wbb-toys` are unchanged.
- BB-lite (spec: "those bins `route` to full BB or the effective likelihood"): implemented as the warn condition
  `bb-lite-mc-statistics` on `shape-limit`, `contour` and `shape-significance` whose text names the route targets.
  Reason: the route targets are another model (template yields with per-template MC, `template_fit.py`), not an
  operation of `likelihood_limits.py`, and an automatic switch inside `likelihood_limits.py` (for example a Poisson
  `shapesys`-type constraint in those bins) would change the numbers of existing inputs (A4 #8, beyond Q6, which
  pre-approves additive output only); the same choice T2 made for contour and shape-significance (T2.md N3).
  Spec deviation, listed under Open issues for the user's decision. `multibin-limit` has no applicability block (not
  migrated) and is not changed.
- Weighted unbinned fits: the existing adapter's one model (Gaussian peak plus exponential, extended) gains the
  subcommand `weighted-fit`; the sWeights covariance is implemented in general form (`sweights_covariance`, any
  parameter vector with per-event scores), used by `weighted-fit` and checked against `sweighted_fit.py`. Other
  model families and signed per-event densities are out of scope.
- Out: COWs, binned sWeights, event-level negative-weight resampling (hep-ml `cell_resample` is linked, not wrapped),
  `multibin-limit` BB-lite conditions.

## Design
- Effective likelihood (Argüelles, Schneider and Yuan, JHEP 06 (2019) 030, arXiv:1901.04645; the equation number 3.15 is unverified,
  also in the eff_bin_log_likelihood docstring, kept there because the study pins that function):
  `ln L = ln Gamma(k + alpha) - ln Gamma(alpha) - alpha log1p(1/beta) - k log1p(beta)` (k! dropped), alpha =
  mu^2/var + 1, beta = mu/var, mu = sum_j a_j sumw_ij (+ shape shifts), var = sum_j a_j^2 sumw2_ij, a_j = Y_j/T_j.
  The ln Gamma difference uses the Stirling series from alpha 10 (`EFF_STIRLING_MIN`, numerical, not a threshold), so
  nearly exact MC (alpha 1e12) loses no digits; var = 0 is the Poisson limit. Fit: the wbb Nelder-Mead/BFGS path and
  numerical Hessian (`_fit_eff_full`), naive comparison from the wbb naive likelihood.
- Rules (`mc_rules`, defaults in brackets, every choice in `mc_handling` and the ledger): `net_weight` [reject] | merge
  (merge with the right neighbour, the left one for the last bin, until no template bin has net sum w <= 0; data and
  nuisance templates merged alike; never truncated); `mixed_sign` [reject] | moment-match (mu = sum w, var = sum w^2,
  a declared method); `empty_bin` [mean-weight] | merge (alpha = 1, beta = 1/wbar, wbar = sum_j a_j^2 S2_j /
  sum_j a_j S1_j, the effective mean weight of the scaled MC; L(k) = wbar^k/(1 + wbar)^(k+1), finite). Mixed-sign
  detection: `sumw_neg` > 0 when given, otherwise a declared `"weights": "signed"` template or sum w^2 > (sum w)^2.
- Poisson bootstrap (UNC-2 tool): event-level templates `{"events": {"bin", "w"}}`; scheme single-analysis with the
  given seed, key = running event index over the templates; replica r weights `poisson_weight(h, r)`; `eff-fit
  --mc-bootstrap R --seed S` refits the naive yields per replica at fixed data (spread = MC-statistical error, added in
  quadrature to the naive data error); `eff-toys --mc-fluctuation bootstrap` uses replica t as toy t's MC.
- Weighted unbinned fit: -log L_w = (n_sig + n_bkg) - sum w_i log(dens_i). known: V = H^-1 (sum w^2 s s^T) H^-1;
  sweights: sPlot from per-event discriminant densities F (Newton yields), V from the stacked equations [yields,
  W upper triangle, theta] with A numerical for the first stage and the weight derivatives, theta block = -H,
  B = U^T U (Poisson process). `errors_naive` = inverse weighted Hessian, reported only. No profile interval.
  Model-spec adapter: optional block `w` (weighted -log L), `magnitude` weighted.
- Contracts (tool contract 1.2.0): new `template_fit.json` (eff-fit, eff-toys) and `unbinned_fit.json`
  (weighted-fit); `likelihood_limits.json` gains `bb-lite-mc-statistics` on shape-limit, contour,
  shape-significance. `tools/build_applicability_table.py` PREFIXES gains `adapters/unbinned-fit/`. Table regenerated.
- Applicability conditions and ledger items:
  - eff-fit / eff-toys: `net-weight-positive` (reject), `positive-weights-per-bin` (reject), `mixed-sign-moment-match`
    (warn), `empty-mc-bins` (warn), `effective-mc-entries` (warn, 10 [Proposal], overridable), `fit-converged`
    (fail; eff-fit), `toy-failure-rate` and `boundary-fits` (warn; eff-toys). Shared: davies, ensemble-consistency, flip-flopping do not
    apply (reasons in the contract).
  - weighted-fit: `weights-declared` (reject), `sweights-factorization` (declared; warn otherwise), `effective-events`
    (warn, 10 [Proposal], overridable), `fit-converged` (fail).
  - shape-limit, contour, shape-significance: `bb-lite-mc-statistics` (warn, 10 equivalent MC events (b/mc_stat)^2,
    [Proposal], overridable), evaluated only when a bin gives mc_stat (no ledger item otherwise, so existing outputs
    without mc_stat are unchanged).
- New [Proposal] thresholds (all overridable contract thresholds, none a fixed code constant used for a verdict):
  effective-mc-entries 10, effective-events 10, bb-lite-mc-statistics 10; study tau_approx 0.15.
  Caps (code constants, validated-range style): MAX_MC_EVENTS 200000, MAX_MC_BOOTSTRAP 5000 (20 minimum).
- Exit codes: template_fit.py adds exit 3 (missing eff-* declaration); unbinned_fit.py weighted-fit exit 3 for a
  missing declaration. Existing subcommands unchanged.
- Test plan (§7.1): see Verification. Study `mc_statistics` (A9.6 tier 3): preregistered, seed 202654001,
  4000 items in 8 chunks of 500.

## Verification
- Baseline: campaigns static-fork, units-fork and batch-privacy-fork at FORK aa2455991, prepared together with the
  HEAD-side campaigns at 48ce258f0 (Batch runs); results pending.
- Targeted modules (brief rule; `$HUB/.hepstats/T2/modlist2.py` as copied by MOD-7 to `$HUB/.hepstats/MOD-1/`,
  FORK..48ce258f0, fixed list `$HUB/.hepstats/T2/fixed.list`): 743 modules (`$HUB/.hepstats/MOD-1/modlist2.tsv`:
  class1 93, class2 603, class3 47 (fixed 4, glob 34, help-runner 9); class 2 includes
  the about 230 closures of `contracts/design.py` and the closures of `core/stats/applicability.py` because the table
  was regenerated, and `tests.core.test_intervals_studies` (class 2 through likelihood_limits.py; orchestrator rule
  2026-12-10)). `tests.adapters.test_batch_privacy` runs alone (batch-privacy campaigns). units-head 742, units-fork
  739 (without the three new modules). 172 excluded (`modlist2.excluded.tsv`): 66 registered-profile tests (static
  campaigns' profile-tests check, ruling 2026-12-07) and 106 "no edge"; every excluded module was grepped for the
  changed file names and stems and for sys.path.insert / import_module / run_path / spec_from_file_location /
  run_module (`$HUB/.hepstats/MOD-1/excluded_dyn.txt`, 120 hits): only `tests.core.test_robust` names a changed stem
  ("applicability" in its docstring; robust.py does not import applicability.py); the dynamic hits are generic
  plugin-root insertions resolved by the list rule, the profile run_path tests of their own scripts, the
  geometry-cases gate scripts and `tests.adapters.test_calo_scenarios` (calo assets); none reaches a changed file.
- Chunking (orchestrator rule): per-module MAX over approver-SEL-3c, -SEL-2b, -SEL-3d, -UNC-2-final tmax.json,
  approver-multi-0611/tmax_corrected.json, approver-SEL-4-e/tmax.json, every .summ under `$HUB/.hepstats` outside tmp
  (MOD-2/ and MOD-3/ included) and module_timings.json (`$HUB/.hepstats/MOD-1/tmax.json`, 868 modules, NUL-checked,
  built by MOD-2's `tmax_build.py`); modules absent from it estimated at 30 s (the three new ones, measured 2-23 s,
  and four poisson_bootstrap/cutflow_compare modules); `order_max.py`: 23 modules per chunk, at most one module over
  300 s per chunk (32 such modules), worst chunk 1417 s (head) / 1425 s (fork), 1 CPU, 2000 MB, 1 h, throttle 12.
  Argparse proof: the frozen `--list` tokens equal `units-fork.list` / `units-head.list` (739 / 742 modules, no
  duplicates, set equal to the module lists).
- Login-node reader runs before freezing (lrun): 19 modules, 286 tests (template_fit, weighted MC, mc statistics,
  unbinned fit, model spec, applicability tools and contracts, tool contract, protected entry points, capability map,
  reference links, shipped links, documented output claims, core-stats guide, adapter declarations,
  test_intervals_studies, step0 robust, doc consistency, check_wiring): one failure, `test_core_stats_guide`
  (eff-fit not named in the template_fit section), fixed in 4d07e5985 before the commit, then OK; second batch
  (test_cli_robustness, test_reference_inventory, test_skill_scripts, test_stats_likelihood_limits,
  test_fault_injection, test_applicability_step0, test_sweighted_fit, test_weighted_unbinned_fit and the new module):
  184 tests OK (2 skips); the fuzz cases of `test_cli_input_fuzz` restricted to template_fit.py and
  likelihood_limits.py: OK. Step-7 checks: check_layering, check_wiring --since FORK, check_instruction_text,
  build_applicability_table --check, capability_map --check, skill_scripts --check, reference_inventory --check,
  insert_interpreter_guard --check, measure_entrypoints --no-cli, check_routing_static, scifix_ledger report,
  tool_contract check of both new contracts, append-only CHANGELOG/VALIDATION, signed-off sci-fixes unchanged,
  path-join check: all pass; check_naming --base BASE_COMMIT: 17 findings on the first run (wnll, eff_bin_ll*,
  `data` names, `uf` in tests, the `--data` flag of weighted-fit), all renamed (weighted_nll,
  eff_bin_log_likelihood*, counts, fitter, `--events`) before the commit; then pass.
- Tests (login node, lrun):
  - `tests/core/test_effective_likelihood.py` (27 tests, about 3 s): oracles (negative binomial closed form for equal
    weights to 1e-9, Poisson limit, no cancellation at alpha 1e12 and across alpha 10, zero-event prescription closed
    form; nearly exact MC equals the naive fit to 1e-3 in yield and 1e-2 in error; errors within 10% and yields within
    0.25 sigma of bb-fit for unit weights; error inflation in (1.5, 2.0) at k about 0.45); metamorphic (bin
    permutation, weight-scale invariance of one template with its generated total); rules (net weight <= 0 rejected
    with the never-truncated text; merge then mixed sign rejected; merge with moment match, ledger evidence and
    warning; sum w^2 > (sum w)^2 detected as mixed; empty bin mean-weight and merge; unknown rule rejected; few
    effective entries warned and overridable); bootstrap (combined error within 25% of the effective-likelihood
    error; deterministic; events and seed required; event level equals sums); eff-toys both fluctuations; BB-lite
    condition (few events warned with the route text, enough events pass, no mc_stat no item); ledger through
    `result_artifact.py` to the gate summary; declarations equal the contract. Thresholds fixed before the first run;
    all passed at the first run except two test-construction errors (a test declared signed weights where it meant
    to test detection, and used contour with the shape-limit input form), fixed in the tests only.
  - `tests/adapters/test_unbinned_weighted.py` (10 tests, about 23 s with multithreaded BLAS on the login node):
    sWeights covariance equals sweighted_fit.py to 1e-6 (observed 2.5e-10 relative in development); unit weights equal
    the unweighted fit; model-spec weight block; efficiency-weight toys (200; sandwich pull width in [0.85, 1.15], mean
    pull within 0.25, naive width above 1.2, thresholds from the population value E_gen[1/eff] = 2.0 computed before
    the run); sWeights toys (150; asymptotic pull width in [0.85, 1.15]); CLI ledger, rejections, declaration.
  - `tests/core/test_mc_statistics_study.py` (2 tests, about 2 s): prereg keys, partial runs add up (seed 999, 4 items).
- Collection 2026-12-12 ~08:00Z (A9.6): every chunk that ended (static-fork 8361656, static-head3 8361669,
  batch-privacy-fork 8361666, batch-privacy-head3 8361658, the units-fork 8361670 and units-head3 8361660 pilots
  c0000, the study pilot 8361668 c0000), all COMPLETED on hpa-wn15 or hpa-wn20 between 04:56:18Z and 05:21:14Z.
  2-h rule: `sacctmgr show event` for wn15 and wn20 since 04:00Z: none; `sinfo -R`: neither listed (the drains with a
  ceph reason are from 12-11); all windows closed by 07:21:14Z. 12-11 07:20-07:50Z incident: not applicable. Content
  scan of records/ and outputs/ of all seven campaigns: no NUL byte, every JSON parses, no "Failed to find font",
  no timeout, every unittest log has its final OK/FAILED line. No chunk is suspect.
  - static-head3 against static-fork: check by check equal (29 pass, 2 skip: claude-plugin-validate,
    codex-plugin-load; 1 fail: packaging_scan, README size-statement drift 62.3 MB against 70.5 MB at FORK and
    70.6 MB at HEAD: the known FORK condition, brief 2026-12-07).
  - batch-privacy HEAD against FORK: equal; both fail
    `PackagingTests.test_planted_account_fails_the_packaging_check` (the packaging check's first run exits 1, the
    same size drift), identically at FORK.
  - units pilots: units-fork c0000 23/23 OK (311 s, 229 MB), units-head3 c0000 23/23 OK (330 s, 141 MB).
  - study pilot (counts, failures and timing only, nothing else read): 500 runs of every configuration and method,
    0 failed; 50 s, 37 MB.
  - Full requests frozen from the pilots with the same list, chunking, config, bundle and 8-node exclusion; the
    pilot resources are kept (1 CPU, 2000 MB, 1 h; the worst units chunk is estimated at about 1425 s).
- Collection of the full runs 2026-12-12 ~10:50Z: units-fork-33 (job 8364653), units-head3-35 (8364679),
  mc-statistics-37 (8364743): 71 array tasks, all COMPLETED on hpa-wn11, wn14, wn15, wn18, wn19, ending 08:38:39Z to
  08:57:31Z; `sacctmgr show event` for those nodes since 08:00Z: none, none listed in `sinfo -R` (rechecked at 11:07Z, after the last
  window closed at 10:57:31Z: still no event, none drained); 12-11 07:20-07:50Z: not applicable. Content scan
  (`$HUB/.hepstats/MOD-1/full_scan.txt`): no NUL, all JSON parses, no font error, no timeout, every unittest log has its
  final line. No suspect chunk.
- units FORK (739) against HEAD3 (742) (`$HUB/.hepstats/MOD-1/compare_units.txt`): FORK 735 OK, HEAD 736 OK; the three
  new modules OK at HEAD; equal on every common module except (1) `tests.contracts.test_reconstruction_old_recipes`:
  the new contracts template_fit.json and unbinned_fit.json were missing from its LATER_CONTRACTS registry (a MOD-1
  omission; fixed in the step-10 commit by one appended line, then 4 tests OK on the login node); (2)
  `tests.adapters.test_t04_evaluation_tasks` `TimedOutIsIncomplete` failed at HEAD only: the known timing flake (brief),
  42 tests OK on the login-node rerun. Failing alike at FORK and HEAD: `test_python_api` (step 0 default column),
  `test_check_packaging_size` (README size drift), `test_run_all_checks` (timing coverage), event-display `test_page`
  (no tests ran).
- Study verdict (frozen script in the run worktree at 48ce258f0, on the merged counts; the merged file's `merged`
  member written unchanged to `$HUB/.hepstats/MOD-1/mc-statistics.counts.json` because the frozen script reads the top
  level): **fail**, no inconclusive reason. Coverage U 0.7475, W 0.7538 (pass, threshold 0.6527); approximation Delta
  U eff +0.360, U bb +0.337, W eff +0.363, W wbb +0.339 against bounds about 0.225 (fail); controls U naive -0.550, W
  naive -0.548 rejected (requirements about 0.206 met); large MC L eff +0.044, bb +0.044, naive -0.006 (pass).
  Details and the diagnosis after the result: VALIDATION HEPSTATS-MOD1. Grade not raised.
- Step-10 readers (411e33b1c against 503ba9397, the last full-check commit; `template_fit.py` kept at 503ba9397 for
  this reason): the list rule (`modlist2.py`, empty earlier list) gives 732 modules, 604 of them through the closures
  of `examples/bc-usine-reproduction/run.py` and `skills/hep-statistics/scripts/propagation_fit.py`, which name
  VALIDATION.md in comments, docstrings and two output-label strings (run.py:790, propagation_fit.py:2264), never as a
  file read (review r4 N1). 17 of the 604 are re-added by the other lists, so 587 are left out (`readers.excluded`
  minus `readers.mods`; review r4 N3). Exclusion rule extended (review r4 C1): every left-out module is also scanned
  for its own recursive file routes (`rglob('*.md')`, `rglob('*.json')`, `glob.glob` with `**`, `"…/**/…"` patterns)
  and kept when the route's root holds a changed file. 16 left-out modules have such routes; 14 are rooted in folders
  without a changed file (profile modules, examples outputs and recorded specs, contracts/fixtures, csv inputs,
  review rounds); 2 reach changed files and are added: `tests.skills.hep_measurement.test_cosmic_ray_flux`
  (`(ROOT / 'skills').rglob('*.md')` reads the changed references) and
  `tests.skills.hep_measurement.test_coupled_backgrounds_m4` (`glob.glob(ROOT / "**" / "*.json", recursive=True)`
  reads skill_scripts.json and reference-inventory.json). Readers set after r4: `readers2.mods`, 147 modules, campaign
  readers-final2 at the same commit 411e33b1c (readers-final-43 superseded).
  Approver rejection of readers-final2-45 (first rejection of that campaign, 2026-12-12): it missed
  `tests.skills.hep_computing.test_extract_names`, whose `test_n16_reads_the_plugin_vocabulary` calls
  `extract_n16(ROOT, ["."])`; `core/naming/extract.py` `walk()` / `TextIndex` reads every .md, .json and .py of the
  plugin, changed files included. Exclusion scan extended to helper tree walks (`walk(`, `files_of(`,
  `extract_n*(ROOT, ...)`, `copytree(ROOT ...)`, `os.walk(ROOT ...)`) and rerun over the 585 modules still left out
  (`$HUB/.hepstats/MOD-1/helper_walk_scan.txt`): 30 hits. 25 are `ast.walk` over a parsed source, recursive walks over
  in-memory JSON or geometry, or local functions named walk (no file reads); `tests.contracts.test_geant4_a1` copies an
  examples folder and `tests.tools.test_outputs_keep_their_version` copies `.claude-plugin`, `contracts`, `core` and a
  theory profile, none holding a file changed since 503ba9397; `tests.adapters.test_batch_privacy` (copytree(ROOT))
  runs in batch-privacy-final; `tests.skills.hep_computing.test_extract_names` is added. Readers set after the
  rejection: `readers3.mods`, 148 modules, campaign readers-final3 at 411e33b1c (readers-final2-45 rejected and closed
  by the orchestrator). Readers set
  (`readers.mods`, 145): the other list entries (class1 name readers of VALIDATION, CHANGELOG, capability-matrix,
  core-stats-commands, nuisance-modeling, reference-inventory, skill_scripts; class3 whole-tree scanners and help
  runners; the tool-reader closures of check_instruction_text, reference_inventory, extract_names), UNC-4's
  `valreaders.list`, the brief's step-10 scanners (test_handoffs, test_check_packaging_size, test_reference_inventory,
  test_reference_soft_budget, test_pyproject, test_subprocess_timeouts, test_no_bytecode, test_documented_output_claims,
  test_shipped_links, test_doc_consistency, test_reference_links, the VALIDATION path readers, test_validation_volumes,
  test_check_naming, test_capability_map), test_reconstruction_old_recipes, test_applicability_contracts and
  test_effective_likelihood; test_batch_privacy alone. Timing: per-module MAX over all 42 approver tmax*.json under
  `.hepstats/tmp` (approver-MOD-3-final2 included), the 25 .summ files outside tmp and module_timings.json, with the
  three killed:600 s placeholders dropped (`tmax_build2.py`, `tmax2.json`, 880 modules); 6 chunks of 25, each
  1456-1502 s estimated, exactly one module over 300 s in each (checked chunk by chunk); the frozen token equals
  `readers.list`.
- Collection 2026-12-12 13:12Z: static-final-39 (8365374), batch-privacy-final-41 (8365375) and the readers-final3
  pilot c0000 (8365381), all COMPLETED on hpa-wn15, ending 12:10:06Z to 12:32:30Z. No drain event on wn15 since
  12:00Z and it is not in `sinfo -R`; the readers pilot's 2-h window closes at 14:32:30Z (recheck at the next
  collection). Content scan clean (no NUL, JSON parses, no font error, no timeout; the static `stdout.log` is the
  complete JSON summary, the same form at FORK, not a unittest log). static-final equals static-fork check by check;
  batch-privacy-final equals batch-privacy-fork.
- Step-10 readers result (readers-final3 pilot c0000 and full c0001-c0005; `$HUB/.hepstats/MOD-1/readers3_compare.txt`):
  148 modules, 145 OK. Content scan clean (no NUL, JSON parses, no font error, no timeout, every unittest log has its
  final line). Drain rule: no event on hpa-wn15 since 12:00Z and it is not in `sinfo -R`; the pilot's window closed
  at 14:32:30Z clean; the full chunks' windows close by 15:49:46Z (no event at the 15:1xZ check; the orchestrator's
  next block-7 check covers the remainder). Module by module against units-head3 (503ba9397): every reader is also in
  units-head3; the only difference is `tests.contracts.test_reconstruction_old_recipes`, FAILED at 503ba9397 and OK
  at 411e33b1c (the LATER_CONTRACTS fix). The three failures are identical at units-head3 and units-fork (FORK):
  `test_python_api` (step 0 default column, look_elsewhere_2d euler), `test_check_packaging_size` (README size
  drift) and `test_run_all_checks` (timing coverage). No new failure.
- Generated files at 411e33b1c (in the run worktree `run-MOD-1-static-final`): `tools/skill_scripts.py --check` ok
  (up to date), `tools/reference_inventory.py --check` pass (304 references); the worktree stays clean.
- Status: DONE_READY at the record head (no change outside this record since 411e33b1c).
- Merge notes for block 3 (FORK aa2455991, integration now 43a575292 with MOD-3; MOD-7 merges next): files changed
  on both sides: CHANGELOG.md, VALIDATION.md, core/stats/applicability_table.json (regenerate),
  docs/capability-map.json and .md (MOD-1 appended after SEL-4 in fits-and-limits items; regenerate the .md),
  docs/capability-matrix.md (two capability rows after the SEL-6 row; three applicability rows and one note at the
  end), docs/reference-inventory.json and .md and tools/skill_scripts.json (regenerate),
  skills/hep-statistics/references/core-stats-commands.md (Contents: MOD-1 added item 37, which MOD-3 now holds and
  MOD-7 takes 38: renumber MOD-1's to 39; the template_fit section bullets and the appended section at the end),
  nuisance-modeling.md (MC statistics bullets), tests/contracts/test_reconstruction_old_recipes.py (one
  LATER_CONTRACTS line after the SEL-4 line). README: no count change from MOD-1 (no new reference, helper or skill
  script)., units-head and batch-privacy-head at 48ce258f0 (Batch runs); pending. Study verdict
  pending (run `mc_statistics.py verdict` on the merged file after the full campaign).

## Independent review
- r1 (2026-12-12, `$HUB/.hepstats/tmp/review-MOD-1-r1/review-r1.md`): ACCEPT-CONDITIONAL, no B findings. Handled in
  the fix commit after 002ada94c (code changes outside the study path only):
  - C1: eff-toys left boundary yields (outcome converged-at-boundary, placeholder variance 1e-306) in the pulls,
    giving pull widths of about 1e153. Now a yield on its bound is counted (`boundary_fits` per template) and left out
    of the pulls and coverage. Regression test `Toys.test_boundary_yields_left_out_of_the_pulls` (60 toys, seed 9,
    true background 0.5): the 48ce258f0 code gives pull_width 2.4e152 there, the fix a finite width.
  - C2: `_toy_failure_warning` takes the fit name (default "Barlow-Beeston", so bb-toys and wbb-toys text is
    byte-identical); eff-toys passes "effective-likelihood". Test `Toys.test_failure_warning_names_the_fit`.
  - C3: decided under the user's auto-continue (coordinator, 2026-12-12): option (a), keep the warning, no route; see
    Open issues. The capability-matrix note now says the route condition is not claimed by any grade and that
    multibin-limit gets no condition.
  - N1: `unbinned_fit.py` main catches `applicability.DeclarationMissing` only (other RuntimeErrors propagate as at
    FORK). Test `Cli.test_only_a_missing_declaration_is_incomplete`.
  - N2: both citations verified by the reviewer on INSPIRE (JHEP 06 (2019) 030, DOI 10.1007/JHEP06(2019)030,
    arXiv:1901.04645; EPJC 82 (2022) 393, DOI 10.1140/epjc/s10052-022-10254-8, arXiv:1911.01303). The equation
    number 3.15 is unverified: marked so in this record; left in the `eff_bin_log_likelihood` docstring because that
    function is on the study path (changing its docstring would change the pinned AST).
  - N3: `nuisance-modeling.md` now says "the flat-prior marginal of the Barlow-Beeston model (a negative binomial;
    full Barlow-Beeston profiles that mean instead)".
  - N7: the `BB_INPUT_HELP` whitespace restored (the line is now identical to FORK).
  - N4 (effective-mc-entries counts whole templates, not bins), N5 (disclosure adequate), N6 (reviewer's independent
    400-toy sandwich check agrees), N8 (mean-weight wbar is a declared choice): recorded, no change. N4's reason text
    sits in the contract; changing it would regenerate the applicability table, left for a later package.
  - Study path: AST diff of core/stats/template_fit.py, 48ce258f0 against the fix commit
    (`$HUB/.hepstats/MOD-1/study_path_ast.txt`): the top-level nodes that differ are `_toy_failure_warning` and
    `eff_toys_loaded`; the name closure of the study's imports (eff_fit, bb_fit, wbb_fit, FAILED_OUTCOMES, ToyError;
    54 nodes) contains neither. statistical_toys.py, toy_ensemble.py, the study script and the prereg are unchanged.
    So MOD-1-mc-statistics-19 stays frozen at 48ce258f0.
- r2 (2026-12-12, `$HUB/.hepstats/tmp/review-MOD-1-r2/review-r2.md`): ACCEPT-CONDITIONAL, no B findings; C1, C2, N1, N7
  verified fixed, the study path independently confirmed unchanged. Handled in the commit after b312d57e2:
  - C1-r2: boundary fits were "used" and invisible to the ledger. eff-toys now reports `pulls_used` per template and
    fit and `boundary_fits_effective_likelihood` (counts, largest fraction, limit); `toy-failure-rate` evidence gains
    `boundary_fits`; new warn condition `boundary-fits` (contract eff-toys, table regenerated) fires when a template's
    boundary fraction of the used toys exceeds the binomial standard error of a 1-sigma coverage (the same rule as
    toy-failure-rate, no new number). Documented in core-stats-commands.md (template_fit section and section 37):
    pulls and coverage leave out boundary fits and are conditional on being off the boundary. Tests: the real case
    (bkg 0.5, seed 9) now warns `boundary-fits` and `pulls_used + boundary_fits = toys_used`;
    `test_forced_boundary_fits_are_warned` forces 40% of the fits onto the bound (20 of 50): warned, pulls_used 30;
    unforced: pass.
  - N3: the sentence now reads "For equal weights it equals the flat-prior marginal ...; for exact MC it equals the
    Poisson likelihood."
  - N: the eff-toys warning says "skipped as empty or with a bin of net weight <= 0" (parameter of
    `_toy_failure_warning`; the bb-toys and wbb-toys text is unchanged, tested).
  - Pre-existing defect, not fixed here (for a later package): FORK `wbb-toys` with nuisances raises OverflowError in
    the Barlow-Beeston bin solver (`template_fit.py` `_bb_bin_w`, about line 588), identically at FORK and HEAD
    (reviewer probe N3-r2). See Open issues.
  - Study path again (`$HUB/.hepstats/MOD-1/study_path_ast_r2.txt`): the nodes differing from 48ce258f0 are the
    module docstring, `_run_eff`, `_toy_failure_warning` and `eff_toys_loaded`; none is in the 54-node closure of the
    study's imports; statistical_toys.py, toy_ensemble.py and the study files are unchanged. mc-statistics-19 kept.
- r3 (2026-12-12, `$HUB/.hepstats/tmp/review-MOD-1-r3/review-r3.md`): ACCEPT. Notes for the step-10 docs commit:
  - N1-r3: `boundary-fits` checks only the effective-likelihood fit; the naive fit's boundary counts and
    `pulls_used` are reported but not flagged (the naive fit is the comparison baseline). The docs commit adds
    "(effective-likelihood fit)" to the condition's sentence in core-stats-commands.md.
  - N2-r3: a non-failed fit off the bound without a positive Hessian variance (covariance-warning) is in neither
    `pulls_used` nor `boundary_fits`, so their sum can be below `toys_used` (never seen in 25 probes). The docs
    commit says "pulls_used counts the toys with a pull" in core-stats-commands.md; the eff-toys output note
    ("pulls_used counts the rest") is left as it is, so that `template_fit.py` stays at 503ba9397 and the step-10
    readers stay the real readers of the docs change (its closure is about 270 modules).
  - N3-r3: `toy-failure-rate` uses lost/toys and `boundary-fits` boundary/used with the same limit; this is
    intended and is not to be aligned.
  - Carried: "eq. 3.15" stays unverified and is not cited as verified.
- r4 (2026-12-12, `$HUB/.hepstats/tmp/review-MOD-1-r4/review-r4.md`): ACCEPT-CONDITIONAL, no B findings; the verdict
  reproduced byte-identical. C1-r4 (two readers missed): fixed by the readers-final2 campaign above. N1-r4 and N3-r4:
  wording fixed above. N2-r4: the frozen study script reads `merged.get("counts", merged)` while block 7 writes the
  counts under `merged`; the extraction of that member is disclosed with both sha256 values (Verification). Future
  study scripts should accept `merged` (or the study template should name the key). N4-r4: the nuisance-modeling.md
  sentence says "because they treat ..." with the label "(diagnosis after the result, not tested)"; "probably
  because" would match the label better. Not changed: an edit of that line at a new commit would move the docs commit
  and the readers off 411e33b1c; left for the next docs edit. N5-r4: step 10 completes only after static-final-39,
  batch-privacy-final-41 and readers-final2 pass.

## Step 0 default tools

## Test timings and optional modules
- New modules (login node, lrun): `tests.core.test_effective_likelihood` about 3 s, `tests.adapters.test_unbinned_weighted`
  about 23 s (multithreaded BLAS; single-thread time measured in the pilot), `tests.core.test_mc_statistics_study`
  about 2 s. The second needs NumPy and SciPy (skips without them); none needs pyhf or ROOT.

## Deferred metamorphic tests
- None deferred: bin permutation and weight-scale invariance are in `test_effective_likelihood.py`.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| MOD-1-static-fork-2 | full | aa2455991 | static-fork (check, static layout; config cce849fcad50, bundle 8e6ff92d75e1; 8-node exclusion) | s001 | 8361656 | COMPLETED (492 s, 1884 MB, hpa-wn15) | 0.14 | complete (1/1) | 29 pass, 1 fail (packaging_scan, known), 2 skip; equal to static-head3 |
| MOD-1-static-head-4 | full | 48ce258f0 | static-head (check, static layout; config 2d01268f8932, bundle bdeb4952de24; 8-node exclusion) | requested | | | | | |
| MOD-1-batch-privacy-fork-15 | pilot (single chunk, own pilot) | aa2455991 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; S6 pilot resources, throttle 1; config af5d9cc016f4, bundle 8cfd5670136c) | s001 | 8361666 | COMPLETED (164 s, 366 MB, hpa-wn15) | 0.05 | complete (1/1) | the same failure as HEAD (known size drift) |
| MOD-1-batch-privacy-head-16 | pilot (single chunk, own pilot) | 48ce258f0 | batch-privacy-head (same; config 521da2316ab0, bundle 30499b552bf6) | requested | | | | | |
| MOD-1-units-fork-17 | pilot (c0000 of 33) | aa2455991 | units-fork (739 modules, 33 chunks of 23, throttle 12; config 8ee22c9a75df, bundle bbcf09430e37; max 67 core-hours) | s001 (c0000) | 8361670 | COMPLETED (311 s, 229 MB, hpa-wn20) | 0.09 | 1/33 | 23 modules OK |
| MOD-1-units-head-18 | pilot (c0000 of 33) | 48ce258f0 | units-head (742 modules, 33 chunks of 23, throttle 12; config 68a3c5ed0307, bundle e3b876073aa6; max 67 core-hours) | requested | | | | | |
| MOD-1-mc-statistics-19 | pilot (c0000 of 8) | 48ce258f0 | mc-statistics (study, 4000 items, 8 chunks of 500, seed 202654001, throttle 8; config 8b395706c156, bundle 325852396667; max 17 core-hours) | s001 (c0000) | 8361668 | COMPLETED (50 s, 37 MB, hpa-wn15) | 0.01 | 1/8 | 500 runs per test, 0 failed (outcome counts not read) |
| MOD-1-units-fork-33 | full | aa2455991 | units-fork c0001-c0032 (same list, chunking, config 8ee22c9a75df, bundle bbcf09430e37; pilot resources kept: pilot 311 s, 229 MB; throttle 12, 8-node exclusion) | requested | | | | | |
| MOD-1-units-head3-35 | full | 503ba9397 | units-head3 c0001-c0032 (config 475e1c8f5750, bundle f75a5529eb2a; pilot 330 s, 141 MB; throttle 12, 8-node exclusion) | requested | | | | | |
| MOD-1-mc-statistics-37 | full | 48ce258f0 | mc-statistics c0001-c0007 (config 8b395706c156, bundle 325852396667; pilot 50 s, 37 MB; throttle 8, 8-node exclusion) | requested | | | | | |
| MOD-1-units-fork-32, -units-head3-34, -mc-statistics-36 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-1-static-final-39 | full | 411e33b1c | static-final (step 10; check, static layout; config 11353f6242ed, bundle de37cce1944d; 8-node exclusion) | s001 | 8365374 | COMPLETED (455 s, 2426 MB, hpa-wn15, ended 12:10:53Z) | 0.13 | complete (1/1) | equal to static-fork check by check (29 pass, 2 skip, packaging_scan fail: the known size drift) |
| MOD-1-batch-privacy-final-41 | pilot (single chunk, own pilot) | 411e33b1c | batch-privacy-final (config 612b4bcf177d, bundle bfcfc4f9675e) | s001 | 8365375 | COMPLETED (233 s, 373 MB, hpa-wn15, ended 12:10:06Z) | 0.06 | complete (1/1) | equal to batch-privacy-fork (the same planted-account packaging failure, 4 tests) |
| MOD-1-readers-final3-49 | full | 411e33b1c | readers-final3 c0001-c0005 (same list, chunking, config 38c5b179b30c, bundle b9db3531f8e9; pilot resources kept: pilot 354 s, 159 MB, worst chunk estimated 1562 s; throttle 6, 8-node exclusion) | submitted | 8365475 | all 5 COMPLETED (209-327 s, hpa-wn15, ended 13:47:48-13:49:46Z) | about 0.4 incl. pilot | complete (6/6) | 145 of 148 OK; the 3 failures identical in units-head3 and units-fork (known) |
| MOD-1-readers-final3-48 | | | (plain block-5 request) | superseded by the 8-node exclusion request -49 | | | | | |
| MOD-1-readers-final3-47 (ran: job 8365381 c0000, COMPLETED 354 s, 159 MB, hpa-wn15, ended 12:32:30Z; 24 of 25 OK, test_python_api fails test_default_column_of_the_step0_table (look_elsewhere_2d euler), the known FORK failure, identical at FORK in units-fork) | pilot (c0000 of 6) | 411e33b1c | readers-final3: readers-final2's 147 plus test_extract_names (148 modules, `$HUB/.hepstats/MOD-1/readers3.mods`, 6 chunks of 25 (last 23), estimated 1536-1562 s each, exactly one module over 300 s in each, checked chunk by chunk; same MAX table `tmax2.json` (test_extract_names 155 s); throttle 6, 8-node exclusion; config 38c5b179b30c, bundle b9db3531f8e9; argparse proof: token equals readers3.list, set equals readers3.mods) | requested | | | | | |
| MOD-1-readers-final3-46 | | | (plain block-5 request) | superseded by the 8-node exclusion request -47 | | | | | |
| MOD-1-readers-final2-45 (REJECTED by the approver, closed) | pilot (c0000 of 6) | 411e33b1c | readers-final2: the 145 readers plus test_cosmic_ray_flux and test_coupled_backgrounds_m4 (review r4 C1; 147 modules, `$HUB/.hepstats/MOD-1/readers2.mods`, 6 chunks of 25 (last 22), estimated 1506-1537 s each, exactly one module over 300 s in each, checked chunk by chunk; same MAX table `tmax2.json`; throttle 6, 8-node exclusion; config fc44f98cf7e3, bundle 694ff7318273; argparse proof: token equals readers2.list, set equals readers2.mods) | requested | | | | | |
| MOD-1-readers-final-43 | | 411e33b1c | | superseded by readers-final2 (review r4 C1); never submitted | | | | | |
| MOD-1-readers-final2-44 | | | (plain block-5 request) | superseded by the 8-node exclusion request -45 | | | | | |
| MOD-1-readers-final-43 | pilot (c0000 of 6) | 411e33b1c | readers-final: readers of 503ba9397..411e33b1c (145 modules, `$HUB/.hepstats/MOD-1/readers.mods`, 6 chunks of 25, throttle 6; config 1f424cf51805, bundle 4beeafaab20d; max 13 core-hours) | requested | | | | | |
| MOD-1-static-final-38, -batch-privacy-final-40, -readers-final-42 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-1-units-fork-33 (ran) | full | aa2455991 | units-fork c0001-c0032 | submitted | 8364653 | all COMPLETED | see VALIDATION | complete (33/33) | 735 OK of 739; compared with HEAD3 |
| MOD-1-units-head3-35 (ran) | full | 503ba9397 | units-head3 c0001-c0032 | submitted | 8364679 | all COMPLETED | see VALIDATION | complete (33/33) | 736 OK of 742; two differences (above) |
| MOD-1-mc-statistics-37 (ran) | full | 48ce258f0 | mc-statistics c0001-c0007 | submitted | 8364743 | all COMPLETED (about 77 s each, hpa-wn19) | about 0.15 | complete (8/8), sha256 fd7adddc939c | fail (VALIDATION HEPSTATS-MOD1) |
| MOD-1-static-head3-27 | full | 503ba9397 | static-head3 (check, static layout; after review r2; config 775d12fce07e, bundle 08cba6230946; 8-node exclusion) | s001 | 8361669 | COMPLETED (504 s, 2410 MB, hpa-wn15) | 0.14 | complete (1/1) | equal to static-fork check by check |
| MOD-1-batch-privacy-head3-29 | pilot (single chunk, own pilot) | 503ba9397 | batch-privacy-head3 (test_batch_privacy alone; config c5f4b8535d8a, bundle 588fd0c969ce) | s001 | 8361658 | COMPLETED (191 s, 389 MB, hpa-wn20) | 0.05 | complete (1/1) | 1 module failed: test_planted_account_fails_the_packaging_check, identical to FORK |
| MOD-1-units-head3-31 | pilot (c0000 of 33) | 503ba9397 | units-head3 (the same 742 modules and order; FORK..503ba9397 gives the same set; config 475e1c8f5750, bundle f75a5529eb2a; token equals units-head.list) | s001 (c0000) | 8361660 | COMPLETED (330 s, 141 MB, hpa-wn15) | 0.09 | 1/33 | 23 modules OK |
| MOD-1-static-head2-21, -batch-privacy-head2-23, -units-head2-25 | | ce6e3d354 | | superseded after review r2 (fix commit 503ba9397); never submitted | | | | | |
| MOD-1-static-head3-26, -batch-privacy-head3-28, -units-head3-30 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-1-static-head2-21 | full | ce6e3d354 | static-head2 (check, static layout; after review r1; config afb8b298f469, bundle 7acc6cdf121c; 8-node exclusion) | requested | | | | | |
| MOD-1-batch-privacy-head2-23 | pilot (single chunk, own pilot) | ce6e3d354 | batch-privacy-head2 (tests.adapters.test_batch_privacy alone; config 66c1f8b99240, bundle 2a78d917c433) | requested | | | | | |
| MOD-1-units-head2-25 | pilot (c0000 of 33) | ce6e3d354 | units-head2 (the same 742 modules and order as units-head: FORK..800a04390 with the earlier list gives the same set, and ce6e3d354 adds only the regenerated reference inventory, already a changed file; per-module MAX table and 8-node exclusion; config bd729da55678, bundle df6c67e1db70; argparse proof: token equals units-head.list) | requested | | | | | |
| MOD-1-static-head-4, -batch-privacy-head-16, -units-head-18 | | 48ce258f0 | | superseded after review r1 (fix commits 800a04390, ce6e3d354); never submitted | | | | | |
| MOD-1-static-head2-20, -batch-privacy-head2-22, -units-head2-24 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-1-static-fork-1, -static-head-3, -batch-privacy-fork-5, -batch-privacy-head-7, -units-fork-9, -units-head-11, -mc-statistics-13 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-1-batch-privacy-fork-6, -batch-privacy-head-8, -units-fork-10, -units-head-12, -mc-statistics-14 | | | (8-node exclusion requests written with kind full: the first request of a campaign must be a pilot) | superseded by the pilot requests -15 to -19 (same config and bundle) | | | | | |

## Open issues
- Decision 2026-12-12 (coordinator, under the user's "auto continue with your recommendation"; A4 #5): option (a)
  for this run. The FAIL verdict stands as recorded (A9.6 Evidence: a failed verdict is a result), the grade is not
  raised, the measured conservativeness stays documented, and the seed-999 diagnosis stays labelled post-hoc, not
  evidence. Option (b), a new preregistered study with Poisson-like MC counts (a new study file, never an edit of
  this prereg), is a proposed follow-up for the next run and a gate-3 item; it is not run now (about 2100
  core-hours remain, and the user said to stop after phase 3). VALIDATION HEPSTATS-MOD1 already says the new study
  is not run, so it is unchanged and the docs commit stays 411e33b1c.
- Study result (2026-12-12): `mc_statistics` fails its POI-variance family on the conservative side (both the
  effective likelihood and full Barlow-Beeston overstate the variance by about 35% with fixed-size fully contained MC
  at k = 0.5). A failed verdict is a result; no toys are added. Options for the user (A4 #5, a new preregistration):
  (a) accept the result, keep the grade at demonstrated-on-synthetic-data and the documented conservativeness;
  (b) a new preregistered study with nearly Poisson MC counts (open acceptance), the configuration the
  Barlow-Beeston model assumes, to test the method there (diagnosis run, seed 999, 400 toys: Delta about +0.07);
  (c) both. Recommendation: (c), with (b) as a new study file, never an edit of this prereg.
- Disclosure: the fresh-context approver of MOD-1-mc-statistics-37 read the pilot output with the covered counts of
  500 items (orchestrator report); the package subagent did not.
- Decision 2026-12-12 (coordinator, under the user's auto-continue; review r1 C3): option (a) below, keep the
  warning and do not route; recorded spec deviation (T2 precedent); the condition is not claimed in any capability
  grade; multibin-limit gets no condition. Still open for the user's final decision.
- Pre-existing defect (**done 2026-12-26**, sci-fix TEMPLATE-FIT-YIELD-AT-ZERO; review r2): `template_fit.py wbb-toys` with nuisances raises OverflowError in `_bb_bin_w`
  (about line 588) at FORK and HEAD alike; outside MOD-1's change, left for a later fix package.
- Spec deviation for the user (A4 #8 option, not blocking): BB-lite bins with few equivalent MC events are warned
  (`bb-lite-mc-statistics`), not routed automatically. Options: (a) keep the warning (additive, Q6; recommended for
  now); (b) route inside `likelihood_limits.py` by switching those bins to a Poisson (gamma) MC constraint, which
  changes the numbers of existing inputs with small mc_stat counts (A4 #8, needs the user's approval and a FORK/HEAD
  verdict list); (c) refuse such inputs (A4 #8; stronger than the spec).
- Citation check: the effective-likelihood reference (Argüelles, Schneider, Yuan, JHEP 06 (2019) 030,
  arXiv:1901.04645, eq. 3.15) and the Langenbruch 2022 reference were written from the existing references and the
  formula itself; the form is verified by the negative-binomial oracle. A hep-citations check of the DOI is
  recommended at review.
- Merge notes: `core/stats/applicability_table.json` (regenerate after merging siblings), `docs/capability-matrix.md`
  (two capability rows after the SEL-6 row; three applicability rows and one note at the end), capability-map
  fits-and-limits items (MOD-1 appended after SEL-4), `core-stats-commands.md` Contents 37, CHANGELOG Unreleased,
  `tools/build_applicability_table.py` PREFIXES, `adapters/unbinned-fit/adapter.json` tests.
