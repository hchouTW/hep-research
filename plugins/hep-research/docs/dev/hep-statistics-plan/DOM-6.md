# DOM-6 Statistics specific to neutrino oscillations

- Spec: Part B §6.8 DOM-6 (A5.2 row 4.1, P3; dependencies INF-1 and R2, both merged; coordination: hep-theory,
  reference overlap). Rules: §2, §3 (applicability, ledger, guards, vocabularies), §4 R1 (the R1 approximation rule
  and its DOM-6 default control) and R2, §5, §7.1-§7.4, §8.
- Branch / FORK: hepstats/dom-6 / bf9f6f7c68d79d196e0c4d833dc76b6482bf5e96 (main after PR #483).
- Status: done-ready-for-review (step 8). Every request has ended (71 of 71 tasks COMPLETED, exit 0). The units
  FORK and HEAD results are equal apart from the two new modules. The study `mo_gaussian` passed (VALIDATION
  HEPSTATS-DOM6). The preregistration `mo_gaussian`
  was approved by the orchestrator on 2026-12-16 under the user's standing rule (progress Notes 8e6827fec,
  sha256 c012ac6c...); it is unchanged since 90f7c3864.

## Current state check
- Search commands (worktree at FORK): `rg -l -i 'oscillation|mass[-_ ]ordering|delta_?cp|octant|raster|pull method'`
  over the plugin (docs/dev, CHANGELOG and VALIDATION excluded). The hits with statistical or physics content were
  read: `skills/hep-theory/scripts/neutrino_oscillation.py`, `skills/hep-theory/references/neutrino-oscillations.md`
  (4562 B), `tests/skills/hep_theory/test_neutrino_oscillation.py`, and capability-matrix row 106 and
  capability-map entry `neutrino-oscillations` (hep-theory, Th4). `likelihood_limits.py profile-fc` and
  `core/stats/intervals.py` (`run_neyman`) were read as well. The other hits only mention oscillations: hep-authoring
  examples and blueprints, hep-detector references, hep-citations, routing cases, and generated inventories.
- Findings, matching the spec's "Current state". FC with nuisances is present (`likelihood_limits.py profile-fc`,
  and the general `intervals.py neyman` of INF-1). The mass-ordering test is missing: hep-theory only defines the
  ordering as the sign of dm31. Raster and global scans, and the pull method, are missing. hep-theory's
  `probabilities()` gives the full three-flavour matrix in vacuum or constant-density matter. It needs NumPy and
  takes about 336 µs per call (login node). Its `_check` limits the angles to [0, 90] deg but leaves delta_cp
  unbounded. The reference already states "Fits of oscillation parameters to data are inference (hep-statistics)".
  No other package has an oscillation tool in progress.

## Scope
- (a) as specified. One tool, `oscillation_stats.py`, has five operations: `interval`, `mass-ordering`, `raster`,
  `global-scan` and `pull-covariance`. Fits never use Wilks; all intervals and p-values come from FC or toys.
- The probabilities come from hep-theory's script, loaded by path (`importlib.util.spec_from_file_location`, the
  precedent of `propagation_fit.py`). It is never imported as a skill and never moved (no R5b question). The
  two-flavour formula uses hep-theory's phase factor (`phase_k()`).
- Ownership decision (spec option 2, under Q4 appends and links): hep-statistics owns the statistical part. A
  two-line pointer was appended to hep-theory's `neutrino-oscillations.md`, matching the sentence already there. No
  guidance was copied, so the two references do not overlap.
- Not covered: three-flavour fits with energy-dependent density profiles (hep-theory provides constant density
  only), a vectorized probability call, and a benchmark against a published oscillation release (see T3 below).

## Design
- Files: `skills/hep-statistics/scripts/oscillation_stats.py` (standard library; three-flavour channels need NumPy
  through hep-theory, and without it the run is incomplete, exit 3), `contracts/tool_contracts/oscillation_stats.json`
  (1.2.0, five operations), the regenerated `core/stats/applicability_table.json`, tests
  `tests/skills/hep_statistics/test_oscillation_stats.py` and `test_oscillation_stats_study.py`, and the study
  `docs/dev/hep-statistics-plan/studies/DOM-6/mo_gaussian.py` with `mo_gaussian.prereg.json`. Registrations:
  CHANGELOG Unreleased, LATER_CONTRACTS, MISSING_FILE_ARGS, `skill_scripts.json`, the capability matrix (one row and
  five declaration rows), capability-map item DOM-6 of `fits-and-limits`, the README (sixty-seven helpers),
  `skill-scripts.md`, `core-stats-commands.md` section 42, the hep-theory pointer, and the reference inventory.
- Model: an opaque `model-spec/1` ModelSpec with a direct binding. The expected count is mu = signal_norm u P +
  background_norm b. The NLL is the Poisson terms (`model_spec._poisson_terms`) plus Gaussian constraint terms. Toys
  of the four ensemble kinds use the R2 harness, with the generator stream random.Random(toy_seed(seed, i)).
  Probabilities are cached per parameter tuple, so fixed oscillation parameters cost one call.
- Periodic delta_CP. The parameter has no bounds, because the NLL is periodic in it, and declared bounds are
  rejected (`periodic-parameter-unbounded`). The `interval` grid is [LO, LO + 360) with n points and no duplicate
  endpoint (`periodic-grid-one-period` rejects any other range). The accepted grid points are joined into arcs on
  the circle. An arc that contains both the last and the first grid point wraps; it is given with `from`, `to`,
  `wraps` and `to_unwrapped`. Fits run from four delta starts (PERIODIC_STARTS).
- theta23 octant. A free theta23 is started from both octants (theta and 90 - theta). `octant` reports the two
  minima, and `octant-resolved` warns when they differ by less than 0.5 in -ln L `[Proposal]`, overridable.
- `mass-ordering`. The IO hypothesis flips the sign of dm31, and a dm31 constraint measures |dm31|. Every free
  parameter is refitted under each hypothesis. T = 2 (NLL_IO - NLL_NO). T0 of each ordering comes from its Asimov
  data set (the generator's own kind: init for plug-in, the conditional fit otherwise). The output gives the
  Gaussian-limit p-values, and `median_sensitivity` = sqrt(T0) with the stated definition "approximation to the
  median sensitivity ..., never the observed significance". Without toys, `gaussian-limit` calibrates and the run is
  incomplete. With toys, NO uses seed S and IO seed S + 1, and both ensembles go through `te.run_model`, so
  ensemble-consistency and toy-failure-rate are checked. The toy p-values are P(T >= T_obs | IO) and
  P(T <= T_obs | NO). The toy tails at T_obs are compared with the approximation by the R1 rule (z_(1 - 0.05/4),
  tau 0.15; fewer than 10 toys in a tail gives undecided).
- `raster` runs one `run_neyman` per dm2 value on sin^2 2theta. `global-scan` is the two-parameter Neyman
  construction on the (sin^2 2theta, dm2) grid. It profiles over the grid with a refit at the minimum, runs toys at
  every grid point, and takes the ensemble sample at the first grid point only (mixing points gave a spurious
  ensemble-consistency failure). `minimum-inside-dm2-grid` passes when the best sin^2 2theta is 0, because dm2 is
  undefined there. Davies `applies: false` for global-scan: a route to itself would be a cycle, and the Neyman
  construction with toys at every point already handles the non-identified dm2. The output states which question
  each answers.
- `pull-covariance` gives chi2_cov = r^T (V + S S^T)^-1 r and the pull form min_xi |r - S xi|^2_V + |xi|^2. Their
  equality (Woodbury) is checked. The pulls come from the normal equations (I + S^T V^-1 S) xi = S^T V^-1 r.
  `covariance-positive-definite` rejects, `linear-in-pulls` warns on asymmetric shifts (threshold 1e-9, not
  overridable) and then adds a piecewise-linear Newton fit, and `gaussian-errors` is declarable.
- Design deviations (recorded for review): (1) the private helpers `intervals._bounded_fit` and
  `intervals._Verdict` are used, and `DomainRun` subclasses `intervals.Run`. This reuses the INF-1 engine without
  copying it, and needs no change to the engine. (2) `gaussian-limit` uses `calibrate` with the toys as calibration
  input instead of `route`: no other operation is its target. (3) The global-scan ensemble sample is taken at one
  grid point (above). (4) The two-flavour P is computed here, with hep-theory's k, because hep-theory has no
  two-flavour entry point.

## Verification
- Baseline: the static and units campaigns at FORK (`## Batch runs`) were prepared together with the HEAD ones.
- Tests (`tests/skills/hep_statistics/test_oscillation_stats.py`, 25 tests, 40 s with lrun on the login node, NumPy
  present).
  - Oracles: the two-flavour P against the closed form with hep-theory's k (and averaged energies). Three flavours
    with theta12 = theta13 = 0 and dm21 = 0 in vacuum against two-flavour disappearance (1e-12). The probabilities
    equal hep-theory's call. The Asimov T0 against 2 sum(mu_o - mu_t - mu_t ln(mu_o / mu_t)) (1e-6), with its
    Gaussian chi2 limit within 5% at a large common background. Pull = covariance for linear shifts (1e-12) and
    against a direct Newton fit of the pull chi2. `gaussian_tail`.
  - Periodic: an end-to-end delta_CP interval at truth 350 deg. Both sides of 0 are accepted and form one wrapping
    arc. The NLL is periodic (theta + 360 gives the same value) and the parameter has no bounds. Octant starts and
    the octant check.
  - Negatives: bounded delta_cp, a non-integer count, no toys, no `--poi-range` for a non-periodic POI,
    mass-ordering on two-flavour input, unsorted dm2 values, an empty input, a bad option (rejected JSON), a
    half-period delta range, mass-ordering without toys (exit 3, `gaussian-limit` fail/none, sqrt T0 labeled), NumPy
    missing (incomplete), a non-positive-definite covariance, and a length mismatch. Asymmetric shifts are warned
    and fitted piecewise; `gaussian-errors` is declared.
  - Scans: raster against global on the same data, including the no-mixing line accepted and no edge warning. Global
    determinism.
  - Ledger: interval output to `result_artifact.build` (the ledger equals the extension's) and the publication gate
    summary. Declarations equal the contract per operation. --help without NumPy.
  - Property and metamorphic: rotating the accepted pattern rotates the arcs, and the arcs partition the accepted
    values (Hypothesis, 200 examples; skipped without it). Pull-covariance is invariant under bin order, and
    mass-ordering under channel order. Mass-ordering toys are deterministic, with seeds {S, S + 1}.
- Fixes during testing. `_linalg.solve` takes a matrix right-hand side (wrapper `_solve_vec`). The auxiliary
  measurements of each ordering now come from its own rows, and the dm31 constraint is on |dm31|. The global-scan
  ensemble sample is taken at one grid point. The edge warning at zero mixing was removed. Two test inputs were
  changed so that the model is identified (the scan data were pulled below background, and the Gaussian-limit
  oracle got a large common background).
- Study test (`test_oscillation_stats_study.py`, 6 tests, about 1 s): runs with seed 999, partition independence,
  the study streams equal the tool's own `run_model` toys, the thresholds are the normal quantiles (T0 >= 9), the
  verdict on synthetic counts (pass, fail, inconclusive with an accepted control and over the failure limit),
  required keys, and the committed preregistration's derivations.
- Static checks on the login node, at HEAD 90f7c3864:
  - ruff (core, contracts and the new files) is clean, and mypy (222 files) finds no issues.
  - check_naming `--base BASE_COMMIT` passes after two renames (`ye` to `electron_fraction`, `OCTANT_RESOLVED_DNLL`
    to `OCTANT_RESOLVED_DELTA_NLL`).
  - check_wiring `--since FORK`, check_layering, check_instruction_text, check_routing_static and
    `contracts/tool_contract.py` (every contract) pass. `capability_map --check`, `reference_inventory --check` and
    `insert_interpreter_guard --check` (0 changed) pass.
  - `test_reconstruction_old_recipes` and `test_applicability_contracts` pass.
  - No removed lines against FORK in CHANGELOG.md or docs/dev, and no path joins by string in the new scripts.
  - The full static part and `tests.core.test_intervals_studies` at FORK and HEAD run in the campaigns below.
- Targeted modules (brief rule): `$HUB/.hepstats/T2/modlist2.py`, copied to `$HUB/.hepstats/DOM-6/`, run on
  FORK..90f7c3864 with the fixed list `$HUB/.hepstats/T2/fixed.list` and empty extra and earlier lists. It gives 771
  modules (`modlist2.tsv`).
  - By class: class1 36, class2 685 (this includes the closure of applicability.py, because the table was
    regenerated, and `tests.core.test_intervals_studies`), class3 glob 33, iterates-skills 4, fixed 4, and
    help-runner 9 (`tests.skills.hep_theory.test_neutrino_oscillation` among them).
  - `tests.adapters.test_batch_privacy` runs alone, in the batch-privacy campaigns. units-head has 770 modules and
    units-fork 768 (without the two new modules).
  - 177 modules are excluded (`modlist2.excluded.tsv`): 68 registered-profile tests, covered by the static
    campaigns' profile-tests check, and 109 with no edge. Every no-edge module was grepped for the changed file
    stems and for import_module, run_path, spec_from_file_location and run_module (`excluded_dyn.txt`). There were
    two hits. `test_calo_scenarios` imports `t08_scenarios`, which is unchanged. `test_summary_uproot_c4` reads the
    hep-computing and hep-theory READMEs, which are unchanged. Neither reaches a changed file.

## Independent review

## Test timings and optional modules
- `tests.skills.hep_statistics.test_oscillation_stats` takes about 40 s and `test_oscillation_stats_study` about
  1 s (login node, lrun). The three-flavour tests need NumPy and skip cleanly without it; the NumPy-missing test
  simulates the absence. The property test needs Hypothesis and skips without it. Neither module was added to
  `tools/module_timings.json` or `tools/optional_modules.json` (brief).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-6-static-fork-2 | full | bf9f6f7c6 | static-fork (check, static layout; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config a26641e4f700, bundle 3a9ca425b375; cap 48 core-hours | submitted | 8455371 | COMPLETED, exit 0 (hpa-wn19, 19:37:54-19:45:17Z, 446 s, 2437 MB) | about 1.0 | complete (1 of 1) | 31 pass, 2 skip, 0 fail |
| DOM-6-static-head-4 | full | 90f7c3864 | static-head (same); 8-node exclusion (add_exclude_wn11); config 31c115dee062, bundle 4592daa49e45; cap 48 core-hours | submitted | 8456130 | COMPLETED, exit 0 (hpa-wn19, 19:50:23-19:57:30Z, 433 s, 1887 MB) | about 1.0 | complete (1 of 1) | 31 pass, 2 skip, 0 fail; equal to FORK check by check |
| DOM-6-batch-privacy-fork-6 | pilot (single chunk, own pilot) | bf9f6f7c6 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion (add_exclude_wn11); config 83bc183865e2, bundle fb1544af31d1; cap 3 core-hours | submitted | 8456885 | COMPLETED, exit 0 (hpa-wn19, 216 s, 382 MB) | 0.06 | complete (1 of 1) | 1 module ok |
| DOM-6-batch-privacy-head-8 | pilot (single chunk, own pilot) | 90f7c3864 | batch-privacy-head (same); 8-node exclusion (add_exclude_wn11); config 0fd02e0c1f6a, bundle 131e4c029886; cap 3 core-hours | submitted | 8457510 | COMPLETED, exit 0 (hpa-wn19, 220 s, 383 MB) | 0.06 | complete (1 of 1) | 1 module ok; equal to FORK |
| DOM-6-units-fork-10 | pilot (c0000 of 34) | bf9f6f7c6 | units-fork (768 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1435 s; 1 CPU, 2000 MB, 1 h); 8-node exclusion (add_exclude_wn11); config a2412503bb5e, bundle a27841fc2685; cap 69 core-hours | submitted | 8458012 | COMPLETED, exit 0 (hpa-wn19, 288 s, 140 MB) | 0.08 | pilot only | c0000: 23 of 23 ok |
| DOM-6-units-head-12 | pilot (c0000 of 34) | 90f7c3864 | units-head (770 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1435 s); 8-node exclusion (add_exclude_wn11); config 0af9bcd71d95, bundle 13ae3b143a63; cap 69 core-hours | submitted | 8458575 | COMPLETED, exit 0 (hpa-wn19, 273 s, 129 MB) | 0.08 | pilot only | c0000: 23 of 23 ok |
| DOM-6-mo-gaussian-14 | pilot (c0000 of 6; preregistration approved 2026-12-16) | 90f7c3864 | mo-gaussian (study mo_gaussian, 6000 items, 6 chunks of 1000 (about 1.5 min each), seed 202668601, 1 CPU, 2000 MB, 1 h, throttle 6); 8-node exclusion (add_exclude_wn11); config c38ac99de472, bundle 0699ff8cd842; cap 13 core-hours | submitted | 8459137 | COMPLETED, exit 0 (hpa-wn19, 20:39:17-20:39:36Z, 22 s, 18 MB) | 0.01 | pilot only | c0000: 1000 toys per stream, 0 failed in each of 4 streams (tail counts not read before the campaign is complete) |
| DOM-6-units-fork-16 | full (c0001-c0033) | bf9f6f7c6 | units-fork (same list and bundle as the pilot; 1 CPU, 2000 MB, 1:30:00, throttle 12); 8-node exclusion (add_exclude_wn11); config 2e8850d4f268, bundle a27841fc2685; cap 104 core-hours | submitted (by the orchestrator) | 8468281 | COMPLETED, exit 0, 33 tasks (hpa-wn18 5, wn19 28 with the pilot on wn19; last end 23:22:59Z; longest chunk 495 s) | 2.19 (all 34 chunks) | complete (34 of 34 with the pilot) | 768 modules: 767 OK, 1 no tests (event-display test_page) |
| DOM-6-units-head-18 | full (c0001-c0033) | 90f7c3864 | units-head (same list and bundle as the pilot; 1 CPU, 2000 MB, 1:30:00, throttle 12); 8-node exclusion (add_exclude_wn11); config 471323fe0c7e, bundle 13ae3b143a63; cap 104 core-hours | submitted (by the orchestrator) | 8469516 | COMPLETED, exit 0, 33 tasks (hpa-wn19; last end 23:45:56Z; longest chunk 437 s) | 1.98 (all 34 chunks) | complete (34 of 34 with the pilot) | 770 modules: 769 OK, 1 no tests (event-display test_page); equal to FORK apart from the two new modules |
| DOM-6-mo-gaussian-20 | full (c0001-c0005) | 90f7c3864 | mo-gaussian (same bundle as the pilot; 1 CPU, 1000 MB, 0:30:00, throttle 6); 8-node exclusion (add_exclude_wn11); config 71b9208d6e77, bundle 0699ff8cd842; cap 7 core-hours | submitted (by the orchestrator) | 8470564 | COMPLETED, exit 0, 5 tasks (hpa-wn19; last end 23:50:31Z; longest chunk 19 s) | 0.02 (all 6 chunks) | complete (6 of 6 with the pilot) | pass (12 of 12 agree, control rejected, 0 failed) |

- Superseded before submission: the plain block-5 requests DOM-6-static-fork-1, DOM-6-static-head-3, DOM-6-batch-privacy-fork-5, DOM-6-batch-privacy-head-7, DOM-6-units-fork-9, DOM-6-units-head-11, DOM-6-mo-gaussian-13 (replaced by the exclusion requests of add_exclude_wn11, same bundles). The run worktrees are `$HUB/run-DOM-6-<campaign>`.

- Superseded before submission (full requests): the plain block-5 requests DOM-6-units-fork-15, DOM-6-units-head-17
  and DOM-6-mo-gaussian-19 (replaced by the exclusion requests, same bundles).
- Static FORK against HEAD: the two check-run records list the same 33 checks with the same status (31 pass, including
  packaging_scan, naming, wiring, reference_inventory, routing_static and every registered profile's profile-tests;
  2 skip, claude-plugin-validate and codex-plugin-load). No difference. batch-privacy: ok on both sides.
- Record scan of every collected chunk (static, batch-privacy, both unit pilots, the study pilot): no NUL bytes, no
  empty or unparsable JSON, no "Failed to find font", runner_error none, exit 0. All ran on hpa-wn19. `sinfo -R` and
  `sacctmgr show event` at 2026-12-16 22:42Z show no event for hpa-wn19 (drains: wn05 04:53Z, wn17 05:34Z, wn10
  17:14Z/19:21Z, all excluded or unschedulable), more than 2 h after the last chunk ended (20:39:36Z): no chunk is
  suspect (2026-12-09 ruling).
- Resources of the full requests. Units: the per-module MAX table gives 1435 s for the worst chunk (c0000, the pilot
  chunk, which held the slowest module and ran in 288 s / 273 s, 140 MB). With the 2.1 node factor that is 3014 s; a
  limit of 1:30:00 (5400 s) leaves 1.8x over that, as DOM-2 used for the same case. Memory stays at 2000 MB (14x the
  pilot's peak). Study: the pilot chunk took 22 s and 18 MB; every chunk has the same 1000 items x 4 streams, so
  0:30:00 and 1000 MB leave over 80x and 50x headroom, within S6.
- Units FORK against HEAD (all 34 chunks; per-module status and test count parsed from each module's log; list in
  `$HUB/.hepstats/DOM-6/units-compare.txt`):
  - 768 modules at FORK and 770 at HEAD. Status and test count are equal for every common module.
  - The two new modules exist at HEAD only: `test_oscillation_stats` (25 OK, 11.7 s) and
    `test_oscillation_stats_study` (6 OK, 0.4 s).
  - `skills.hep-computing.assets.event-display.test_page` gives "NO TESTS RAN" on both sides. It is the merge's one
    "failed" module per side, and the same result was recorded in DOM-2 and MOD-7.
  - `tests.contracts.test_reconstruction_old_recipes` (class 1, the new contract): 4 OK at FORK and at HEAD.
    `oscillation_stats.json` is in LATER_CONTRACTS since 021e6546f, so no fix was needed.
  - `tests.core.test_intervals_studies`: 11 OK (1 skipped) on both sides.
  - Neither known flake showed: `tests.core.test_constant_literals` and `tests.skills.hep_computing.test_executor_b2`
    are OK on both sides.
- Record scan of all 34 + 34 + 6 chunks: no NUL bytes, no empty or unparsable JSON, no "Failed to find font", and
  every module log has its "Ran" line. Every chunk ended with exit 0 and runner_error none.
- Drain ruling (2026-12-09). The full chunks ran on hpa-wn18 (5 units-fork chunks, last end 23:22:39Z) and hpa-wn19
  (the rest, last end 23:50:31Z). At 2026-12-17 00:12Z, `sinfo -R` and `sacctmgr show event` show no event for
  either node; the only drains are wn05, wn10 and wn17. The 2-hour windows close at 2026-12-17 01:22:39Z (wn18) and
  01:50:31Z (wn19). A ceph_write_problem drain of either node before then would make its chunks suspect.
- Study verdict: on the login node with lrun, from the run worktree at 90f7c3864 (preregistration sha256
  `c012ac6c…`, as approved). The input is the `merged` object of `mo-gaussian.merged.json`, extracted unchanged into
  `$HUB/.hepstats/DOM-6/mo-gaussian.counts.json`, because the script reads the counts at the top level. Output:
  `$HUB/.hepstats/DOM-6/mo-gaussian.verdict.json`. All rows are in VALIDATION HEPSTATS-DOM6.
  - Verdict: pass. 12 of 12 agree at both bounds: there were no failures, so the two bounds are equal.
  - The largest difference is 0.0080 against a bound of 0.147 (A normal, q = 0.9). At q = 0.1 the largest is 0.0053
    against 0.025 (A inverted).
  - Control: Wilks chi2_1 gives 0.0523 against the toy tail 0.908, so it is rejected.
  - Failed toys: 0 in each of the 4 streams of 6000.
- HEAD for every HEAD-side campaign is 90f7c3864 (code, study, preregistration, docs, inventory, CHANGELOG). The
  later record commit changes only this file.
- Nodes: `sinfo -R` at 2026-12-16 ~18:50Z shows hpa-wn05, -wn10 and -wn17 drained (ceph_write_problem). wn10 is in
  the exclusion list; wn05 and wn17 are unschedulable.
- Expected use: static about 1 core-hour each. Units about 13.4 core-hours each side (48367 s and 48307 s estimated
  from the DOM-2 timing table; the new modules are counted at 30 s). Batch-privacy about 0.15 each. The study is
  about 0.15 CPU-hours (6 chunks of about 1.5 min). About 30 core-hours in all.

## T3 (§7.7, neutrino row): what DOM-6 provides and what is missing
- Provided: a neutrino-domain inference tool with an applicability contract and ledger. It covers FC intervals of
  oscillation parameters (periodic delta_CP, octant), the mass-ordering test with toys, raster and global scans, and
  pull/covariance chi2. It has the four-part test set, including the property and metamorphic tests of §7.2-§7.3,
  and a preregistered acceptance study of the Gaussian limit that passed (VALIDATION HEPSTATS-DOM6). The tool reads the
  standard binned inputs a public release gives (per-bin unoscillated prediction, background, observed counts,
  baseline, energies). The `pull-covariance` operation takes a published covariance and its systematic shifts.
- Missing for `benchmarked`:
  - (1) A benchmark against a real published record, with tolerances registered in advance. Candidates are a public
    oscillation fit release with binned predictions, or the toy oscillation example of Feldman and Cousins 1998,
    Sec. V, as an intermediate check. Neither was downloaded or reproduced here: a network download for data is
    A4 #10, and no number from it was verified.
  - (2) The `robust` grade's fault-injection tests (§7.4) were not written in this package. T3 or T2 brings the
    chosen item to robust.
  - (3) No FC coverage study of the delta_CP interval itself was run (cost). Coverage of `run_neyman` is INF-1's
    evidence. This tool's own coverage is not claimed, and the capability-matrix row says so implicitly by claiming
    tested only.
  - (4) A vectorized three-flavour probability call would make realistic fits (many bins x grid x toys) feasible.
    At about 336 µs per call, a 12-point delta_CP interval with 20 toys and 6 bins took 33 s. A benchmark at
    release size would need this hep-theory addition (an append under Q4, or a separate package).

## Open issues
- A4 #5 (closed 2026-12-16): the preregistration `studies/DOM-6/mo_gaussian.prereg.json` (commit 90f7c3864, code
  021e6546f) was approved by the orchestrator under the user's standing rule (progress Notes 8e6827fec); the design
  below is as approved.
  - Design: the toy distribution of T against N(+-T0, 2 sqrt T0) on outer-tail fractions at the levels 0.9, 0.5 and
    0.1, for two configurations x two orderings, so m = 12. Configuration A has fixed oscillation parameters.
    Configuration B adds a 5% signal_norm constraint. Both have 2 channels x 9 bins, 1000 signal and 1000
    background per bin, and Asimov T0 = 13.01/12.95 (A) and 13.00/12.72 (B).
  - Tolerances: tau = 0.15 relative and z = 2.865. N = 6000 per stream (need 5496 at q = 0.1, beta = 0.2), in 6
    chunks of 1000, with seeds 202668601-202668604 (disjoint from every branch).
  - Negative control: Wilks chi2_1 for T at the 0.9 level of A/normal (t = 3.766, chi2_1 tail 0.052 against 0.9;
    T0 >= 9 and P <= 0.9 as R1 requires). It must be rejected.
  - Failed toys follow the 2026-12-14 denominator ruling (a), with bounds k/N and (k + failed)/N. More than 1%
    failed in a stream gives inconclusive.
- Section numbering (merge note from the orchestrator, 2026-12-16): DOM-2, DOM-6, TST-4, DOM-1, MOD-8 and DOM-3 all
  add a `core-stats-commands.md` section 42 and change the README helper counts. The final numbers are set at merge.
- The capability-matrix row is now graded tested (Slurm E6, 2026-12-17) and cites the passed study. It does not
  claim robust or benchmarked (see T3).
- For review: the R1 tolerance is relative to p (tau q), so the three q = 0.9 comparisons per configuration allow
  about 0.15 and test the approximation much less than the q = 0.1 ones (about 0.026). This follows the approved
  preregistration and is stated in VALIDATION.
