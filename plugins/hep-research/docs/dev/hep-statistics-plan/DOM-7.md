# DOM-7 Astroparticle and point-source analysis

- Spec: Part B §6.8 DOM-7 (plan row 4.2; dependencies INF-1, TST-5 and DOM-1, all merged). Rules used: §2, §3
  (applicability, ledger and guards), §4 R1 (the R1 approximation rule), §5 and §7.1. A6.2 allows the import of DOM-1's
  `sky-exposure-map/1` format and sky utilities.
- Branch / FORK: hepstats/dom-7 / 30259f66274d1d9fac6c60d7e68b56c733abbae0.
- Status (2026-12-19, after step 9): done-ready-for-merge. Steps 8 and 9 are done, and every step-9 campaign is
  collected and matches (Step-9 final comparison). Earlier step-9 status: review fixes committed at f3fc539c9. static-head2 equals static-head, and the
  units-head3 pilot is 20/20 OK. WAITING_JOBS: the units-head3 full (request 31) and the batch-privacy-head2 pilot
  (request 33). Earlier status: done-ready-for-review (step 8 next, from the orchestrator). All campaigns are collected. Both studies
  passed. Units HEAD equals units FORK apart from the HEAD-only test_point_source and the FORK-only stale reference
  inventory. The drain windows close by 22:36:20Z; the orchestrator rechecks.
- Decisions:
  1. Both preregistrations are approved as written (approver; recorded by the orchestrator under A4 #5 in the
     progress Notes, 2026-12-18): fixed_ts sha256 5f6ed9f5…8329 and scan_null ac14f197…ff66. Unchanged at HEAD.
  2. The two-token append to `core/naming/data/hep-abbreviations.json` (`ra`, `psf`) is confirmed by the orchestrator
     under Q4 (append only), as recorded in the progress Notes on 2026-12-18.

## Current state check
- Search at FORK: `git grep -l -i -E 'point[ -_]source|bayesian[ _-]blocks|right.ascension scrambl|ra.scrambl'` over
  skills, core, contracts, tools and tests.
- What the search found:
  - guidance only: hep-statistics `astroparticle-statistics.md` ("Point sources, test statistics, periodicity and
    variability"), `core-stats-commands.md` and `time-series-inference.md`;
  - other skills' references (hep-detector neutrino astronomy and IACT, hep-authoring, hep-citations,
    hep-measurement cosmic rays);
  - `li_ma_significance.py`, which does ON/OFF counting only.
- No point-source likelihood, scrambling, stacking, TS map or Bayesian-blocks code exists, as the spec's "Current
  state" says. DOM-1 is merged and provides `sky_anisotropy.py`, with HEALPix RING, `sky-exposure-map/1`,
  `isotropic_directions` and the Sommers exposure. TST-5 is merged and provides `core/stats/euler_characteristic.py`.
- Differences from the spec: none in scope. healpy is not installed and no dependency may be added, so the HEALPix
  utilities come from DOM-1.

## Scope
- In scope:
  - New skill script `skills/hep-statistics/scripts/point_source.py` with four operations: `fit`, `stack`, `scan`
    and `bayesian-blocks`.
  - New tool contract `contracts/tool_contracts/point_source.json` (1.2.0) with applicability declared, and the
    regenerated `core/stats/applicability_table.json`.
  - Test module `tests/skills/hep_statistics/test_point_source.py`.
  - Registrations: LATER_CONTRACTS, the MISSING_FILE_ARGS of test_cli_robustness, capability-matrix rows, DOM-7 in the
    capability map's fits-and-limits, the README and skill-scripts entries, core-stats-commands section 50 (its number
    is set at merge), an append to `astroparticle-statistics.md`, the CHANGELOG Unreleased entry, and the regenerated
    `skill_scripts.json`, reference inventory and `capability-map.md`.
  - Vocabulary append: `ra` and `psf` in `core/naming/data/hep-abbreviations.json`.
  - Study script `studies/DOM-7/ps_studies.py` and the two preregistrations.
- Out of scope:
  - Periodicity searches (Rayleigh, Z_m^2, H-test). They are not in the §6.8 deliverable; the reference keeps them as
    guidance.
  - Time scrambling for detectors whose acceptance is not uniform in right ascension. Such scrambling is refused, and
    the reference says so.
  - The PSF and the exposure. These are inputs from hep-detector (the §6.8 handoff).
- Not changed: the `.py` files and contracts of other skills.

## Design
- Likelihood (Braun et al. 2008): L(n_s, gamma) = prod_i [n_s / N S_i + (1 - n_s / N) B_i], 0 <= n_s <= N.
  - S_i: a von Mises-Fisher PSF with kappa = 1 / sigma^2, per event or global, times the energy PDF
    `point-source-energy-pdf/1` at gamma. gamma is fixed and interpolated between rows, or `free` (the largest TS over
    the rows).
  - B_i, spatial part: with a map, the exposure density. A map uniform in right ascension (ring spread <= 1e-6) is
    used as a declination profile: ring means linear in cos(theta) (`declination_profile`). Without a map, the data's
    sin(dec) histogram over 2 pi. The energy part is the events' own histogram.
  - Fit: n_s and its likelihood-ratio test of n_s = 0 run in `core/stats/intervals.py` (an opaque model-spec model,
    with the boundary at 0 judged there).
  - TS map: a vectorized safeguarded Newton solve per position. It equals the INF-1 fit to 1e-6 (test).
- Reference distribution (§6.8 correctness conditions):
  - With fixed position and gamma, the asymptotic 1/2 chi2_0 + 1/2 chi2_1 holds only when b_eff >= 100 `[Proposal]`.
    b_eff = N / (E_B[(S/B)^2] - 1) is the background-only Gaussian-limit variance of n_s_hat as a count, computed by
    quadrature of int S^2 / B times the energy moment.
  - With a free gamma (`gamma-identified`) or fewer counts (`asymptotic-counts`), both conditions are `calibrate`
    with `calibration_input` scrambles. When scrambles run, the ledger records method-switched. Without them the run
    is incomplete and gives no p.
  - A scan needs scrambled trials always (`scrambled-trials`, calibrate). The trial factor and N_eff are reported.
    `--euler` adds the TST-5 expansion beside the scrambles, with its toy check (`euler-toy-check`, not-checked when
    the scrambles cannot resolve it).
  - The shared davies condition is declared applies:false with a reason. Its route would need an operation
    `scramble`, and scrambling is the calibration input of each operation instead
    (`tool.route_not_executable` otherwise).
- Scrambling: new uniform right ascensions; declination, energy and PSF width are kept.
  - Scrambles are refused when the map's per-ring spread is above 0.01 `[Proposal]` (`scramble-symmetry`), or, without
    a map, unless `ra-uniform-acceptance` is declared.
  - The declination profile was introduced after the first study smoke run (disclosed in both preregistrations). On
    the pixel density, every scramble of a Sommers sky failed: an event near the field-of-view edge moved into a pixel
    without exposure, because HEALPix pixel edges are not lines of constant declination.
- Stacking: one n_s for sum_k w_k R_k S_k / sum_k w_k R_k.
  - Weights are equal or a column; R_k is the relative exposure at source k.
  - b_eff is a Jensen lower bound here.
  - `catalogue-fixed` warns unless declared; `acceptance-weighting` warns.
- Bayesian blocks (Scargle et al. 2013): the exact dynamic programme on event cells or bins, with the eq. 21 prior
  from `--p0`. Constant-rate toys give the false-positive fraction and the p of variability. `prior-simulated` warns
  without toys.
- Exit codes: 0 ok; 1 refused or failed (an arithmetic error is reported as JSON); 2 rejected; 3 incomplete (no
  scrambles where needed, NumPy missing, or the declaration missing). Caps are rejected above, as listed in the
  docstring.

## Verification
### Baseline
- Step 2 and step 7 static checks are Slurm check campaigns at FORK and HEAD (static-fork, static-head; brief
  "Parallelism"). The targeted units campaigns run the same module list at FORK and HEAD (units-fork, units-head),
  less the HEAD-only test_point_source.

### Tests
- Fast tier `tests.skills.hep_statistics.test_point_source`: 25 tests OK in 15–19 s (login node, lrun, Python 3.13).
  It covers four parts:
  - oracles: the PSF integrates to 1 and is Gaussian at small angles; int S^2 / B = kappa coth kappa on a uniform
    sky, and b_eff from it; the closed-form MLE n_s = k - (N - k) / a, for both the INF-1 fit and the segment solver;
    the INF-1 fit equals the TS map; Bayesian blocks equal an exhaustive search over all partitions of 8 cells, and
    eq. 21 holds; gamma interpolation; a scramble keeps dec, energy and kappa; the declination profile is normalized
    and keeps every scrambled event at a positive density; `ra_symmetry`;
  - fast checks (not the acceptance): on 300 null skies, about half have TS > 0 and P(TS >= 2.706) is near 0.05;
    an injected source is recovered; the asymptotic p is used with an energy PDF and a map; a scan with `--euler`
    finds the injected spot; Bayesian blocks find an injected flare;
  - negatives: free gamma and low counts without scrambles are incomplete with no p; with scrambles the run is
    method-switched; missing symmetry is refused (no map without a declaration; a map that is not uniform in right
    ascension); 20+ malformed inputs are rejected; a missing declaration is incomplete; an arithmetic error is
    returned as JSON; NumPy missing is incomplete and --help works without it; a HEALPix scan without scrambles is
    incomplete and a coarse grid warns;
  - ledger: through `result_artifact.py` to `validate_artifact` and the gate summary; the contract equals the
    generated table and passes `tool_contract.check`.
- `tests.contracts.test_reconstruction_old_recipes`: OK (LATER_CONTRACTS includes point_source.json).
- Login-node checks at b15babc0f's content:
  - ruff (core, contracts, the new files): pass;
  - mypy: one error, `core/stats/matrix_element.py:467` "Module has no attribute design". It is present at FORK and
    not from this package (Open issues);
  - check_naming --base: pass;
  - check_wiring --since FORK: pass;
  - check_layering: ok;
  - check_instruction_text: pass;
  - check_routing_static: ok;
  - build_applicability_table --check: not stale;
  - capability_map --check: ok;
  - skill_scripts --check: up to date;
  - reference_inventory --check: pass;
  - insert_interpreter_guard --check: 0 changed;
  - tool_contract check of point_source.json: pass.

### Full checks
- Static checks (Slurm check campaigns, `--layout static`):
  - static-fork (job 8533083, 30259f662): 30 pass, 1 fail, 2 skip.
  - static-head (job 8533390, b15babc0f): 31 pass, 0 fail, 2 skip.
  - The only difference is `reference_inventory`. It fails at FORK ("the committed inventory is stale") and passes at
    HEAD, where this package regenerated the inventory. The two skips (claude-plugin-validate, codex-plugin-load)
    are the same on both sides.
- Batch privacy: tests.adapters.test_batch_privacy OK at FORK (job 8533576) and at HEAD (job 8533712).
- Units pilots (c0000, 20 modules each): 20/20 OK at FORK (job 8533837, 6:57) and at HEAD (job 8534051, 6:37).
  No module failed, timed out or lacked a "Ran" line, and there was no font error and no runner_error.
- Full units comparison (units-fork2 jobs 8536875 and 8538723; units-head2 jobs 8537197 and 8539376; 40/40 chunks
  each, one attempt, no NUL byte, no font error, no runner_error, no missing "Ran" line):
  - FORK: 799 modules, 14,118 tests, 796 OK and 3 not OK. HEAD: 800 modules, 14,143 tests, 799 OK and 1 not OK.
  - Module by module, the only differences are:
    - tests.skills.hep_statistics.test_point_source, which exists only at HEAD (c0029, 25 OK);
    - tests.tools.test_reference_inventory (test_committed_inventory_is_current) and
      tests.tools.test_reference_soft_budget (test_cli_reports_warnings_without_failing). Both FAIL at FORK with "the
      committed inventory is stale", the same cause as the static reference_inventory check, and are OK at HEAD.
  - skills.hep-computing.assets.event-display.test_page runs 0 tests on both sides (known).
  - The race trio is in c0001 and OK on both sides.
- Grade: tested-in-declared-environment (capability matrix; VALIDATION HEPSTATS-DOM7).

### Step 9 checks (2026-12-18, login node, at the step-9 code)
- `tests.skills.hep_statistics.test_point_source`: 38 tests OK in 6–14 s. The 13 new tests are in class
  ReviewFindings (Dispositions).
- `tests.contracts.test_reconstruction_old_recipes` and `tests.skills.test_cli_robustness`: 14 tests OK.
- Checks:
  - ruff (core, contracts, the changed files): pass;
  - mypy on core, contracts and `point_source.py`: only the FORK error at `core/stats/matrix_element.py:467`;
  - check_naming --base FORK: pass;
  - check_wiring --since FORK: no new gaps;
  - check_layering: ok;
  - check_instruction_text: pass;
  - check_routing_static: ok;
  - build_applicability_table --check: not stale (regenerated);
  - capability_map --check: ok;
  - skill_scripts --check: up to date;
  - reference_inventory --check: pass (regenerated after the reference edits);
  - insert_interpreter_guard --check: 0 changed;
  - tool_contract check of point_source.json: pass.
- The contract is regenerated by the scratch generator `$HUB/.hepstats/tmp/DOM-7/make_contract.py` (step-8 copy
  make_contract.step8.py). The capability-matrix declaration rows gain `toy-failure-rate`.

## Independent review
The step-8 review (fresh context, 2026-12-18; findings in `$HUB/.hepstats/tmp/review-dom7/findings.md`) found 2
blocking issues, 6 to fix and 11 notes. The studies recompute exactly from the merged counts.

### B1 impact assessment (before any code change)
- The bug: `_solve_segments` clipped the starts of trailing empty segments, so `np.add.reduceat` dropped the last
  near event of the last non-empty position of a TS-map block when the block ended in positions with no event within
  KAPPA_CUT. The TS and n_s at that position were wrong with status ok.
- fixed_ts cannot be affected: its statistic is the `fit` path (`best_over_gamma`, `fit_ns`, the INF-1 engine), which
  never calls `ts_map` or `_solve_segments`.
- scan_null: `$HUB/.hepstats/tmp/DOM-7/b1_count.py` imports the b15babc0f code read-only from the run worktree
  `$HUB/run-DOM-7-scan-null`. It rebuilds every study input with the study's own generators and seeds:
  `background_sky` on toy_seed(202682101, i), `scramble` of the observed sky on toy_seed(202682102, i), and the
  observed sky on toy_seed(202682103, 0). It then counts, block by block (PAIR_BLOCK // 10000 = 400 positions of the
  651), the blocks whose last position has no event within KAPPA_CUT while an earlier position has one. It counts
  only and computes no TS.
  - It ran on the login node, two processes at a time, with 2000 items per process (about 65 s each). The first four
    processes had 4000 items, 100–132 s each.
  - Result: 0 of 80000 toys, 0 of 80000 scrambles and 0 of 1 observed sky are affected. Every position had at least
    665 events within KAPPA_CUT (toys 665, scrambles 668, observed 744). The item ranges are contiguous over
    [0, 80000).
  - Evidence: `$HUB/.hepstats/DOM-7/b1-impact/` (the script, per-process counts and times, `summary.json`).
- Conclusion: no study item took the affected path. Both verdicts stand, and no rerun is needed.

### Dispositions
- B1 fixed as suggested: `reduceat(np.append(v, 0.0), seg_start)`, with no clipping. Oracle test: void positions
  inside and at the end of a block, against the INF-1 fit, and the segment solver against the closed form with an
  empty last segment. The old code fails the test.
- B2 fixed as ruled:
  - PROFILE_TOL = 0.01, equal to the scramble-symmetry threshold, so every map that scrambling accepts is used as a
    declination profile. A larger spread refuses scrambling (unchanged).
  - New condition on fit, stack, scan and bayesian-blocks: a failed fraction above 0.01 `[Proposal]` warns, and
    above TOY_FAIL_LIMIT 0.05 `[Proposal]` the run is incomplete (exit 3, reason `toy-failures`).
  - The condition id is `toy-failure-rate` (computed `failed_toy_fraction`), not `toy-failures`. That is the id
    nine other tool contracts use for the same check (intervals, robust_fit, template_fit, toy_ensemble, …), so
    ledger readers and the gate summary see one name. `toy-failures` is the incomplete reason. If the orchestrator
    wants the literal id, it is a one-line change in the contract generator.
  - Tests: the reviewer's Sommers map with 0.1% noise (fit with 30 scrambles and scan with 10, 0 failed); counted
    failures in fit (2 of 20: incomplete; 1 of 60: warned; 0: pass), scan (2 of 20: incomplete) and Bayesian-blocks
    toys (3 of 30: incomplete). The old PROFILE_TOL fails the noisy-map test.
  - The studies used the analytic Sommers map, with ra_symmetry exactly 0 for both (checked), so the profile was used
    and B2 did not affect them. 0 toys and scrambles failed.
- S1: formula assertions kill every listed survivor. A rerun of the reviewer's mutations against the new test file
  kills M1, M2, M3, M4, M5, M10, M11, M13 and M15, and also the old B1 code, the old PROFILE_TOL, a removed
  incomplete limit and a removed boundary item (log `$HUB/.hepstats/tmp/DOM-7/mut9.log`).
- S2: fit-converged fail (exit 1, status failed, no p) and euler-toy-check holds (pass) and fails (warned) are
  tested.
- S3: `fit` and `stack` write the `boundary-minimum` item (source numerical-guard, from
  `fit_diagnostics.boundary_ledger_item`) when n_s stops on a bound. The test has TS = 0 and p = 1/2.
- S4: the radec grid size is checked before rounding and allocation, and the right-ascension span is at most 360 deg
  (N9). An `--out` that cannot be written gives exit 2 (`PointSourceError`). Both are tested.
- S5: VALIDATION gets an appended correction: the "pending" line is superseded, and the A9.6 items are added
  (prereg paths and commit, run commit, config, bundle and manifest hashes, partition, SciPy version, merged counts,
  failures by outcome).
- S6: disclosed in VALIDATION and below (Study results). The batch manifest seed was 1. The study streams come only
  from the preregistered bases through toy_seed(base, i), and `ps_studies.py` never reads the chunk seed.
- Notes:
  - N4 is recorded as a finding (VALIDATION, Study results): the mixture is conservative at b_eff about 105.
  - N6 is documented: TS = 0 gives p = 1/2 (docstring and command reference).
  - N7: `exposed_psf_fraction` gives the PSF mass on the exposed sky. `fit`, `stack` and `scan` (at the hottest
    position) warn below 0.99 `[Proposal]`, with the note that the fit is conservative there.
  - N8: lower PSF cap MIN_SIGMA_DEG = 0.01 deg `[Proposal]`, rejected below it (tested at 1e-9 and 0.009).
  - N9: `--start` and `--stop` with `--bins` are rejected, and RA spans above 360 deg are rejected.
  - N10: the `acceptance-weighting` wording in the command reference now says what the check does: it warns when
    no map is given, since then R_k = 1.
  - N1, N2 and N3 need no action. N5 (scan_null leaves background mis-specification and the data-dec path
    untested) is recorded as a limit of the acceptance, in Open issues. N11: the stray ignored pyc is not in git.
- Also: `read_events` gets an explicit assert, for a mypy arg-type error on `float(psf_sigma_deg)` that a wider mypy
  run found in this package's own file.

## Studies (preregistered, approved as written)
- Both studies are run by `studies/DOM-7/ps_studies.py` (sha256 b68ec025…), which has the subcommands `derive`,
  `place`, `run` and `verdict`. `run` and `verdict` stop unless every derived quantity equals the preregistered one.
- Both use the same tests:
  - the R1 approximation rule, |Δ| <= τ p_toy + z σ, with m = 3, α = 0.05 (z = 2.394) and β = 0.2;
  - τ from the TST-5 example (0.15 at p = 0.1, 0.20 at p <= 0.01, log-linear between);
  - the denominator under the 2026-12-14 ruling (a): a failed run counts as exceeding;
  - the verdict: pass, fail, or inconclusive (when the control is not rejected or the power condition fails).
- fixed_ts (acceptance 1):
  - setting: the Sommers map at nside 16 (latitude -35 deg, zenith 60 deg), 20000 background events, PSF 4 deg,
    source (120, -35), and a 6-bin energy PDF at gamma 2.5 (b_eff about 105);
  - thresholds 1.642, 5.412 and 9.550, where the mixture's tail is 0.1, 0.01 and 0.001;
  - negative control: Wilks chi2_1 (error +1);
  - 360000 toys on seed 202682001 (power down to p_toy 7.3e-4), in 18 chunks of 20000.
- scan_null (acceptance 2):
  - setting: the same map, 10000 events, PSF 3 deg, spatial only, and a 2-deg grid with 651 positions over RA
    100–160 and dec -55 to -15;
  - comparison: the maximum TS from 80000 scrambles of one observed sky (seeds 202682103 and 202682102) against
    80000 toy skies (seed 202682101);
  - thresholds 10.799, 13.378 and 15.322, placed by the Euler expansion fitted on non-study seed 12 (global p 0.1,
    0.03 and 0.012);
  - negative control: the fixed-position mixture as the global p (TF about 197–265, so the error is about -0.995);
  - 40 chunks of 2000 items.
- Disclosed in both preregistrations (none on a study stream; no outcome read):
  - smoke runs on seeds 5, 3, 4 and 9;
  - the benchmark (seed 991);
  - b_eff (seeds 992 and 995);
  - the placements (seed 11 superseded, seed 12 used);
  - the `run` smoke runs on seeds 7001–7004, with the failed-scramble finding.
- Seed disjointness: git grep over every hepstats/* branch finds no number from 202682000 to 202682199.

## Batch runs
All requests below were prepared at 2026-12-18 with block 5 and `add_exclude_wn11.sh` (8-node exclude list).
- Request numbers: the even numbers are the valid requests. The odd numbers 1, 3, 5, 7, 9, 11, 13 and 15 are block 5's
  own requests, superseded by the re-freeze.
- Throttle: 12 for units, 10 for studies. Check campaigns are full.
- Resources: S6 pilot resources (1 CPU, 2000 MB, 01:00:00), except the check campaigns (8 CPU, 16000 MB, 02:00:00).

| Request | Campaign | Kind | Commit | Content |
|---|---|---|---|---|
| DOM-7-static-fork-2 | static-fork | full (check) | 30259f662 | `--layout static --shards 1 --jobs 2` |
| DOM-7-static-head-4 | static-head | full (check) | b15babc0f | same |
| DOM-7-batch-privacy-fork-6 | batch-privacy-fork | pilot (1 chunk) | 30259f662 | tests.adapters.test_batch_privacy alone |
| DOM-7-batch-privacy-head-8 | batch-privacy-head | pilot (1 chunk) | b15babc0f | same |
| DOM-7-units-fork-10 | units-fork | pilot (c0000 of 40) | 30259f662 | 799 modules, chunks of 20 |
| DOM-7-units-head-12 | units-head | pilot (c0000 of 40) | b15babc0f | 800 modules (the FORK list plus test_point_source) |
| DOM-7-fixed-ts-14 | fixed-ts | pilot (c0000 of 18) | b15babc0f | study fixed_ts (after approval) |
| DOM-7-scan-null-16 | scan-null | pilot (c0000 of 40) | b15babc0f | study scan_null (after approval) |

- Targeted-module list:
  - Built with a copy of DOM-2's `modlist2.py`, the rule stated in its docstring:
    - class 1: readers of changed files;
    - class 2: the import closure, including every module reaching `core/naming/vocab.py` (the vocabulary change)
      and `applicability.py` (the regenerated table);
    - class 3: whole-tree scanners and `$HUB/.hepstats/T2/fixed.list`.
  - Excluded, with reasons in `$HUB/.hepstats/DOM-7/modlist2.excluded.tsv`: modules of registered profiles under
    hyphenated folders, which the static profile-tests check covers (ruling 2026-12-07), and candidates with no edge.
  - tests.adapters.test_batch_privacy runs alone (batch-privacy campaigns).
  - Required modules present: test_reconstruction_old_recipes, test_coupled_backgrounds_m4, test_intervals_studies
    and test_cli_robustness.
  - The race trio (test_constant_literals, test_check_layering, test_g4sim_digi_packaging_scan) is in one chunk,
    c0001, not the pilot.
- Sizing from R5b/v2/tmax.json: 30 s for untimed modules, and the fuzz floors of 181 s and 132 s. The worst chunk is
  1226 s; × 2.1 = 2574 s, under 1:00:00. c0000 is 1222 s (fork) and 1226 s (head).
- Study pilot sizing, from login-node smoke runs on non-study seeds:
  - fixed_ts: about 56 ms per item, so about 19 min per chunk;
  - scan_null: about 0.55 s per item, so about 18 min per chunk;
  - peak RSS: 41 MB and 102 MB;
  - both pilots run well over 15 s.
- Lists and logs: `$HUB/.hepstats/DOM-7/` (units-fork.list, units-head.list, the *.joined lists, chunker.py, b5-*.log,
  ex-*.log) and `$HUB/.hepstats/jobs/DOM-7/resume.json`.

### Collection of the pilots and check runs (2026-12-18)
| Request | Job | Node | Elapsed | MaxRSS | End (Z) |
|---|---|---|---|---|---|
| DOM-7-static-fork-2 | 8533083 | hpa-wn05 | 8:07 | n/a | 16:41:41 |
| DOM-7-static-head-4 | 8533390 | hpa-wn05 | 7:42 | n/a | 16:57:54 |
| DOM-7-batch-privacy-fork-6 | 8533576 | hpa-wn05 | 3:55 | n/a | 17:06:43 |
| DOM-7-batch-privacy-head-8 | 8533712 | hpa-wn05 | 3:58 | n/a | 17:16:20 |
| DOM-7-units-fork-10 (c0000) | 8533837 | hpa-wn05 | 6:57 | 333 MB | 17:28:53 |
| DOM-7-units-head-12 (c0000) | 8534051 | hpa-wn05 | 6:37 | 332 MB | 17:42:09 |
| DOM-7-fixed-ts-14 (c0000) | 8533129 | hpa-wn05 | 4:21 | 47 MB | 16:40:57 |
| DOM-7-scan-null-16 (c0000) | 8533324 | hpa-wn05 | 5:45 | 109 MB | 16:52:25 |

- All eight completed with exit 0. A scan of every file under records/, outputs/ and submissions/ of the eight
  campaigns found no NUL byte. The only empty files are Slurm stdout and stderr logs, and one empty stderr.log in
  static-head.
- For the study pilots only sacct timing and memory were read, never their result files.
- Drain windows (2-h rule of the 2026-12-09 ruling) close at 18:40:57Z to 19:42:09Z; the last is units-head c0000.
  hpa-wn05 is to be rechecked by the orchestrator.

### Full requests (2026-12-18)
- Written with `b5_request_part.sh` (KIND=full) from the existing freezes. Block 5 was not re-run and nothing was
  re-frozen; the config hashes equal the pilots'.

| Request | Campaign | Chunks | Commit | Config hash |
|---|---|---|---|---|
| DOM-7-units-fork-17 | units-fork | c0001-c0039 | 30259f662 | e4923f7fb69d |
| DOM-7-units-head-18 | units-head | c0001-c0039 | b15babc0f | 7302e11ed598 |
| DOM-7-fixed-ts-19 | fixed-ts | c0001-c0017 | b15babc0f | 2fa09eea83ea |
| DOM-7-scan-null-20 | scan-null | c0001-c0039 | b15babc0f | 6db7e153bb27 |

- Sizing (2026-12-18 ruling): for the 20 c0000 modules, this package's own pilot times replace tmax.json; the rest
  use R5b/v2/tmax.json (30 s for untimed modules, fuzz floors 181 s and 132 s). The worst chunk of c0001+ is 1224 s on
  both sides; × 2.1 = 2571 s, under 1:00:00 and outside the 1.2x margin, so the frozen 01:00:00 stays. The race trio
  is in c0001 on both sides.
- **Rejection of units-fork-17 and units-head-18 (approver, item 5; first rejection of each).** The sizing above was
  wrong. R5b/v2/tmax.json carries R5b's own measured times, and only DOM-7's own times may replace tmax.json. With the
  task tmax (R5b/tmax.json, from T2-F5), test_cli_input_fuzz is 717 s (in c0011) and test_propagation_fit_m1 is 924 s
  (in c0038). Those chunks then come to 1901 s and 1900 s, and × 2.1 = 3992 s, over 3600 s.
  - Both requests are withdrawn and were never submitted.
  - The frozen 01:00:00 cannot change (orchestrator ruling), so new campaigns were frozen. Block 5 was not re-run on
    units-fork or units-head.
- **New campaigns units-fork2 and units-head2** (block 5 with RES "1 2000 01:30:00", then add_exclude_wn11.sh with
  throttle 12, check-config and freeze):
  - The module lists are identical: the same joined `--list` as units-fork and units-head (checked with cmp), at the
    same commits 30259f662 and b15babc0f, in 40 chunks of 20.
  - Sizing (`$HUB/.hepstats/DOM-7/size_units.py`): own c0000 pilot times (32 modules over fork and head) first, then
    R5b/tmax.json, then 30 s for untimed modules, with the fuzz floors 181 s and 132 s as minimums.
    - Worst chunk: c0011, 1901 s (fork) and 1904 s (head); × 2.1 = 3992 s and 3998 s, in 3600–5400 s, so 01:30:00.
    - c0000 is 394 s.
    - The race trio is in c0001.
  - The old units-fork and units-head c0000 pilots stay as evidence: 20/20 OK, the same modules and commit as the new
    c0000.

| Request | Campaign | Kind | Commit | Config hash | Resources |
|---|---|---|---|---|---|
| DOM-7-units-fork-17 | units-fork | full, REJECTED, withdrawn, never submitted | 30259f662 | e4923f7fb69d | 01:00:00 |
| DOM-7-units-head-18 | units-head | full, REJECTED, withdrawn, never submitted | b15babc0f | 7302e11ed598 | 01:00:00 |
| DOM-7-units-fork2-22 | units-fork2 | pilot (c0000 of 40) | 30259f662 | b266d63dc781 | 1 CPU, 2000 MB, 01:30:00 |
| DOM-7-units-head2-24 | units-head2 | pilot (c0000 of 40) | b15babc0f | e3c4915edfdc | 1 CPU, 2000 MB, 01:30:00 |

- DOM-7-units-fork2-21 and DOM-7-units-head2-23 are block 5's own requests, superseded by the re-freeze in
  add_exclude_wn11.sh.
- Status of the study fulls: DOM-7-fixed-ts-19 and DOM-7-scan-null-20 were approved and submitted by the orchestrator
  (2026-12-18).
- Study chunks: the pilots took 4:21 (fixed_ts, about 13 ms per item) and 5:45 (scan_null, about 0.17 s per item),
  so × 2.1 is 9 min and 12 min, well inside 01:00:00. MaxRSS is 47 MB and 109 MB, against 2000 MB requested.
- Throttle: 12 for units and 10 for studies, as frozen.

### Approver's non-blocking notes on the preregistrations (recorded here; the preregistrations are not edited)
1. `code_commit` says "the commit that adds this file (point_source.py, ps_studies.py and this preregistration
   together)". point_source.py actually came in 41de17c0d, and the declination-profile change in e83cc1f05. The
   preregistrations and ps_studies.py came in b15babc0f, and the code they run is the tool at b15babc0f.
2. The preregistrations do not name the sha256 of ps_studies.py. It is b68ec025…d660 at b15babc0f (Studies,
   above).
3. b_eff of about 105 is just above the tool's asymptotic-counts threshold of 100 `[Proposal]`. The study tests the
   reference at the edge of the regime where the tool uses it, which is the intent, but it does not establish
   behaviour well inside or below the threshold.
4. The per-item cost was stated as 20–33 ms, while the login-node RSS run measured about 56 ms. The Slurm pilot
   measured about 13 ms (4:21 for 20000 items on hpa-wn05).

### Units2 pilots and full requests (2026-12-18)
| Request | Job | Node | Elapsed | End (Z) | Drain window closes |
|---|---|---|---|---|---|
| DOM-7-units-fork2-22 (c0000) | 8536875 | hpa-wn20 | 9:02 | 19:19:32 | 21:19:32Z |
| DOM-7-units-head2-24 (c0000) | 8537197 | hpa-wn14 | 8:46 | 19:33:24 | 21:33:24Z |

- Both pilots: 20/20 modules OK, 0 failed, 0 timed out. Every module has its "Ran" line, with no font error, no
  runner_error and no NUL byte.
- Each pilot's module set, test counts and statuses equal those of the matching old c0000 pilot (units-fork job
  8533837, units-head job 8534051).
- Sizing (`size_units.py`): own times are the maximum over the four c0000 pilots; then R5b/tmax.json; then 30 s for
  untimed modules; then the fuzz floors.
  - Worst chunk: c0011, 1901 s (fork) and 1904 s (head). × 2.1 = 3992 s and 3998 s, in 3600–5400 s and below
    5400 / 1.2, so 01:30:00 (as frozen).
  - c0000 is now 532 s (slower nodes). The race trio is in c0001.
- Full requests, written with `b5_request_part.sh` (KIND=full) from the units2 freezes; config hashes equal the
  pilots':

| Request | Campaign | Chunks | Commit | Config hash | Resources |
|---|---|---|---|---|---|
| DOM-7-units-fork2-25 | units-fork2 | c0001-c0039 | 30259f662 | b266d63dc781 | 1 CPU, 2000 MB, 01:30:00, throttle 12 |
| DOM-7-units-head2-26 | units-head2 | c0001-c0039 | b15babc0f | e3c4915edfdc | same |

### Step-9 requests (2026-12-19, at the step-9 code commit f3fc539c9)
Prepared with block 5 and `add_exclude_wn11.sh` (8-node exclude list, check-config, re-freeze) through
`$HUB/.hepstats/DOM-7/prep.sh`. Block 5's own requests 27 and 29 are superseded.

| Request | Campaign | Kind | Commit | Content | Resources |
|---|---|---|---|---|---|
| DOM-7-static-head2-28 | static-head2 | full (check) | f3fc539c9 | `--layout static --shards 1 --jobs 2` | 8 CPU, 16000 MB, 02:00:00 |
| DOM-7-units-head3-30 | units-head3 | pilot (c0000 of 40) | f3fc539c9 | 800 modules, chunks of 20, throttle 12 | 1 CPU, 2000 MB, 01:00:00 |

- Module list: the own copy of `modlist2.py` rerun at f3fc539c9 (`$HUB/.hepstats/DOM-7/modlist3.tsv`) gives the same
  801 modules as before: units-head.list (800) plus test_batch_privacy, which runs alone. Step 9 adds no new test
  module; the new tests are in test_point_source.
- Chunking and sizing (2026-12-18 ruling), by `chunker.py` on `tmax-own3.json` from `own_times.py`:
  - DOM-7's own times are the largest "Ran ... in T s" per module. They come from the c0000 pilots of units-fork,
    units-head, units-fork2 and units-head2, and from every chunk of the units-head2 full. That covers all 800
    modules; the task tmax.json (`$HUB/.hepstats/R5b/tmax.json`) is only the fallback, and no module is untimed.
  - Fuzz floors: scripts_a 181 s and scripts_b 132 s.
  - The race trio (test_constant_literals, test_check_layering, test_g4sim_digi_packaging_scan) is together in
    c0001.
  - The worst chunk is c0000, the pilot, at 314 s. × 2.1 = 660 s, and × 1.2 margin = 792 s, under the 3600 s step,
    so the time limit is 01:00:00.
  - Measured walls of the units2 fulls agree: at most 526 s (head2) and 542 s (fork2), both c0000. MaxRSS is at
    most 1127 MB, under 2000 MB.
- units-fork2 stays the FORK side of the comparison. No FORK campaign is rerun.
- After the pilot: a full request for c0001–c0039 through `b5_request_part.sh` (KIND=full), with block 5 not rerun
  on the submitted campaign.

### Step-9 collection and new requests (2026-12-19)
- Approved and completed:
  - static-head2 (request 28): job 8547943 on hpa-wn05, 10:27, ended 00:23:34Z. COMPLETED, exit 0, one attempt,
    MaxRSS 2648 MB.
  - units-head3 c0000 (request 30): job 8548825 on hpa-wn18, 8:52, ended 00:37:11Z. COMPLETED, exit 0, one
    attempt, MaxRSS 350 MB.
  - No NUL byte in the records, outputs or submissions of either campaign.
  - Drain windows (2-h rule) close at 02:23:34Z and 02:37:11Z.
- static-head2 (f3fc539c9): 31 pass, 0 fail, 2 skip.
  - It is check by check equal to static-head (b15babc0f).
  - Against static-fork (30259f662), the only difference is `reference_inventory`: it fails at FORK, where the
    inventory is stale, and passes at HEAD, where it is regenerated. The two skips are the same on all three.
- units-head3 c0000: 20/20 modules OK. Each module has the same test count and status as in units-fork2 (the FORK
  side) and in units-head2. No module failed or lacked a "Ran" line, and there was no font error.
  - The slowest module, test_momentum_scale_fit (61 tests), took 509 s on hpa-wn18. Its earlier runs took 237–314 s,
    so this is node speed.
  - Resized with these times and the units-fork2 full logs added (`own_times4.py`, `tmax-own4.json`): the worst chunk
    is c0000 at 509 s, × 2.1 = 1070 s, × 1.2 = 1284 s. The worst full chunk is c0002 at 310 s. The 01:00:00 limit
    holds. As the approver said, adding the fork2 logs changes nothing.
- New requests:
  - DOM-7-units-head3-31: the full c0001–c0039, written through `b5_request_part.sh` (KIND=full) on the existing
    freeze. Config d3c8cda7…, the same as the pilot's; bundle 738184b5…; 1 CPU, 2000 MB, 01:00:00; 81 core-hours.
    Block 5 was not rerun.
  - DOM-7-batch-privacy-head2-33: a single-chunk pilot of tests.adapters.test_batch_privacy at f3fc539c9. The
    approver asked for it because the step-9 commit changes files this whole-tree scanner reads. It was prepared
    with block 5 and `add_exclude_wn11.sh` (block 5's own request 32 is superseded); 1 CPU, 2000 MB, 01:00:00.

### Step-9 final comparison (2026-12-19)
- Approved and completed:
  - units-head3 full (request 31): job 8549588, 39/39 chunks on hpa-wn05, wn14, wn15, wn17, wn18, wn19, wn20, wn21
    and wn22, last end 01:15:38Z.
  - batch-privacy-head2 (request 33): job 8550555 on hpa-wn18, end 01:22:16Z.
  - All 41 chunks are COMPLETED with exit 0 after one attempt each, with no NUL byte in the records, outputs or
    submissions.
  - The slowest units chunk is c0006 at 900 s, under the 3600 s limit. MaxRSS is at most 1247 MB (units) and 390 MB
    (batch privacy).
- units-head3 (f3fc539c9, all 40 chunks) against units-fork2 (30259f662), module by module:
  - HEAD has 800 modules and 14,156 tests, 799 OK. FORK has 799 modules and 14,118 tests, 796 OK. Every module has
    a "Ran" line, and there is no font error.
  - The only differences are the expected ones:
    - test_point_source exists only at HEAD (c0018, 38 OK);
    - test_reference_inventory and test_reference_soft_budget FAIL at FORK only (stale inventory) and are OK at HEAD.
  - skills.hep-computing.assets.event-display.test_page runs 0 tests on both sides (known).
  - The race trio is in c0001 and OK: test_constant_literals 3, test_check_layering 28,
    test_g4sim_digi_packaging_scan 3.
  - HEAD has 13 more tests than units-head2 (14,143), all of them the new ReviewFindings tests.
- batch-privacy-head2 (f3fc539c9): tests.adapters.test_batch_privacy ran 4 tests, OK, in 289 s. It equals
  batch-privacy-fork (4 OK, 227 s) and batch-privacy-head (4 OK, 227 s).
- Drain windows (2-h rule):
  - units-head3 c0000 (hpa-wn18) closes at 02:37:11Z. The approver's condition: if hpa-wn18 is drained before then,
    c0000 is suspect. At 01:25Z, `sinfo` showed hpa-wn18 "mixed" with no drain reason. The orchestrator rechecks
    at merge.
  - static-head2 closes at 02:23:34Z, the units-head3 full at 03:15:38Z, and batch-privacy-head2 (hpa-wn18) at
    03:22:16Z.
- Step-9 campaigns to close (complete): static-head2, units-head3 and batch-privacy-head2. Their run worktrees,
  $HUB/run-DOM-7-{static-head2, units-head3, batch-privacy-head2}, can be removed at the orchestrator's choice, in
  addition to the earlier list below (Campaigns to close).

## Study results (2026-12-18)
- Collection:
  - fixed-ts: job 8534650 (17 chunks on hpa-wn05, last end 18:21:45Z) plus the pilot c0000 (job 8533129).
  - scan-null: job 8534898 (34 chunks on hpa-wn05; c0027-c0031 on hpa-wn19, ended 18:57Z; last end 19:04:01Z) plus
    the pilot c0000 (job 8533324).
  - All chunks are COMPLETED with exit 0, one attempt each, and contiguous over [0, 360000) and [0, 80000). There are
    no NUL bytes in the records, outputs or submissions.
  - The orchestrator's merged files are complete (18/18 and 40/40 chunks, no problems). My own sums of the chunk
    outputs equal them.
  - MaxRSS is at most 54 MB and 113 MB. The slowest chunks took 4:19 and 11:44.
- Verdicts, run with `ps_studies.py verdict` from the run worktrees at b15babc0f. The prereg and script sha256 equal
  the committed ones (5f6ed9f5…, ac14f197…, b68ec025…). Outputs are in `$HUB/.hepstats/DOM-7/fixed_ts.verdict.json`
  and `scan_null.verdict.json`.
  - fixed_ts: **pass**. 0 failed of 360000.
    - P(TS >= u) against the mixture: 0.094425 / 0.1 (|Δ| 0.00558 <= bound 0.01533), 0.0092056 / 0.01 (0.00079 <=
      0.00222) and 0.00086944 / 0.001 (0.00013 <= 0.00029).
    - The Wilks control (0.2 / 0.02 / 0.002) is rejected at all three thresholds. The power condition is met.
    - Reported: P(TS > 0) = 0.4863.
  - scan_null: **pass**. 0 failed toys and scrambles.
    - Scrambles against toys: 0.081 / 0.077875 (|Δ| 0.0031 <= 0.0149), 0.024325 / 0.0222625 (0.0021 <= 0.0057) and
      0.0091125 / 0.0092 (0.00009 <= 0.0029).
    - The mixture control is rejected at all three thresholds. The power condition is met.
    - Reported: trial factors 153, 175 and 203.
  - The decision rules were applied as preregistered. Nothing was changed after the fact.
- Drain windows (2-h rule): fixed-ts until 20:21:45Z; scan-null until 21:04:01Z (hpa-wn19 until 20:57:18Z). At
  19:13Z, `sinfo -R` showed no drain on hpa-wn05 or hpa-wn19. The orchestrator rechecks after the windows close.
- Appended VALIDATION HEPSTATS-DOM7, and updated the capability-matrix Point sources row to say that both studies
  passed.

- Campaign seed disclosure (review S6): every DOM-7 campaign ran with the batch manifest seed 1, which gives chunk
  seeds 100003 and up. The study streams do not use it. `ps_studies.py` draws every toy, scramble and observed sky
  from default_rng(toy_seed(base, i)) with the preregistered bases, so the outcome does not depend on the manifest
  seed.
- Finding (review N4): the fixed_ts toy tails are 5.6%, 7.9% and 13% below the mixture, and P(TS > 0) = 0.4863 is 16
  standard errors below 1/2. The reference is conservative at b_eff about 105 in this configuration. The
  preregistered rule passes within tau.
- B1 and B2 did not touch either study (Independent review).

### Campaigns to close
- Rejected and withdrawn, never submitted: DOM-7-units-fork-17 and DOM-7-units-head-18. Their campaigns units-fork and
  units-head are closed with only their c0000 pilots, which are kept as evidence.
- Complete and ready to close: static-fork, static-head, batch-privacy-fork, batch-privacy-head, fixed-ts,
  scan-null, units-fork2 and units-head2.
- Run worktrees to remove at the orchestrator's choice: $HUB/run-DOM-7-{static-fork, static-head, batch-privacy-fork,
  batch-privacy-head, units-fork, units-head, fixed-ts, scan-null, units-fork2, units-head2}.
- Drain windows (2-h rule): close by 22:36:20Z (units-head2, last end 20:36:20Z). units-fork2 closes at 22:11:46Z.
  The orchestrator reported 21:28Z and 22:34Z clean.

## Open issues
0. Step 9 (2026-12-18):
   - N5 is not addressed: scan_null tests scrambling against toys with a correct background model on the map path
     only. Background mis-specification and the data-driven declination background (`data-dec`) have no
     acceptance study. A follow-up study would need a new preregistration.
   - The condition id is `toy-failure-rate`, not the literal `toy-failures` of the ruling (see Dispositions). The
     orchestrator can confirm it or ask for the rename.
1. Preregistration approval (A4 #5): granted (approver, recorded by the orchestrator, 2026-12-18).
2. `core/naming/data/hep-abbreviations.json` gains `ra` and `psf`, appended next to `ir`. They are experiment-neutral
   abbreviations, used in the CLI flags `--source-ra-deg`, `--ra-column` and `--psf-sigma-deg`. If an append to core
   vocabulary data is not covered by Q4, the alternatives are:
   (a) rename the flags (`--source-right-ascension-deg`, …), which is longer and unlike astroparticle usage;
   (b) a naming waiver.
   Recommendation: keep the append. Resolved: the orchestrator confirmed it under Q4 (append only), 2026-12-18.
3. Pre-existing at FORK, not from this package: mypy reports `core/stats/matrix_element.py:467` "Module has no
   attribute design" (MOD-8 code).
4. Running DOM-2's `$HUB/.hepstats/DOM-2/modlist2.py` in place overwrote its side outputs
   `modlist2.excluded.tsv` and `modlist2.readers.tsv` in `$HUB/.hepstats/DOM-2/`. DOM-2 is merged; these are scratch
   files that DOM-2's own later runs had already rewritten. DOM-7 now uses its own copy.
5. The README helper count (seventy-five) and core-stats-commands section 50 are set at merge.
