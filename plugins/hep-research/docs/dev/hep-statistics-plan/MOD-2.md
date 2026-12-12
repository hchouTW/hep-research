# MOD-2 Handling of systematic templates

- Spec: Part B §6.4 MOD-2 (A5.2 row 3.2, P1; depends on R1b, R6b, CMB-1); rules §3.5-§3.8 (applicability, ledger,
  numerical guards: expected-yield positivity), §5, §7.1-§7.3
- Branch / FORK: hepstats/mod-2 / 4fb4f67f7b74b42437e65177f9019c970571af37 (hepstats/integration)
- Status: DONE_READY (record head below; code and docs at d57f096e4, FORK 4fb4f67f7): study PASS; static,
  batch-privacy, units and step-10 readers compared with FORK, no new failure; reviews r1-r4 handled

## Current state check
- Search commands (plugin root, `docs/dev` excluded): `rg -n -i 'smooth|symmetri|prun|decorrelat|morph'` (files
  only, then per hit); `rg -n -i 'histosys|normsys'`; `rg -n 'era_correlation'`; `rg -n -i 'morph' profiles/`;
  `grep -n 'def \|interp' core/stats/likelihood_limits.py`; `core/stats/model_adapters.py`, `core/stats/model_spec.py`;
  `skills/hep-statistics/scripts/eft_scan.py --help` text; the CMB-1 record and `combine_likelihoods.py`.
- Existing implementations found:
  - `core/stats/likelihood_limits.py:804-836` `_code4_coefficients`, `_interp_norm` (normsys code0/1/4),
    `_interp_shape` (histosys code0/code4p); `_load_shape:841` (shape-limit input; shape nuisances default code0,
    hi/lo default code4); `_ShapeModel.nll:1027` returns INVALID (+inf) for a negative or zero mean with events, so
    the minimizer steps around a non-positive yield (no clipping, but no declared bound and no report);
    `tests/core/test_stats_interpolation.py` matches pyhf 0.7.6 on a grid. As the spec says.
  - `skills/hep-statistics/references/nuisance-modeling.md`: sections "Interpolation between variations",
    "Two-point and one-sided systematics", "Smoothing, symmetrization and pruning", "Correlation scheme" (guidance
    only). As the spec says.
  - `contracts/schemas/ext_measurement_spec.json:126` `systematics[].era_correlation` (correlated | uncorrelated |
    partial; "partial needs its scheme in correlation_evidence or notes"), accepted by `contracts/validate.py:1979`,
    reviewed by hep-measurement's `review_measurement_spec.py` (era rules). As the spec says.
  - Morphing: guidance only in `profiles/experiments/ams-02/modules/methods/efficiency-acceptance-backgrounds.md:106`
    and `.../species/antimatter-and-leptons.md:64`; no tool. `eft_scan.py` scans nu = b + c I + c^2 Q from given
    b, I, Q (no morphing basis). As the spec says.
  - CMB-1 `combine_likelihoods.py rho-scan` (correlation scans of a likelihood-level combination of published
    inputs); `core/stats/model_adapters.py shape_spec` binds a shape-limit input as model-spec/1.
  - No smoothing, symmetrization, pruning, decorrelation or morphing code anywhere (`template_fit.py:752` "shape
    nuisances morph the per-bin weight" is vertical interpolation inside wbb-fit, not a morphing tool).
- Differences from the spec's "Current state": none of substance. Smoothing/symmetrization/pruning/decorrelation are
  "partial" only as guidance; the expected-yield guard of §3.7 is not implemented in `shape-limit` (INVALID region,
  silent to the user).

## Scope
(a) as specified, with these narrowings (all within MOD-2, no contract or vocabulary change, no cross-owner edit):
- One new skill script `skills/hep-statistics/scripts/syst_templates.py` (standard library; reuses
  `likelihood_limits._load_shape`, `_ShapeModel`, `_interp_shape`, `_interp_norm`, `intervals._bounded_fit` and
  `_hessian`, `statistical_toys.chi2_sf`) and its tool contract `contracts/tool_contracts/syst_templates.json` (1.2.0,
  applicability on all seven operations). The template-set format is the existing shape-limit input (F6: outputs feed
  `shape-limit` and `model_adapters.shape_spec`), so no new format.
- `likelihood_limits.py` is NOT changed: the shape-limit default path stays bitwise identical (orchestrator note).
  The §3.7 positivity guard runs in the new tool's fits and in its `positivity` operation, which checks any
  shape-limit input; adding the guard to `shape-limit` itself would change its default behaviour (A4 #8) and is left
  as a follow-up candidate (Open issues).
- Decorrelation reuses `systematics[].era_correlation` for eras only; channels and experiments are refused (a
  contract change, A4 #3, is not requested here; Open issues). Correlation scans: the tool's own rho scan of the
  template likelihood; CMB-1's `combine_likelihoods.py rho-scan` remains the tool for combinations of published inputs
  (cross-referenced in the docs).
- EFT morphing: the quadratic basis (one or two coefficients) is solved from template points and printed as
  `eft_scan.py` input; `eft_scan.py` is unchanged (DOM-11 owns the shared interface).
- Smoothing methods: weighted polynomial and Gaussian kernel of the relative variation (no ROOT TH1::Smooth
  emulation).
- T2 follow-ups touch Step 0 tools; MOD-2 adds no Step 0 row and edits no Step 0 tool (no overlap).

## Design
Files: `skills/hep-statistics/scripts/syst_templates.py`; `contracts/tool_contracts/syst_templates.json`; generated
`core/stats/applicability_table.json`; `tests/skills/hep_statistics/test_syst_templates.py` (40 tests),
`tests/skills/hep_statistics/test_syst_templates_study.py` (4), `tests/core/metamorphic_cases_mod2.py` (2 cases);
study `docs/dev/hep-statistics-plan/studies/MOD-2/template_coverage.{py,prereg.json}`; docs and registries below.

Operations (each with a with-versus-without comparison of mu_hat and the Hessian sigma_mu, on the Asimov data at
`--asimov-mu` (default) or the observed counts):
- `fit`: one template set; the guard.
- `positivity`: exact minimum content per sample and bin over |theta_k| <= A (shape shifts are additive and
  separable: the joint minimum is the sum of per-nuisance minima; code4p minima by a 2001-point grid refined by
  golden section; normalization factors by grid), per nuisance and jointly, and the largest safe symmetric box
  (bisection).
- `smooth`: relative variation smoothed by a weighted polynomial (degree 0-5) or a Gaussian kernel (bandwidth in
  bins), weights from `up_err`/`down_err`; chi2 of raw vs smoothed with n - trace(S) dof; p < 0.01 [Proposal] keeps
  the raw templates (route).
- `symmetrize`: average / mirror-up / mirror-down / larger-side (whole template) / one-sided; two-point rule; the
  same-direction fraction (share of |shift| in bins where up and down move the same way) > 0.5 [Proposal] refuses
  average; negative mirror fails.
- `prune`: refit impacts on the Asimov data (theta_k fixed at +-1, others refitted), candidates below
  `--impact-threshold` (0.05 of sigma_mu); full and pruned sets refitted on the analysis data; change
  max(|d mu_hat|, |d sigma_mu|)/sigma_mu > 0.1 [Proposal] routes to the full set.
- `decorrelate`: eras concatenated; correlated = one nuisance, uncorrelated = one per era, partial = one per era with
  constraint correlation rho (shape-limit `correlation`); alternatives all-correlated/all-uncorrelated and a rho scan
  (0, 0.25, 0.5, 0.75, 1; rho 0 and 1 use the uncorrelated and correlated forms).
- `morph`: vertical; horizontal (piecewise-linear CDFs, quantile functions interpolated, morphed CDF by bisection);
  moment (two neighbours shifted and scaled to the linearly interpolated mean and width); quadratic (least squares on
  the monomials 1, c, c^2 or 1, c1, c2, c1^2, c1 c2, c2^2, eft_scan b/I/Q); leave-one-out closure of every interior
  point (chi2 with template errors, morph errors by linear propagation, Bonferroni-adjusted min p >= 0.01 [Proposal]),
  nearest template beside it.

Applicability conditions (contract; on_fail): `interpolation-declared` reject; `nuisance-bound-declared` (declared
`nuisance-bound`) reject; `expected-yield-positive` fail; `fit-converged` fail; `smoothing-keeps-shape` route to `fit`;
`poi-shift-small` warn (0.1); `variation-two-sided` refuse (0.5); `symmetric-effect` (declared) warn;
`template-nonnegative` fail; `pruning-frozen-before-unblinding` (declared) reject; `pruning-poi-change` route to `fit`
(0.1); `era-correlation-declared` reject; `scheme-sensitivity` warn (0.1); `target-inside-range` reject;
`closure-point-available` calibrate (input); `morphing-closure` fail (0.01). Shared: davies, ensemble-consistency,
flip-flopping do not apply (reasons in the contract). Validated range: shape-limit asymptotic caps (100 bins, 1e6
total n, 8 nuisances; overridable), `decorrelate eras` 8, `morph bins` 1000, `morph template points` 50.
Ledger: every condition through `applicability.Context`; the declared bound is a `declared` item.

Registries: `tests/core/metamorphic.py` CASE_MODULES (+1 line), `test_reconstruction_old_recipes` LATER_CONTRACTS
(+1), `test_cli_robustness` MISSING_FILE_ARGS (+1); no core/stats module (no HELPERS/OWNERS entry), no SKILL.md or
core-stats-guide edit (the script is listed in `references/skill-scripts.md` and the README). Docs: core-stats-commands
section 32 (Contents +1), nuisance-modeling (four appended paragraphs; the file is now 25,953 bytes, above the 24 KB
soft budget: a warning of `reference_inventory.py`, not a failure; splitting morphing out would need a new reference
reachable from SKILL.md's Resources table), skill-scripts line, README count (fifty-nine -> sixty) and line,
capability-matrix row and seven applicability rows, capability-map item `MOD-2` in `fits-and-limits`, CHANGELOG.

## Verification
- Baseline: FORK-side campaigns static-fork, units-fork2 and batch-privacy-fork prepared together with the HEAD side
  (brief "Parallelism"); results pending.
- Study `template_coverage` (prereg committed in 03be35fd9 with the code): coverage of mu_hat +- sigma_mu at 68.27% CL
  in four tests (declared two-era scheme built by decorrelate; the set adopted by prune; model B smoothed by smooth;
  model B raw) by the section 7.1 CMB-2 pattern, m = 4, delta 0.03, 2400 toys (binomial-error rule), seeds 202652001
  and 202652002 (disjointness scan of all 58 hepstats branches in the prereg), ensemble conditional-fluctuated-aux at
  mu = 1, theta = 0; mu bounded below at -3 (interior). Timing pilot at seeds 7/8 (disclosed in the prereg): 0.13 s per
  toy; one chunk of 2400 at the S6 pilot resources is its own pilot.
- Tests (login node, lrun): `test_syst_templates` 40 OK, `test_syst_templates_study` 4 OK, `test_metamorphic` (incl.
  2 MOD-2 cases) OK; with `test_reconstruction_old_recipes`, `test_capability_map`, `test_reference_links`,
  `test_shipped_links`, `test_documented_output_claims`: 135 tests OK in 24 s.
  - Oracles: code4p nominal 1, up 15, down 0.5: minimum -1/9 at theta = -1/3 (spec: -0.11 at about -0.33); single
    histosys threshold: with down 0.05, up 11 stays positive and up 12 does not (the threshold tends to 11.2 as
    down -> 0 and is 13.4 at down 0.5, so the spec's "up >~ 11x nominal" is the down -> 0 limit); additive sum of two
    shifts -0.2 at the corner while each alone stays positive; normsys code0 1 - 5 x 0.3 and safe box 1/0.3;
    degree-1 smoothing of a linear variation unchanged; averaging and mirroring by formula; correlated decorrelation
    equals the hand-built input; rho-scan ends equal the alternatives and sigma_mu rises with rho; vertical morphing at
    a template point is the template; moment and horizontal morphing of Gaussian peaks with linear mean and width
    within 2% of the exact template; quadratic basis exact (one and two coefficients).
  - Negative benchmarks: every reject, refuse, fail, route and calibrate condition fires on its input.
  - With versus without (acceptance): smoothing, symmetrization, pruning, decorrelation, morphing.
  - Ledger: through `result_artifact.build`, `validate_artifact` and the publication gate summary; contract equals
    the table and passes `tool_contract.check`; the output `shape_input` runs in `shape_limit`.
- Static checks (login node): check_layering ok; check_wiring --since FORK pass (after the CHANGELOG entry);
  check_instruction_text pass; build_applicability_table --check, capability_map --check, skill_scripts --check,
  reference_inventory --check (soft-budget warning for nuisance-modeling.md, see Design), measure_entrypoints,
  check_routing_static, insert_interpreter_guard --check ok; check_naming --base BASE_COMMIT pass after renames
  (data, new, ST, TC); check_packaging: size-statement drift (README 62.3 MB vs 70.1 MB), compared at FORK by the
  static-fork campaign.
- Login-node readers (lrun, once before freezing; 657 s, above the 300 s login budget because the brief asks for one
  local run of every reader module): test_cli_input_fuzz, test_cli_robustness, test_core_stats_guide,
  test_applicability_contracts, test_applicability_tools, test_intervals_studies, test_check_wiring,
  test_reference_soft_budget, test_doc_consistency, test_routing_static, test_python_compat: 141 tests OK, 1 skip.
  `tests.core.test_intervals_studies` is also in the frozen units lists (class 2 through applicability.py).
- Targeted modules (brief rule, `$HUB/.hepstats/T2/modlist2.py` copied to `$HUB/.hepstats/MOD-2/`, FORK..03be35fd9):
  730 modules (`$HUB/.hepstats/MOD-2/modlist2.tsv`: class1 37, class2 646, class3 fixed 4, glob 33, iterates-skills 2,
  help-runner 9); `tests.adapters.test_batch_privacy` runs alone (batch-privacy campaigns). FORK list 728 (without the
  two new test modules), HEAD list 730; ordered by `$HUB/.hepstats/T2/order.py` with the maximum per module over every
  `timing.summ` of the task and `tools/module_timings.json` (`$HUB/.hepstats/MOD-2/timing.max.summ`): 26 and 27 chunks
  of 28, at most one module over 300 s per chunk, estimated max chunk 1285 s (fork) and 1270 s (head). A first freeze
  ordered by one timing source (SEL-4) put two modules over 300 s in one chunk (fork c0006, head c0010): withdrawn
  before submission (units-fork, units-head), replaced by units-fork2 and units-head2.
- Excluded modules (`modlist2.excluded.tsv`, 174): 66 tests of registered profiles (covered by the static campaigns'
  profile-tests checks, ruling 2026-12-07) and 108 "no edge". The 108 were grepped for sys.path.insert,
  import_module, spec_from_file_location, run_path and for the names of every changed file
  (`$HUB/.hepstats/MOD-2/noedge_hits.txt`, 60 hits): the hits are sys.path insertions of their own skill or asset
  folders importing named modules that are unchanged (eft_scan, sweighted_fit, pcl_efficiency_ratio,
  ratio_estimation, calo fixture tools, t08_scenarios), "applicability" only in a docstring (test_robust), "capability"
  as a CLI argument (test_agile_development) and other skills' README files (test_summary_uproot_c4). None reaches a
  changed file; adding a new script to skills/hep-statistics/scripts changes no import of these modules.
- Collection 2026-12-12 ~04:45Z: static-fork, static-head2, batch-privacy-fork, batch-privacy-head2,
  template-coverage2 and the pilots c0000 of units-fork3 and units-head4. All ran on hpa-wn20 (jobs 8361510-8361526,
  ended 2026-12-11T23:52Z to 2026-12-12T00:19:51Z). Content scan (`scan_campaign.py`): no NUL, no truncated log, no
  timeout. `sacctmgr show event` for hpa-wn20 since 2026-12-11T20:00Z: none; `sinfo -R` at 04:42Z lists wn01, wn12,
  wn13, wn16, wn17, wn21, wn22, wn24, wn30, wn32 (earlier drains) and wn23 (re-drained 04:39Z, excluded): no chunk is
  suspect, every 2-h window closed by 02:20Z.
- Static: static-head2 equals static-fork check by check (29 pass, 2 skip, packaging_scan fails on both sides with
  the README size drift). batch-privacy: the same single failure on both sides (the packaging drift); equal.
- Units: pilots 23/23 OK on both sides; full runs requested (units-fork3-32, units-head4-34).
- Study verdict (`template_coverage.py verdict` of the run worktree at e7841d78e on `template-coverage2.merged.json`,
  status complete; output `$HUB/.hepstats/MOD-2/template_coverage.verdict.json`): PASS. Prereg commit 03be35fd9, run
  commit e7841d78e (script and prereg unchanged between them), config 786f94e0f022, bundle 2e4e133a90e8, job 8361517
  on hpa-wn20 (edr1-al9_short_serial), Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1 (env.lock). Merged counts: 2400 toys,
  setup mismatches 0; declared 1632 covered (0.6800, binomial error 0.0095), pruned 1636 (0.6817), smoothed 1580
  (0.6583, 0.0097), raw 1579 (0.6579); threshold 0.6527. Failures by outcome: 0 in every test, so 0 guard-fired and 0
  not converged (N6-r2: no diagnostic rerun needed). VALIDATION HEPSTATS-MOD2; the capability-matrix row now cites it.
- Collection 2026-12-12 ~09:05Z: units-fork3 (jobs 8361523, 8363256; 32 chunks on hpa-wn20 1, hpa-wn05 20, hpa-wn15
  11) and units-head4 (jobs 8361526, 8363272; hpa-wn20 4, hpa-wn15 3, hpa-wn05 25), every chunk done; last chunk ended
  06:13:36Z; `sacctmgr show event` for wn05, wn15, wn20 since 00:00Z: none; every 2-h window closed by 08:13:36Z; content
  scan: no NUL, no timeout; the one "truncated" flag on each side is
  `skills.hep-computing.assets.event-display.test_page` ("NO TESTS RAN", the hyphenated module, known in earlier
  packages). No suspect chunk.
- Full checks, units FORK (728) vs HEAD (730), module by module (`$HUB/.hepstats/MOD-2/units_compare.txt`): the two new
  modules OK at HEAD; 726 modules OK on both sides except: on both sides `test_check_packaging_size`
  (test_the_plugin_readme_is_within_margin: the integration-wide README size drift) and `test_run_all_checks`
  (test_at_most_a_tenth_of_the_modules_lack_a_timing: the phase's new modules lack timings until the orchestrator adds
  them), and `test_page` NO TESTS RAN; one difference: `tests.skills.hep_statistics.test_multiple_testing`
  Properties.test_adjusted_bounds_and_nesting fails at HEAD with the Hypothesis example p = [0.25], level = 0.25
  (bonferroni against sidak at the rejection edge), the known Sidak tie flake of the brief; MOD-2 does not touch
  `multiple_testing` or `core/stats/multiplicity.py`. No new failure from MOD-2.

## Independent review
r1 (orchestrator, `$HUB/.hepstats/tmp/review-MOD-2-r1/review-r1.md`): ACCEPT-CONDITIONAL; shape-limit byte-identical,
study clean. Handling (fix commit e7841d78e; each fix has a regression test in `test_syst_templates.py`, now 47
tests; with test_syst_templates_study, test_metamorphic, test_reconstruction_old_recipes, test_capability_map,
test_reference_links, test_shipped_links, test_documented_output_claims, test_applicability_contracts: 163 tests OK on
the login node):
- B1 fixed: `Guard.bad_bins(th, mu)` flags the total mu s + b <= 0 per bin (< 0 where the nominal background is 0) and
  every normalization factor <= 0, besides the per-sample rule (kept as a deliberate strengthening of spec 3.7, N5,
  documented in the docstring, the contract reason and core-stats-commands section 32). Tests
  `test_guard_flags_a_non_positive_total_below_zero_mu` (probe P1 model, --poi-lower -5: failed, guard reports the
  total) and `test_guard_flags_a_non_positive_normalization_factor` (probe P11).
- B2 fixed: new condition `variation-not-one-sided` (refuse, smaller-side share of the total |shift| >= 0.05
  [Proposal]) for `average`; test `test_one_sided_variation_is_refused_for_average` now uses down = nominal; the old
  same-direction case is `test_same_direction_variation_is_refused_for_average`.
- C1 fixed: one `smoothing-keeps-shape` item per run on the smallest p, evidence with every nuisance's p and the
  nuisances kept raw; test with both argument orders.
- C2 fixed: `template-nonnegative` (fail) added to `smooth` (content <= 0 where the nominal is > 0), checked before the
  changed set is built: failed, ledgered, no fit; test `test_non_positive_smoothed_template_fails`.
- N1: `--impact-threshold` 0.05 and SCAN_RANGE 5 marked [Proposal] (help, contract input constraints, section 32).
- N2: correction to the prereg's `seed_disjointness` (the prereg is immutable): T2-F1 uses 202650001-202650043 in its
  record and `tests/core/test_four_part_t2f1.py`, outside the scanned `studies/` folders; no collision with the MOD-2
  bases 202652001 and 202652002.
- N3: `template_coverage.py:15` "b >= 5 s in every bin" is wrong for model B (bin 3: 60/16 = 3.75, bin 4: 44/10 = 4.4);
  at mu = -3, theta = 0 the totals stay positive (12 and 14). Docstring error only; the study script is left
  unchanged (it is pinned by the preregistration).
- N4 fixed: `template-nonnegative` in symmetrize uses <= 0 where the nominal is > 0; test `test_zero_mirror_fails`.
- N5: see B1 (documented strengthening).
- N6 fixed: two-coefficient targets are checked against the convex hull of the template points
  (`in_convex_hull`); test `test_two_coefficient_target_outside_the_hull_is_rejected`.
- N7: recorded: the study has no negative control (not required by the CMB-2 pattern); the `pruned` test is nearly
  trivial (only `tiny` is pruned). Not changed: the prereg is committed and immutable.
- Study impact: the study script and prereg are unchanged. B1 makes the guard inside `fit_set` stricter (totals and
  factors); the prereg's failure policy ("the positivity guard fired") covers it, so the prereg still matches.

r2 (`$HUB/.hepstats/tmp/review-MOD-2-r2/review-r2.md`): ACCEPT, no B or C blocking. Notes, recorded for the next
docs edit and the evidence write-up:
- C1-r2: `variation-not-one-sided` is global; a variation one-sided per bin (up only in some bins, down only in others,
  smaller-side share 0.28 in probe Q2c) is still averaged. To do at the next docs edit: state in section 32 and
  `nuisance-modeling.md` that the check is global and per-bin one-sided variations need `one-sided` or the raw
  templates.
- N1-r2: the `expected-yield-positive` message names only theta remedies; for a total that goes <= 0 through mu < 0 the
  remedy is a `--poi-lower` above -min_i b_i / s_i (next code edit, with section 32).
- N2-r2: specificity tests to add (a negative-mu fit that stays ok; an asymmetric two-sided variation just above the
  0.05 share that still averages).
- N3-r2: a zero total in a bin with b = 0 (mu = 0) stays allowed (recorded relaxation).
- N4-r2: some edited CHANGELOG and section 32 lines exceed the wrap width (cosmetic).
- N6-r2: the guard counts line-search excursions; a converged fit can be scored failed (about 1 in 1200 at a non-study
  seed). The study script counts guard-fired and non-converged fits together (`<test>_failed`); when the verdict is
  recorded, the failed toys are split by reason in a post-verdict diagnostic rerun of those toy indices only, and the
  record states the prereg commit 03be35fd9 and the run commit e7841d78e.

Step 10 readers (docs commits e7841d78e..f1500db31: CHANGELOG, VALIDATION, capability-matrix, reference inventory,
core-stats-commands, nuisance-modeling, the record): `$HUB/.hepstats/T2/modlist2.py` over e7841d78e..f1500db31 gives
724 modules (`$HUB/.hepstats/MOD-2/readers/modlist2.tsv`). Kept 121 (`readers.mods`): class1 name readers (35), class3
whole-tree scanners and fixed list (47), class2 closures to real readers (check_instruction_text, reference_inventory,
test_ci_plan, test_core_stats_guide, workflow_check), UNC-4 `valreaders.list` and the brief's step-10 list
(test_handoffs, test_batch_privacy, test_check_packaging_size, test_reference_inventory, test_reference_soft_budget,
VALIDATION path readers, test_documented_output_claims, test_shipped_links, test_doc_consistency,
test_reference_links, test_validation_volumes). Excluded 603 (`readers.excluded.tsv`): modules whose first recorded reason
was a class2 closure through examples/bc-usine-reproduction/run.py, propagation_fit.py or extract_names.py (totals
in modlist2.tsv 554 / 43 / 16; excluded 539 / 40 / 15), which name VALIDATION.md or CHANGELOG.md only in comments,
docstrings or a file-name set and read neither, plus 9 help-runners: 539 + 40 + 15 + 9 = 603.
Correction (review r3 C1-r3, decision (a)): modlist2 records only the first reason, so this exclusion was unsound;
rerunning the classifier without the three non-readers (`$HUB/.hepstats/tmp/review-MOD-2-r3/cls/masked.tsv`) selects
224 of the 603 (42 class2 closures to kept readers, 159 class3 glob matches including test_cosmic_ray_flux, which
reads the changed docs directly, and 23 help-runners). All 224 are added. Review r4 C1-r4: the second direct reader,
`tests.skills.hep_measurement.test_coupled_backgrounds_m4` (globs **/*.json, parses docs/reference-inventory.json), is
NOT among the 224 (it was not in masked.tsv), contrary to the earlier wording here; it is added on its own. The
step-10 readers are 345 modules plus test_batch_privacy alone, frozen at the final docs commit e6caa2773
(readers-final3, Batch runs). Chunked by the per-module MAX table `tmax.json` (the three killed placeholders are not
in it; their non-killed values 86, 234 and 24 s apply and none is a reader): 23 chunks of 15, worst chunk 1181 s, at
most one module over 300 s per chunk (pilot c0000 first), and test_batch_privacy alone (privacy-final2); argparse
proofs `$HUB/.hepstats/MOD-2/readers/argparse_proof3.txt` (readers-final3) and `argparse_proof2.txt`
(privacy-final2; readers-final2 superseded). The two new test modules have no entry in `tmax.json` and count as 30 s
each (measured about 2 s; r4 N3-r4).

Step 10 (final docs commit): C1-r2 documented in section 32 and `nuisance-modeling.md` (the one-sidedness checks are
global; a variation one-sided bin by bin needs `one-sided` or the raw templates); N4-r2 lines rewrapped. Left for a
later package (code changes need a new review and reruns): N1-r2 (a `--poi-lower` remedy in the
`expected-yield-positive` message and section 32) and N2-r2 (specificity tests: a negative-mu fit that stays ok; an
asymmetric two-sided variation just above the 0.05 share that averages). The README size statement (integration-wide
drift) is not in the MOD-2 diff and is left to the orchestrator.

r3 (`$HUB/.hepstats/tmp/review-MOD-2-r3/review-r3.md`): ACCEPT-CONDITIONAL, no B; the study verdict and the units
comparison reproduce. C1-r3 handled above (readers enlarged, counts corrected). N1-r3: Python 3.13.18 added to the
VALIDATION study bullet. N2-r3: a units result line added to HEPSTATS-MOD2 before its footer (append-only). N3-r3:
section 32 reflowed (no orphan lines), and a pre-existing toy_ensemble line that the N4-r2 rewrap had split is
restored byte for byte (no line before FORK is changed). N4-r3: a CHANGELOG study-result entry with the
VALIDATION id and the C1-r2 caveat. N5-r3: the study script's docstring counts "mu_hat on the bound" as failed, which
the prereg failure policy does not list; immaterial here (0 failures in every test) and the script is pinned by the
prereg, so it is not edited; later study files should align the two.

r4 (`$HUB/.hepstats/tmp/review-MOD-2-r4/review-r4.md`): ACCEPT-CONDITIONAL, no B. C1-r4 handled (readers-final3
adds test_coupled_backgrounds_m4; readers-final2 superseded). N1-r4: the C1-r3 paragraph above now gives the actual
chunking (23 chunks of 15) and the argparse proofs. N2-r4: one added VALIDATION line in HEPSTATS-MOD2 (the units
result line naming hpa-wn05, wn15, wn20 and test_check_packaging_size) is 121 characters; left unchanged because a fix
would change the final docs commit e6caa2773 (cosmetic). N3-r4: noted above (new modules counted as 30 s). N4-r4: the
class2 count of the masked modules is 42 (masked.tsv); "43" in the r3 prose is superseded, and the 43 in "554 / 43 / 16"
is the propagation_fit.py total of modlist2.tsv, not this count.

Step-10 readers result (readers-final4 at e6caa2773, collected 2026-12-12 ~14:30Z): 25 chunks (jobs 8365294, 8365421;
hpa-wn14 1, hpa-wn15 24), content scan clean; wn14 windows of static-final2 (12:49:37Z) and the pilot (13:07:31Z)
closed with no event; the full run's last chunk ended 13:03:18Z on wn15 (window to 15:03:18Z, no event at 14:32Z).
Module by module against units-head4 (`$HUB/.hepstats/MOD-2/readers_compare.txt`): 341 OK; failing on both
test_check_packaging_size and test_run_all_checks; test_executor_b2 BoundedChildren fails here and passed in
units-head4 (a known flake of the brief); test_multiple_testing passes here (the Sidak flake of units-head4). NEW:
`tests.tools.test_skill_scripts` test_committed_list_is_up_to_date: the step-10 edits of nuisance-modeling.md
shifted four line numbers recorded in the generated `tools/skill_scripts.json`, which was not regenerated (my
omission). Fixed in d57f096e4 (generated file only); its readers, static and privacy campaigns are frozen there
(Batch runs). Not DONE_READY until they pass.

Final readers result (readers-final5 at d57f096e4, collected 2026-12-12 ~18:08Z): 22 chunks (jobs 8366732, 8368079;
hpa-wn15 18, hpa-wn11 4), content scan clean; the windows of static-final3 (17:25:23Z), privacy-final3 (17:28:27Z) and
the pilot (17:36:20Z) closed with no event; the full's last chunk ended 17:02:08Z on wn11 (window to 19:02:08Z; no
event and no drain on wn11 or wn15 at 18:08Z). Module by module (`$HUB/.hepstats/MOD-2/readers5_compare.txt`): 284 of
286 OK, test_skill_scripts now passes; the two failures (test_check_packaging_size, test_run_all_checks) fail
identically in readers-final4, units-head4 and at FORK. No new failure: DONE_READY at this record commit (code and
docs final at d57f096e4).

## Step 0 default tools

## Test timings and optional modules
- New modules (login node, lrun): `tests.skills.hep_statistics.test_syst_templates` 1.3 s,
  `tests.skills.hep_statistics.test_syst_templates_study` about 1 s; `tests.core.test_metamorphic` unchanged order
  (about 4 s). None needs pyhf or ROOT.

## Deferred metamorphic tests
- none (T1 is integrated; MOD-2 adds `tests/core/metamorphic_cases_mod2.py`: bin reordering of the template-set fit
  and positivity scan; era-order permutation of decorrelate).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| MOD-2-static-fork-2 | full | 4fb4f67f7 | static-fork (check, static layout, 8 CPU, 16000 MB, 2 h; 8-node exclusion; config cce849fcad50, bundle ab3906d31921; FORK unchanged: reused after r1) | approved, submitted | 8361510 | COMPLETED (434 s, max RSS 1941 MB) | 0.96 (hpa-wn20) | complete (1/1) | 29 pass, 1 fail (packaging_scan: README size drift), 2 skip; equal to static-head2 |
| MOD-2-static-head-4 | full | 03be35fd9 | static-head (same; config 2d01268f8932, bundle dea0715161ba) | requested | | | | | |
| MOD-2-units-fork2-16 | pilot (c0000 of 26) | 4fb4f67f7 | units-fork2 (728 modules, 26 chunks of 28, 1 CPU, 2000 MB, 1 h, throttle 12, 8-node exclusion; config 25334f8a2550, bundle db3b5b7b8f9f) | requested | | | | | |
| MOD-2-units-head2-18 | pilot (c0000 of 27) | 03be35fd9 | units-head2 (730 modules, 27 chunks of 28, same resources; config 5689d8e88930, bundle 1c68bd4dd5d8) | requested | | | | | |
| MOD-2-batch-privacy-fork-8 | pilot (single chunk, own pilot) | 4fb4f67f7 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; S6 pilot resources; config af5d9cc016f4) | approved, submitted | 8361513 | COMPLETED (157 s, 364 MB) | 0.04 (hpa-wn20) | complete (1/1) | 1 failure: test_planted_account_fails_the_packaging_check (README size drift 62.3 vs 69.9 MB); same at HEAD |
| MOD-2-batch-privacy-head-12 | pilot (single chunk, own pilot) | 03be35fd9 | batch-privacy-head (same; config 521da2316ab0) | requested | | | | | |
| MOD-2-template-coverage-14 | pilot (single chunk, own pilot) | 03be35fd9 | template-coverage (study, 2400 toys in one chunk, S6 pilot resources 1 CPU, 2000 MB, 1 h; throttle 1; 8-node exclusion; config f1120d873223, bundle afa123f6ffcf) | requested | | | | | |
| MOD-2-static-head2-20 | full | e7841d78e | static-head2 (r1 fixes; check, static layout, 8 CPU, 16000 MB, 2 h; 8-node exclusion; config afb8b298f469, bundle fb7736fa2193) | approved, submitted | 8361511 | COMPLETED (404 s, max RSS 1745 MB) | 0.90 (hpa-wn20) | complete (1/1) | equal to static-fork check by check |
| MOD-2-units-head3-22 | pilot (c0000 of 27) | e7841d78e | units-head3 (the same 730-module list as units-head2: the fix changes no file set; config d72b2de1eb34, bundle 898f29e0afdc; throttle 12) | requested | | | | | |
| MOD-2-batch-privacy-head2-24 | pilot (single chunk, own pilot) | e7841d78e | batch-privacy-head2 (config 66c1f8b99240, bundle f0df2146e5b8) | approved, submitted | 8361514 | COMPLETED (165 s, 365 MB) | 0.05 (hpa-wn20) | complete (1/1) | same single failure as FORK (drift 70.1 MB): equal |
| MOD-2-template-coverage2-26 | pilot (single chunk, own pilot) | e7841d78e | template-coverage2 (study script and prereg unchanged since 03be35fd9; 2400 toys, one chunk, S6 pilot resources; config 786f94e0f022, bundle 2e4e133a90e8) | approved, submitted | 8361517 | COMPLETED (187 s, 39 MB) | 0.05 (hpa-wn20) | complete (1/1) | PASS: declared 0.6800, pruned 0.6817, smoothed 0.6583, raw 0.6579 (threshold 0.6527); 0 failures |
| MOD-2-static-head-4, -units-head2-18, -batch-privacy-head-12, -template-coverage-14 | | 03be35fd9 | (pre-review HEAD side) | superseded by the r1 fix commit, never submitted; run worktrees removed | | | | | not run |
| MOD-2-static-head2-19, -units-head3-21, -batch-privacy-head2-23, -template-coverage2-25 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-2-units-fork2-16, MOD-2-units-head3-22 | pilot | | units-fork2, units-head3 | REJECTED by the approver (first rejection each): chunks built from too few timing sources (6 fork and 6 head chunks with two modules over 300 s against the approver's per-module MAX); lists confirmed; never submitted; run worktrees removed | | | | | not run |
| MOD-2-units-fork3-28 | pilot (c0000 of 32; approved, submitted, job 8361523, hpa-wn20, COMPLETED 317 s, 146 MB, 23/23 OK) | 4fb4f67f7 | units-fork3 (same 728 modules, re-chunked 32 x 23 with the per-module MAX over the six approver tmax tables, every .summ under .hepstats outside tmp incl. MOD-3/timing.max.summ, and module_timings.json: `$HUB/.hepstats/MOD-2/tmax.json`, `order_max.py`; at most one module over 300 s per chunk, worst chunk 1418 s; 1 CPU, 2000 MB, 1 h; throttle 12; 8-node exclusion; config 4809f3b1b37b, bundle aef51bb022e6; argparse proof `$HUB/.hepstats/MOD-2/argparse_proof.txt`) | requested | | | | | |
| MOD-2-units-head4-30 | pilot (c0000 of 32; approved, submitted, job 8361526, hpa-wn20, COMPLETED 294 s, 157 MB, 23/23 OK) | e7841d78e | units-head4 (same 730 modules, same method, worst chunk 1419 s; config 3b1fa175b65b, bundle 73886b7daf56) | requested | | | | | |
| MOD-2-units-fork3-32 | full (c0001-c0031) | 4fb4f67f7 | units-fork3 full: the pilot's list, chunking, config 4809f3b1b37b and bundle aef51bb022e6 (resources kept: 1 CPU, 2000 MB, 1 h; pilot 317 s, 146 MB against an estimate of 1418 s); throttle 12; 8-node exclusion | requested | | | | | |
| MOD-2-units-head4-34 | full (c0001-c0031) | e7841d78e | units-head4 full: config 3b1fa175b65b, bundle 73886b7daf56 (as the pilot; pilot 294 s, 157 MB) | requested | | | | | |
| MOD-2-units-fork3-31, MOD-2-units-head4-33 | | | (plain block-5 full requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-2-units-fork3-27, MOD-2-units-head4-29 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-2-units-fork3-32 / MOD-2-units-head4-34 (results) | | | | approved, submitted | 8363256 / 8363272 | all 31 + pilot COMPLETED (hpa-wn05, wn15, wn20) | | complete (32/32 each), closed by block 7 | FORK 725 OK, 2 failed, 1 no tests; HEAD 726 OK, 3 failed, 1 no tests: only difference the Sidak tie flake in test_multiple_testing (see Verification) |
| MOD-2-static-final-36 | full | f1500db31 | static-final (step 10; check, static layout, 8 CPU, 16000 MB, 2 h; 8-node exclusion; config 11353f6242ed, bundle 329d8f6503ed) | requested | | | | | |
| MOD-2-readers-final-a-38 | pilot (single chunk, own pilot) | f1500db31 | readers-final-a: 39 step-10 readers (list `$HUB/.hepstats/MOD-2/readers/readers-a.list`; est 2098 s by the per-module MAX `tmax.json`, one module over 300 s); S6 pilot resources; throttle 1; 8-node exclusion; config 25e2aad2bcc9, bundle 88f85416c9a6 | requested | | | | | |
| MOD-2-readers-final-b-40 | pilot (single chunk, own pilot) | f1500db31 | readers-final-b: 40 readers (est 2097 s, one over 300 s); config ed7292e9a68f, bundle c05ec294bcf3 | requested | | | | | |
| MOD-2-readers-final-c-42 | pilot (single chunk, own pilot) | f1500db31 | readers-final-c: 41 readers (est 2101 s, none over 300 s); config 8a4f658c378a, bundle f8135e712a9d | requested | | | | | |
| MOD-2-privacy-final-44 | pilot (single chunk, own pilot) | f1500db31 | privacy-final: tests.adapters.test_batch_privacy alone; config 5055bcf76190, bundle e2874f0e1096 | requested | | | | | |
| MOD-2-static-final-35, -readers-final-a-37, -b-39, -c-41, -privacy-final-43 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-2-static-final2-46 | full | e6caa2773 | static-final2 (final docs commit after r3; check, static layout, 8 CPU, 16000 MB, 2 h; 8-node exclusion; config a4f82019d7e3, bundle 35e82040f0ff) | requested | | | | | |
| MOD-2-privacy-final2-48 | pilot (single chunk, own pilot) | e6caa2773 | privacy-final2: tests.adapters.test_batch_privacy alone; S6 pilot resources; config 978933ec57dd, bundle 1d85fa1d9fdf | requested | | | | | |
| MOD-2-readers-final2-50 | pilot (c0000 of 23) | e6caa2773 | readers-final2: 344 step-10 readers (121 + the 224 masked modules of r3, `$HUB/.hepstats/MOD-2/readers/readers2.list`), 23 chunks of 15 by the per-module MAX `tmax.json` (worst 1178 s, at most one module over 300 s per chunk); 1 CPU, 2000 MB, 1 h; throttle 12; 8-node exclusion; config 3aba1703c4b9, bundle 9e995d96a2f1; argparse proof `readers/argparse_proof2.txt` | requested | | | | | |
| MOD-2-static-final-36, -readers-final-a-38, -b-40, -c-42, -privacy-final-44 | | f1500db31 | (step-10 campaigns before r3) | superseded by the final docs commit e6caa2773, never submitted | | | | | not run |
| MOD-2-static-final2-45, -privacy-final2-47, -readers-final2-49 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-2-readers-final3-52 | pilot (c0000 of 23) | e6caa2773 | readers-final3: the 344 modules of readers-final2 plus tests.skills.hep_measurement.test_coupled_backgrounds_m4 (r4 C1-r4), 345 modules, `$HUB/.hepstats/MOD-2/readers/readers3.list`, 23 chunks of 15 by `tmax.json` (worst 1181 s, at most one module over 300 s per chunk); 1 CPU, 2000 MB, 1 h; throttle 12; 8-node exclusion; config 8e8801e1059c, bundle 93b1d5767e24 | requested | | | | | |
| MOD-2-readers-final2-50 | | e6caa2773 | readers-final2 | superseded by readers-final3 (missing test_coupled_backgrounds_m4), never submitted | | | | | not run |
| MOD-2-readers-final3-51 | | | (plain block-5 request) | superseded by the 8-node exclusion request | | | | | |
| MOD-2-readers-final4-54 | pilot (c0000 of 25) | e6caa2773 | readers-final4: the same 345 modules as readers-final3, re-chunked 25 x 14 by `$HUB/.hepstats/MOD-2/tmax2.json` (`tmax_build2.py`: all 41 approver tmax*.json, the 25 .summ outside tmp incl. MOD-3 and MOD-7, module_timings.json; the three killed:600 placeholders dropped; no module higher in approver-MOD-2-final/tmax.json): worst chunk 1112 s, at most one module over 300 s per chunk against both tables; 1 CPU, 2000 MB, 1 h; throttle 12; 8-node exclusion; config 3ba20534432f, bundle d622d2f7c812; argparse proof `readers/argparse_proof4.txt` | requested | | | | | |
| MOD-2-readers-final3-52 | pilot | e6caa2773 | readers-final3 | REJECTED by the approver (first rejection): c0022 held test_photon_likelihood_multistart (306 s) and test_nuisance_interpolation (301 s) under the newer MOD-3/timing.max2.summ; never submitted; superseded by readers-final4 | | | | | not run |
| MOD-2-readers-final4-53 | | | (plain block-5 request) | superseded by the 8-node exclusion request | | | | | |
| MOD-2-static-final2-46 | full | e6caa2773 | static-final2 | approved, submitted | 8365178 | COMPLETED (590 s, 1926 MB) | 1.31 (hpa-wn14) | complete (1/1) | equal to static-fork check by check (29 pass, 2 skip, packaging_scan fails with the README size drift on both sides) |
| MOD-2-privacy-final2-48 | single chunk | e6caa2773 | privacy-final2 | approved, submitted | 8365164 | COMPLETED (216 s, 373 MB) | 0.06 (hpa-wn14) | complete (1/1) | the same single failure as batch-privacy-fork (test_planted_account_fails_the_packaging_check, README drift 70.1 MB): equal |
| MOD-2-readers-final4-54 (result) | pilot c0000 | e6caa2773 | readers-final4 | approved, submitted | 8365294 | COMPLETED (324 s, 138 MB) | 0.09 (hpa-wn14) | 1/25 | 14/14 OK |
| MOD-2-readers-final4-56 | full (c0001-c0024) | e6caa2773 | readers-final4 full: the pilot's list, chunking, config 3ba20534432f and bundle d622d2f7c812 (1 CPU, 2000 MB, 1 h kept: pilot 324 s against an estimate of 1112 s for the worst chunk; expected use about 2.5 core-hours, limit 51); throttle 12; 8-node exclusion | requested | | | | | |
| MOD-2-readers-final4-55 | | | (plain block-5 full request) | superseded by the 8-node exclusion request | | | | | |
| MOD-2-readers-final4-56 (result) | full | e6caa2773 | readers-final4 c0001-c0024 | approved, submitted | 8365421 | all COMPLETED (hpa-wn15 24) | | complete (25/25) | 341 OK, 4 failed: test_check_packaging_size and test_run_all_checks (as in units-head4 and FORK), test_executor_b2 BoundedChildren (known flake), test_skill_scripts test_committed_list_is_up_to_date (NEW: stale generated tools/skill_scripts.json, fixed in d57f096e4) |
| MOD-2-static-final3-58 | full | d57f096e4 | static-final3 (after the skill_scripts.json regeneration; config a44500b112fe, bundle 4986118bdb03) | requested | | | | | |
| MOD-2-privacy-final3-60 | single chunk, own pilot | d57f096e4 | privacy-final3 (test_batch_privacy alone; config 601918149884, bundle 160bda8dccc6) | requested | | | | | |
| MOD-2-readers-final5-62 | pilot (c0000 of 22) | d57f096e4 | readers-final5: readers of tools/skill_scripts.json (modlist2 over e6caa2773..d57f096e4: 313 modules; kept 286 = class1 test_skill_scripts and test_python_compat, 32 fixed and 253 glob scanners, minus test_batch_privacy run alone; 26 help-runners excluded, no script changed); 22 chunks of 13 by tmax2.json (worst 1138 s, at most one module over 300 s); 1 CPU, 2000 MB, 1 h; throttle 12; 8-node exclusion; config 7d1800b63a9b, bundle d077134e0e56; argparse proof `$HUB/.hepstats/MOD-2/readers5/argparse_proof5.txt` | requested | | | | | |
| MOD-2-static-final3-57, -privacy-final3-59, -readers-final5-61 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-2-static-final3-58 (result) | full | d57f096e4 | static-final3 | approved, submitted | 8366728 | COMPLETED (460 s, 2091 MB) | 1.02 (hpa-wn11) | complete (1/1) | equal to static-fork check by check (29 pass, 2 skip, packaging_scan README drift on both) |
| MOD-2-privacy-final3-60 (result) | single chunk | d57f096e4 | privacy-final3 | approved, submitted | 8366729 | COMPLETED (235 s, 374 MB) | 0.07 (hpa-wn15) | complete (1/1) | the same single README-drift failure as batch-privacy-fork: equal |
| MOD-2-readers-final5-62 (result) | pilot c0000 | d57f096e4 | readers-final5 | approved, submitted | 8366732 | COMPLETED (298 s, 133 MB) | 0.08 (hpa-wn15) | 1/22 | 13/13 OK |
| MOD-2-readers-final5-64 | full (c0001-c0021) | d57f096e4 | readers-final5 full: the pilot's list, chunking, config 7d1800b63a9b and bundle d077134e0e56 (1 CPU, 2000 MB, 1 h kept: pilot 298 s against a worst-chunk estimate of 1138 s; expected about 2 core-hours); throttle 12; 8-node exclusion | requested | | | | | |
| MOD-2-readers-final5-63 | | | (plain block-5 full request) | superseded by the 8-node exclusion request | | | | | |
| MOD-2-readers-final5-64 (result) | full | d57f096e4 | readers-final5 c0001-c0021 | approved, submitted | 8368079 | all COMPLETED (hpa-wn15 18, hpa-wn11 4 incl. the pilot) | | complete (22/22) | 284 OK; test_skill_scripts and test_python_compat OK; failing only test_check_packaging_size and test_run_all_checks, as in readers-final4, units-head4 and FORK: no new failure |
| MOD-2-static-fork-1, -static-head-3, -units-fork-5, -units-head-9, -units-fork2-15, -units-head2-17, -batch-privacy-fork-7, -batch-privacy-head-11, -template-coverage-13 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-2-units-fork-6, MOD-2-units-head-10 | | | units-fork, units-head (one timing source: two modules over 300 s in a chunk) | withdrawn before submission; replaced by units-fork2, units-head2; run worktrees removed | | | | | not run |

## Open issues
- Follow-up candidate (not MOD-2): the §3.7 expected-yield guard in `likelihood_limits.py shape-limit` itself (today
  the INVALID region silently steers the fit). Adding it changes a default output (A4 #8); recommendation: an opt-in
  flag or an additive guard report field with a CHANGELOG entry, in a separate package.
- Channels and experiments in decorrelation need a contract change of the measurement spec (A4 #3); not requested.
- `docs/capability-map.json`: appending `MOD-2` to the `fits-and-limits` items list adds a comma to the `UNC-5` line
  (the same pattern as MOD-6 on `INF-5`); MOD-3/MOD-7 appending there may conflict (standing rule 4 does not cover an
  edited line).
