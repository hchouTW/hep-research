# TST-1 Multivariate/unbinned GoF and two-sample tests

- Spec: Part B §6.3 TST-1 (phase 2, order 2.3; depends on INF-2)
- Branch / FORK: hepstats/tst-1 / fa7345440
- Status: in progress (step 10: waiting for jobs)

## Current state check
- Search commands: `rg -n -il 'two.sample|two_sample|energy.distance|energy_distance|maximum mean discrepancy|\bMMD\b|anderson|kolmogorov|ks_2samp|kstest|lilliefors|kruskal'`
  over skills/, core/, adapters/, contracts/, tools/, examples/ (docs/dev, CHANGELOG, VALIDATION read, not edited);
  `rg -n 'permutation_test|permutation_p_value' core skills`; `rg -n 'unbinned' skills/hep-statistics/scripts/split_consistency.py`.
- Existing implementations found:
  - `skills/hep-ml/scripts/domain_shift_report.py:69-118`: `kolmogorov_sf`, `n_eff`, weighted `ks_test` (asymptotic
    Kolmogorov p with n_eff, Stephens' correction), `wasserstein`, `binned_chi2`, and a grouped-CV logistic classifier
    test; all asymptotic, no permutation calibration; hep-ml owns it.
  - `core/stats/resample.py:341` `permutation_test` (INF-2): scalar statistics (mean, median) of two 1D samples; exact
    enumeration up to 200000 arrangements, else (1 + k)/(B + 1). Not a multivariate or weighted statistic.
  - `skills/hep-statistics/scripts/sweighted_fit.py:139`: Kruskal-Wallis (`scipy.stats.kruskal`) as an independence
    check of an sWeighted fit; `inference-recipes.md:147`: a KS uniformity test of calibrated p-values (text).
  - KS with fixed parameters used as checks: `modulation_series_fit.py:2707` (pulls vs N(0,1)),
    `examples/modulation-series-fit/closure.py:162`, `adapters/acts-tracking/assets/fixture_tools/check_t07_generator.py`.
  - `split_consistency.py`: Gaussian vectors with covariances only (generalized chi2, pairwise Sidak, Gaussian toys).
  - No energy, MMD, kNN, k-sample AD or weighted two-sample tool on the statistics side; no Lilliefors handling.
- Differences from the spec's "Current state": none material. Sharing with hep-ml: `tools/check_layering.py` forbids
  importing another skill's script, and moving hep-ml's functions is beyond Q4 (appends and links only); as in INF-2
  the implementations live in `core/stats` (importable by hep-ml later) and hep-ml's reference gets a link (Q4).

## Scope
(a) As specified. Deliverables: `two_sample.py` (energy, kNN, MMD, Anderson-Darling, 1D KS; permutation-calibrated
p-values (1 + #{T_b >= T_obs})/(B + 1); weighted events); an unbinned mode of `split_consistency.py`; the "Goodness of
fit" section of `inference-recipes.md` extended, with the two-sample part split out into `references/two-sample.md`
(Appendix B: "split out if too long"). Additions within the correctness conditions: a centered bootstrap for samples
with different weight distributions (spec: "calibrate under the null of equal weighted distributions with a bootstrap
or toy construction and declare it"), and one-sample GoF operations so that the Lilliefors route exists. Negative
weights are rejected (spec option `reject`). No schema, vocabulary, contracts-version or CORE_VERSION change (a new
1.2.0 tool-contract instance only). hep-ml: one appended paragraph with a link (Q4 pre-approved); no hep-ml code
change. The default behaviour of `split_consistency.py` (`--mode gaussian`) is unchanged (new option only, Q6).

## Design
Files:
- `core/stats/distribution_tests.py` (new helper, no CLI; NumPy, SciPy for family CDFs): `Pooled` (k samples, weights,
  pooled-std scaling), `Statistic` (energy, mmd, knn, ad, ks as functions of per-sample mass vectors), 
  `permutation_null`, `bootstrap_null` (centered), `gof_statistic`, `fit_family`, `family_cdf`, `draw_family`,
  `kolmogorov_p` (scipy.stats.kstwo), `parametric_bootstrap`.
  - energy: sum_{i<j} (n_i n_j / N) (m_i - m_j)^T (-D) (m_i - m_j); for k = 2 the weighted energy distance (equals
    scipy.stats.energy_distance squared). mmd: the same with the Gaussian kernel, width = median pooled distance
    (label-free) or fixed. knn: Schilling's statistic, event weight (n_i/N) w_e / W_i. ad: sum_i n_i sum_t (F_i - H)^2
    h_t / (H (1 - H)), H = sum_i (n_i/N) F_i (Scholz-Stephens A2_kN / Pettitt when unweighted, no ties). ks: max over
    pairs of sup |F_i - F_j|.
  - Permutation: labels permuted with the (x, w) pairs. Centered bootstrap: (x, w) pairs resampled within each
    sample, statistic of m_i* - m_i (ad: H and its jumps fixed at the observed ones); keeps the weight distribution and
    its dependence on x (the case the spec names: data versus weighted MC). Ties count as exceedances (relative 1e-12).
- `skills/hep-statistics/scripts/two_sample.py` (new): operations `permutation`, `bootstrap`, `gof-reference`,
  `gof-parametric-bootstrap`; options `--input --statistic --resamples (999) --seed --scale (pooled-std) --bandwidth
  (median) --neighbours (5) --applicability --allow-outside-validated-range`; `execute()` importable.
- `split_consistency.py --mode unbinned` (options `--statistic --calibration --resamples --scale --applicability`):
  converts the splits to a `two_sample.py` input, runs `execute()`, carries its ledger; verdict with `--alpha`.
- `contracts/tool_contracts/two_sample.json` (1.2.0) and the regenerated `core/stats/applicability_table.json`.
- Docs: `references/two-sample.md` (new; reachable from the hub `core-stats-commands.md`, section 18, and from
  `inference-recipes.md` and `skill-scripts.md`), `inference-recipes.md` (GoF bullet appended), `skill-scripts.md`
  (line before the last bullet), `core-stats-commands.md` (Contents 18, section, caps row), hep-statistics README
  (twenty references, script line), hep-ml `robustness-and-distribution-shift.md` (appended link, Q4),
  `docs/capability-matrix.md` (capability row, four applicability rows), `docs/capability-map.json` (TST-1 in
  `split-consistency`), generated capability map, reference inventory, `tools/skill_scripts.json`, CHANGELOG.
- Registries: `MISSING_FILE_ARGS` (test_cli_robustness), `HELPERS` (test_core_stats_guide), `NO_CLI`
  (test_cli_input_fuzz), `core/OWNERS.json` `modules.stats.files`, `LATER_CONTRACTS` (appended line).

Applicability conditions (tool contract; ledger items with these names):

| Operation | Conditions (on_fail) |
|---|---|
| permutation | `non-negative-weights` (reject), `weight-exchangeability` (route to bootstrap; holds for unweighted samples, weights constant within each sample, or the declaration `joint-exchangeable`), `exchangeable-under-null` (declared; warn), `reference-not-fitted` (declared; warn), `enough-resamples` B >= 999 [Proposal] (warn) |
| bootstrap | `non-negative-weights` (reject), `mass-statistic` (refuse knn), `independent-events` (declared; warn), `validated-sample-size` min n_eff >= 100 (warn; from the study design; enforced by the cap below), `reference-not-fitted` (warn), `enough-resamples` (warn) |
| gof-reference | `reference-distribution-known` (ks only; route to gof-parametric-bootstrap), `parameters-independent-of-sample` (route to gof-parametric-bootstrap: Lilliefors), `no-ties` (warn), `independent-events` (warn) |
| gof-parametric-bootstrap | `independent-events` (warn), `enough-resamples` (warn) |

Shared conditions: davies, ensemble-consistency, flip-flopping do not apply (reasons in the contract). Caps:
resamples <= 100000 (partitioning, not overridable); pooled events <= 5000 for energy, mmd, knn and <= 100000 for ad,
ks and GoF (overridable, `outside-validated-range`); the centered bootstrap's smallest effective sample size >= 100
(`MIN_BOOTSTRAP_N_EFF`, a lower-bound cap named `bootstrap smallest effective sample size`, overridable: below it
the run is rejected with exit 2 unless `--allow-outside-validated-range` is given, and the output is then labeled
`outside-validated-range`; listed under bootstrap and permutation, which can route to the bootstrap;
`split_consistency.py --mode unbinned` has the same option). Added after the user's decision on A4 #5 (condition 3,
2026-12-07). Bandwidth: median heuristic of the pooled sample or a fixed
number; no label-dependent choice is offered (spec condition 2). Ledger items: one per condition that applied; no new
ledger action or vocabulary value.

Test plan (`tests/skills/hep_statistics/test_two_sample.py`, fast tier): oracles (energy vs SciPy's energy_distance,
KS vs ks_2samp, AD vs Pettitt's formula, MMD and kNN vs loops, one-sample KS and exact p vs kstest, one-sample AD vs
its sum, permutation KS p vs exact ks_2samp within 4 MC errors); the Lilliefors negative test (criterion in the
module docstring, fixed before the first run); negative benchmarks (rejected inputs, routes, refusals, caps, unknown
override, missing declaration); metamorphic tests (event order, sample order, per-sample weight factor, translation,
label-free bandwidth, same seed same p, zero centered masses); ledger propagation to `result_artifact.py` and the
publication gate; contract equals table; `split_consistency.py --mode unbinned` (three splits, verdicts, inputs,
gaussian default unchanged).

Tiers (A9.6; login-node micro-benchmark, 2026-12-07, single BLAS thread): uniformity study about 0.75 CPU-s per toy
index (28 configurations, B = 999) -> 10000 toys about 2.1 CPU-hours; power study about 1.3 CPU-s per toy index (69
configurations) -> 1000 toys about 0.4 CPU-hours. Both are studies (Slurm), not committed tests. The study script pins
the BLAS threads to one (an unpinned run used about 35 CPU-s per toy index in thread contention).

Exploration before the preregistration (login node, recorded here because it informed the bootstrap validated range;
no study numbers): centered bootstrap, 1D, an unweighted N(0,1) sample against x ~ N(0, 1.5^2) weighted to N(0,1), B =
199, rejection rate at alpha = 0.05 (400 toys; 600 at n = 200; 800 at n >= 500): n = 30: energy 0.068, ks 0.093, ad
0.068, mmd 0.063; n = 50: 0.048, 0.068, 0.068, 0.063; n = 100: 0.043, 0.050, 0.050, 0.038; n = 200: 0.052, 0.060,
0.062, 0.050; n = 500 (ks, ad): 0.045, 0.030; n = 1000: 0.051, 0.059; 3D n = 50: energy 0.048, mmd 0.043; 3D n = 100:
0.035, 0.043. So the bootstrap is tested at 200 against 200 events (1D and 3D) and recorded at 50 against 50.

Preregistered studies (committed before the first request; `docs/dev/hep-statistics-plan/studies/TST-1/`):
- `uniformity.prereg.json` (script `uniformity.py`): 23 tested configurations plus one negative control (permutation
  P1 1D 50/80 all five statistics, P2 3D 60/90 energy/mmd/knn, P3 weighted joint-exchangeable 80/80 energy/ks, P4
  three samples 40/50/60 energy/ad; bootstrap B1 1D 200/200 data vs weighted MC energy/mmd/ks/ad, B2 3D 200/200
  energy/mmd; parametric bootstrap with fitted Gaussian and exponential parameters, KS and AD, n = 50; exact Kolmogorov
  reference with fixed parameters; negative control: the Kolmogorov p-value with fitted parameters), recorded B3 1D
  50/50; levels 0.01, 0.05, 0.10; m = 72; z = z_{1-0.05/72} = 3.197; N = 10000 per configuration; two-sided for
  continuous statistics, one-sided for ks, ad, knn; seed 20261207; chunks of 200.
- `power.prereg.json` (script `power.py`, the same code): 69 recorded configurations (1D location shifts 0 to 0.5 and
  scale factors 1.1 to 1.5 for all five statistics; 3D shifts and a correlation deformation with unchanged marginals
  for energy/mmd/knn; weighted shifts under the bootstrap for energy/ks), levels 0.01 and 0.05, N = 1000, seed
  20262001 (first 20261208; moved before any batch run, see below), chunks of 50.
- Pre-run change (2026-12-07, user decision on A4 #5, condition 5): the power seeds seed + c (c = 0..68,
  20261208..20261276) overlapped uniformity's (20261207..20261234), so the two studies could share toy streams. The
  power seed is now 20262001 (20262001..20262069, disjoint), recorded in `power.prereg.json` under `pre_run_changes`
  (date, old and new value, reason, authority); no batch run of either study had started.
- Additivity: two partial runs (items 0-2, 2-4) sum to the one-run counts (items 0-4); the same items give identical
  counts with and without the BLAS-thread pin (login node).

## Verification
- Baseline: campaigns static-fork and units-fork at FORK fa7345440 (pending; Batch runs). `packaging_scan` fails at
  FORK because VALIDATION.md is over 2 MiB: a known integration-wide condition (FIX-VALIDATION-VOLUMES splits the
  file); recorded as known in the comparisons.
- Tests (login node, S3 Python 3.13, NumPy 2.4.6, SciPy 1.17.1): `tests.skills.hep_statistics.test_two_sample` 27
  tests OK, about 3.4 s.
- Full checks: static-head and units-head campaigns at 0168606b7 (pending; Batch runs). Login-node step-7 checks at
  the working tree of 0168606b7: `check_wiring --since FORK` pass (after the README helper count 48 -> 49);
  `check_routing_static` ok; `measure_entrypoints --no-cli` ok; `skill_scripts --check` up to date;
  `reference_inventory --check` pass; `capability_map --check` ok; `build_applicability_table --check` not stale;
  `contracts/tool_contract.py two_sample.json` pass; `tests.skills.test_routing_tables` OK; `check_naming --base
  BASE_COMMIT` no new findings (five test names renamed: no abbreviations `knn`, `ad`, `mmd`, `sps`); CHANGELOG.md and
  VALIDATION.md diffs append-only. Registry modules: `test_core_stats_guide` dependency marker fixed (two_sample.py
  imports NumPy/SciPy lazily, so no marker); `test_cli_input_fuzz` gets a per-script fill (`--statistic ks` for
  two_sample.py, since the shared `mean` is not one of its choices); both rerun on the new scripts OK.
- Studies: uniformity (10000 toys, 50 chunks of 200) and power (1000 toys, 20 chunks of 50) pilots requested;
  additivity of `run` rechecked on two toys at 0168606b7.
- Second round (after the approver's review and the user's A4 #5 decision, 2026-12-07): the bootstrap range is
  enforced (commit 13a3f9e9e; `test_two_sample` 30 tests OK, about 4 s; `tool_contract` pass; applicability table not
  stale; `skill_scripts --check` ok after regeneration), the docs and the power seed follow (ed6ce6f87;
  `reference_inventory --check` pass; `power.py run` on one toy with the new prereg OK). All campaigns are prepared
  again at the commit of this record (static-head, both units pilots with one list, uniformity and power);
  static-fork-1 (FORK unchanged) is kept.
- Module list (second round, `$HUB/.hepstats/TST-1/units-v2.txt`, 155 modules, the same list at FORK and HEAD;
  `test_two_sample` does not exist at FORK and fails there by design). Coverage rule: the list is the union of these
  classes; every test module of the tree (`tests/**/test_*.py`) was checked against each; files changed =
  `git diff --name-only FORK HEAD` (29 files):
  1. Named readers (120 modules): the module names a changed file by path, file name, file stem or dotted module
     name, also as joined path pieces (`"docs" / "capability-map.json"`); generic names (README.md, SKILL.md,
     CHANGELOG.md, OWNERS.json) count only with their folder (`hep-statistics/README.md`, `"core" / "OWNERS.json"`)
     or as `CHANGELOG` (so `test_scifix_ledger` is in). The stems `power` and `uniformity` of the study scripts are
     ordinary words: they add about 70 modules that only use the word; kept (a superset costs time, not coverage).
  2. Import readers: the static import closure inside the plugin (every import statement, module- or
     function-level, AST; bare names resolved in the importer's folder and the script folders) reaches a changed .py
     file. All 8 such modules are already in class 1 (two_sample.py is loaded by path, not imported).
  3. Whole-tree scanners, copiers and folder readers: `test_batch_privacy` (git ls-files copy, `check_packaging.py
     --root`), `test_e6_harness_carried` (rglob over the plugin root), `test_constant_literals` (skills/ and core/
     code), `test_subprocess_timeouts` (tests/*.py), `test_outputs_keep_their_version` (copies contracts/ and core/),
     `test_executor_b2` (copies a scripts folder), `test_handoffs` (rglob of .json/.md/.py over the plugin),
     `test_cosmic_ray_flux` (every skills/*.md), `test_coupled_backgrounds_m4` (every JSON under the plugin),
     `test_check_packaging_size`, `test_shipped_links`, `test_check_layering`, `test_reference_soft_budget`,
     `test_check_instruction_text`, `test_check_retired_names`, `test_no_bytecode`, `test_ci_plan`, and the routing
     tests that read references or the capability map (`test_routing_tables`, `test_theory_routing` globs
     `*/references/*.md`, `test_ml_inference_routing` reads hep-ml and hep-statistics references).
  4. The first-round list (`units-head.txt`, 54 modules; 20 of them are in no class above, kept).
  Checked and left out, with the reason (every module that globs, walks or copies and is not in the list): scans or
  copies of temporary trees, run outputs or stores (`test_detsim_run`, `test_partition_robustness`,
  `test_partition_guard_variables`, `test_side_effects_f13`, `test_revocation`, `test_check_manuscript_main`,
  `test_communication_audit`, `test_terminology`, `test_review_end_to_end`, `test_review_generator`,
  `test_review_repair_check`, `test_workflow_c6`, `test_workflow_native`, `test_silicon_hits`, `test_scifix_advisories`,
  `test_train_bdt`, `test_propagation_fit`, `test_event_display_templates`, `test_t07_evaluation_scoring`,
  `test_check_packaging_rules` (a temp tree), `test_detsim_allpix`, `test_design_reproducible`, `test_g4sim_run`,
  `test_literature_lookup`, `test_t04_evaluation_tasks`, `test_analysis_to_paper`, `test_bc_fragmentation`,
  `test_design_space_spectrometer`, `test_detector_resolution_and_recasting`, `test_multi_era_fit`,
  `test_numbers_from_artifacts`, `test_reconcile_check_runs`, `test_run_all_checks`, `test_run_all_checks_git`); fixtures, examples or
  one adapter's or skill's assets, none of which TST-1 changes (`test_acts_fake_rate`, `test_crdb_query`,
  `test_destriper`, `test_detsim_plan`, `test_detsim_missing_dependency`, `test_adapter_missing_dependency`,
  `test_photon_likelihood_negative`, `test_t04_evaluation_core`, `test_t08_scoring`, `test_g4sim_inventory`,
  `test_g4sim_translate` (examples specs), `test_contracts` (artifact fixtures), `test_crprop_degeneracy` and
  `test_crprop_transport_breaks` (contracts/fixtures, examples, profiles), `test_gate_verdict_snapshot` (examples,
  fixture artifacts), `test_input_inspector` (CSV files and the JSON of profiles/ and examples/), `test_profile_vocab_hint`,
  `test_response_contract`, `test_review_filter_contract`, `test_robustness`, `test_schema_keywords` (contracts/schemas,
  adapter schemas), `test_simcal_schemas`, `test_constants`, `test_provider` (core/provider), `test_simcal_compat`,
  `test_simcal_g4sim_binding`, `test_simcal_migrate`, `test_simcal_specialization`, `test_simcal_phase3_g4cals`,
  `test_communication_project`, `test_contract_baseline_gaps`, `test_custody`, `test_geant4_upgrade`,
  `test_ml_provenance_gate`, `test_profile_loading`, `test_project_preflight`, `test_reference_profile_kind_d13`,
  `test_simulated_dataset`, `test_skill_names`, `test_check_geant4_study`, `test_design_f4_label`,
  `test_design_search_g4`, `test_detector_atlas`, `test_g4kit`, `test_f_s12_g4kit_geometric_defaults`,
  `test_f_scope_g4kit_listing`, `test_ams_flux_ratio`, `test_bc_propagation_fit`, `test_collider_angular`,
  `test_design_minimal_spectrometer`, `test_reconstruction_calorimetry`, `test_reconstruction_photon_likelihood`,
  `test_reconstruction_tracking`, `test_diagrams` and `test_lint_task`/`test_task_authoring` (examples/),
  `test_invariants`, `test_review_eras_m3` (measurement fixtures and assets)); another skill's own references, which
  TST-1 does not change (`test_reference_links` of hep-detector and hep-measurement, `test_reference_values`,
  `test_method_references`); a fixed file list (`test_g4sim_digi_packaging_scan`); `test_validate_skill_bundle` (copies
  the hep-computing skill only); `test_companion_independence` (.github workflows); `test_scifix_schemas` (advisories
  and schemas); `test_store` (names check_packaging in a comment only); `model.glob` method calls, not file globs
  (`test_fault_injection`, `test_stats_interpolation`, `test_stats_p0_regressions`, `test_stats_weighted_mc`).
  Modules that name a changed folder but run one fixed, unchanged file in it (for example other scripts of
  `skills/hep-statistics/scripts`, other `core/stats` modules) are not readers of a changed file and are left out.
  Estimated runtime 4190 s by `tools/module_timings.json` (135 timed, the rest at the median); chunks of 5 modules
  (31 chunks, list order); the longest chunk is about 510 s.
- Module list, third round (`$HUB/.hepstats/TST-1/units-v3.txt`, 789 modules: every `tests/**/test_*.py` module;
  the same list at FORK and at 123eee5b8). It supersedes the second-round list (which missed readers through tools
  run as subprocesses or loaded by path). Added sweep (class 5 of the coverage rule): a test that runs a plugin module
  as a subprocess, through importlib or runpy, or imports it, where that module reads a changed file. Readers: a
  non-test module whose string literals (docstrings and comments excluded) name a changed file by path or file name,
  or that lists the folder of a changed file (`contracts/tool_contracts`, `core/stats`,
  `skills/hep-statistics/scripts`, `skills/hep-statistics/references`, `skills/hep-ml/references`); then, to a fixed
  point, every module that imports a reader or names a reader's file (generic names such as `run.py` only with their
  folder). Result: 38 direct readers (for example `tools/check_routing_static.py` and `tools/check_wiring.py`
  (capability map), `contracts/recipe_semantics.py`, `contracts/tool_contract.py`, `contracts/design.py` and
  `tools/build_applicability_table.py` (all tool contracts), `core/stats/applicability.py` (the applicability table),
  `tools/reference_inventory.py`, `tools/skill_scripts.py`, `tools/check_layering.py` (OWNERS.json),
  `tools/check_ownership.py` (capability matrix)), 705 readers with their importers and runners, and 592 more test
  modules, so the union is 747 of the 789 test modules; the 42 left (for example `test_constants`, `test_status`,
  `test_g4sim`, `test_pyhf_shape`, the hep-theory essentials tests) cost about 80 s, so the whole tree is taken instead
  of arguing each one: no test module under `tests/` is left out. Both rejected modules are in
  (`tests.routing.test_routing_static`, `tests.contracts.test_contract_baseline_gaps`).
  Left out (corrected in the fourth list below): the profile test modules under hyphenated profile folders; the
  third list's count and reason were incomplete. Estimated 9864 s by `tools/module_timings.json`; the list is ordered by a longest-first
  packing so that the 25 chunks of 32 modules stay short (longest about 760 s); throttle 25 (block 5 sets min(50,
  chunks)).
- Static comparison (2026-12-08): static-fork-1 (fa7345440) and static-head2-7 (123eee5b8), the same 32 checks of
  `run_all_checks.py --part static --no-cli`: 29 pass, 2 skip (`claude-plugin-validate`, `codex-plugin-load`), 1 fail
  at both: `packaging_scan`, its only finding `VALIDATION.md` large-file (2143662 bytes), the known integration-wide
  condition (FIX-VALIDATION-VOLUMES). No check changed status: no new failure.
- Power pilot (power2-11, c0000, 50 toys): every one of the 69 configurations has 50 toys; 71 s wall on one CPU. The
  full request power2-16 covers c0001-c0019 with the pilot's configuration (config hash d0790806..., same bundle),
  so the 1 CPU / 2000 MB / 01:00:00 limit has a wide margin and the throttle stays 20.
- Power study result (2026-12-08): `power2.merged.json` status complete, 20/20 chunks, no problems; evaluated with
  `power.py verdict` of the run worktree at 123eee5b8 against the committed `power.prereg.json` (byte-identical),
  rule as pre-registered, no post-hoc change: verdict **recorded** (all 69 configurations have exactly N = 1000
  toys; no pass or fail, the spec states no power threshold). The rates and binomial errors are appended to
  VALIDATION.md (HEPSTATS-TST1-POWER) and to `two-sample.md` (power curves), as the prereg's `recorded_rule` says.
  Example rates at alpha = 0.05: 1D shift 0.3 energy 0.515, ad 0.534, ks 0.414, mmd 0.445, knn 0.113; 1D scale 1.5
  mmd 0.771; 3D correlation 0.7 knn 0.709, energy 0.180. The shift-0 points are recorded only (size is judged by the
  uniformity study). These two edits come after 123eee5b8, so a final static and targeted-module run at the final
  commit is still needed (with the uniformity evidence, in one campaign pair).
- Collected-output integrity (user decision 2026-12-08, after a ceph fault on hpa-wn22/23/24): every collected
  campaign gets a NUL-byte scan of its records/ (and outputs/) before use. Scanned 2026-12-08: static-fork (5 files),
  static-head2 (5), power2 (40), units-fork4 (34), units-head4 (34): no file contains a NUL byte. units-head4 ran on
  hpa-wn24 (a node that later went bad); the orchestrator also checked that all 32 module logs end with a summary.
  The power verdict above used power2 outputs that pass this scan.
- Units pilots (c0000, the first 32 modules of units-v4): units-fork4-14 and units-head4-15 both 32/32 modules OK;
  per module the same test count and status at FORK and HEAD (495 tests, 19 skipped at both); no difference. Full
  requests units-fork4-17 and units-head4-18 cover c0001-c0024 with each pilot's configuration (config hash and bundle
  equal to the pilot's; batch files unchanged).
- Scope of the 123eee5b8 evidence (approver note, 2026-12-08): the branch tip is not 123eee5b8 plus record-only
  commits. c6df6d80d changed `skills/hep-statistics/references/two-sample.md`, `docs/reference-inventory.json`,
  `docs/reference-inventory.md` and `VALIDATION.md` after it (the other later commits change only this record). So
  static-head2-7 and units-head4-15/-18 are the FORK versus 123eee5b8 comparison, not evidence for the final commit.
  Plan: once units-fork4-17 and units-head4-18 are collected (and the uniformity evidence is appended, which changes
  VALIDATION.md, two-sample.md and the inventories again), prepare one final pair at the final commit: static-final
  (`--layout static`) and units-final covering only the modules the coverage rule (classes 1 to 5 as above) reaches
  from `git diff --name-only 123eee5b8 <final>`, with every candidate left out given a reason, as before.
- Units comparison, FORK versus 123eee5b8 (2026-12-08; units-fork4-14/-17 and units-head4-15/-18, all 792 modules
  of units-v4, 25/25 chunks each, merges complete with no problems). NUL-byte scan of records/ and outputs/: 842 files
  each, none with a NUL byte; every module log has its unittest summary (searched in the whole file). Module by module
  (test count, OK/FAILED and the failure/error/skip counts): 790 modules identical. Differences: (1)
  `tests.skills.hep_statistics.test_two_sample`: absent at FORK (1 import error), 30 tests OK at HEAD (by design);
  (2) `tests.contracts.test_tool_contract`: FAILED at FORK (`efficiency.json`: `efficiency.py weighted --help` timed
  out after 60 s on the batch node, `tool.help_unchecked`), OK at HEAD; a timing failure in an unchanged tool, not a
  TST-1 effect. 11 modules fail at both commits, identically (same counts). Corrected 2026-12-08 (orchestrator):
  6 of them are font failures and are not evidence: the shared matplotlib font cache was rewritten empty at 01:32Z
  during the ceph fault (rebuilt about 05:00Z with the user's approval), so `Failed to find font DejaVu Sans` errored
  `test_ams_flux_ratio`, `test_collider_angular`, `test_detector_resolution_and_recasting`,
  `test_ml_classifier_to_inference` (setUpClass errors), `test_spectrum_plot_com5` and `test_ci_plan` (a plotting
  subprocess fails). They are rerun: at HEAD by units-final-21 (all 6 are in units-final.txt), at FORK by the
  single-chunk campaign units-fork-font. The other 5 fail identically at both commits for reasons unrelated to
  TST-1 (`test_batch_privacy`, `test_run_all_checks` (modules without a timing), `test_geant4_thin_silicon` (tool
  version), `test_published_comparison` (schema list), `test_qed_prediction` (missing results file in its temp run)).
  Result: no new failure at 123eee5b8 among the modules with valid evidence; the 6 font modules are pending rerun.
- Uniformity pilot (uniformity2-10, c0000, items 0-199): every one of the 28 configurations has 200 toys; 68 s on
  one CPU (hpa-wn23). Full request uniformity2-19 (c0001-c0049) with the pilot's configuration (config hash
  8983c82d..., same bundle; batch file unchanged).
- Final-commit confirmation pair (planned 2026-12-08, before the uniformity evidence): at the commit of this
  record entry, static-final (`--layout static`) and units-final over `$HUB/.hepstats/TST-1/units-final.txt` (742
  modules). Files changed from 123eee5b8: `VALIDATION.md`, `docs/reference-inventory.json`,
  `docs/reference-inventory.md`, `skills/hep-statistics/references/two-sample.md` and this record. Coverage rule as
  above: class 1 named readers (17 modules), class 2 none (no .py changed), class 3 the whole-tree scanners that read
  .md or .json files (`test_batch_privacy`, `test_e6_harness_carried`, `test_handoffs`, `test_cosmic_ray_flux`,
  `test_coupled_backgrounds_m4`, `test_check_packaging_size`, `test_shipped_links`, `test_reference_soft_budget`,
  `test_check_instruction_text`, `test_check_retired_names`, `test_no_bytecode`, the routing tests), class 5 the
  sweep (13 direct readers: `tools/check_wiring.py` and `tools/reference_inventory.py` (they list the hep-statistics
  references), `two_sample.py` (names two-sample.md), `tools/check_instruction_text.py`, `tools/check_retired_names.py`,
  `propagation_fit.py`, the cr-flux-fits and cr-propagation workflow checks, `examples/bc-usine-reproduction/run.py`
  and four cr_propagation fixture scripts (VALIDATION.md); then their importers and runners: 738 test modules). Three
  heuristic hits were checked by hand and are not readers: `contracts/validate.py` (its `rglob` walks an artifact
  root; "hep-statistics/references" occurs only in a message), `tests/core/simcal_phase5_gates.py` (globs log files),
  `docs/dev/hep-statistics-plan/jobs/hepstats_job.py` (checks that a study script lies under studies/, reads no
  record). Left out, 50 modules (about 480 s), none reached: they read only fixed files or trees TST-1 does not
  change since 123eee5b8 (core code, schemas, adapters, examples, other skills' references and scripts, SKILL.md;
  for example `test_constant_literals` reads only .py files, `test_schema_keywords` contracts/schemas,
  `test_review_question_tables` combinations.md, `test_skill_resources` SKILL.md and scripts, the hep-detector and
  hep-measurement `test_reference_links` their own skills, `test_step0_decision_tree` SKILL.md and unchanged scripts,
  `test_cli_input_fuzz_simcal_a/_b` the simcal scripts; the list is in the scratch output of the sweep and can be
  regenerated). The uniformity evidence will change VALIDATION.md, two-sample.md and the inventories again; if it
  is appended after this pair, a last static check plus the same reader set confirms it.
- Module list, fourth round (`$HUB/.hepstats/TST-1/units-v4.txt`, 792 modules, the same at FORK and 123eee5b8): the
  third list plus every test module outside `tests/` that the rule reaches, in the dotted `:` form:
  `profiles:theory:cr-positron-phenomenology:tests:test_model` and `...:test_artifacts` (the profile is not in
  `profiles/registry.json`, so `run_all_checks.py` has no profile-tests check for it and the static campaigns do not
  cover it; the rule reaches both: `test_model` imports the profile's `scripts/positron_model.py`, `test_artifacts`
  runs `contracts/validate.py`), and `docs:dev:cr-propagation:test_workflow_check` (runs
  `tools/check_layering.py`, a reader of `core/OWNERS.json`). All three exist at FORK and pass on the login node
  (`python3 -m unittest <dotted name>` from the plugin root). Every test module outside `tests/`:
  - the other 71 profile test modules (`profiles/*/*/tests/test_*.py` of profiles listed in `profiles/registry.json`):
    covered by the 14 profile-tests checks of the static campaigns (static-fork-1, static-head2-7; user decision,
    2026-12-07);
  - the 2 cr-positron-phenomenology modules and `docs/dev/cr-propagation/test_workflow_check.py`: in the list;
  - `skills/hep-computing/assets/event-display/test_page.py`: left out. It is not a unittest module (no TestCase): a
    command-line browser test of a built event-display bundle (`test_page.py BUNDLE_DIR`, needs Playwright and
    Chromium), so a unittest run would collect nothing from it; TST-1 changes nothing that it serves or drives.
  25 chunks of 32 (the last holds the three additions), throttle 25.

- Step-8 review response (2026-12-08; review `$HUB/.hepstats/reviews/TST-1-step8.md`, REJECT with B1 to B4):
  - B1 (kNN with tied distances): `Statistic("knn")` took the k nearest by a stable argsort, so equal distances were
    broken by pooled index, which encodes the labels. Fixed in `core/stats/distribution_tests.py`
    (`Statistic._boundary_ties`): for an event whose k-th neighbour distance r is tied (equal up to the relative
    1e-12, distance 0 included), the events closer than r count 1 each and the remaining places are shared equally by
    every event at distance r. The weights depend on the pooled distance matrix only, so the permutation null is exact
    again; `split_consistency.py --statistic knn` uses the same code. When no event has more candidates than places,
    the old neighbour index and the old mean are used unchanged, so the statistic is bit-identical (the info field
    `events_with_tied_kth_neighbour` counts the affected events). Checks: the reviewer's tied configurations (B = 199,
    alpha 0.05, 300 toys, scratch script) give 0.030 (integers 0..4, 90 then 30; was 1.000), 0.043 (30 then 90; was
    0.000), 0.057 (integers 0..19, 90 then 30; was 0.917), 0.060 (4x4 lattice, 60 and 60; was 0.080). No-tie
    equivalence: power2 chunk c0000 (toys 0-49, all 69 configurations, 15 kNN) and uniformity2 chunk c0000 (toys
    0-199, all 28 configurations, P1-knn and P2-knn) rerun locally with the fixed code reproduce the batch counts
    exactly (207 and 112 keys, no difference). So the power evidence (power2-16) and the uniformity request
    uniformity2-19 (frozen at 123eee5b8, continuous generators) stay valid. New tests (class `Ties`, 5 tests): a direct
    loop of the shared places on integer data; invariance under sample order and event order on a 2D integer lattice;
    continuous data have no tied boundary; permutation size on integers 0..4 in both size orders (100 toys, B = 99,
    1 to 15 rejections at alpha 0.05); the GoF ties warning. `test_invariances` now also checks the sample order for
    knn (it was skipped).
  - B2 (ties in goodness of fit): the `no-ties` reason claimed the Kolmogorov reference is conservative with ties,
    which holds only for a discrete hypothesized model; every family here is continuous, so ties make the test
    anti-conservative. Corrected in `two_sample.py` (`TIES_MESSAGE`), the contract (regenerated with the private
    generator) and `core/stats/applicability_table.json` (regenerated, `--check` ok). `gof-parametric-bootstrap` now
    checks `no-ties` too (warn, same reason; contract condition added). `two-sample.md` gains "Ties and discrete
    data" (permutation exact with ties for all five statistics, centered bootstrap asymptotic, GoF families
    continuous: model the resolution or treat a rejection as possibly caused by rounding).
  - B3 (overclaim): "never below its nominal size" in `two-sample.md` and "stays super-uniform" in the
    `distribution_tests.py` docstring now hold only for the permutation test of exchangeable pairs and the parametric
    bootstrap of a pivotal statistic; the centered bootstrap is asymptotic and points to its enforced validated range.
  - B4 (power evidence): appended to HEPSTATS-TST1-POWER in VALIDATION.md (preregistration commits 271a4f7ff and
    ed6ce6f87, run commit, config hash d0790806..., bundle 2eac23c3..., jobs, partition `edr1-al9_short_serial`,
    nine nodes, env.lock versions, 20/20 done with no failure or retry, and the correction to 0.4617 core-hours). The
    Batch runs row of power2-16 said "about 0.42": corrected below to 0.4617 (`power2.run.json`).
  - N1 (uniformity, for the coming section): P3-ks, B1-ks and B1-ad are continuous statistics although the
    preregistration lists them as discrete (one-sided). The preregistration is not edited; the verdict report and the
    VALIDATION section will also give, for these three, the lower-side comparison (rate >= alpha - z sigma) as a
    recorded, non-gating observation, and say that only anti-conservativeness was tested for them. The
    `two-sample.md` ks row now says the p-values are discrete only for unweighted samples.
  - N3 (p < alpha in `split_consistency.py --mode unbinned`): kept as in the binned mode, documented in
    `two-sample.md` (size at most 1/(B + 1) below the rule p <= alpha). N4: `two-sample.md` says that with ties the AD
    statistic is the right-continuous A2kN, not the midrank A2akN. N2, N5: Open issues.
  - Local checks after the fix: `test_two_sample` 35 tests OK; `build_applicability_table.py --check`,
    `skill_scripts.py --check` (regenerated), `reference_inventory.py --check` (regenerated), `check_layering`,
    `check_wiring`, `check_naming --base fa7345440` as recorded in the commit's Verification line.
- Final-commit confirmation pair after the step-8 fixes (2026-12-08), at 35de34843: static-final2-23
  (`--layout static`) and units-final2-24 over `$HUB/.hepstats/TST-1/units-final2.txt` (746 modules). They supersede
  static-final-20 and units-final-21 (at c9bccd6c7; context only). Files changed from 123eee5b8: CHANGELOG.md,
  VALIDATION.md, `contracts/tool_contracts/two_sample.json`, `core/stats/applicability_table.json`,
  `core/stats/distribution_tests.py`, this record, `docs/reference-inventory.json` and `.md`, `two-sample.md`,
  `two_sample.py`, `test_two_sample.py`, `tools/skill_scripts.json`. Coverage rule (classes 1 to 5 as above, private
  scripts rerun on `git diff 123eee5b8 35de34843`): class 1 named readers 31 modules; class 2 import closure 2
  (`test_two_sample`, `test_split_consistency`: the only test modules whose closure reaches a changed .py); class 3
  whole-tree scanners 90; class 5 sweep 32 direct readers, 704 readers with importers, 738 test modules; union 744,
  plus `tests.routing.test_ml_inference_routing` and `tests.routing.test_theory_routing` kept from units-final (class 3
  routing tests, judged there) = 746. All 6 font modules are in it (they rerun at the final commit here; at FORK in
  units-fork-font-22). Every module is in units-v4 (no new module). Left out, 46 modules of units-v4 (792 - 746; the rule's own union leaves out 48, two of which, the routing tests, are kept), none reached:
  they import no changed module and read only fixed files TST-1 does not change (checked by hand for the ones that
  glob or name hep-statistics: `test_schema_keywords` contracts/schemas, `test_constants` core/constants/data,
  `test_recasting_templates` its own template folder, `test_review_question_tables` combinations.md,
  `test_weighted_unbinned_fit` likelihood-fitting.md, `test_step0_decision_tree` and `test_handoff_text` routing rows
  and SKILL.md, `test_p2_fit_driver` (the word VALIDATION only in a docstring), `test_skill_resources` checks that the
  scripts SKILL.md names exist (two_sample.py's path is unchanged), `test_design_search_lib` and
  `test_astroparticle_essentials` their own skills' scripts; the rest as listed for units-final). Comparison plan:
  static-final2 against static-fork; units-final2 against units-fork4 module by module (the 6 font modules against
  units-fork-font-22); NUL-byte scan of records/ and outputs/ first. The uniformity request uniformity2-19 stays at
  123eee5b8 (kNN unchanged on its continuous data, checked above). If the uniformity evidence is appended after
  35de34843 (VALIDATION.md, two-sample.md, inventories), a last static check plus the same reader set confirms it.
- Step-8 round-2 response (2026-12-08; review `$HUB/.hepstats/reviews/TST-1-step8-r2.md`, REJECT with R2-B1 to
  R2-B3; static-final2-23 and units-final2-24 were stopped before submission and are superseded):
  - R2-B1 (order dependence through the Gram distances): the kNN distances now come from `difference_distances`
    (pair-by-pair coordinate differences, in place), so each entry depends only on its two events: coincident events
    are exactly 0 apart and the matrix is exactly permutation-equivariant. energy and mmd keep `pairwise_distances`
    (unchanged, so their evidence is untouched). The record's earlier claim ("the weights depend on the pooled
    distance matrix only, so the permutation null is exact again") was true of the design but not of the Gram
    matrix at N >= 500 in several coordinates; it holds now. Check (scratch `r2check.py`): 3D integers 0..3 and a 0.5
    grid in 2D at 1125 against 375, six seeds each, shuffled events and swapped samples: max |dT| 1.1e-16 (summation
    order of the swapped samples), against up to 3.9e-3 before.
  - R2-B2 (memory): the neighbour search (`Statistic._neighbours`, replacing `_boundary_ties`) works in row blocks
    of about 32 MB and needs no N x N argsort; the tied rows of `label_value` are evaluated in blocks of about 32 MB
    (`TIED_BLOCK_BYTES`). Peak RSS of `permutation_null` with 256 resamples on integers 0..4 (k = 5): 154 MB at
    N = 2000 (was 2051 MB per the review), 428 MB at N = 5000 (the cap; about 12 GB before), same p-values as the
    unblocked code. New test: a subprocess at N = 5000 asserts a peak below 1 GB.
  - Bit-identity without ties, after both changes: 300 random continuous configurations (1 to 4 coordinates, 20 to
    400 events per sample, k 1 to 11, half weighted; the observed value and 20 permutations each) give identical
    values with the 35de34843 module (scratch `bitid.py`); power2 c0000 and c0019 and uniformity2 c0000 and c0007
    rerun locally reproduce the batch counts exactly (207, 207, 112, 112 keys, no difference).
  - R2-B3 (unscoped GoF ties text): recomputed (scratch `gof_ties.py`, seed 20264001, alpha 0.05, true N(0, 1)): the
    Kolmogorov reference on a 0.25 grid 0.031, 0.088, 0.126, 0.200, 0.395, 1.000 at n = 10, 20, 50, 100, 200, 1000
    (0.1 grid: 0.051, 0.045, 0.066, 0.080, 0.105, 0.409); the parametric bootstrap with refit on the 0.25 grid
    (B = 199, 1000 toys) ks 0.082, 0.121, 0.250, 0.510 and ad 0.056, 0.071, 0.121, 0.215 at n = 10, 20, 50, 100. The
    reason (TIES_MESSAGE, both contract conditions, both table entries) now states the growth with n and the grid,
    the scoped figures and that small n can err either way; two-sample.md gets the table.
  - Non-blocking: `events_with_tied_kth_neighbour` and `distinct_values` documented in the two_sample.py output list
    and two-sample.md (N-a); the p < alpha sentence scoped to continuous statistics, "at least as conservative" for
    tied resampled values (N-b); the bootstrap's validated range phrased as the tested configurations with 100 as the
    enforced lower bound (N-c); tie tests strengthened (N-d): 1500-event invariance in 2D and 3D, the memory bound.
- Uniformity result (uniformity2, 2026-12-08; collected by the orchestrator, scans clean; my own NUL scan of the 100
  output files clean): merged 50/50 chunks, every configuration 10000 toys. `uniformity.py verdict` with the
  preregistration (m 72, z 3.197): **fail**, one comparison of 69: G-exponential-ad at alpha 0.01, 0.0136 against
  the bound 0.0032. Verdict file `$HUB/.hepstats/TST-1/uniformity2.verdict.json` (sha256 0267d34d...). Diagnosis,
  exploration (seed 777, 2000 toys: 0.0125; seed 20261299, 10000 toys: 0.0088 at 0.01), N1 lower side and B3 in
  VALIDATION.md HEPSTATS-TST1-UNIFORMITY. User decision A4 #5 (2026-12-08): record the fail, retest with a new
  preregistered study. `uniformity3.prereg.json` (G-exponential-ad only, N = 40000, m = 3, z 2.128, bounds 0.00106,
  0.00232, 0.00319, seed 20263001, disjoint from every earlier seed, listed in the file) is committed in the final
  commit, before any run; the study code is `uniformity.py`, unchanged.
- Font baseline at FORK (units-fork-font-22, collected, NUL scan clean): all 6 font modules OK with no DejaVu error
  (test_ams_flux_ratio 17 tests, test_collider_angular 13, test_detector_resolution_and_recasting 13,
  test_ml_classifier_to_inference 10, test_spectrum_plot_com5 5, test_ci_plan 26; hpa-wn23, 245 s). They are
  compared with the final units campaign.
- Final freeze after step-8 round 2 (2026-12-08), at 4d1ff934d (the round-2 fixes, the uniformity result and the
  uniformity3 preregistration in one commit): uniformity3-25 (pilot of the retest; seed 20263001, chunk 4000 toys),
  static-final3-26 and units-final3-27. Coverage rule rerun on `git diff 123eee5b8 4d1ff934d` (13 files: the 12 of
  35de34843 plus `uniformity3.prereg.json`): class 1 31, class 2 2, class 3 90, sweep 738 (32 direct readers, 704
  with importers), union 744, plus the 2 routing tests kept from units-final: 746, identical to units-final2.txt
  (`units-final3.txt`; 46 of units-v4 left out, reasons as for units-final2). Readers of `distribution_tests.py`,
  `pairwise_distances` and the new `difference_distances` rechecked by name over every .py file: `two_sample.py`,
  `uniformity.py` (study code, not a unit module), `test_two_sample`, `test_core_stats_guide`, `test_cli_input_fuzz`
  (the three test modules are in the list, with `test_split_consistency`); no other module imports them. The 6 font
  modules are in the list. Comparison plan as for units-final2 (font modules against units-fork-font-22).
  `uniformity3.prereg.json` commit: 4d1ff934d.
- units-final3-27 rejected (approver, 2026-12-08, item 7, first rejection of the campaign): the coverage rule must
  be applied to every file changed since FORK (31), since the final commit is the evidence for the whole package; on
  123eee5b8..4d1ff934d (13 files) it missed 4 modules: `test_step0_decision_tree` (imports `test_core_stats_guide`,
  changed, and runs `split_consistency.py --help`, changed), `test_cli_input_fuzz_simcal_a` and `_b` (import
  FuzzCases and base_args from `test_cli_input_fuzz`, changed), `test_era_changes_ml1` (reads hep-ml's
  `robustness-and-distribution-shift.md`, changed). My exclusion reasons for them ("fixed files TST-1 does not change
  since 123eee5b8") were scoped to the wrong diff. Added: `units-final4.txt`, 750 modules, all in units-v4 (42 of
  units-v4 left out). The 4 pass on the login node at 4d1ff934d with lrun (step0 10 tests 18 s, simcal_a 3 tests
  157 s, simcal_b 3 tests 150 s, era_changes 1 test 0.1 s). Chunks of 30 (25 chunks); per-chunk estimate from the
  units-head4 module timings at most about 1000 s, well inside 1 h. Frozen as units-final4-28 (config 910683b3...).
- uniformity3 pilot (uniformity3-25, job 8245041): the chunk took 10 s against the approver's estimate of about
  200 s, so I checked it: 4000 toys, counts at all three levels (40, 183, 388 at 0.01, 0.05, 0.10), exit code 0, no
  runner error, start 09:19:48Z and end 09:19:54Z on hpa-wn23. Rerunning items 0-3999 of uniformity3.prereg.json at
  4d1ff934d on the login node (run worktree, lrun) reproduces the counts exactly in 11 s (2.7 ms per toy: one
  vectorized parametric bootstrap of 999 replicates of 50 values). My earlier "about 1 min" was the wall time of a
  wait for a login slot, and the approver's 200 s is an overestimate. The pilot is valid; the full request
  uniformity3-29 (c0001-c0009) uses the pilot's configuration (config ad1eeda3..., batch file unchanged). No verdict
  is computed before the full run.
- static-final3-26 (job 8245055, 4d1ff934d): 29 pass, 1 fail (packaging_scan, the known VALIDATION size), 2 skip;
  check by check (32 checks) identical to static-fork. NUL scan of its 5 record and output files clean. Matches its
  comparison plan.
- units-final4-28 rejected (approver, 2026-12-08, item 7, second rejection of the final units list). User decision
  under A4 #14, 2026-12-08: add the 3 modules and refreeze; the coverage rule is not loosened. Missing:
  `tests.core.test_metamorphic` (importlib loads `metamorphic_cases_t1`, which imports likelihood_limits,
  poisson_diagnostics and statistical_toys, reaching `core/stats/applicability.py`, the reader of the changed
  applicability_table.json), `tests.adapters.test_simreco_spec_strip` (through sys.path: simreco_spec, batch_means,
  poisson_diagnostics, applicability) and `tests.adapters.test_acts_refit_field` (an in-function import at
  `acts_native_product.py:463` reaching contracts.conditions and recipe_semantics, which load the contracts folder
  with the new two_sample.json, and applicability). My closure missed them because it resolves only absolute module
  names and script folders, not importlib by file name or sys.path insertions. The 3 pass on the login node with
  lrun (21 tests 3.7 s; 2 tests 1.0 s; 35 tests 2.8 s, 8 skipped without ACTS).
- Recheck of every other exclusion before the freeze (39 modules of units-v4 outside the 753), for chains reaching
  `core/stats/applicability.py`, `contracts/recipe_semantics.py` or `contracts/design.py`, or reads of any of the 31
  files changed since FORK:
  - dynamic: each of the 39 (and the 3 additions) run once with lrun under a Python audit hook (sitecustomize on
    PYTHONPATH, so subprocesses are traced too), logging every import and every opened file. The 3 additions show
    `core.stats.applicability` imported (test_metamorphic, test_simreco_spec_strip; the refit-field branch is in a
    test skipped without ACTS), which validates the tracer. None of the 39 imports any of the three modules or opens
    a changed file; all 39 pass.
  - static, for paths a run does not execute (8 of the 39 skip tests: the pyhf modules without pyhf,
    test_combine_datacard_template, test_constants): an over-approximate import closure that resolves every
    imported name, including in-function imports and sys.path imports, to every .py file of that stem. Its only
    hits among the 39 come through the name `validate` (`from contracts.schema import validate`) resolving to
    `contracts/validate.py`, a false edge; a variant that also follows .py names in string constants adds chains
    through message and doc strings only (checked by hand for test_constants, test_status, test_repro,
    test_design_search_lib and the g4sim modules: no import of the three modules).
  Result: the 3 approver modules are the only additions. List `units-final5.txt`, 753 modules, all in units-v4
  (39 left out); 26 chunks of 30 (the last 3), estimated at most about 930 s per chunk from units-head4 timings.
  Frozen as units-final5-30 (config 01f10888...).
- uniformity3 result (2026-12-08): merged 10/10 chunks (uniformity3.merged.json, status complete, no problems,
  sha256 5369ba55...), 40000 toys. `uniformity.py verdict` with `uniformity3.prereg.json` exactly as preregistered
  (m 3, z 2.1280): **pass**. G-exponential-ad: 390, 1969 and 4001 rejections, rates 0.00975, 0.04922 and 0.10003 at
  alpha 0.01, 0.05 and 0.10, bounds 0.00106, 0.00232 and 0.00319 (deviations 0.00025, 0.00078, 0.00003). Verdict file
  `$HUB/.hepstats/TST-1/uniformity3.verdict.json` (sha256 1fce00cd...). A9.6 evidence: preregistration and run commit
  4d1ff934d (the preregistration committed before any run); config hash ad1eeda37808f591..., bundle digest
  39df43d94be8cba5... (pilot and full request); Slurm jobs 8245041 (pilot) and 8245255 (array), partition
  `edr1-al9_short_serial`, 1 CPU / 2000 MB / 01:00:00; node hpa-wn23; env.lock Python 3.13.18, NumPy 2.4.6, SciPy
  1.17.1; 10 of 10 chunks done on the first attempt, 0 failed, 0 retried; 0.0478 core-hours; NUL scan of its 20
  output files clean. The acceptance status of G-exponential-ad follows this retest (pass); the uniformity2 verdict
  fail stays the result of record of that study. The VALIDATION section (HEPSTATS-TST1-UNIFORMITY3) is appended in
  the step-9 doc commit, with the N-1, N-3 and N-4 corrections.
- units-final5 pilot (units-final5-30, c0000, 30 modules): NUL scan clean (32 files); every module log has its
  summary; per module (test count and OK/FAILED with counts) identical to units-fork4 (font modules against
  units-fork-font-22): 30/30 OK, no difference. Full request units-final5-31 (c0001-c0025) frozen with the pilot's
  configuration (config 01f10888..., batch file unchanged).
- units-final5 full (units-final5-31, c0001-c0025; with the pilot, 753 modules): NUL scan clean (805 files in
  records/ and outputs/); every module log has its summary. Per module against units-fork4 (font modules against
  units-fork-font-22): 747 OK, 6 FAILED. Four failures are the same as at FORK (same test count and outcome):
  `test_batch_privacy`, `test_run_all_checks`, `test_geant4_thin_silicon`, `test_published_comparison`. Three FORK
  failures now pass: `test_tool_contract` (the FORK efficiency `--help` timeout), `test_qed_prediction` (an error at
  FORK and at units-head4) and `test_two_sample` (absent at FORK, 37 tests OK). Two failures are not FORK failures;
  both modules passed at units-fork4 and units-head4, and TST-1 changes no file they import or test
  (`git diff --name-only fa7345440 4d1ff934d` has no executor or multiple-testing file):
  - `tests.skills.hep_computing.test_executor_b2` (c0022): `test_a_child_that_stops_short_of_its_acknowledgements_is_bounded`,
    "acknowledged 0 of 2 within 2 s" where "1 of 2" is expected; a 2 s wall-clock window in a fault-injection child,
    read as a timing failure under load. Not diagnosed further (stop requested).
  - `tests.skills.hep_statistics.test_multiple_testing` (c0018): Hypothesis property
    `test_adjusted_bounds_and_nesting` found p = [0.25], level = 0.25 where Bonferroni rejects and Sidak does not;
    an edge case at p = level (floating point in 1 - (1 - p)^m), pre-existing, reached by an unseeded Hypothesis
    search. Not diagnosed further (stop requested).
  Neither is classed as a known failure here; both go to the coordinator (open issue below).
- Orchestrator decision on the two non-FORK failures of units-final5 (2026-12-08, by recommendation; no rerun):
  - `tests.skills.hep_statistics.test_multiple_testing` (c0018): recorded as the known pre-existing flake, the Sidak
    tie at p = level = 0.25 in `core/stats/multiplicity.py` (Hypothesis falsifying example `p=[0.25], level=0.25`,
    ('bonferroni', 'sidak') nesting; 24 tests, 1 failure). FIX-G4-DIGESTS, UNC-4 and TST-3 classified it the same way.
  - `tests.skills.hep_computing.test_executor_b2` (c0022): log read in full. The only failure is
    `BoundedChildren.test_a_child_that_stops_short_of_its_acknowledgements_is_bounded` (line 454,
    `assertIn("acknowledged 1 of 2", ...)`); measured message "a G5 fault-injection child acknowledged 0 of 2 within
    2 s": the child (`python3 -B -c` of an inline script that prints `ACK t0` at once, then sleeps) did not print its
    first line within the patched 2 s window (`SPAWN_ACK_S` = 2). The other 30 tests pass (2 skipped); the module
    took 103.9 s against 66.3 s (units-fork4) and 80.7 s (units-head4), a sign of node load. The module reads nothing
    TST-1 changed: it imports `core.hostcaps`, `tests._platform` and hep-computing's `executor_capabilities.py`
    (copying only `skills/hep-computing/scripts` and symlinking the rest of the plugin for one other test); none of
    these names any of the 31 files changed since FORK (checked by grep over the module, `core/hostcaps.py`,
    `executor_capabilities.py`, `control_layer.py` and `control_layer_support/`; the `contracts` hits there are
    task-log contract records, not the contracts folder), and the failing test's child reads no plugin file.
    Recorded as a timing flake; no FORK + HEAD pair needed.
  Result of units-final5 with these two classifications: no failure attributable to TST-1.
- Step-9 doc commit (2026-12-08, append-only for CHANGELOG.md and VALIDATION.md):
  - VALIDATION.md: section HEPSTATS-TST1-UNIFORMITY3 with the A9.6 evidence of the retest (preregistration and run
    commit 4d1ff934d, config hash ad1eeda3..., bundle 39df43d9..., jobs 8245041 and 8245255, partition, node
    hpa-wn23, env.lock versions, 10/10 chunks first attempt, 0.0478 core-hours, merged sha256 5369ba55..., counts,
    rates, bounds, verdict pass), the statement that the uniformity2 fail stays the result of record, and the three
    corrections N-1, N-3, N-4 of the step-8 round-3 review with their configurations.
  - CHANGELOG.md: a dated correction line appended to the TST-1 entry (N-1: 0.4 GB holds for 5 distinct values,
    integers 0..4, 256 resamples, k = 5; 2 values about 0.64 GB; 5000 identical events about 1 GB) and the retest
    result.
  - `two-sample.md`: the uniformity summary now gives the retest (pass: 0.00975, 0.0492, 0.1000 within 0.0011, 0.0023,
    0.0032) and names the new section; N-4 "lower by at most 1/(B + 1)".
  - N-3 (correction of this record, Step-8 round-2 response, R2-B1 check): the 1500-event invariance holds to
    rounding, about 1e-15 (reviewer: observed statistic up to 2.2e-16, resampled values up to 7.8e-16, exceedance
    counts identical), not "1e-16"; the earlier line is left as written (append-only).
  - Regenerated `docs/reference-inventory.json` and `.md` (two-sample.md size).
  - A3.1 checks on the working tree (TMPDIR on ceph): `reference_inventory --check` pass; `skill_scripts --check` up to
    date; `check_wiring --since fa7345440` pass, no findings; `check_routing_static` ok; `capability_map --check` ok;
    `build_applicability_table --check` not stale; `check_layering` no violations; `check_instruction_text` no
    findings; `check_retired_names` ok; `measure_entrypoints --no-cli` ok; `check_naming --base BASE_COMMIT` pass, 0
    new findings; append-only (CHANGELOG 35/0, VALIDATION 203/0 against FORK); signed-off sci-fix entries none
    changed; no path join into left-out folders.
- Step-10 reader set (2026-12-08; `$HUB/.hepstats/TST-1/readers-final.txt`, 76 modules, the same list at the doc commit;
  FORK references from units-fork4-14/-17 for every module, all 76 are in units-v4; `test_ci_plan` against
  units-fork-font-22). Files changed after the code commit 4d1ff934d: `CHANGELOG.md`, `VALIDATION.md`,
  `skills/hep-statistics/references/two-sample.md`, `docs/reference-inventory.json` and `.md`, this record. No .py,
  test, contract, schema or `sci-fixes.json` file changed, so import closure, test-file scanners and
  `test_run_required_backends` are not reached by the rule (the last kept off: sci-fixes.json unchanged). Rule: the
  union of
  1. UNC-4's `valreaders.list` (51 modules: VALIDATION and CHANGELOG path readers, whole-tree scanners, reference
     readers);
  2. brief-common's step-10 readers not already in it: `test_shipped_links` (in), `test_pyproject` and
     `test_subprocess_timeouts` (kept although no test file changed; cheap);
  3. a sweep of every .py file of the plugin (AST string literals, docstrings excluded) for `VALIDATION`,
     `CHANGELOG`, `two-sample`, `reference-inventory`/`reference_inventory`, `hep-statistics-plan`/`TST-1`, the
     hep-statistics references folder and whole-tree walks (`rglob`, `os.walk`, `git ls-files`, `*.md`): test
     modules that read one of these files directly, plus the test modules that run or import a non-test reader
     (`check_instruction_text`, `check_retired_names` (also run by `test_skill_names`, `test_reference_links`),
     `check_wiring`, `reference_inventory` (also by `test_routing_tables`, `test_reference_overlap_error`),
     `run_all_checks` (its testers `test_run_all_checks`, `test_run_all_checks_git`, `test_python_compat`,
     `test_rule_registry`, `test_reconcile_check_runs`, `test_check_packaging_size`, `test_ci_plan`), the
     cr-propagation `workflow_check`, `check_layering` (`test_check_layering`, `test_crdb_query`, `test_provider`,
     `test_detector_atlas`, `test_reconcile_check_runs`, `test_ci_plan`, `test_workflow_check`), `check_packaging`
     (`test_batch_privacy`, `test_store`, `test_check_packaging_rules`, `test_check_packaging_size`,
     `test_g4sim_digi_packaging_scan`, `test_shipped_links`), `check_relocation` (`test_time_slice_reduction`),
     `skill_scripts` (`test_skill_scripts`, `test_python_compat`), `core/protected/identity.py`
     (`test_identity_and_versions`, `test_protected_entry_points`, `test_release_manifest`), `core/naming/extract.py`
     (`test_check_naming`));
  4. whole-tree and folder scanners of earlier rounds: `test_e6_harness_carried`, `test_cosmic_ray_flux` (every
     skills/*.md), `test_coupled_backgrounds_m4` (every JSON), `test_no_bytecode`, `test_routing_static`,
     `test_ml_inference_routing`, `test_theory_routing`, `test_one_owner_per_topic_x2`, and `test_two_sample`.
  Left out, with the reason:
  - named hits that read another fixed record, not this one: `test_applicability_contracts` and
    `test_step0_decision_tree` (R4.md), `test_model_spec_consistency` (studies/R1b), `test_toy_ensemble_model`
    (studies/R2), `test_efficiency` (studies/SEL-1);
  - hits whose string is a label or message, not a read: `two_sample.py` and `resample.py`, `domain_shift_report.py`,
    `contracts/validate.py` (the words two-sample / references in messages), `li_ma_significance.py` (a path in a
    caveat string), `propagation_fit.py`, `examples/bc-usine-reproduction/run.py` and the cr_propagation fixture
    scripts (`"rule": "VALIDATION.md ..."` labels), `extract_names.py` (CHANGELOG.md in a conventional-name set),
    `hepstats_job.py` (checks a study path; runs no test);
  - walks of their own folder, a temporary tree or run outputs, none of which holds a changed file:
    `test_acts_fake_rate`, `test_calo_cluster`, `test_destriper`, the five `test_photon_likelihood*` asset scans,
    `test_cr_propagation` (rglob of its data/run dirs; in the list anyway through valreaders), `test_detsim_run`,
    `test_g4sim_inventory`, `test_g4sim_translate`, `test_t07_evaluation_scoring`, `test_contracts`,
    `test_crprop_degeneracy`/`_transport_breaks` (JSON of fixtures, examples, profiles; in the list through
    valreaders), `test_design_reproducible`, `test_gate_verdict_snapshot`, `test_input_inspector` (CSV and JSON of
    other tops), `test_review_filter_contract`, `test_revocation`, `test_schema_keywords`, `test_constant_literals`
    (.py only), `test_partition`, `test_partition_robustness`, the example tests (`test_ams_flux_ratio`,
    `test_bc_propagation_fit`, `test_collider_angular`, `test_design_minimal_spectrometer`,
    `test_geant4_thin_silicon`), the hep-authoring temp-tree tests (`test_check_manuscript_main`,
    `test_communication_audit`, `test_diagrams` (examples), `test_review_end_to_end`, `test_review_generator`,
    `test_terminology`), `test_executor_b2` and `test_workflow_c6` (receipts and temp dirs), `test_evaluate_design`,
    `test_silicon_hits`, `test_t_hadbench_response`, the hep-detector and hep-measurement `test_reference_links`,
    `test_reference_values`, `test_method_references` (their own skills' references; the first two are in the list
    anyway through valreaders), `test_propagation_fit`/`_n2` run outputs (in the list through valreaders),
    `test_scifix_advisories` (a temp project);
  - other whole-tree tools with no test reaching a changed file: `check_host_neutral.py` (no test module),
    `check_ams_optional.py`, `optional_selection.py`, `reconcile_check_runs.py` (check-run JSON), `crflux_job.py`,
    `scifix_advisories.py`, `contracts/design.py`, `permit.py`, `registry.py`, `core/simcal/migrate.py`,
    `lint_task.py`, `check_manuscript.py`, `check_diagram_sources.py` (paths given or their own trees);
  - profile test modules that rglob their own profile root: covered by the static campaign's profile-tests checks
    (user ruling 2026-12-07); no profile file changed.
  Local runs (lrun, login node, TMPDIR on ceph, working tree of the doc commit): the 66 readers below 30 s each in one unittest run, 1106 tests, 1 failure, 51 skipped: the failure is `test_run_all_checks.test_at_most_a_tenth_of_the_modules_lack_a_timing` (86 modules without a timing, limit 78), the FORK failure of that module (it fails at units-fork4 and units-final5 too); `docs/dev/cr-propagation/test_workflow_check.py` OK; `test_cosmic_ray_flux` and `test_check_retired_names` OK. The other 7 slow modules (`test_batch_privacy`, `test_cr_propagation`, `test_g4sim_digi_assess`, `test_p2_fit_driver`, `test_propagation_fit`, `test_propagation_fit_n2`, `test_no_bytecode`) run only in the campaign.
  Estimated batch time from the units-final5 logs about 880 s plus about 500 s for `test_batch_privacy` (measured
  about 506 s in earlier runs), so one chunk at the S6 pilot resources (1 CPU / 2000 MB / 01:00:00), its own pilot
  under the single-chunk ruling.
- Step-10 freeze (2026-12-08) at the step-9 doc commit b88427571: static-final4 (`--layout static`, 8 CPU /
  16000 MB / 2 h as static-final3), comparison plan: check by check against static-fork (packaging_scan the known
  VALIDATION size failure); readers-final (76 modules above, one chunk, 1 CPU / 2000 MB / 01:00:00, its own pilot
  under the single-chunk ruling), comparison plan: module by module against units-fork4 (`test_ci_plan` against
  units-fork-font-22), FORK failures expected unchanged (`test_batch_privacy`, `test_run_all_checks`); NUL-byte and
  truncated-log scan first.
- readers-final-33 rejected (approver, 2026-12-08, item 7, first rejection of this campaign; never submitted):
  it missed `tests.skills.hep_computing.test_extract_names` (`test_n16_reads_the_plugin_vocabulary` calls
  `extract_names.extract_n16(ROOT, ["."])`; `core/naming/extract.walk()` lists the tree with `iterdir` and its
  TextIndex reads every text file under 2 MB). My sweep looked for `rglob`, `os.walk` and `git ls-files` only and
  named `core/naming/extract.py` with `test_check_naming` as its only user. static-final4-32 was approved and is
  unaffected.
- Widened check for readers-final2 (2026-12-08). Static: every .py of the plugin with a walk primitive (`iterdir`,
  `os.scandir`, `os.listdir`, `os.walk`, `glob`/`rglob`, `**`, `git ls-files`): 1141 files, 460 outside tests, too many to
  judge by reading, so the decisive check is dynamic. Dynamic: every test module of units-v4 not already in the list
  (716 modules, the two cr-positron-phenomenology profile modules included) was run once on the login node (lrun, one
  process per module, two lanes) in an independent copy of the run worktree at b88427571 (cp -a, own git repository
  with every file committed, so `git ls-files` sees the same tree), under a Python audit hook (sitecustomize on
  PYTHONPATH, inherited by child processes) that logs every `open` of a file named like one of the six changed files,
  in the tree or in any copy of it, and every child process. The hook was first checked on test_extract_names: it
  logs the five opens the approver found. Children started with `python3 -I` ignore PYTHONPATH, so the 106 modules
  that start any `-I` child were run again with a hook that replaces `-I` by `-s` in child command lines and keeps the
  trace variables in an explicit `env` (7935 children traced). Non-Python children were listed: git (rev-parse,
  ls-files, status, and commands in temporary repositories), the compiled g4sim tools and fixtures on temporary
  inputs, compilers, lualatex, and fake scheduler commands of the batch tests (their test harness records the calls;
  the trace submitted nothing). None of them reads a plugin file on its own.
  Result: 10 test modules open changed files, and all 10 are added:
  - `tests.skills.hep_computing.test_extract_names` (the approver's module): CHANGELOG.md, TST-1.md, both inventories,
    two-sample.md (VALIDATION.md is above the 2 MB cap);
  - 9 hep-authoring review modules, `test_review_canaries`, `test_review_end_to_end`, `test_review_expert_slot`,
    `test_review_filter_pass`, `test_review_generator`, `test_review_lens_models`, `test_review_pilot_fixes`,
    `test_review_receipt`, `test_review_repair_check`. They open all six files: `review_lib/units.py`
    `_texts()` and `plugin_index()` walk the whole plugin by default (`os.walk(PLUGIN)`) to find copied text in a
    review packet. My first sweep had `units.py` as a walker but did not follow it to these tests (two of them,
    end_to_end and generator, were excluded as temp-tree walks; that reason was wrong).
  No other module opened a changed file. Exit codes: 714 of 716 pass; `test_geant4_thin_silicon` and
  `test_published_comparison` fail as at FORK. In the `-I` rerun only `test_t04_evaluation_layout` fails:
  `test_a_module_not_found_child_is_a_crash_not_a_negative` tests isolated mode itself, so removing `-I` changes it.
  Its child is a temporary script, and it passes in the plain trace. All 10 additions pass in the trace and at
  units-fork4 (FORK references: 8, 14, 23, 19, 7, 7, 8, 39, 29 and 13 tests, all OK).
  Exclusions: every module of units-v4 outside readers-final2 (706) is excluded because the trace shows that it opens
  no changed file, in the process or in any child. The per-module reasons given for readers-final stand as static
  context, except that end_to_end and generator are now in the list. Profile modules of registered profiles stay
  covered by the static campaign (user ruling 2026-12-07);
  `skills/hep-computing/assets/event-display/test_page.py` is not a unittest module. Trace logs:
  `$HUB/.hepstats/tmp/TST-1/trace` and `trace3`.
  List `$HUB/.hepstats/TST-1/readers-final2.txt`, 86 modules (readers-final plus these 10), all in units-v4. One chunk
  at 1 CPU / 2000 MB / 01:00:00, its own pilot. Estimate about 980 s in-test plus test_batch_privacy (about 506 s
  wall), well under 1 h. Frozen as readers-final2-34 at b88427571 (config 723eb285..., bundle 9dd02a10...).
  Comparison plan as for readers-final.
- readers-final2-34 failed (2026-12-09 diagnosis; nothing frozen, reset or resubmitted). Job 8288684_0 ran on
  hpa-wn19 from 23:36:14 to 23:51:57Z: state FAILED, exit 120, no signal, 943 s, max RSS 1190 MB of 2000 MB; Slurm
  stdout and stderr are empty. 50 of the 86 modules have logs (the last, `test_p2_fit_driver`, line 50, OK at
  23:49:48); `test_p2_slim_fit` (line 51) has no log.
  - Where the exit came from. `outputs/c0000/` holds no `c0000-a01.meta.json` and still holds the runner's
    temporary folder `.run-_tk8bds3`. `runner.py` writes the meta file after every worker exit, including a failed
    one (lines 183-188), and removes the temporary folder on return. So the runner process itself died before or
    while writing to the campaign folder. `hepstats_job.py modules` opens `records/<chunk>/<run>/<module>.log` before
    it starts each module (`run_modules`, `open(rec / f"{m}.log", "w")`), and that file was never created for
    `test_p2_slim_fit`. The failure was therefore a file creation in the ceph campaign folder: `test_p2_slim_fit`
    never started. Exit 120 is the code CPython uses when flushing stdout/stderr fails at shutdown. Both streams go to
    ceph (the submission logs, empty), so it fits a worker, then a runner, whose writes to ceph failed, not a test
    exit code.
  - The node: `scontrol show node hpa-wn19` gives `State=MIXED+DRAIN`, `Reason=ceph_write_problem
    [root@2026-12-08T23:54:43]`, set 2 min 46 s after the job ended.
  - `test_p2_slim_fit` itself: 23 tests in 0.47 s, OK at FORK (units-fork4 c0013); 0.72 s, OK at 4d1ff934d
    (units-final5); `tools/module_timings.json` 1.12 s. On the login node at the tip of this branch, whose
    tree differs from b88427571 only in this record: lrun, 23 tests OK in 1.7 s, exit 0, about 3 s wall. Its
    in-function import chain plays no part, since the module never ran in the job.
  - The 50 logs: no NUL byte, every log ends with its unittest summary. Two FAILED: `test_batch_privacy` (the FORK
    failure) and `test_g4sim_digi_assess`, `test_recommends_g4sim_digi_and_apply_writes_a_plan_digi_jobs_passes`
    (`saving_core_minutes` -0.0028, expected > 0; a projection computed from measured run times, 40.1 s against 24.9 s
    at FORK, on the node that was degrading). The module passed at FORK and at 4d1ff934d and reads no file TST-1
    changed apart from being a VALIDATION reader; it is not evidence either way, since the chunk is suspect.
  - Classification: **site fault** (ceph write problem on hpa-wn19), not a test or runner defect and not caused by
    TST-1.
  - Recovery (recommended, inside the standing rulings, so no new user decision): no reset. Close readers-final2 with
    the reason "hpa-wn19 ceph_write_problem, drained 23:54:43Z; chunk c0000 failed with exit 120 before module 51". The
    50 finished logs are suspect under the 2026-12-08 ~02:40Z decision (the node later shows ceph_write_problem) and
    are not used. Then freeze readers-final3 at b88427571 with the same 86-module list and the same resources (1 CPU /
    2000 MB / 01:00:00; new config hash), one chunk, its own pilot (A4 #14 ruling of 2026-12-08: a chunk that fails
    from a node or file-system fault is not reset, the package freezes a new campaign with the same list and
    resources). The orchestrator may add an exclusion of the drained node if the site allows one; no limit changes.
    Not recommended: a reset of c0000 (max_resets_per_chunk 0, a user decision as for hpa-wn06), or a campaign for
    modules 51-86 only reusing the 50 logs (they come from a node later marked ceph_write_problem, so the ruling
    makes them suspect).
- static-final4-32 (2026-12-09; collected and merged complete by block 7): job 8268446_0 on hpa-wn20 (neither
  hpa-wn19 nor hpa-wn06), done on the first attempt, exit 0, 1.4733 core-hours; NUL scan of its 5 record and output
  files clean. Check by check (32 checks) identical to static-fork: 29 pass, 1 fail, 2 skip (`claude-plugin-validate`,
  `codex-plugin-load`). The fail is `packaging_scan` with its only finding `VALIDATION.md` large-file (2160147 bytes
  at b88427571, 2143662 at FORK), the known integration-wide condition (FIX-VALIDATION-VOLUMES). Matches its comparison
  plan.
- Recovery after the readers-final2 site fault (orchestrator decision under A9.8, 2026-12-09): readers-final2-34 closed
  as failed (site fault, hpa-wn19 ceph_write_problem, drained 23:54:43Z); its 50 logs are suspect and not evidence.
  readers-final3 frozen at b88427571 with block 5: the same 86 modules in the same order (`readers-final2.txt`;
  the `--list` of both specs is identical), the same resources (1 CPU / 2000 MB / 01:00:00), one chunk, its own pilot;
  no node exclusion in the configuration (that was authorised for INF-3 only). Request readers-final3-35 (config
  02096a85..., bundle 14982ef8...). Comparison plan as for readers-final2.
- Recovery after the readers-final3 site fault (2026-12-09): readers-final3-35 (job 8290593, hpa-wn13) timed out:
  `test_cr_propagation` hung from 00:21 to 01:17Z, then the node went down; only 5 of 86 modules finished. The
  orchestrator closed it in the ledger (A9.8, reason recorded); the 5 logs are not used. Under the 2026-12-08 user
  ruling (a site-fault campaign is replaced by a new campaign with the same list and resources, not reset)
  readers-final4 was frozen at b88427571 with block 5: the 86-module list of `readers-final2.txt` (sha256
  ff52c938...; the `--list` of the readers-final4 spec is byte-identical to that of readers-final3 and readers-final2),
  configuration identical to readers-final3 apart from the campaign directory (1 CPU / 2000 MB / 01:00:00,
  edr1-al9_short_serial, max_attempts 2, max_resets_per_chunk 0), one chunk c0000 (seed 100003), its own pilot under
  the single-chunk ruling; bundle 5912 files. Request readers-final4-36 (config 09b63213..., bundle 29a232ae...,
  manifest b40881d3...). Comparison plan: module by module against units-fork4, `test_ci_plan` against
  units-fork-font-22; `test_batch_privacy` and `test_run_all_checks` fail as at FORK; NUL/truncated-log scan and node
  check (no later ceph_write_problem) before use. If it matches: done-ready-for-integration.
- readers-final4-36 result (2026-12-09; collected and merged complete by block 7, campaign closed 09:26Z): job
  8296129_0 on hpa-wn14, 09:03:18-09:21:03Z, exit 0 on the first attempt, elapsed 1075 s, max RSS 660 MB; merged 86
  modules, 84 OK, 2 FAILED, 0 timed out, no problems or provenance warnings; Slurm stdout/stderr empty.
  - Integrity: no NUL byte in any of the 86 logs or 2 output files under records/ and outputs/. Every log holds its
    unittest summary (`Ran N tests` then OK/FAILED); three logs (`test_ci_plan`, `test_reference_inventory`,
    `test_skill_scripts`) end with JSON a subprocess printed after the summary, the same at FORK, so they are not
    truncated. No "Failed to find font" in any log.
  - Node check (`sacctmgr show event`, read 09:37Z, times UTC): hpa-wn14 was drained ceph_write_problem
    03:41:38-07:58:59Z on 12-09 (with "Kill task failed" 07:31:04-07:32:17Z), the same drain wave as
    hpa-wn12/15/16/19/20. The drain ended 64 min before the job started; there is no event for the node after it, and
    `sinfo` shows it mixed with no reason. Under the ~02:40Z ruling only a later ceph_write_problem makes a chunk
    suspect, so the chunk is valid as of 09:37Z.
  - Comparison, module by module (number of tests, final status line, names of failing tests) against units-fork4 at
    FORK, and `tests.tools.test_ci_plan` against units-fork-font-22 (its units-fork4 run had the font-cache failure):
    85 of 86 modules are identical. The two failures are the FORK ones: `test_batch_privacy`
    (`test_planted_account_fails_the_packaging_check`, the VALIDATION.md size condition) and `test_run_all_checks`
    (`test_at_most_a_tenth_of_the_modules_lack_a_timing`). The one difference is
    `tests.skills.hep_statistics.test_two_sample`, the module TST-1 adds: ModuleNotFoundError at FORK, 37 tests OK at
    b88427571 (37 OK at 4d1ff934d in units-final5 as well). Run times differ, statuses do not (e.g. test_cr_propagation
    57 s against 132 s at FORK).
  - Verdict: matches its comparison plan. Step-10 campaigns at b88427571 are complete (static-final4 and
    readers-final4 both match FORK): done-ready-for-integration.
## Independent review

## Step 0 default tools

## Test timings and optional modules
- `tests.skills.hep_statistics.test_two_sample`: about 3.4 s (login node). Needs neither pyhf nor ROOT (NumPy and
  SciPy; skips without them).

## Deferred metamorphic tests
None: the package adds its own metamorphic tests (T1 is integrated at FORK).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| TST-1-static-fork-1 | full | fa7345440 | static-fork | approved, submitted (kept: FORK unchanged) | | completed, collected | | 1/1 | 29 pass, 1 fail (packaging_scan, known), 2 skip |
| TST-1-static-head-2 | full | 0168606b7 | static-head | approved, submitted; superseded by static-head2-7 (code changed) | | | | | |
| TST-1-units-fork-3 | pilot | fa7345440 | units-fork | rejected (item 7, module list); superseded by units-fork2-8 | | | | | |
| TST-1-units-head-4 | pilot | 0168606b7 | units-head | rejected (item 7, module list); superseded by units-head2-9 | | | | | |
| TST-1-uniformity-5 | pilot | 0168606b7 | uniformity | approved, held, never submitted; superseded by uniformity2-10 | | | | | |
| TST-1-power-6 | pilot | 0168606b7 | power | approved, held, never submitted; superseded by power2-11 (seed moved) | | | | | |
| TST-1-static-head2-7 | full | 123eee5b8 | static-head2 | approved, submitted (coordinator, round 2) | 8238042 | completed (9:43), collected | | 1/1 | 29 pass, 1 fail (packaging_scan, known), 2 skip: same as FORK |
| TST-1-units-fork2-8 | pilot | fa7345440 | units-fork2 | rejected at approval (item 7, second rejection; user A4 #14 "add both, resubmit"), not run; superseded by units-fork3-12 | | | | | |
| TST-1-units-head2-9 | pilot | 123eee5b8 | units-head2 | rejected at approval (item 7, second rejection), not run; superseded by units-head3-13 | | | | | |
| TST-1-uniformity2-10 | pilot | 123eee5b8 | uniformity2 | approved; refused once by block 6 (global throttle), submitted after the pause | 8241081 | completed (1:18, hpa-wn23), collected; NUL scan clean | | c0000 | 200 toys in each of 28 configurations |
| TST-1-power2-11 | pilot | 123eee5b8 | power2 | approved, submitted (coordinator, round 2) | 8238192 | completed (1:16), collected | | c0000 | 50 toys in each of 69 configurations |
| TST-1-units-fork3-12 | pilot | fa7345440 | units-fork3 | withdrawn before approval (profile-module gap), not run; superseded by units-fork4-14 | | | | | |
| TST-1-units-head3-13 | pilot | 123eee5b8 | units-head3 | withdrawn before approval (profile-module gap), not run; superseded by units-head4-15 | | | | | |
| TST-1-units-fork4-14 | pilot | fa7345440 | units-fork4 | approved, submitted | | completed (hpa-wn14, 6.5 min), collected; NUL scan clean | | c0000 | 32/32 modules OK, 495 tests, 19 skipped |
| TST-1-units-head4-15 | pilot | 123eee5b8 | units-head4 | approved, submitted | | completed (hpa-wn24, 5.1 min), collected; NUL scan clean, all 32 logs end with a summary | | c0000 | 32/32 modules OK, 495 tests, 19 skipped: same as FORK |
| TST-1-power2-16 | full | 123eee5b8 | power2 | requested (chunks c0001-c0019; the pilot's configuration unchanged, throttle 20) | 8238891 | completed, collected | 0.4617 (with the pilot; corrected from "about 0.42", step-8 B4) | 20/20 | recorded (every configuration 1000 toys) |
| TST-1-units-fork4-17 | full | fa7345440 | units-fork4 | approved, submitted after the pause | 8240914 | completed, collected; NUL scan clean | | 25/25 | 779 OK, 13 failed (see Verification) |
| TST-1-units-head4-18 | full | 123eee5b8 | units-head4 | approved, submitted after the pause; FORK vs 123eee5b8 evidence, not for the final commit | 8241019 | completed, collected; NUL scan clean | | 25/25 | 781 OK, 11 failed: no new failure |
| TST-1-uniformity2-19 | full | 123eee5b8 | uniformity2 | approved, submitted | 8243578 | completed, collected (hpa-wn19, -20, -23); NUL scan clean | 1.5392 (with the pilot) | 50/50 | **fail** (G-exponential-ad at 0.01: 0.0136 vs bound 0.0032); retest uniformity3 |
| TST-1-static-final-20 | full | c9bccd6c7 | static-final | requested; superseded by static-final2-23 (step-8 fixes change code after c9bccd6c7): context only, not evidence for the final commit | | | | | |
| TST-1-units-final-21 | pilot | c9bccd6c7 | units-final | requested (742 modules, 25 chunks of 30, throttle 25); superseded by units-final2-24 (step-8 fixes): context only | | | | | |
| TST-1-units-fork-font-22 | pilot | fa7345440 | units-fork-font | approved, submitted; stays valid (FORK unchanged) | 8243575 | completed (hpa-wn23, 245 s), collected; NUL scan clean | | 1/1 | 6/6 modules OK, no DejaVu error |
| TST-1-static-final2-23 | full | 35de34843 | static-final2 | approved; stopped before submission (step-8 round 2 REJECT), superseded by static-final3-26 | | | | | |
| TST-1-units-final2-24 | pilot | 35de34843 | units-final2 | approved; stopped before submission (step-8 round 2 REJECT), superseded by units-final3-27 | | | | | |
| TST-1-uniformity3-25 | pilot | 4d1ff934d | uniformity3 | approved, submitted (preregistered retest of G-exponential-ad, 40000 toys, 10 chunks of 4000) | 8245041 | completed (10 s, hpa-wn23), collected; NUL scan clean; output checked: 4000 toys, all three levels, exit 0, and reproduced exactly on the login node (11 s) | | c0000 | pilot only (no verdict before the full run) |
| TST-1-uniformity3-29 | full | 4d1ff934d | uniformity3 | approved, submitted (chunks c0001-c0009; the pilot's configuration unchanged, config ad1eeda3...) | 8245255 | completed (hpa-wn23), collected; NUL scan clean | 0.0478 (with the pilot) | 10/10 | **pass** (0.00975, 0.04922, 0.10003 at 0.01, 0.05, 0.10; 40000 toys) |
| TST-1-static-final3-26 | full | 4d1ff934d | static-final3 | approved, submitted (final-commit confirmation; 8 CPU / 16000 MB / 2 h) | 8245055 | completed (6:59), collected; NUL scan clean | | 1/1 | 29 pass, 1 fail (packaging_scan, known), 2 skip: check by check the same as static-fork |
| TST-1-units-final3-27 | pilot | 4d1ff934d | units-final3 | rejected at approval (item 7, first rejection of this campaign): the list was built from the 13 files changed in 123eee5b8..4d1ff934d, not all 31 changed since FORK; not run; superseded by units-final4-28 | | | | | |
| TST-1-units-final4-28 | pilot | 4d1ff934d | units-final4 | rejected at approval (item 7, second rejection; user decision A4 #14, 2026-12-08: add the 3 modules and refreeze, rule not loosened); not run; superseded by units-final5-30 | | | | | |
| TST-1-units-final5-30 | pilot | 4d1ff934d | units-final5 | approved, submitted (753 modules, `$HUB/.hepstats/TST-1/units-final5.txt`, 26 chunks of 30, last 3) | 8245321 | completed (5:44), collected; NUL scan clean | | c0000 | 30/30 modules OK, per module the same as units-fork4 |
| TST-1-units-final5-31 | full | 4d1ff934d | units-final5 | approved, submitted (chunks c0001-c0025; the pilot's configuration unchanged, config 01f10888...; tag hepr-0b78204983894bcb-s002, 2026-12-08T11:00:10Z) | | completed, collected; NUL scan clean (805 files) | | c0001-c0025 | 747 OK, 6 FAILED: 4 as at FORK; 2 not FORK failures (test_executor_b2 timing, test_multiple_testing Hypothesis edge case), see Verification |
| TST-1-static-final4-32 | full | b88427571 | static-final4 | approved, submitted (step-10 confirmation at the step-9 doc commit; 8 CPU / 16000 MB / 2 h; config 5008eca0..., bundle 3e4cc226...) | 8268446 | completed (hpa-wn20), collected; NUL scan clean | 1.4733 | 1/1 | 29 pass, 1 fail (packaging_scan, known), 2 skip: check by check the same as static-fork |
| TST-1-readers-final-33 | pilot | b88427571 | readers-final | rejected at approval (item 7, first rejection: missed test_extract_names); never submitted; superseded by readers-final2-34 | | | | | |
| TST-1-readers-final2-34 | pilot | b88427571 | readers-final2 | approved, submitted (86 modules, `$HUB/.hepstats/TST-1/readers-final2.txt`, one chunk, own pilot; config 723eb285..., bundle 9dd02a10...) | 8288684 | failed (hpa-wn19, exit 120 after 943 s, before module 51; node drained ceph_write_problem 23:54:43Z): site fault; 50 logs suspect, not used; closed as failed (orchestrator, A9.8); replaced by readers-final3-35 | | 0/1 | none |
| TST-1-readers-final3-35 | pilot | b88427571 | readers-final3 | approved, submitted (same 86 modules and order as readers-final2, same resources, one chunk, own pilot; config 02096a85..., bundle 14982ef8...) | 8290593 | timeout (hpa-wn13): site fault, test_cr_propagation hung 00:21-01:17Z, then the node went down; 5 of 86 modules finished, not used; closed (orchestrator, A9.8); replaced by readers-final4-36 | | 0/1 | none |
| TST-1-readers-final4-36 | pilot | b88427571 | readers-final4 | approved, submitted (same 86 modules and order as readers-final2/3, same resources 1 CPU / 2000 MB / 01:00:00, one chunk, own pilot; config 09b63213..., bundle 29a232ae...) | 8296129 | completed (17:55, hpa-wn14, exit 0, first attempt), collected by block 7, campaign closed 09:26Z; NUL scan clean; node check clean | 0.30 | 1/1 | 84 OK / 2 FAILED; module by module same as FORK (units-fork4; test_ci_plan vs units-fork-font-22); only difference the new module test_two_sample (absent at FORK) |

## Open issues
- Stopped on user request (2026-12-08) after the units-final5 comparison. Two failures not seen at FORK
  (`test_executor_b2`, `test_multiple_testing`, Verification) need a coordinator decision (rerun or known flake)
  before the step-10 campaigns. Step 9 (doc commit) not started; no partial edits.
  Resolved 2026-12-08: the orchestrator classified both (known Sidak-tie flake; timing flake after the log check,
  Verification); step 9 done, step-10 campaigns frozen (Batch runs).
- Step-8 round 3 (2026-12-08, `$HUB/.hepstats/reviews/TST-1-step8-r3.md`): ACCEPT on conditions: static-final3-26
  and units-final4-28 must match their comparison plans; uniformity3 runs as preregistered and its result is recorded
  as it comes out; if the retest fails, the preregistration has no further rule, so stop and return A4 #5 with
  options. Non-blocking items:
  - Step-9 doc commit (appended with the uniformity3 VALIDATION section, append-only): N-1, a dated CHANGELOG
    correction: "at most about 0.4 GB at 5000 integer events" holds for 5 distinct values; the reviewer measured
    0.64 GB with 2 values and about 1 GB when all events coincide. N-3, the 1500-event invariance is about 1e-15, not
    1e-16. N-4, "lower by 1/(B + 1)" should read "at most 1/(B + 1)".
  - Follow-ups (no code change now): N-1, the `_neighbours` docstring should state the memory dependence on the
    tie-group size; N-2, the 1500-event test would not have caught R2-B1 (add deterministic assertions on
    `difference_distances`: exact zeros for coincident events, exact equivariance under a permutation); N-5,
    pre-existing: with `--scale none` the uncentred Gram form of `pairwise_distances` (energy, mmd) loses precision
    at large coordinate offsets (centre before the Gram product).
  - Wording only, noted: N-6, the `seed_disjointness` list of uniformity3 omits the plain streams 1 and 45 (tests)
    and 20264001 (`gof_ties`); they cannot collide with `toy_seed` hashes, so the claim holds. N-7, the power of
    uniformity3 is given as a pass probability below 1e-5 for a true rate of 0.0136 but is not labelled beta (A9.6);
    the original preregistration has no beta either. The preregistration is not edited.
- A4 #5 (preregistration), user decision 2026-12-07 "Accept with conditions": (1) KS, AD and kNN discrete and checked
  one-sided, the others two-sided; (2) the Lilliefors negative control passes when the naive rate is below
  alpha - z sigma; (4) inconclusive if any toy count differs from N: accepted as written (the step-8 reviewer checks
  the discrete/continuous split). (3) bootstrap validated range n_eff >= 100 accepted only if enforced: done
  (13a3f9e9e, cap `bootstrap smallest effective sample size`, tests, contract). (5) power seeds moved before any run:
  done (ed6ce6f87, `pre_run_changes`).
- Known limit (condition 3): the centered bootstrap below an effective size of 100 is not validated. The preregistered
  configuration B3 (1D, 50 against 50 events, effective size about 40) is recorded, not tested; the exploratory
  rejection rates at alpha = 0.05 (400 toys, B = 199) were up to 0.068 at n = 50 and up to 0.093 (ks) at n = 30
  (Design, Exploration). Such runs need `--allow-outside-validated-range` and carry `outside-validated-range`.
- Approval round 2 (2026-12-07): static-head2-7, uniformity2-10 and power2-11 approved and submitted;
  units-fork2-8 and units-head2-9 rejected on item 7 (missing `tests.routing.test_routing_static`, which runs
  `tools/check_routing_static.py`, a reader of `docs/capability-map.json`; the exclusion reason of
  `tests.contracts.test_contract_baseline_gaps` incomplete: it runs `contracts/recipe_semantics.py`, which loads every
  tool contract, `two_sample.json` included). User decision on A4 #14: "Add both, resubmit". Rebuilt as the third list
  (Verification).
- Approval round 1 (2026-12-07): units-fork-3 and units-head-4 rejected on item 7 (module list missed readers:
  `test_skill_scripts`, `test_reference_overlap_error`, `test_scifix_ledger`, `test_constant_literals`,
  `test_subprocess_timeouts`); first rejection, a second goes to the user (A4 #14). The list is rebuilt under the
  coverage rule in Verification.
- Step-8 review, non-blocking items left open: N2, the power preregistration was edited in place before any run
  (ed6ce6f87, user condition 5, with a `pre_run_changes` entry), a deviation from A9.6 ("a change is a new study
  file"), transparent in git and in the file. N5, hand-off to hep-ml: `domain_shift_report.py` keeps its own
  asymptotic weighted KS with n_eff; hep-ml may later import `core/stats/distribution_tests.py` (a change in hep-ml's
  files, not made here: `check_layering` forbids importing another skill's script, and moving hep-ml code is A4).
  N3 (p < alpha in the unbinned split verdict, as in the binned mode) and N4 (the AD variant with ties) are documented
  in `two-sample.md`.
- Coordination (A5, Q4): hep-ml's `robustness-and-distribution-shift.md` gets one appended paragraph linking
  `two-sample.md`; `domain_shift_report.py` is not changed (moving or merging it would be A4).
- Sibling same-line edits at integration: the README reference count ("nineteen" -> "twenty"; other packages adding a
  reference change the same word), `core-stats-commands.md` Contents numbering (18), the last entries of
  `modules.stats.files` in `core/OWNERS.json` and of the `HELPERS`/`NO_CLI` tuples (one item per line), the
  `LATER_CONTRACTS` appended line, `capability-map.json` (`"S6"` gains a comma).
