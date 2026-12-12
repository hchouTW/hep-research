# MOD-3 Choice of background function

- Spec: Part B §6.4 MOD-3 (A5.2 row 3.2, depends on R1b, INF-4, MOD-5; P1; layers L1, L3; goal C); rules §3.5-§3.8
  (applicability, ledger, guards, vocabularies), §5, §7.1-§7.4, §4 R2 (R1 agreement rule), A9.6 (study);
  Appendix B (extend §Envelopes and alternative models of `nuisance-modeling.md`), Appendix C (`background_functions.py`),
  Appendix D rows "Discrete profiling", "Spurious signal", "F-test", "Exponential and power-law", "Bernstein", "Dijet".
- Branch / FORK: hepstats/mod-3 / 4fb4f67f7b74b42437e65177f9019c970571af37 (hepstats/integration with R1b, INF-4, MOD-5)
- Status: step 10 (2026-12-12): study verdict pass, FORK/HEAD units equal; WAITING_JOBS for the step-10 static and readers campaigns; earlier: review r1 fixes at 6a31b6353, r2 fixes at 32d6da102; WAITING_JOBS was: static and targeted-module campaigns at FORK and
  HEAD, and the pilot of the acceptance study)

## Current state check
- Search commands (worktree `plugins/hep-research`): `grep -rn -i -E 'f.test|f_cdf|f_ppf|bernstein|dijet|ua2|landau|spurious|discrete.prof|envelope' --include=*.py core skills tools contracts adapters examples`;
  `grep -rn 'tail_extrapolation\.\|discrete_profile' tests examples tools`; `sed -n` of the two tools; `grep -n '^## '
  skills/hep-statistics/references/nuisance-modeling.md`; `docs/capability-map.json`, `docs/capability-matrix.md`.
- Existing implementations found (at FORK):
  - `skills/hep-statistics/scripts/tail_extrapolation.py`: exponential, power-law, exp+power and plugin families as
    exact bin integrals (`_exp_int`, `_pow_int`, `_family`, `_start`), Poisson ML, validation region, envelope between
    models, model-spec adapter `tail-extrapolation` (as the spec says).
  - `skills/hep-statistics/scripts/discrete_profile.py` (EXPERIMENTAL): exp1, pow1, exp2, bern3 forms at fixed bin
    centres of a 40-bin study, the envelope with PENALTY_PER_PARAMETER = 1, the study with toys per truth including
    one outside the family; benchmark outputs under `examples/.../discrete-profile/output` read by
    `tests/examples/test_stats_benchmarks.py` (as the spec says; it reports the mean fitted mu at mu = 0 per truth).
  - `core/stats/distributions.py`: `f_cdf`, `f_ppf` (regularized incomplete beta), reused for the F-test.
  - `core/stats/spurious_signal.py` (MOD-5): declared threshold, verdict, systematic, MC allowance; and
    `skills/hep-statistics/scripts/nonparametric_background.py spurious-signal` for GP/spline smoothers. Reused.
  - `skills/hep-statistics/scripts/model_comparison.py` (INF-4): nested LRT with chi-bar-square routes, non-nested
    toys under each model, `toy_p_value` ((1 + k + f) / (n + 1)). Reused (its toy p rule, imported).
  - `core/stats/fit_diagnostics.py newton_fit`: the convergence judge, used for every fit.
  - `nuisance-modeling.md` §Envelopes and alternative models: discrete alternatives, spurious-signal criterion,
    discrete profiling with a penalty and coverage toys (as the spec says).
  - No F-test tool, no Bernstein of arbitrary order, no dijet/UA2 or Landau family anywhere (grep), no spurious-signal
    test of parametric functions.
- Differences from the spec's "Current state": none in substance. MOD-5 delivered the shared spurious-signal module
  (`core/stats/spurious_signal.py`) and the Gaussian signal template (`nonparametric.gaussian_template`), both reused.

## Scope
- In (as specified): `core/stats/background_families.py` (the families co-located in one module; `tail_extrapolation.py`
  and `discrete_profile.py` import theirs from it, same arithmetic) with dijet (3 to 5 parameters), UA2-type,
  Bernstein of any order (up to 12), Landau-type (scipy.stats.landau), exponential-polynomial, power-law and
  exponential-sum families; `skills/hep-statistics/scripts/background_functions.py` with order selection (F-test or
  Wilks for nested pairs, toys for non-nested and irregular ones, INF-4 toy p-values), the spurious-signal test with
  a declared threshold as the selection criterion (shared `spurious_signal.py`), the signal yield with the spurious
  signal carried, and discrete profiling; guidance appended to §Envelopes and alternative models of
  `nuisance-modeling.md`; tool contract, tests, the acceptance study.
- Narrowed: the uncertainty of the function choice is treated by discrete profiling; Bayesian model averaging (the
  spec's alternative, "or") is not implemented (stated in the guidance). The signal shape is a Gaussian of declared
  mass and width (MOD-4's shapes are not wired in). `discrete_profile.py` keeps its fixed study (it now imports the
  forms); the general envelope is `background_functions.py discrete-profile`.
- Out: global significance over masses (look_elsewhere.py, global_significance.py; DOM-8); unbinned fits.

## Design
- Files: `core/stats/background_families.py` (NumPy and SciPy inside functions), `skills/hep-statistics/scripts/
  background_functions.py`, `contracts/tool_contracts/background_functions.json` (1.2.0, five operations, all with
  applicability; `core/stats/applicability_table.json` regenerated), `tests/core/test_background_families.py`,
  `tests/skills/hep_statistics/test_background_functions.py`, `tests/skills/hep_statistics/test_background_study.py`;
  study `docs/dev/hep-statistics-plan/studies/MOD-3/acceptance.{prereg.json,py}`.
- Families: a function is `{family, order}`; densities per unit x integrated over each bin by 8-node Gauss-Legendre
  (exact for Bernstein); log-linear families (expo-poly, power-law, dijet, ua2) are exp(basis . theta); fits run in
  orthonormalized internal coordinates (QR of the linear part at the bin centres, R upper triangular so the nesting is
  kept), which removed the non-convergence of dijet-2 and ua2-2 seen in development; -ln L is half the Baker-Cousins
  deviance (small near the minimum, so finite differences keep precision at large counts); the covariance is the
  inverse of the observed information from central differences of the analytic gradient (agrees with the inverse
  Fisher information at Asimov points to 1e-4, test).
- Nesting: same family, consecutive orders; regular for the log-linear families (extra coefficient 0) and Bernstein
  (degree elevation); irregular for exp-sum (extra amplitude on its boundary, extra slope unidentified: Chernoff and
  Davies); `embed` gives the start of the larger fit at the smaller fit, so nested deviances never increase.
- Applicability (contract; [Proposal] thresholds):
  - order-select (`background-order-selection`): `no-peak-comparison` refuse (a `signal` in the input: Davies),
    `fits-converged` fail, `nested-pairs` route, `regular-nesting` route, `asymptotic-counts` route (min expected
    count >= 10), `toys-for-route` calibrate (incomplete without toys), `larger-model-adequate` warn (gof p >= 0.01,
    F-test only). Routes go to order-toys in the same run when the input has toys; the ledger of order-select is kept.
  - order-toys (`background-order-toys`): `no-peak-comparison`, `fits-converged`, `toy-failures-max` (0.02) fail;
    shared ensemble-consistency (plug-in at the smaller fit). For an irregular pair the larger function's toy fit is
    used for its minimum value (its extra terms are flat under the smaller one), with four further starts.
  - spurious-signal (`background-function-spurious-signal`): `signal-window-inside-range` refuse (2 widths),
    `template-background-only` and `template-normalized-to-data` declared (warn), `scan-fits-converged` warn,
    `template-mc-precision` calibrate (0.5 of the threshold; `--mc-toys` with scaled-Poisson template fluctuations),
    `candidate-below-threshold` refuse. Each candidate record carries `settings_sha256` (function, range, bins, signal
    width, sqrt_s).
  - signal-fit (`background-function-signal-fit`): window refuse, `fit-converged` fail, `asymptotic-counts` warn,
    `goodness-of-fit` warn, `spurious-signal-measured` calibrate, `spurious-signal-below-threshold` refuse; the
    spurious systematic is carried in `total_error` also below the threshold; the local significance is chi2_1 at the
    declared mass, the global p-value named as another tool's.
  - discrete-profile (`discrete-profiling`): window refuse, `spurious-signal-measured` calibrate,
    `candidates-below-threshold` warn (left out), `candidate-retained` refuse, `envelope-fits-converged` fail,
    `toy-failures-max` fail, `envelope-coverage` fail (one-sided 95% Clopper-Pearson upper bound, Bonferroni over the
    candidates, below nominal - delta), `coverage-checked` calibrate (`--coverage-toys`).
- Ledger items: the conditions above, `ensemble-consistency` (order-toys); `boundary-minimum` does not arise (no
  bounded parameters).
- Registries: `core/OWNERS.json` stats files, `test_core_stats_guide` HELPERS, `test_cli_input_fuzz` NO_CLI,
  `test_cli_robustness` MISSING_FILE_ARGS, `test_reconstruction_old_recipes` LATER_CONTRACTS; capability-matrix row
  (demonstrated) plus five applicability rows; capability-map item MOD-3 (fits-and-limits); README script count
  (sixty) and list; `skill-scripts.md` line; `core-stats-commands.md` Contents 32, caps row and section; CHANGELOG.
  All appended on new lines (no neighbouring line edited) except the README count line.
- Acceptance study (A9.6 tier 3), `studies/MOD-3/acceptance.prereg.json` committed at aa906ba0a before any run on its
  seeds (202651001-202651016): part A bias of the signal yield with the spurious signal carried (2 spectra, 2
  functions each, injected 0 and 500; A-coverage m = 8, A-recovery m = 4 by the R1 agreement rule with the power
  condition); part B coverage of discrete profiling (candidates expo-poly-2, power-law-2, bernstein-3, penalty 1;
  toys from each candidate and from one truth outside the family, injected 0 and 150; B-envelope m = 6, B-total m = 2).
  2200 items in 110 chunks of 20 (about 195 s per chunk on the login node, about 6 CPU-hours). Campaign
  `acceptance` (MODE=study, ITEMS=2200, CHUNK=20, SEED=202651001), pilot c0000 first; throttle 10.
- Timing micro-benchmark and smoke runs: disclosed in the prereg (seed 999000 and 998000, outside the stream).

## Verification
- Baseline: campaigns static-fork (check, static layout) and units-fork (targeted modules at FORK), see Batch runs.
- Tests (login node, lrun): `tests.core.test_background_families` 9 OK (1.2 s); `tests.skills.hep_statistics.
  test_background_functions` 20 OK (27 s); `tests.skills.hep_statistics.test_background_study` 3 OK (14 s);
  `test_tail_extrapolation`, `test_stats_benchmarks.DiscreteProfile`, `test_model_spec`, `test_extension_points` 86 OK
  (110 s); `test_core_stats_guide`, `test_reconstruction_old_recipes`, `test_reference_links`, `test_shipped_links`,
  `test_doc_consistency`, `test_routing_tables`, `test_reference_soft_budget`, `test_capability_map`,
  `test_skill_resources`, `test_documented_output_claims` 74 OK (47 s); `test_applicability_contracts` and
  `test_cli_robustness` 31 OK (132 s).
- Static checks on the login node: check_wiring --since FORK pass, check_layering ok, check_instruction_text pass,
  insert_interpreter_guard --check ok, tool_contract.py on the new contract pass, build_applicability_table (written),
  capability_map.py --write, reference_inventory.py, skill_scripts.py regenerated. check_naming is left to the static
  campaigns.
- Targeted modules: rule of the brief (class 1 readers of changed files, class 2 import closure incl. readers of
  changed data files, class 3 whole-tree scanners and the fixed brief list), built by `$HUB/.hepstats/T2/modlist2.py`
  (FORK..HEAD); the regenerated `core/stats/applicability_table.json` makes most of class 2. Lists and exclusions in
  Batch runs.
- Module list (`$HUB/.hepstats/MOD-3/modlist.tsv`, FORK..cc5a15136): 732 modules (class1 57, class2 642, class3 and
  fixed 33); `units-fork.list` 728 (without the three new modules, absent at FORK, and test_batch_privacy, run alone),
  `units-head.list` 731. Includes tests.core.test_intervals_studies (applicability.py closure). Ordered by
  `$HUB/.hepstats/T2/order.py` with per-module maxima (`$HUB/.hepstats/MOD-3/timing.max.summ`: the approver table
  `tmp/approver-SEL-2b/tmax.json`, SEL-4's maxima, the module logs of MOD-4, MOD-5, MOD-6, UNC-5, CMB-1, SEL-3, T2, R9,
  SEL-6 campaigns; three modules without any timing assumed 300 to 600 s). Nothing left out otherwise; profile test
  modules under hyphenated registered profile folders are covered by the static campaigns' profile-tests checks.
- Class-1 modules run on the login node before freezing (lrun, cc5a15136): all 57 except test_cli_input_fuzz,
  test_cli_input_fuzz_simcal_a/b (about 730 s, in the campaigns) and test_batch_privacy (its own campaign): 652 tests
  OK, 45 skipped, plus the modules listed under Tests above.
- Full checks: static-head and units-head campaigns at HEAD (cc5a15136; later commits change only this record).

- Collection 2 (2026-12-12 ~09:20Z): units-fork-28 (job 8363302), units-head3-30 (8363327), acceptance-32 (8363356)
  COMPLETED on hpa-wn05, wn15, wn19, wn20 (last end 06:23:51Z); scan_campaign: no NUL or timeout, the only flag the
  event-display test_page "NO TESTS RAN" (both sides, as in every earlier run); no drain event on these nodes
  (sacctmgr since 2026-12-11; checked 09:19Z, every 2-h window closed): no suspect chunk.
- Units FORK/HEAD3 (`$HUB/.hepstats/MOD-3/units-compare.txt`): the 728 common modules identical (status, test count,
  skip text); the three new modules OK at HEAD (10, 28, 3 tests at 32d6da102); non-OK on both sides only test_page
  (NO TESTS RAN), test_check_packaging_size and test_run_all_checks (FAILED identically; README size drift).
- Study verdict (2026-12-12, `acceptance.py verdict` from the run worktree at cc5a15136 on
  `jobs/MOD-3/acceptance.merged.json`, sha256 d025961a86a59a4e, 110/110 chunks, sums checked): **pass**, output
  `$HUB/.hepstats/MOD-3/verdict/acceptance.verdict.json` (sha256 aad1d5867de09441). All rows in VALIDATION
  HEPSTATS-MOD3.
- Step-10 commit: VALIDATION HEPSTATS-MOD3, capability grade tested for spurious-signal, signal-fit, discrete-profile;
  naming renames (`BF`/`bf` in the two test modules, `--test` to `--order-test`, `obj` to `nll_z` in
  `background_families.fit`); r3 N16-N20 (all-failed note, mock benchmark
  `test_failed_template_toys_drive_the_outcome`, rescue count and no retry of the first mass, docs of the new
  conditions and the regenerated applicability rows, guidance on the low bias under an override).
  - `obj` rename: `$HUB/.hepstats/tmp/MOD-3/ast_rename_check.py` (cc5a15136 against the step-10 tree): plain ASTs
    differ, equal after mapping nll_z back to obj, no `obj` left. acceptance c0000 rerun on the login node (lrun,
    09:24:03-09:27:30Z, `acceptance.py run --start 0 --stop 20` at the step-10 tree): result hash 23c698f14c09e4c7...
    equal to the collected c0000-a01 result (IDENTICAL; `$HUB/.hepstats/MOD-3/hashcheck/`).
  - Login node at the step-10 tree (lrun): the new modules and the readers of the changed files (tail extrapolation,
    stats benchmarks DiscreteProfile, core-stats guide, reconstruction recipes, applicability contracts, CLI
    robustness, reference and shipped links, doc consistency, routing tables, capability map, documented claims,
    python compat, skill scripts, check_wiring, reference soft budget): 185 tests OK, 1 skipped (511 s);
    check_naming --base BASE_COMMIT pass (no new finding); check_wiring, check_layering, check_instruction_text,
    interpreter guard, tool_contract, build_applicability_table --check pass; CHANGELOG and VALIDATION append-only.

## Independent review
- Round r1 (step 8, 2026-12-11, `$HUB/.hepstats/tmp/review-MOD-3-r1/review-r1.md`): ACCEPT-CONDITIONAL. Verified:
  the refactor is byte-identical to FORK (tail_extrapolation CLI on 23 inputs, discrete_profile study, raw form
  bytes); F, Wilks, the Davies refusal and the routes; the study's order, seeds, toy count arithmetic and the 250 to
  500 change (judged legitimate, N1). Handling (fix commit, see Batch runs):
  - B1 fixed: a function with more parameters than bins is rejected (exit 2, in the script's `_model`, not in the
    study path); `f-test-dof` routes a pair with no residual degree of freedom to toys; no unguarded comparison of a
    missing p-value. Negative benchmarks from the probes `os_dof0`, `os_dof0_ep`, `os_overparam` in
    `test_background_functions`.
  - C1 NOT changed (it is in `background_families.fit` and `yield_scan`, the study path): the signal yield is not
    scaled in the internal coordinates, so newton_fit can class the mu direction as numerically singular and a
    warm-started scan fit can fail on a smooth template (fail-safe: the candidate is not measured, never a wrong
    number). Open issue and gate-3 item: scale mu by its Fisher error and retry a failed warm start from the
    background-only fit; a later study needs a new prereg. Risk to the running study: a part A scan failure makes the
    verdict inconclusive, toy failures count as non-covering.
  - C2 fixed in `background_functions.py` only: without `template_variance` the MC error is reported null
    (`error_mc`, `mc_error_at_max`, `mc_precision`) and the run is incomplete unless `template-mc-error-negligible`
    is declared. C3 fixed: `allowance-below-threshold` fails when the allowance reaches the threshold in events at
    the maximum (1.0, [Proposal]). Follow-up for MOD-5 (`nonparametric_background.py spurious-signal` and
    `core/stats/spurious_signal.py`, merged; not edited here): the same two issues; coordinate a fix package.
  - C4 fixed: the coverage output gives the section 7.1 toy count (N >= z^2_(1-0.05/m) C (1-C) / delta^2) and
    `coverage-toy-count` warns below it; BOUND_CL 0.95, the minimum of 50 coverage toys and the 2% template-toy
    failures are named constants marked [Proposal].
  - C5 fixed: wording (co-located module, forms kept as they were; Bernstein orders 0 to 12) in the module
    docstring, the two tools' comments, `core-stats-commands.md`, the capability-matrix row, the script docstring and
    CHANGELOG; new test `test_part_3_agrees_with_parts_1_and_2` (expo-poly-1 against the tail exponential 1e-12,
    bernstein-3 against `dp_bern3` integrated by quad 1e-11).
  - N2 fixed (failed toys counted exactly, > 2% fails), N3 fixed (Davies refusal before the toy check), N4 fixed (no
    asymptotic p for a pair not regularly nested; `asymptotic_reference: none`), N5 fixed (edges in the settings
    hash), N6 documented in the `--seed` help, N7 fixed (wording), N8 fixed (coverage toys only from a converged
    truth fit). N9 (A-recovery interpretation: the bias measured on the S = 0 Asimov template is compared under the
    zero-tolerance agreement rule) recorded for the verdict.
  - Study path unchanged, proven by `$HUB/.hepstats/tmp/MOD-3/ast_study_path.py` (pre-fix snapshot of cc5a15136 in
    `$HUB/.hepstats/tmp/MOD-3/pre-r1/`): the AST of `core/stats/background_families.py` without docstrings is
    identical (38 definitions); in `background_functions.py` `_envelope` and `_plugin_import` are identical (changed:
    `_model`, the op functions, `settings_record`, `build_parser`, two new constants, none called by the study);
    `git diff cc5a15136 -- studies/ spurious_signal.py toy_ensemble.py nonparametric.py fit_diagnostics.py
    distributions.py tail_estimation.py` empty. The acceptance campaign stays frozen at cc5a15136.
  - Login node after the fixes (lrun): the new and changed modules plus their readers (test_background_*, tail
    extrapolation, stats benchmarks, core-stats guide, reconstruction recipes, applicability contracts and tools, CLI
    robustness, reference and shipped links, doc consistency, routing tables, capability map, documented claims,
    python compat, skill scripts, check_wiring, model spec): 263 tests OK, 5 skipped (324 s); check_wiring,
    check_layering, check_instruction_text, the interpreter guard and tool_contract pass.
  - Module list rebuilt at the fix commit 6a31b6353 (`$HUB/.hepstats/MOD-3/modlist2.tsv`, FORK..6a31b6353, old list
    the units-head list): the same 732 modules, so units-head2 reuses `units-head.list` (731, ordering unchanged).

- Round r4 (step 8, 2026-12-12): ACCEPT. C7: the `obj` rename in `background_families.fit` (the A4 #5 question of
  collection 1) was decided by the orchestrator as option (a), under the user's "auto continue with your
  recommendation" (2026-12-12), with the MOD-5 precedent (2026-12-10 renames after the study freeze, hash-identical
  c0000 rerun); carried out in 478b50c5b (AST equal after mapping the name back, c0000 result hash identical).
  N21: tests.tools.test_run_all_checks fails at FORK and at HEAD on timing coverage (more than a tenth of the modules
  lack a timing in tools/module_timings.json, which packages do not edit); identical on both sides, the orchestrator's
  end-of-phase timing update. N22: the units comparison ran at 32d6da102 (units-head3); the step-10 commit's readers
  run in readers-final2. Merged results: units-fork `jobs/MOD-3/units-fork.merged.json` (sha256 a0bcd6aa195b0bd2,
  34/34 chunks, 728 modules: 725 OK, 3 failed, 0 timed out); units-head3 `units-head3.merged.json` (sha256
  27a02d5c72de5a8f, 34/34 chunks, 731 modules: 728 OK, 3 failed, 0 timed out); the 3 failed on each side are the
  same modules (test_page NO TESTS RAN counted failed, test_check_packaging_size, test_run_all_checks).
- Round r3 (step 8, 2026-12-12, `$HUB/.hepstats/tmp/review-MOD-3-r3/review-r3.md`): ACCEPT; notes N16-N20 for
  the step-10 docs commit (Open issues).
- Round r2 (step 8, 2026-12-11, `$HUB/.hepstats/tmp/review-MOD-3-r2/review-r2.md`): ACCEPT-CONDITIONAL, no B
  finding; B1 and C2-C5 verified; the study-path identity independently confirmed (acceptance-14 at cc5a15136
  stays). Handling:
  - C6 fixed: the template-toy failure rule is the contract condition `toy-failures-max` on spurious-signal (warn,
    0.02 [Proposal], overridable; a candidate above it is not measured), the output records n, used, failed and the
    failed fraction, and a scan fit that fails from its warm start is retried once from the background-only fit
    (`_toy_scan`, script only). Tests: `test_template_toy_failures_are_a_ledger_condition`.
  - N10 fixed: signal-fit, spurious-signal and discrete-profile count the signal yield (k + 1 > bins rejected,
    exit 2; test). N11: guidance in nuisance-modeling.md (the allowance helps only just above half the threshold).
    N12 fixed (not-checked without an allowance). N13: matrix wording and the cross-check extended to the power law,
    dp_exp1 and dp_exp2. N14: BOUND_CL and MIN_COVERAGE_TOYS are documented as fixed tool constants (label
    removed); the failed-toy fraction became the overridable threshold. N15 fixed.
  - Study path re-verified at the C6 fix commit with `ast_study_path.py` and the reviewer's
    `probes/study_path_closure.py` (see Batch runs). Login node after the fixes: readers of the changed files 207
    tests OK (371 s); check_wiring, check_layering, check_instruction_text, interpreter guard, tool_contract pass.
  - N10 note: `BF.fit` in process still reports converged for an unidentified fit with k + 1 > bins; the CLI rejects
    such inputs now; recorded.

## Merge notes (block 3)
- Files that siblings also append to: CHANGELOG.md (four MOD-3 bullets at the top of Unreleased), VALIDATION.md
  (HEPSTATS-MOD3 at the end), skills/hep-statistics/README.md (scripts count fifty-nine -> sixty; one script line after
  nonparametric_background.py; the references count is unchanged), core/OWNERS.json (background_families after
  spurious_signal), tests/skills/hep_statistics/test_core_stats_guide.py HELPERS, test_cli_input_fuzz.py NO_CLI,
  tests/skills/test_cli_robustness.py MISSING_FILE_ARGS, tests/contracts/test_reconstruction_old_recipes.py
  LATER_CONTRACTS, docs/capability-matrix.md (one row after MOD-5's, five applicability rows at the end),
  docs/capability-map.json (MOD-3 after MOD-5) and capability-map.md, skills/hep-statistics/references/
  core-stats-commands.md (Contents 32, a caps row after nonparametric_background, a section at the end),
  skill-scripts.md (a line after nonparametric_background.py), nuisance-modeling.md (subsection after the discrete
  profiling bullet). Regenerate core/stats/applicability_table.json, docs/reference-inventory.*, tools/skill_scripts.json
  and docs/capability-map.md after merging.

## Test timings and optional modules
- `tests.core.test_background_families` 1.2 s, `tests.skills.hep_statistics.test_background_functions` 27 s,
  `tests.skills.hep_statistics.test_background_study` 14 s (login node, lrun). All need NumPy and SciPy (skip
  without them); none needs pyhf or ROOT. Not added to tools/module_timings.json or tools/optional_modules.json
  (brief).

## Deferred metamorphic tests
- None deferred: translation of the variable (edges, signal and scan masses by +c) leaves the order statistic, the
  yield, its error and the spurious signal unchanged for expo-poly and Bernstein (1e-6), in
  `test_background_functions.Metamorphic`.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| MOD-3-static-fork-2 | full | 4fb4f67f7 | static-fork (check, static layout; 8 CPU / 16000 MB / 02:00:00) | requested | | | | | |
| MOD-3-static-head-4 | full | cc5a15136 | static-head (check, static layout) | requested | | | | | |
| MOD-3-units-fork-6 | pilot | 4fb4f67f7 | units-fork (728 modules: the list without the 3 new modules and test_batch_privacy; 34 chunks of 22, at most one module over 300 s per chunk, estimated max chunk 1249 s; 1 CPU / 2000 MB / 01:00:00; throttle 12) | requested | | | | | |
| MOD-3-batch-privacy-fork-8 | pilot | 4fb4f67f7 | batch-privacy-fork (tests.adapters.test_batch_privacy alone) | requested | | | | | |
| MOD-3-units-head-10 | pilot | cc5a15136 | units-head (731 modules: the FORK list plus the 3 new modules; 34 chunks of 22, estimated max chunk 1240 s; throttle 12) | requested | | | | | |
| MOD-3-batch-privacy-head-12 | pilot | cc5a15136 | batch-privacy-head (the same) | requested | | | | | |
| MOD-3-acceptance-14 | pilot | cc5a15136 | acceptance (study, prereg aa906ba0a; 2200 items, 110 chunks of 20; 1 CPU / 2000 MB / 01:00:00; throttle 10; pilot = c0000) | requested | | | | | |
| MOD-3-static-head2-16 | full | 6a31b6353 | static-head2 (check, static layout; the review r1 fix commit) | requested | | | | | |
| MOD-3-units-head2-18 | pilot | 6a31b6353 | units-head2 (the units-head list, 731 modules, 34 chunks of 22; throttle 12) | requested | | | | | |
| MOD-3-batch-privacy-head2-20 | pilot | 6a31b6353 | batch-privacy-head2 (tests.adapters.test_batch_privacy alone) | requested | | | | | |
| MOD-3-static-head-4, -units-head-10, -batch-privacy-head-12 | | cc5a15136 | | superseded by the head2 requests (code changed in review r1); if already submitted, information only, to be closed | | | | | |
| MOD-3-acceptance-14 | | cc5a15136 | | kept: the study path is identical at 6a31b6353 (AST proof, Independent review) | | | | | |
| MOD-3-static-head2-15, -units-head2-17, -batch-privacy-head2-19 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-3-static-head3-22 | full | 32d6da102 | static-head3 (check, static layout; the review r2 fix commit) | requested | | | | | |
| MOD-3-units-head3-24 | pilot | 32d6da102 | units-head3 (the same 731 modules, re-ordered with the full per-module maxima `$HUB/.hepstats/MOD-3/timing.max2.summ`: approver SEL-3c, SEL-2b, SEL-3d, UNC-2-final, multi-0611 (corrected), SEL-4-e tables and every .summ outside tmp incl. MOD-2 and MOD-3; 32 modules over 300 s, at most one per chunk; 34 chunks of 22, estimated max chunk 1367 s; throttle 12) | requested | | | | | |
| MOD-3-batch-privacy-head3-26 | pilot | 32d6da102 | batch-privacy-head3 | requested | | | | | |
| MOD-3-static-head2-16, -units-head2-18, -batch-privacy-head2-20 | | 6a31b6353 | | superseded by the head3 requests (review r2 fixes); if submitted, information only, to be closed | | | | | |
| study-path check at 32d6da102 | | | | `ast_study_path.py`: background_families.py AST identical, `_envelope`/`_plugin_import` identical; reviewer `probes/study_path_closure.py cc5a15136 32d6da102`: VERDICT study path identical (only new import-time statement `MIN_COVERAGE_TOYS = 50`); acceptance-14 stays at cc5a15136 | | | | | |
| MOD-3-static-head3-21, -units-head3-23, -batch-privacy-head3-25 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| collection 1 (2026-12-12 ~04:55Z) | | | | every ended chunk ran on hpa-wn20: static-fork 8361527_0 (00:17:54-00:24:52Z, 418 s), static-head3 8361547_0 (01:15:28-01:22:19Z), units-fork pilot 8361528_0 (00:21:01-00:26:56Z, 355 s, 261 MB, 22 of 22 OK), units-head3 pilot 8361560_0 (01:20:49-01:27:10Z, 381 s, 133 MB, 22 of 22 OK), batch-privacy-fork 8361530_0, batch-privacy-head3 8361559_0, acceptance pilot 8361545_0 (01:03:02-01:04:11Z, 69 s, 69 MB); all COMPLETED exit 0. scan_campaign.py: no NUL, truncation or timeout in any record. hpa-wn20 not drained (sinfo mixed; sacctmgr show event: none since 2026-12-11), every 2-h window closed by 03:27:10Z: no suspect chunk | | | | | |
| acceptance pilot (counts allowed by the prereg) | | cc5a15136 | acceptance c0000 | | | | | | read only: 16 configurations x 20 runs, 0 failed, 88 keys; 69 s for 20 items. No covered, recovery, spurious or retained value read |
| static comparison | | | static-fork vs static-head3 | | | | | | FORK 29 pass, 1 fail (packaging_scan: README size drift 62.3 MB vs 69.9 MB, known), 2 skip; HEAD3 28 pass, 2 fail (packaging_scan the same, 70.1 MB; naming: 4 new findings from MOD-3: `obj` in core/stats/background_families.py:435 (fit, the study path), `BF` in tests/core/test_background_families.py:50, `bf` in tests/skills/hep_statistics/test_background_functions.py:114, the flag `--test` in background_functions.py:991), 2 skip. A regression of this package: see Open issues |
| batch-privacy comparison | | | batch-privacy-fork vs -head3 | | | | | | identical: 4 tests, 1 failure on both sides (test_planted_account_fails_the_packaging_check: the same README size drift, 69.9 vs 70.1 MB), no other difference |
| MOD-3-units-fork-28 | full | 4fb4f67f7 | units-fork c0001-c0033 (config hash 001cc8799fec and bundle 323c28153f64 as the pilot -6; RES 1 CPU / 2000 MB / 01:00:00 from the pilot, 355 s and 261 MB; 8-node exclude list; throttle 12) | requested | | | | | |
| MOD-3-units-head3-30 | full | 32d6da102 | units-head3 c0001-c0033 (config hash dc5ca0aeb172 and bundle 15f70c07bce3 as the pilot -24; RES from the pilot, 381 s, 133 MB; throttle 12) | requested | | | | | |
| MOD-3-acceptance-32 | full | cc5a15136 | acceptance c0001-c0109 (config hash fb44ac63995d and bundle 8321bd1f125b as the pilot -14; RES from the pilot, 69 s, 69 MB; throttle 10) | requested | | | | | |
| MOD-3-units-fork-27, -units-head3-29, -acceptance-31 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| MOD-3-static-final-34 | full | 478b50c5b | static-final (check, static layout; the step-10 commit) | approved, submitted | | | | | |
| MOD-3-importers-final-36 | pilot | 478b50c5b | importers-final (the 18 modules that import background_families or the script, 2 chunks of 9; throttle 2) | approved, submitted | | | | | |
| MOD-3-batch-privacy-final-40 | pilot | 478b50c5b | batch-privacy-final (tests.adapters.test_batch_privacy alone) | approved, submitted | | | | | |
| MOD-3-readers-final-38 | pilot | 478b50c5b | readers-final (731 modules ordered by timing.max3.summ) | REJECTED (first rejection of the campaign, item 5 timing): the table dropped the values 601 s (test_unfolding_coverage_gate), 301 s (test_nuisance_interpolation) and 601 s (test_partial_pooling), so c0004, c0011 and c0027 held two modules over 300 s; withdrawn | | | | | |
| MOD-3-readers-final2-42 | pilot (c0000) | 478b50c5b | readers-final2 (new campaign, the approver's recommendation: the same 731 modules in the units-head3 chunk order `$HUB/.hepstats/MOD-3/units-head3.list`, 34 chunks of 22; with the approver table `tmp/approver-MOD-3-final/tmax.json`: exact cover, no untimed module, at most one module over 300 s per chunk, worst chunk c0000 1478 s; argparse proof `$HUB/.hepstats/MOD-3/readers-final2.argparse.txt`: the job entry parses mode modules, 731 modules equal to the list, c0000 index 0 to 22; 8-node exclude list; throttle 12; 1 CPU / 2000 MB / 01:00:00; config hash bdbb65df5349, bundle edbd38c40dc5) | requested | | | | | |
| MOD-3-static-final-33, -importers-final-35, -readers-final-37, -batch-privacy-final-39, -readers-final2-41 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| collection 3 (step-10 pilots, ~12:00Z) | | 478b50c5b | | static-final-34 job 8365288 (hpa-wn14, ended 10:54:22Z): 29 pass, 1 fail (packaging_scan, README size drift 70.1 MB), 2 skip, the same statuses as static-fork (the naming regression of static-head3 is gone); batch-privacy-final-40 job 8365291 (wn14): 1 failure (the same drift), identical to FORK and HEAD3; importers-final-36 c0000 job 8365289 (wn15): 9/9 OK; readers-final2-42 c0000 job 8365292 (wn14): 22/22 OK, 508 s, 161 MB; scan clean; wn14 and wn15 not drained, windows closed 12:54Z and 13:04Z (rechecked 14:21Z) | | | | | |
| MOD-3-importers-final-44 | full | 478b50c5b | importers-final c0001 (config hash 603f020d77c0, bundle 960293e7107f as the pilot -36) | approved, submitted | | | | | |
| MOD-3-readers-final2-46 | full | 478b50c5b | readers-final2 c0001-c0033 (config hash bdbb65df5349, bundle edbd38c40dc5 as the pilot -42) | approved, submitted | | | | | |
| MOD-3-importers-final-43, -readers-final2-45 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| collection 4 (step-10 fulls, 14:21Z) | | 478b50c5b | | importers-final job 8365383 and readers-final2 job 8365384 COMPLETED on hpa-wn15 (last end 12:48:36Z); merged: importers-final 2/2 chunks, 18 modules OK (sha256 bf2998787329ce9b); readers-final2 34/34 chunks, 731 modules, 728 OK, 3 failed, 0 timed out (sha256 27a02d5c72de5a8f); scan: only the event-display test_page "NO TESTS RAN" flag; module by module against units-head3 (`$HUB/.hepstats/MOD-3/readers-compare.txt`): identical except test_background_functions with 29 tests instead of 28 (the r3 N17 test), OK; non-OK on both: test_page, test_check_packaging_size, test_run_all_checks (known, N21); importers identical to units-head3 apart from the same module; no new failure | | | | | |
| MOD-3-static-fork-1, -static-head-3, -units-fork-5, -batch-privacy-fork-7, -units-head-9, -batch-privacy-head-11, -acceptance-13 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests above | | | | | |

## Open issues
- `[Proposal]` values: asymptotic-counts 10, larger-model-adequate 0.01, goodness-of-fit 0.01, template precision
  0.5, allowance quantile 0.68, toy failures 0.02, coverage delta min(0.03, 0.3 (1 - cl)), the irregular-pair starts.
- Merge notes: README script count line, `core/OWNERS.json`, the registries, capability matrix and map,
  `core-stats-commands.md` Contents (32) and `core/stats/applicability_table.json` (regenerate after merging
  siblings) may meet sibling edits.
- A4 #5 question (2026-12-12, static-head3): check_naming finds 4 new names. Three are outside the study path (the
  test variables `BF`/`bf` and the flag `--test`, to be renamed to `--order-test` in the step-10 commit). The fourth
  is the local variable `obj` in `background_families.fit`, which the frozen acceptance study runs. Options:
  (a) rename it (for example to `nll_z`) in the step-10 commit; the study stays at cc5a15136, and the identity is shown
  by an AST diff that differs only in that name, plus a hash-identical rerun of acceptance c0000 at the new commit
  (as for MOD-5 in 2026-12-10); (b) leave it and accept the naming failure until the study is done, then rename;
  (c) add it to naming_known_gaps.json (not allowed: that file only shrinks). Recommendation: (a).
- Step-10 docs commit (review r3): N16 note "no template toy succeeded" for the all-failed branch; N17 a fast
  negative benchmark with background_families.fit wrapped (above-threshold candidate not measured, the override
  changes it, a retry rescues a warm-start failure, N12 not-checked), as in the reviewer's probes/c6_inproc.py; N18
  count rescues as well as retries and skip the retry of the first mass; N19 document toy-failures-max and the retry
  in the module docstring, the core-stats-commands spurious-signal bullet and the capability-matrix applicability
  rows (spurious-signal 9 conditions; check the other operations' rows against the contract too); N20 guidance that
  under an override the allowance comes only from the surviving toys and is biased low.
- C1 (review r1, open, gate-3 item): signal-yield scaling in the internal fit coordinates; see Independent review.
- MOD-5 coordination (review r1 C2, C3): unknown MC error and allowance power in nonparametric_background.py.
- Limitation: for an irregular (exp-sum) pair the larger function's minimum in toys comes from the embedding and four
  spread starts; a missed deeper minimum makes q smaller (recorded in the code and here).
