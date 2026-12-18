# R5b Merge overlapping tools into the engines (keep thin CLIs)

- Spec: Part B §4 R5 (phase 4 part, "merge into engines"; Acceptance: "for tools merged into the engines, the old and
  new CLIs give the same output on the existing tests"); A5 order 4.1, depends on R1b; Coordination "Owners of merged
  scripts in other skills"; R9's Q-R9-1 follow-up (user 2026-12-10: the move to `core/formats/` goes with R5b).
- Branch / FORK: hepstats/r5b / b73d9d431 (INTEGRATION with DOM-4, DOM-11, DOM-2, DOM-6, TST-4, DOM-3, DOM-1, R3b,
  DOM-5, DOM-9)
- Status: done-ready-for-merge (step 8 done, step 9 done at 29258fb82, step 10 done: static-head3 and units-head3 at
  29258fb82 equal FORK, apart from R5b's 3 new test modules; no second review needed, orchestrator 2026-12-18). In-skill merges and the approved D2, D3 are committed at
  589129106; the step-9 fixes at 29258fb82. Every submitted request has ended (all COMPLETED on hpa-wn05). Static checks at HEAD equal FORK (31 pass,
  0 fail, 2 skip). Units: 786 FORK and 789 HEAD modules; every common module has the same test count and status; the
  only differences are R5b's 3 new test modules (13 tests, all OK).

## Current state check

Checked on 2026-12-18 in the worktree at FORK b73d9d431.

- Search commands (git-tracked `*.py` outside `tests/` and `docs/dev/`, `git grep -nIE`):
  `'def .*(bonferroni|sidak|holm|benjamini|hochberg)'`, `'def .*metropolis'`, `'def .*bootstrap'`,
  `'def .*(ks_|kolmogorov|anderson|cramer|two_sample)'`, `'def .*(hartlap|ledoit|shrink)'`,
  `'def .*(clopper|wilson|jeffreys)'`, `'def [a-z_]*(asimov|li_ma|punzi|significance)[a-z_]*\('`; then each hit read,
  with its callers (`git grep -n '<name>'`), the importing lines of every skills/hep-statistics script
  (`grep -E '^(from|import) core'`, `_plugin_import`, `_sibling`, `import_module`), and `core/OWNERS.json`.
  Also read: R9.md Q-R9-1, INF-1.md Scope (no CLI rewired to the INF-1 engine), the docstrings of
  `core/stats/mcmc.py`, `multiplicity.py`, `distribution_tests.py`, `sample_covariance.py`.
- Spec premises: §4 R5 says only "merge into engines" for phase 4; no list of tools. Part B §1.1/§1.2 and Appendix A
  name the candidate overlaps; the repository has consolidated most of them since (below). No premise fails (no A4 #6).

### Inventory of overlapping tools (owner from core/OWNERS.json and the skill folder)

Already one implementation at FORK (earlier packages; nothing to do):

| Family | Engine | Callers that already use it |
|---|---|---|
| Multiple testing (Bonferroni, Sidak, Holm, BH, BY) | `core/stats/multiplicity.py` (TST-2) | `multiple_testing.py`, `combine_pvalues.py` (`tippett`, `bonferroni`, `sidak_rule`), `core/simcal/closure.py` `holm`, hep-computing `check_definitions.py` `per_bin_alpha` |
| k-sample and GoF statistics (energy, MMD, kNN, AD, KS) | `core/stats/distribution_tests.py` (TST-1) | `two_sample.py`, `split_consistency.py` unbinned mode (through `two_sample.py`) |
| MCMC diagnostics (rank-normalized R-hat, bulk/tail ESS, MCSE) | `core/stats/mcmc.py` (INF-3) | `bayes_diagnostics.py` (re-exports), `partial_pooling.py`, `propagation_fit.py` (through `bayes_diagnostics.diagnose`) |
| Hartlap factor | `core/simcal/likelihood.py` `bootstrap_report_factor` | `core/stats/sample_covariance.py` `hartlap_factor` (mean estimated) calls it (UNC-1) |
| Clopper-Pearson (pure Python) | `core/stats/tail_estimation.py` `clopper_pearson` | `global_significance.py`, hep-detector `tag_and_probe_efficiency.py` |
| Binomial intervals (Wilson, Jeffreys, CP, Wald; ESS forms) | `skills/hep-statistics/scripts/efficiency.py` (SEL-1; CP from `pcl_efficiency_ratio.py`) | `cutflow_stats.py`, `cutflow_factorization.py` |
| Asimov Z with a background uncertainty (canonical CLI) | `sensitivity_and_gof.py` `z_asimov` | `cutflow_optimize.py` (its scalar `_asimov` path through `_sibling`), `rare_event_limits.py` |

Merged in R5b (hep-statistics-owned; outputs unchanged bit for bit, Design):

| Family | Copies at FORK | Engine after R5b |
|---|---|---|
| Fixed-kernel random-walk Metropolis loop | `propagation_fit.py` `run_posterior`, `core/simcal/interval.py` `metropolis_posterior`, `bayes_diagnostics.py` `demo_sampler` | `core/stats/mcmc.py` `random_walk_metropolis` |
| Asimov counting q0 (Cowan et al. 2011 eq. 97; Cowan 2012 eq. 20) | `sensitivity_and_gof.py` `z_asimov`, `expected_bands.py` (`z_asimov`, `_z_asimov_poisson_aux`, and the Asimov signal of `_discovery_potential`, added after the step-8 review SF4 (a)), `project_uncertainty.py` `asimov_z` | `core/stats/_poisson.py` `asimov_q0_counting` |

Not merged although hep-statistics-owned: a merge would change printed digits (default output change, A4 #8, not
covered by Q6), so each stays and is listed for the user (Open issues, Q-R5b-2):

| Family | Copies | Why the numbers differ |
|---|---|---|
| Clopper-Pearson | `tail_estimation.clopper_pearson` (pure-Python bisection), `pcl_efficiency_ratio.clopper_pearson` (SciPy `beta.ppf`), `sky_anisotropy._cp_large` (own Lentz continued fraction, DOM-1 B1), `core/simcal/validate.clopper_pearson_lower` (SciPy, one-sided) | three different algorithms; last digits differ |
| Split R-hat and bulk ESS | `core/simcal/interval.py` `split_rhat`, `bulk_ess` (classic, not rank-normalized) | `mcmc.py`'s are rank-normalized (Vehtari et al. 2021): different values, not only digits |
| Adaptive vs fixed Metropolis | `mcmc.metropolis_chain` (adaptive burn-in) vs the three fixed kernels | moving the three to the adaptive sampler changes every draw; R5b merged the fixed kernel instead |
| Wilson score | `expected_bands._wilson` (stdlib, z = 1) vs `efficiency.wilson_score` (SciPy z) | different z source and dependency tier (expected_bands must run without SciPy) |
| Two-sided Bonferroni z | `core/simcal/emulator.bonferroni_z` (SciPy `norm.ppf`), `core/stats/fisher.z_bonferroni` (`NormalDist.inv_cdf`) | two quantile implementations |
| Vectorised Asimov Z (step-8 review SF4 (b)) | `cutflow_optimize.py` `_fom_vector` lines 483-489: NumPy copies of eq. 97 and of the auxiliary form over whole arrays (`np.log1p`, `np.log`, `(sigma_b_rel * b) ** 2`) | NumPy's array log need not round as `math.log`, and a per-element call of the scalar engine would be slow on cut grids; not bit for bit, so kept (Q-R5b-2) |
| In-process force field (spec §4 R5; step-8 review SF4 (d)) | `modulation_series_fit.py` `toa_flux` (line 481; `phi_eff` broadcast over nodes and periods) and `propagation_fit.py` `SplineLIS.toa_flux_r` (spline-lis); both read the same `propagation_fit.SplineLIS` LIS, which is already shared. `propagation_fit.py` `FitSideModulation` calls hep-measurement's `solar_modulation_models.py` tool contract as a subprocess | the two in-process forms differ in rounding (`m * m` vs `mass ** 2`, the `phi = 0` shortcut of `toa_flux_r`, the broadcast); a merge is not bit for bit, and `modulation_series_fit.py` is in v1 with the CRFLUX-R4 reproductions (spec 1.2 R7a row: a change is A4 #8); the subprocess path is hep-measurement's tool (A4 #2). Kept |
| INF-1 general engine vs older counting CLIs | `core/stats/intervals.py` + `model_spec` vs `likelihood_limits.py`, `rare_event_limits.py` etc. | different algorithms (INF-1 kept the old CLIs as its oracles, INF-1.md Scope) |

Other skills (A4 #2; drafted, not edited; Open issues, Q-R5b-1):

| Item | Owner | Engine | Byte-equal? |
|---|---|---|---|
| D1 `compare_model_runs.py` `bootstrap_interval` (percentile bootstrap of the mean) | hep-ml | `core/stats/resample.py` `bootstrap_replicates` | yes (same `random.Random` draws; checked on 40 x 2 inputs); stderr may gain the `_caps.timed_range` runtime notice for long runs; the script then needs the plugin root on `sys.path` (it is written to also run when copied outside the plugin) |
| D2 `train_bdt.py` `asimov_z` | hep-ml | `core/stats/_poisson.py` `asimov_q0_counting` | yes (same expression; checked on 9 x 9 inputs incl. 0 and negatives) |
| D3 `charge_confusion_rate.py` calls the private `template_fit._ll_bb`, `_nelder_mead`, `_fit_yields_full`, `_hessian_cov` (Part B §1.3, SFA-2026-044) | hep-detector (`template_fit.py` is hep-statistics) | public names in `core/stats/template_fit.py` (aliases of the same functions) | yes (same function objects) |
| D4 R9 follow-up: canonical TH1-TH3 reader and HEPData table parser in a new `core/formats/` | hep-computing (`check_histogram_errors.py`, `compare_root_histograms.py`, `summarize_histogram_statistics.py`, `assets/event-display/export_histogram.py`), hep-measurement (`check_systematic_variations.py`), hep-theory (`import_published_table.py`), HEPData adapter (`hepdata_record.py`) | new `core/formats/` (steward hep-computing) plus a `check_layering.py` lazy-import exception for uproot/ROOT/yaml | not provable here: the S3 Python has no PyROOT, uproot, PyYAML or astropy (Q-R9-3), so the ROOT/YAML reading paths cannot be run on real files |
| (kept) hep-ml `domain_shift_report.py` `ks_test`/`kolmogorov_sf`, `train_bdt.py` `ks_distance`, `hep_metrics.py` `asimov_significance`; hep-detector `transition_radiation.py` `wilson` | hep-ml, hep-detector | `distribution_tests.py`, `_poisson.py`, `efficiency.py` | no (asymptotic KS with the Stephens correction vs TST-1's p-values; the series branch of `_asimov_g`; `NormalDist` vs SciPy z): a merge would change their outputs; not proposed |

- Differences from the spec: none that change the scope. Appendix A's "two domain-bound Metropolis samplers"
  are three (bayes_diagnostics.py's demo sampler is a third copy of the same fixed kernel).

## Scope

(b) narrowed: most overlaps were already merged by TST-1, TST-2, UNC-1, SEL-1 and INF-3. R5b does the two remaining
hep-statistics-owned merges whose outputs can stay byte-identical (one Metropolis kernel, one Asimov formula), with
golden tests against the FORK code. Merges that would change printed digits are listed, not done (A4 #8). Every
other-skill merge is drafted (patch outside the repository) and asked (A4 #2); D4 (`core/formats/`) is drafted as a
design outline only. No contract, schema, vocabulary or version change; no new tool, CLI or tool contract; no
applicability condition or ledger item added or changed (the merged code paths keep their callers' declarations).

## Design

- `core/stats/mcmc.py`: new `random_walk_metropolis(logp, x, lp, steps, rng, propose, *, keep_from=0, inside=None)`
  returning `{kept, x, lp, accepted, outside}`. One step: `y = propose(x, rng)`; if `inside` is given and false, count
  it as outside (no density call, no uniform draw); otherwise accept when `log(rng.random()) < logp(y) - lp`. States
  from step `keep_from` on are kept (arrays copied). No wrapper around the density (unlike `metropolis_chain`'s
  `_eval`), so errors and `-inf` behave as in each caller before. `rng.uniform()` (two callers) and `rng.random()`
  give the same doubles from a NumPy Generator (checked; the golden tests cover it). Module docstring and `__all__`
  updated.
- Callers: `propagation_fit.py run_posterior` (box test as `inside`, counts summed per chain), `core/simcal/interval.py
  metropolis_posterior` (`keep_from = n // 2`), `bayes_diagnostics.py demo_sampler` (`keep_from = burn`); the start
  points, the proposal expressions and the order of random draws are those of FORK.
- `core/stats/_poisson.py`: new `asimov_q0_counting(s, b, variance=None)`, unclipped q0. The callers keep their input
  checks, their variance expression (`sigma_b ** 2` in sensitivity_and_gof/expected_bands, `sigma_b * sigma_b` in
  project_uncertainty: `x ** 2` and `x * x` need not round the same, so the variance is passed in) and their clipping
  (sensitivity_and_gof and expected_bands do not clip the no-uncertainty form, so a negative rounding residue still
  raises there as before). `sensitivity_and_gof.py` imports `_poisson` lazily (`_core_poisson`, as `_applicability`).
- Tests: `tests/core/test_mcmc_shared_kernel.py` (6 tests: golden references of the three FORK loops, the kernel
  contract) and `tests/core/test_asimov_shared.py` (4 tests: golden references of the three FORK functions on a
  13 x 8 x 9 grid, repr equality or the same exception type). Neither uses a tolerance.
- Four-part test set (§7.1) for a refactoring with unchanged outputs: the oracle is the FORK code (golden references)
  and the FORK-vs-HEAD end-to-end runs; coverage, negative benchmarks and label/ledger propagation are those of the
  callers' existing tests, which run unchanged (units campaigns); the kernel's rejection paths (outside the box,
  `-inf`) have their own tests.
- Not changed: tool contracts, applicability_table.json, capability rows, SKILL.md. References changed at step 9
  only: the section "Shared implementations (R5b)" of `core-stats-commands.md`.

## Verification

- Baseline: FORK static check (static-fork-2: 31 pass, 0 fail, 2 skip) and FORK units pilot (units-fork-6 c0000: 16 of 16
  modules ok); the FORK units full request follows with the HEAD one.
- Tests (login node, lrun): `tests.core.test_mcmc_shared_kernel` 6 OK (0.98 s); `tests.core.test_asimov_shared` 4 OK
  (0.22 s). Discrimination: two kernel mutations (an extra uniform draw on the outside branch; `s > keep_from`) give 5
  and 18 subtest failures; a reassociation in `asimov_q0_counting` (`b * (b + v)` -> `b * b + b * v`) fails 3.
- FORK vs HEAD end to end (FORK tree checked out to `$HUB/.hepstats/tmp/R5b/fork` through a temporary index; outputs
  in `$HUB/.hepstats/tmp/R5b/e2e*`, driver `e2e/driver.py`; the checkout was removed afterwards): byte-identical
  - propagation_fit posterior on the test_propagation_fit fixture (chains 4; steps 200 seed 2 and steps 2000 seed 5)
    plus simcal `metropolis_posterior` (n 4000, seed 3): one JSON, sha256 d0a07efe...6f8fd on both sides;
  - `bayes_diagnostics.py demo-sampler --n 3 --b 1.2 --chains 4 --draws 5000 --seed 11`: sha256 16c4c08c...25c8b2;
  - `sensitivity_and_gof.py asimov-z` (3 calls), `expected_bands.py significance-bands` (3 calls, with and without
    sigma_b), `project_uncertainty.py` (4 calls with asimov_z rows): all 10 stdout files identical.
- Login node, readers of the changed files (lrun, before freezing; brief-common 2026-12-08): 22 modules (the two new
  ones; test_mcmc, test_bayes_diagnostics, test_bayes_inference, test_bayes_arviz_oracle,
  test_simcal_identify_shift_interval, test_sensitivity_and_gof, test_chi2_forms, test_expected_bands,
  test_expected_bands_acceptance, test_project_uncertainty, test_cutflow_optimize, test_rare_event_limits,
  test_stats_poisson, test_stats_poisson_numerics, test_core_stats_guide, test_propagation_fit, test_four_part_t2f1,
  test_step0_robust, test_sampler_formats, test_documented_output_claims): HEAD 407 tests OK (12 skipped), 725 s
  (`$HUB/.hepstats/R5b/after/units-login.txt`); FORK, the same 20 old modules: 397 tests OK (12 skipped), 826 s (397 + the 10 new tests = 407)
  (`$HUB/.hepstats/R5b/baseline/units-login.txt`). The other class-1 and class-2 modules run in the units campaigns.
- Step-7 checks (HEAD 7d10666fd, login node): check_layering, skill_scripts --check, check_wiring --since FORK,
  check_instruction_text, insert_interpreter_guard --check, check_routing_static, capability_map --check,
  reference_inventory --check: exit 0; check_naming --base BASE_COMMIT: pass, 0 new findings (after renaming a local
  `new` in the golden test); append-only CHANGELOG/VALIDATION: untouched; sci-fixes.json untouched; path-join check:
  no line; mypy (lintenv): no issues in 225 source files.
- ruff: `ruff check core contracts` clean (the 4 ruff findings in `propagation_fit.py` lines 3040, 4395, 4978 are at
  FORK too and outside the CI scope).
- After D2/D3 (589129106, login node): step-7 tools pass (check_layering, skill_scripts --check after regeneration,
  check_wiring --since FORK, check_instruction_text, insert_interpreter_guard --check, check_routing_static,
  capability_map --check, reference_inventory --check, measure_entrypoints --no-cli, scifix_ledger report,
  check_naming 0 new findings); ruff core contracts clean; mypy no issues in 225 files; 13 doc, registry and template
  modules (test_core_stats_guide, test_reference_soft_budget, test_reference_links, test_documented_output_claims,
  test_doc_consistency, test_shipped_links, test_reference_inventory, test_check_ownership, test_routing_tables,
  test_skill_resources, test_stats_template_fit, test_r5b_other_skill_merges, test_check_wiring): 107 tests OK.
- Full checks: FORK static 31 pass / 0 fail / 2 skip (static-fork-2); HEAD static and units campaigns: Batch runs.
- After the step-8 review (step 9, login node; dispositions under Independent review): `test_mcmc_shared_kernel` 7
  tests OK, `test_asimov_shared` 6 OK. 57 modules (every non-profile test module that names expected_bands,
  train_bdt, template_fit, core.stats.mcmc or asimov, plus test_constant_literals (tests and core),
  test_check_layering, test_g4sim_digi_packaging_scan, test_skill_scripts, test_python_compat, test_check_naming and
  test_reference_links): 1,091 tests OK, 45 skipped, 2,416 s (`$HUB/.hepstats/R5b/after/units-login5.txt`). Step-7
  tools (`after/step7c.txt`): check_layering, skill_scripts --check, check_wiring --since FORK,
  check_instruction_text, insert_interpreter_guard --check, check_routing_static, capability_map --check,
  reference_inventory --check, measure_entrypoints --no-cli, check_naming --base BASE_COMMIT (pass) and scifix_ledger
  report: exit 0. `ruff check core contracts` clean (and on the four changed scripts and tests); mypy no issues in 225
  source files.

## Independent review

Step 8 (fresh-context reviewer, 2026-12-18, FORK b73d9d431..92b638234; findings in
`$HUB/.hepstats/tmp/review-r5b/findings.md`): 0 blocking, 5 should-fix, 10 notes. Step 9 dispositions (orchestrator
rulings for SF2 and SF4 (a), (c)):

| Finding | Disposition |
|---|---|
| SF1 the run_posterior call site was pinned only through a transcribed loop (mutants C, D, K survived) | fixed: `RunPosterior` in `tests/core/test_mcmc_shared_kernel.py` calls `propagation_fit.run_posterior` itself with stubs for the surrogate, `_covers`, `_refuse_priors`, `_exactly_flat` and `diagnose` (after the reviewer's probe `post.py`), and compares the draws handed to `diagnose`, the outside-box count, the acceptance and the burn-in with the FORK loop: 2 and 3 dimensions x 3 chi2 shapes (with NaN and inf regions) x 2 boxes x 5 (chains, steps, burn_fraction, seed) = 60 cases. Mutants C, D and K now fail (30, 30 and 46 subtests). The same test passes against the FORK `propagation_fit.py` |
| SF2 a negative `burn_fraction` raises at HEAD; FORK returned a silently padded posterior (demo_sampler with `burn < 0`: uninitialized draws) | recorded, no new check (orchestrator: a rejection is A4 #8). The "bit for bit" claims in the CHANGELOG entry, the `mcmc.py` docstring and `core-stats-commands.md` now say "for `burn_fraction` in [0, 1)" and name the divergence; the reviewer's probe found `burn_fraction` 1.0 and 1.5 identical too. Open item for gate 4 below |
| SF3 `significance_bands` `z_asimov` not pinned (mutant F survived) | fixed: `test_significance_bands_z_asimov` calls `expected_bands.significance_bands` (6 x 5 grid) and compares the repr with the FORK formula; a `log1p` -> `log` mutant fails 10 subtests |
| SF4 (a) `expected_bands._discovery_potential` had a fourth scalar copy of eq. 97 | merged: the Asimov signal's root function now calls `asimov_q0_counting` (the same expression, so the bisection sees the same values); golden test `test_discovery_potential` (FORK function copied, 7 x 4 x 3 grid, repr of the whole result); a `log1p` -> `log` mutant fails 33 subtests. `expected_bands.py sensitivity` byte-identical FORK vs HEAD (stdout, stderr, exit code) on 4 informative calls, a fifth refused with exit 2 on both sides, a sixth timed out at 300 s on both (b 100, sigma_b 5: the FC average limit), plus 3 `significance-bands` calls (`$HUB/.hepstats/tmp/R5b/e2e4`) |
| SF4 (b) `cutflow_optimize.py` vectorised copies | inventory row added (kept, not bit for bit); the "already one implementation" row now names the scalar path only |
| SF4 (c) hep-measurement `isotope_fraction.py` calls `template_fit._fit_yields_full`, `_fit_bb`, `_ll_bb` (2) and `_nelder_mead` (2) | not edited (other skill, A4 #2); open item below with a D3-style draft |
| SF4 (d) spec §4 R5 force-field overlap | inventory row added (kept, with the reason) |
| SF5 skill_scripts counts | fixed: plugin-relative paths `skills/hep-ml/scripts/train_bdt.py` and `skills/hep-detector/scripts/charge_confusion_rate.py`, and `core.simcal.interval` named as a module, not a path (it was the 51st `named_without_main`); counts back to FORK's 99 unresolved and 50 named_without_main. What remains different from FORK: line shifts, and hep-statistics added to the skills that name `train_bdt.py` and `charge_confusion_rate.py`. Record corrected (Q-R5b answers) |
| N4 aliases bound at import | comment added next to the aliases in `template_fit.py` |
| N6 `train_bdt.asimov_z` import inside the function | moved to module level, after the plugin-root path insert that `core.status` already needs (no new failure mode outside the plugin); the function body is unchanged, so `test_r5b_other_skill_merges`'s golden test still covers it |
| N7 stale wording | `_poisson.py` docstring names `train_bdt.py` and the discovery potential; Design no longer says "Not changed: references" |
| N1-N3, N5, N8-N10 | no action (confirmations and housekeeping) |

## Step 0 default tools

## Test timings and optional modules

- `tests.core.test_mcmc_shared_kernel`: 0.98 s (login node). `tests.core.test_asimov_shared`: 0.22 s. Neither needs
  pyhf or ROOT.

## Deferred metamorphic tests

None (refactoring with byte-identical outputs; T1 is integrated).

## Batch runs

Module-list rule (brief-common, approver item 7): `$HUB/.hepstats/R5b/modlist2.py` (DOM-5's modlist2, unchanged) over
`git diff --name-only FORK 7d10666fd` gives class 1 (names a changed file: 98 modules, most through the `_poisson`
stem), class 2 (static import closure reaches a changed .py, including in-function and importlib/run_path edges: 628),
class 3 (whole-tree scanners and globs: 47; `--help` runners: 9) and the fixed list `$HUB/.hepstats/R5b/fixed.list`
(T2-F5's and DOM-9's fixed lists, UNC-4's valreaders, plus test_reconstruction_old_recipes,
test_coupled_backgrounds_m4, test_cli_robustness, test_core_stats_guide, test_python_compat, test_intervals_studies):
788 modules at HEAD, 786 at FORK (the two new test modules). Excluded: 178 modules (`modlist2.excluded.tsv`):
registered hyphenated-profile tests (covered by the static campaigns' profile-tests checks, ruling 2026-12-07) and
"no edge" modules. At 7d10666fd no JSON file had changed; the later commit 589129106 changes tools/skill_scripts.json
and docs/reference-inventory.json, and their readers (test_skill_scripts, test_python_compat, the reference-inventory
and registry tests) are class 1 on the head2 list; test_coupled_backgrounds_m4 and test_reconstruction_old_recipes
are on both lists through the fixed list. Chunking (`order.py`): 16 modules per chunk, 50 chunks, at
most one module over 300 s per chunk, greedy balance by the max over all packages' tmax files (fuzz floors 181 s and
132 s; absent modules 60 s, all fast per their records); test_constant_literals (tools and core),
test_check_layering and test_g4sim_digi_packaging_scan pinned at the end of the order so the known shared-worktree
race cannot occur between them. At FORK this did not hold: the last chunk of the 786-module list has room for 2
modules and order.py cut the order every 16 without checking that, so test_constant_literals is in c0048 and
test_check_layering and test_g4sim_digi_packaging_scan are in c0049 (an approver found this). If a race shows in
c0048 or c0049 of units-fork, the remedy is to rerun the affected modules on the login node at FORK. The head2 list
(789 modules, last chunk 5) has all three in c0049; c0000 (the pilot) about 1,065 s estimated (x 2.1 = 2,237 s < 1 h). Throttle 12
(2026-12-18 lesson), 8-node exclusion by `add_exclude_wn11.sh`; `sinfo -R` at freeze (2026-12-18): only hp-rtx6kp01
(Kill task failed), no hpa node drained.

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| R5b-static-fork-2 | full (check, S6 check values 8 CPU, 16000 MB, 2 h) | b73d9d431 | static-fork (config a26641e4f700, bundle 81178dfbf2f0) | submitted | 8529267 (hpa-wn05) | COMPLETED | cap 48 | complete, 1/1 chunk | 31 checks pass, 0 fail, 2 skip; NUL/truncation/bad-node scan clean |
| R5b-static-head-4 | full (check) | 7d10666fd | static-head (config 31c115dee062, bundle 176bbf7aa5d8) | withdrawn (code changed, orchestrator 2026-12-18) | | | cap 48 | | |
| R5b-units-fork-6 | pilot (c0000; 1 CPU, 2000 MB, 1 h) | b73d9d431 | units-fork, 786 modules / 50 chunks (config f2176f68af1f, bundle 691512350ebc) | submitted | 8529538 (hpa-wn05) | COMPLETED, 5:38 elapsed, ended 13:30:13Z | cap 101 | c0000 | 16 modules ok, 0 failed, 0 timed out; scan clean |
| R5b-units-head-8 | pilot (c0000) | 7d10666fd | units-head, 788 modules / 50 chunks (config d2c5080de1c4, bundle 45b506c55192) | withdrawn (code changed) | | | cap 101 | | |
| R5b-static-head2-10 | full (check) | 589129106 | static-head2 (config 71fad10e9d29, bundle b1e26a7c1534) | submitted | 8531732 (hpa-wn05) | COMPLETED, ended 15:20:04Z | cap 48 | complete, 1/1 chunk | 31 checks pass, 0 fail, 2 skip (claude-plugin-validate, codex-plugin-load, as at FORK); same status as static-fork for all 33 checks; scan clean |
| R5b-units-head2-12 | pilot (c0000; 1 CPU, 2000 MB, 1 h) | 589129106 | units-head2, 789 modules / 50 chunks (config 02e7ac4bcb33, bundle f811ca7fe01b) | submitted | 8531948 (hpa-wn05) | COMPLETED, 7:27 elapsed, ended 15:32:24Z | cap 101 | c0000 | 16 modules ok, 0 failed, 0 timed out; scan clean |
| R5b-units-fork-13 | full (c0001-c0049; 1 CPU, 2000 MB, 01:00:00; throttle 12) | b73d9d431 | units-fork (existing freeze: config f2176f68af1f, bundle 691512350ebc) | submitted | 8532800 (hpa-wn05) | COMPLETED, 49/49, last end 16:31:18Z | cap 101 | complete, 50/50 chunks with c0000, one attempt each | 785 modules ok, 1 failed (event-display test_page, see below), 0 timed out; scan clean apart from that log |
| R5b-units-head2-14 | full (c0001-c0049; 1 CPU, 2000 MB, 01:00:00; throttle 12) | 589129106 | units-head2 (existing freeze: config 02e7ac4bcb33, bundle f811ca7fe01b) | submitted | 8533192 (hpa-wn05) | COMPLETED, 49/49, last end 16:53:00Z | cap 101 | complete, 50/50 chunks with c0000, one attempt each | 788 modules ok, 1 failed (the same event-display test_page), 0 timed out; scan clean apart from that log |
| R5b-static-head3-16 | full (check, S6 check values 8 CPU, 16000 MB, 2 h) | 29258fb82 | static-head3 (config 1c6d28110bc8, bundle add9e6403d4a) | submitted | 8535347 (hpa-wn05) | COMPLETED, ended 18:52:23Z | cap 48 | complete, 1/1 chunk | 31 checks pass, 0 fail, 2 skip; same status as static-fork for all 33 checks; scan clean |
| R5b-units-head3-18 | pilot (c0000; 1 CPU, 2000 MB, 1 h; throttle 12) | 29258fb82 | units-head3, 789 modules / 50 chunks (config c7ccc55eda42, bundle daf6f707ed31) | submitted | 8535597 (hpa-wn05) | COMPLETED, 4:30 elapsed, ended 19:01:50Z | cap 101 | c0000 | 16 modules ok, 0 failed, 0 timed out; same test counts and status as units-fork for all 16; scan clean |
| R5b-units-head3-19 | full (c0001-c0049; 1 CPU, 2000 MB, 01:00:00; throttle 12) | 29258fb82 | units-head3 (existing freeze: config c7ccc55eda42, bundle daf6f707ed31) | submitted (approved, no conditions) | 8536925 (hpa-wn14) | COMPLETED, 49/49, last end 19:27:31Z | cap 101 | complete, 50/50 chunks with c0000, one attempt each | 788 modules ok, 1 failed (event-display test_page, as at FORK), 0 timed out; scan clean apart from that log |

Second HEAD pair (after D2/D3, 2026-12-18): the module-list rule rerun at 589129106 gives 789 modules: the 788 of
the first list, all selected again by the rules (no "earlier-list" entries), plus tests.core.test_r5b_other_skill_merges.
The readers of the two other-skill scripts and of template_fit.py (test_train_bdt, test_train_bdt_extensions,
test_charge_confusion_rate, the five test_f_s12_chargeconf_*, test_stats_template_fit) and of tools/skill_scripts.json
(test_skill_scripts, test_python_compat) were already on the first list, so units-fork-6 (786 modules, every one that
exists at FORK) still covers the FORK side: no units-fork2 is needed. Chunking as before, with the c0000 times of
units-fork-6 replacing tmax for its 16 modules; the race modules again share the last chunk; c0000 about 1,006 s
estimated. Superseded plain block-5 requests: R5b-static-head2-9, R5b-units-head2-11. Neither the static-fork nor the
units-fork campaign was touched after submission.

Third HEAD pair (step 10 after the step-9 fixes, 2026-12-18). The module-list rule at 29258fb82 (earlier list: the
head2 list) gives the same 789 modules (class 1: 136, class 2: 597, class 3: 43 glob, 9 help runners, 4 fixed): the
step-9 commit changes 13 files but adds no test module, and every reader of the changed files was already listed.
`$HUB/.hepstats/R5b/v3/`: `units-head3.list`, `modlist2.tsv`, `tmax.json` (own times of all 789 modules, the max
over the units-fork-13 and units-head2-14 records, the login-node times of the two changed test modules, fuzz floors
181 s and 132 s), `order3.py` (order.py with the fix below), `units-head3.order.txt`, `units-head3.chunks.json`.
order3.py puts the pinned modules into the last chunk whose capacity holds all of them, and checks that they share
one chunk: test_constant_literals, test_check_layering and test_g4sim_digi_packaging_scan are all in c0049 (capacity
5). c0000 about 294 s estimated (x 2.1 = 618 s < 1 h); the worst chunk is c0000. Block 5 plus `add_exclude_wn11.sh`
(8-node exclusion, check-config, freeze), throttle 12 for the units campaign. Superseded plain block-5 requests:
R5b-static-head3-15, R5b-units-head3-17. units-fork (786 modules, every one that exists at FORK) stays the FORK side;
no FORK campaign is rerun. `sinfo -R` at 18:23:50Z: only hp-rtx6kp01 (Kill task failed); hpa-wn05 not drained.

Third pair collected (2026-12-18). static-head3 equals static-fork (31 pass, 0 fail, 2 skip, the same status for all
33 checks). The units-head3 pilot c0000 (16 modules, 256 s in all) has the same test count and status as units-fork
for every module (`units-compare.txt`); both scans are clean. Full request R5b-units-head3-19 (approver's condition:
`b5_request_part.sh` KIND=full on the existing freeze only, units-fork stays the FORK side), written by
`b5_request_part.sh` alone; config and freeze were not rerun. Sizing (2026-12-18 ruling): `v3/tmax.json` with the
pilot's times added (`v3/tmax-full.json`); worst chunk c0001 242 s (x 2.1 = 509 s), so 01:00:00 is kept. Drain
windows: static-head3-16 closes at 20:52:23Z and units-head3-18 c0000 at 21:01:50Z; `sinfo -R` at 19:04:13Z: only
hp-rtx6kp01, hpa-wn05 not drained.

Final comparison (2026-12-18), units-head3 (29258fb82, all 50 chunks) against units-fork (FORK, all 50), module by
module from the records logs (`$HUB/.hepstats/R5b/units-compare-head3.txt`): 789 modules; all 786 common modules have
the same test count and status. The only differences are R5b's 3 new modules, all OK: test_asimov_shared (6 tests),
test_mcmc_shared_kernel (7) and test_r5b_other_skill_merges (3). 13,983 tests ran at HEAD against 13,967 at FORK
(difference 16). `skills.hep-computing.assets.event-display.test_page` reports NO TESTS RAN on both sides (head3
c0001, the list artefact above). No module timed out and no chunk needed a second attempt. The race trio ran together
in c0049 (19:25:42-19:26:39Z): test_constant_literals 3, test_check_layering 28 and test_g4sim_digi_packaging_scan 3
tests, all OK, as at FORK. Nothing new against the step-8 review, so no second review (orchestrator).

Drain windows of the head3 runs: static-head3-16 (hpa-wn05) closes at 20:52:23Z, units-head3-18 c0000 (hpa-wn05) at
21:01:50Z, and units-head3-19 (all 49 chunks on hpa-wn14, a node new to this package) at 21:27:31Z. `sinfo -R` at
19:30:46Z: only hp-rtx6kp01 (Kill task failed, since 12-14); neither hpa-wn05 nor hpa-wn14 is drained.

Campaigns to close (final). Evidence: static-fork (R5b-static-fork-2), units-fork (R5b-units-fork-6 pilot,
R5b-units-fork-13 full), static-head3 (R5b-static-head3-16) and units-head3 (R5b-units-head3-18 pilot,
R5b-units-head3-19 full), the FORK and final HEAD sides; static-head2 (R5b-static-head2-10) and units-head2
(R5b-units-head2-12, R5b-units-head2-14), the HEAD side at 589129106 before step 9, kept as supporting evidence.
Withdrawn, never submitted: static-head (R5b-static-head-4), units-head (R5b-units-head-8). Superseded, never
submitted: R5b-static-fork-1, R5b-static-head-3, R5b-units-fork-5, R5b-units-head-7, R5b-static-head2-9,
R5b-units-head2-11, R5b-static-head3-15, R5b-units-head3-17.

Pilot comparison (2026-12-18). The two c0000 chunks share one module, because the head2 order used the updated times:
tests.tools.test_scifix_schemas, 3 tests OK in both. All 32 modules of the two pilots are OK, and none is a module
R5b changed, so nothing differs. FORK against HEAD behaviour for the changed code is shown by the byte-identical
end-to-end outputs and the login-node runs (Verification).

Full requests (2026-12-18), written by `b5_request_part.sh` alone (KIND=full) on the existing freezes; config and
freeze were not rerun on either submitted campaign. Sizing under the 2026-12-18 ruling: own times are the max over
both pilots' c0000 logs for 31 modules and replace tmax; the rest use the max over all packages' tmax files; fuzz
floors 181 s and 132 s; 16 modules with no tmax entry were counted at 60 s (the 13 older ones ran in 0.7-37.8 s in
other packages' records, and the 3 new R5b modules are small). Worst chunk: units-fork c0012 1,053 s (x 2.1 = 2,212 s,
mostly test_calibration_solver 600 s); units-head2 c0012 1,009 s (x 2.1 = 2,118 s, mostly test_simcal_emulator 572 s).
Both are under 3,000 s (1 h / 1.2), so the configs' 01:00:00 time limit is kept. Sizing file:
`$HUB/.hepstats/R5b/v2/sizing-full.json`.

Drain windows (2-h rule; every job ran on hpa-wn05): static-fork-2 ended 13:18:57Z, so its window closed at 15:18:57Z;
units-fork-6 c0000 ended 13:30:13Z and closed at 15:30:13Z; static-head2-10 ended 15:20:04Z and closes at 17:20:04Z;
units-head2-12 c0000 ended 15:32:24Z and closes at 17:32:24Z. `sinfo -R` at 15:51:36Z: only hp-rtx6kp01 (Kill task
failed, since 12-14); hpa-wn05 has not been drained.

Full comparison (2026-12-18), all 50 chunks of each campaign, module by module from the records logs
(`$HUB/.hepstats/R5b/units-compare.txt`): 789 modules; all 786 common modules have the same test count and the same
status; the only differences are the 3 new modules at HEAD, test_asimov_shared (4 tests), test_mcmc_shared_kernel (6)
and test_r5b_other_skill_merges (3), all OK; 13,967 tests ran at FORK and 13,980 at HEAD (difference 13). No module
timed out and no chunk needed a second attempt.

- `skills.hep-computing.assets.event-display.test_page` is reported as failed (and as TRUNC by scan_campaign.py) in
  both campaigns, units-fork c0045 and units-head2 c0026: its log is complete and says "Ran 0 tests ... NO TESTS RAN".
  The file is a Playwright browser script with a `main()`, not a unittest module, so unittest finds no tests and the
  runner counts the module as failed. modlist2 selected it as class 2 (through a false import edge), and DOM-5's lists
  have it too. It is a list artefact, the same at FORK and HEAD; R5b does not change that file.
- The race at FORK: c0048 (16:26:58-16:29:35Z) and c0049 (16:27:34-16:27:45Z) overlapped in time, but
  test_constant_literals (3 tests), test_check_layering (28) and test_g4sim_digi_packaging_scan (3) are all OK, with the
  same counts as at HEAD, where all three ran in c0049. No race showed, so no login-node rerun was needed.

Drain windows of the full runs: units-fork-13 last ended 16:31:18Z, so its window closes at 18:31:18Z; units-head2-14
last ended 16:53:00Z and closes at 18:53:00Z. The windows of static-head2-10 (17:20:04Z) and units-head2-12 c0000
(17:32:24Z) close in between.

Campaigns to close. Evidence: static-fork (R5b-static-fork-2), static-head2 (R5b-static-head2-10), units-fork
(R5b-units-fork-6 pilot, R5b-units-fork-13 full) and units-head2 (R5b-units-head2-12 pilot, R5b-units-head2-14 full);
after step 10, static-head3 and units-head3 (R5b-static-head3-16, R5b-units-head3-18 and its full request), which
replace the head2 pair as the HEAD side at the final code commit.
Withdrawn, never submitted: static-head (R5b-static-head-4) and units-head (R5b-units-head-8), at 7d10666fd. Superseded
requests, never submitted: R5b-static-fork-1, R5b-static-head-3, R5b-units-fork-5, R5b-units-head-7,
R5b-static-head2-9, R5b-units-head2-11, R5b-static-head3-15, R5b-units-head3-17.

Superseded (plain block-5 requests written before `add_exclude_wn11.sh` and the throttle): R5b-static-fork-1,
R5b-static-head-3, R5b-units-fork-5, R5b-units-head-7. The units full requests are written only after the pilots
complete (2026-12-17 lesson), sized from the pilots' own times (2026-12-18 ruling).

## Open issues

### Q-R5b-1 (A4 #2, R5b coordination): merge the drafted other-skill items?

Drafts: `$HUB/.hepstats/R5b/drafts/R5b-other-skill-drafts.patch` (D1-D3, against FORK b73d9d431; the copies before and
after are in `drafts/a` and `drafts/b`; nothing in the worktree was edited for them).
- D1 hep-ml `compare_model_runs.py`: `bootstrap_interval` calls `resample.bootstrap_replicates` (byte-identical
  stdout; the script then needs the plugin root, so it no longer runs when copied outside the plugin).
- D2 hep-ml `train_bdt.py`: `asimov_z` calls `_poisson.asimov_q0_counting` (byte-identical).
- D3 hep-detector `charge_confusion_rate.py`: calls public `template_fit.ll_bb`, `nelder_mead`, `fit_yields_full`,
  `hessian_cov` (aliases added to `core/stats/template_fit.py`), instead of the private names (identical functions).
- D4 `core/formats/` (R9 follow-up): design outline only. The canonical TH1-TH3 reader from
  `check_histogram_errors.py`, called by `compare_root_histograms.py`, `summarize_histogram_statistics.py`,
  `export_histogram.py`, `check_systematic_variations.py`; the HEPData table parser from `hepdata_record.py`, called by
  `import_published_table.py`; the TGraphAsymmErrors and TMatrixDSym readers of R9's registry; a `check_layering.py`
  rule allowing lazy uproot/ROOT/yaml imports inside `core/formats/` functions only; a new OWNERS steward
  (hep-computing). Seven files of four owners plus a layering rule; the reading paths cannot be run on real ROOT or
  YAML files here (Q-R9-3), so byte-identity could be shown only on stand-in objects.
Options:
- (a) approve D1-D3 as drafted (R5b applies them with golden tests and FORK-vs-HEAD runs, CHANGELOG entry), and D4
  as its own package (FIX-FORMATS, steward hep-computing) after phase 4, or not at all;
- (b) approve D2 and D3 only (no standalone-copy cost), D1 dropped, D4 as in (a);
- (c) none: R5b ends with the in-skill merges; the drafts stay in this record.
Recommendation: (b). D2 and D3 are small and remove a private-API dependency named in Part B §1.3; D1's gain (one
loop) does not outweigh breaking the script's documented copy-outside use; D4 is a multi-owner move that this
environment cannot verify on real files, so it should be its own package with the owners, not part of R5b.

### Q-R5b-2 (A4 #8): merges that would change printed digits

The not-merged families of the inventory (Clopper-Pearson copies, classic vs rank-normalized R-hat/ESS in
`core/simcal/interval.py`, adaptive vs fixed Metropolis, Wilson z source, Bonferroni z quantile, INF-1 engine vs the
older counting CLIs) would each change some outputs in their last digits or more. Options: (a) keep them (record as a
narrowed R5 acceptance, A6.1 #1: "merged where the output stays identical"); (b) merge some with a CHANGELOG notice
and numeric-difference tests (`tests/_outputs.py numeric_differences`). Recommendation: (a); none of them is a
correctness defect, and (b) would change results users have already recorded.

### Answers (user, 2026-12-18, relayed by the orchestrator)

- Q-R5b-1: apply D2 (hep-ml `train_bdt.py` `asimov_z` -> `_poisson.asimov_q0_counting`) and D3 (hep-detector
  `charge_confusion_rate.py` -> public `template_fit` names); the in-place edits of those two files are approved for
  exactly these changes. D1 is not applied. D4 (the `core/formats/` move) becomes a separate follow-up package.
  Done in 7a6e81a52 and the following code commit. The public name of `_ll_bb` is `log_likelihood_barlow_beeston`
  (not `ll_bb` as drafted: check_naming refuses `ll` as a vocabulary word, and naming_known_gaps.json may not grow);
  the other three public names are as drafted. Golden tests: `tests/core/test_r5b_other_skill_merges.py` (3 tests:
  the FORK `asimov_z` copied verbatim, repr equality on a 13 x 13 grid with zero, negative, tiny and huge values; the
  four public names are the private function objects; the script uses only the public four of them).
  FORK vs HEAD: `charge_confusion_rate.py template` stdout byte-identical on 3 inputs built with the test module's
  `toy_bin` (seeds 3, 7, 11; 2,000 to 500,000 events per bin; `$HUB/.hepstats/tmp/R5b/e2e3`). The charge-confusion
  and train_bdt test modules (test_charge_confusion_rate, the five test_f_s12_chargeconf_*, test_train_bdt,
  test_train_bdt_extensions): 60 tests OK at FORK, 63 at HEAD with the new module, 25 skipped on both (train_bdt
  tests without XGBoost in the S3 Python). train_bdt.py as a whole cannot run here (no XGBoost), so its end-to-end
  equality rests on the function-level golden test.
- Step 9 (done here at the orchestrator's request): CHANGELOG Unreleased entry naming the three new test modules;
  `core-stats-commands.md` section "Shared implementations (R5b)" (Contents 49; numbering set at merge);
  `docs/reference-inventory.*` and `tools/skill_scripts.json` regenerated. Correction (step-8 review SF5): the
  skill_scripts change was not line shifts only. The section named train_bdt.py and charge_confusion_rate.py bare
  and `core/simcal/interval.py` as a path, which raised `unresolved` from 99 to 101 and `named_without_main` from 50
  to 51. Fixed at step 9 after the review (below).
- Q-R5b-2: keep the digit-changing duplicates. **Acceptance adjusted (A6.1 #1, with the user's agreement):** Part B
  §4 R5 "merge into engines" is met as "merged where the output stays identical"; the families listed under "Not
  merged" stay as they are.

### Open items

- D4 `core/formats/` (R9 Q-R9-1 follow-up): separate package, owners hep-computing (steward), hep-measurement,
  hep-theory and the HEPData adapter; outline in Q-R5b-1 above.
- `charge_confusion_rate.py` still calls two other private `template_fit` functions, `_diagnostics` and `_load`
  (lines 174, 201); they were outside D3 and are unchanged. A public name for them would be a further hep-detector
  coordination item.
- The brief's lessons on the 15 s MaxRSS rule, the short-pilot memory rulings, "never re-run block 5 on a submitted
  campaign" and the constant_literals/packaging_scan race are not in brief-common.md (re-read 2026-12-18 after the
  orchestrator's note; its Phase 4 section ends with the throttle lesson). R5b follows the ones the orchestrator stated
  in its messages: no block 5 on a submitted campaign, the race modules in one chunk, throttle 12 after block 5.
- order.py pins modules at the end of the order but does not check that they fit in the last chunk (the FORK split
  above); a later package that reuses it should pin them into a chunk with room.
- Gate 4, input validation (step-8 review SF2): `propagation_fit.py` posterior `burn_fraction` and
  `bayes_diagnostics.demo_sampler` `burn` are not checked. Proposal: refuse `burn_fraction` outside [0, 1) and
  `burn < 0` with the tools' input-error exit, instead of the ValueError traceback now (and the padded posterior
  before R5b). A default-behaviour change (A4 #8): for the user at gate 4.
- Gate 4, other-skill coordination (step-8 review SF4 (c); spec lines 573 and 2210): hep-measurement's
  `isotope_fraction.py` calls `template_fit._fit_yields_full` (line 209), `_fit_bb` (213), `_ll_bb` (325, 507) and
  `_nelder_mead` (340, 341). Draft, not applied, as D3: `$HUB/.hepstats/R5b/drafts/sf4c/isotope_fraction.patch`
  (the four calls to the public names `fit_yields_full`, `fit_barlow_beeston`, `log_likelihood_barlow_beeston` and
  `nelder_mead`, and a new alias `fit_barlow_beeston = _fit_bb` at the end of `template_fit.py`, after `_fit_bb`'s
  definition; the same function objects, so results are unchanged). Needs hep-measurement's agreement (A4 #2). It
  does not address the single-start bypass of SFA-2026-063, which is R7a's.
- modlist2 selects `skills/hep-computing/assets/event-display/test_page.py`, a browser script with no unittest tests,
  which every units campaign then reports as a failed module; the rule could exclude files without a TestCase.
