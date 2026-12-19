# DOM-5 Low-background and rare-event searches

- Spec: Part B §6.8 DOM-5 (P3; dependencies INF-1 and UNC-4, both merged; coordination: hep-measurement, reference
  overlap). Rules: §2, §3 (applicability, ledger, guards, vocabularies), §4 R1 (agreement and approximation rules) and
  R2, §5, §7.1-§7.4, §8.
- Branch / FORK: hepstats/dom-5 / bf9f6f7c68d79d196e0c4d833dc76b6482bf5e96 (main after PR #483).
- Status: done-ready-for-review (step 8 ahead). Every request has ended (all tasks COMPLETED, exit 0). The study
  `yellin_coverage` ran in full and its preregistered verdict is **fail** (10 of 12 tests pass: all 8 coverage tests
  and both median tests; the 2 agreement tests at negligible background fail; VALIDATION HEPSTATS-DOM5). Static-head
  fails `naming` on the study script (6 findings). Units FORK = HEAD apart from the two new modules and one
  seed-dependent failure of `test_g4sim_digi_fuzz` that reproduces at FORK. The preregistration was approved on
  2026-12-17 (progress e57228e5a, sha256 a4fc0414...d484) and is unchanged.

## Current state check
- Search commands (worktree at FORK): `grep -rl -i -E 'yellin|maximum gap|optimum interval|rolke|neutrino fog|discovery
  limit'` over the plugin (.py, .md, .json; docs/dev, CHANGELOG, VALIDATION and the reference inventory excluded).
  Hits: `skills/hep-statistics/references/inference-recipes.md` line 38 (a Rolke-Lopez-Conrad paragraph, guidance only)
  and `docs/evidence/statistics/sources.json` (the Rolke paper's source entry). No tool implements Yellin's methods,
  the Rolke interval, a discovery limit for rare-event counting beyond UNC-4's general functions, or the neutrino fog.
- Read: hep-measurement's `rare-event-and-neutrino-measurements.md` (6972 B; it already says that the statistics of
  low counts, limits and discovery claims belong to hep-statistics), `counting_reference.py`, hep-theory's
  `dm_direct_rate.py` (its output format), `astroparticle-statistics.md`, `inference-recipes.md`, and the engines used:
  `core/stats/intervals.py` (Problem, Run, run_profile, run_neyman), `applicability.py`, `model_spec.py`,
  `toy_ensemble.toy_seed`, `expected_bands.py` (`_discovery_potential`) and `sensitivity_and_gof.py` (`z_asimov`).
- Findings match the spec's "Current state": Yellin's maximum gap and optimum interval, a Rolke tool and the neutrino
  fog are missing; the general FC/CLs/profile constructions (INF-1) and the discovery definitions (UNC-4) exist. No
  other package has a rare-event tool in progress.

## Scope
- (a) as specified. One tool, `rare_event_limits.py`, with six operations: `max-gap`, `optimum-interval`, `calibrate`,
  `rolke`, `discovery`, `neutrino-fog`.
- Ownership (spec option, under Q4 appends and links): hep-statistics owns the statistics. A three-line pointer was
  added to hep-measurement's `rare-event-and-neutrino-measurements.md` as a new paragraph before its `## Sources`
  heading (no existing sentence changed); it matches the sentence already in that reference's introduction. No
  in-place change to another skill's file, no code change there, no script moved (no A4 #2 or R5b question).
- Not covered: a spectral (energy-shape) likelihood for the neutrino fog (counting only, stated in the output and the
  reference), the p_max variant of Yellin's Appendix C, and values shown only in the paper's figures (open issue 1).

## Design
- Files: `skills/hep-statistics/scripts/rare_event_limits.py` (standard library; `optimum-interval` and `calibrate`
  need NumPy, without it exit 3), `skills/hep-statistics/assets/rare_event_limits_cmax.json` (the registered
  calibration), `contracts/tool_contracts/rare_event_limits.json` (1.2.0, six operations), the regenerated
  `core/stats/applicability_table.json`, tests `tests/skills/hep_statistics/test_rare_event_limits.py` and
  `test_rare_event_limits_study.py`, and the study `docs/dev/hep-statistics-plan/studies/DOM-5/yellin_coverage.py` with
  `yellin_coverage.prereg.json`. Registrations: CHANGELOG Unreleased, LATER_CONTRACTS, MISSING_FILE_ARGS,
  `skill_scripts.json`, the capability matrix (one row and six declaration rows), capability-map item DOM-5 of
  `fits-and-limits`, the README (sixty-seven helpers, the asset row), `skill-scripts.md`, `core-stats-commands.md`
  section 42, the hep-measurement pointer, and the reference inventory.
- Events and spectrum. Events map to u = F(E), the cumulative fraction of the declared piecewise-linear signal
  spectrum over the window (exact integral of the linear pieces). The spectrum is a table or hep-theory's
  `dm_direct_rate.py` output with an exposure; then signal_per_unit = total rate x exposure / sigma_n, and the limit is
  also given on sigma_n. Every event must lie in the window (`events-inside-window` rejects).
- `max-gap`: the largest gap in u (edges included), x = mu g, and the limit solves C0(x, mu) = CL by bisection with
  Yellin's closed form (Eq. 2). With no events the limit is -ln(1 - CL).
- `optimum-interval`: for every n the largest interval with at most n events; C_n(l, mu) is the empirical CDF of the
  largest such interval in toy set A and C_max-bar(CL, mu) the CL quantile of C_max in an independent set B, both
  computed at each value of a fixed grid of mu (0.5 to 51.65: step 0.05 below 5, factor 1.03 above; 170 values) with
  numpy default_rng(toy_seed(202669599, 2j)) and (2j + 1), 20000 toys each. mu is excluded when C_max_obs > C_max-bar.
  The limit is the first excluded grid value; the interpolated value is printed beside it (an earlier version
  interpolated and gave 2.25 for no events, below the exact 2.303: anticonservative, fixed by this rule and the finer
  grid). The registered table (`assets/rare_event_limits_cmax.json`, CL 0.9 and 0.95, with the order-statistic
  interval of each quantile) is recomputed lazily at the grid values a run visits and compared within 1e-12
  (`calibration-table-match` fails otherwise); the calibration error sqrt(CL (1 - CL) / 20000) = 0.0021 at 90% is
  printed. A limit outside the grid is rejected (`limit-inside-grid`). Generating the table took 35 CPU-s and 808 MB.
- `rolke`: an opaque `model-spec/1` model with parameters s (POI, s >= 0), b and e (fixed when known), blocks for the
  main count and the auxiliary measurements (OFF count Pois(tau b) or Gaussian; binomial or Gaussian efficiency). The
  interval {s >= 0 : 2 (NLL_p(s) - NLL_p(s-hat)) <= z^2} uses the engine's bounded fits (a `DomainRun` subclass of
  `intervals.Run`, the DOM-6 pattern). `asymptotic-counts` (min expected count >= 10 `[Proposal]`) calibrates: with
  `--toys` the engine's `run_neyman` Feldman-Cousins construction on the same model replaces the asymptotic interval
  (`method_switched_to`, the engine's ledger merged); without toys the run is incomplete and the asymptotic interval is
  printed under `not_used.rolke_asymptotic`.
- `discovery` and `neutrino-fog` use UNC-4's functions only: the exact known-background tail
  (`expected_bands._discovery_potential`) or, with sigma_b, the median Asimov signal (`sensitivity_and_gof.z_asimov`);
  other powers with sigma_b are rejected. The fog computes sigma_DL(exposure) and n = -(d ln sigma_DL / d ln E)^-1 by
  central differences; below b = 10 the Asimov form is replaced by the exact tail and the change is reported.
- Design deviations (recorded for review): (1) Yellin's statistics are computed in this L5 tool, because no engine
  provides them (G4 asks for thin domain packages); they are self-contained and small. (2) `DomainRun` subclasses
  `intervals.Run` and uses its private bounded fit, as DOM-6 did. (3) The optimum-interval limit is the first excluded
  grid value, not an interpolation (conservative by at most one grid step). (4) The calibration is an asset file
  checked at run time, so a NumPy or generator change that alters the toys is detected as a failure.

## Verification
- Tests (`tests/skills/hep_statistics/test_rare_event_limits.py`, 33 tests (28 at cc351b0bb plus the 5 `YellinPaper`
  tests added after reading the paper, open issue 1), 35 s at cc351b0bb with lrun on the login node, NumPy
  present):
  - Oracles: C0 with no events (1 - e^-mu), its limits and monotonicity; C0 against a NumPy Monte Carlo of the largest
    gap (3 x 20000 data sets, within 4 sigma); the zero-event maximum-gap limit -ln(1 - CL) to 1e-9; the spectrum CDF
    against hand integrals; `dm_direct_rate` input; the registered table equals the recomputation at six grid values
    of both CLs; the optimum interval with no events between 2.30 and 2.6; the Rolke known-b endpoints against the
    closed form 2[(s + b) - n ln(s + b) - (n - n ln n)] = z^2 (1e-4); discovery equal to UNC-4's functions (exact
    tail, and Z_A = 3 at the returned signal); the three fog regimes (n about 1, about 2, above 2.5 with a 10%
    background uncertainty).
  - Negatives: an event outside the window, a missing spectrum, an uncovered window, a zero spectrum, unsorted nodes,
    NaN, bad JSON, a reversed window, CL 1.5, b = 0, five bad `rolke` option sets, power 0.9 with sigma_b, decreasing
    exposures; NumPy missing gives incomplete; a tampered table gives failed; low-count `rolke` without toys gives
    exit 3 with the asymptotic interval under `not_used`.
  - Ledger: max-gap output to `result_artifact.build` (the ledger equals the extension's); declarations equal the
    contract per operation; `--help` without NumPy; `rolke` with toys carries the engine's neyman conditions.
  - Metamorphic and property: an affine change of the energy variable with the Jacobian-transformed spectrum leaves u
    and the limit unchanged; adding an event never lowers the maximum-gap limit (60 random sets); the limit rises with
    CL; a 300-toy maximum-gap coverage smoke at mu = 5 (not the acceptance criterion).
  - Fix during testing: the property test first asserted that an added event never raises the limit; that is the
    wrong direction (a shorter largest gap is evidence for more signal), so the test was corrected, not the tool.
- Study test (`test_rare_event_limits_study.py`, 10 tests, 13 s): the committed preregistration's consistency, bad
  preregistrations refused, every key in every chunk, chunk additivity, complete counts, the sampler against the
  spectrum CDF, q = 0 above the best fit, and the verdict rules on hand-made counts (pass, undercoverage fails, no
  estimate counts as not covering, too many failures inconclusive, a median below the reference fails). Seeds 999/998.
- Static checks on the login node with lrun, on the tree committed as cc351b0bb:
  - ruff (core, contracts and the new files) is clean; mypy (222 files) finds no issues.
  - check_wiring `--since FORK` (no new gaps), check_layering (no violations), check_instruction_text (17 rules, no
    findings), `contracts/tool_contract.py` on the new contract (pass), `capability_map --check`,
    `reference_inventory --check` (pass; only the existing size warnings), `skill_scripts --check` and
    `insert_interpreter_guard --check` (0 changed) pass.
  - `test_reconstruction_old_recipes` (4 OK) and `test_applicability_contracts` (21 OK) pass.
  - check_naming `--base BASE_COMMIT` timed out at 600 s on the busy login node (other packages held the lrun slots);
    it is part of the static campaigns below (static-fork and static-head), which decide it.
  - No removed lines against FORK in CHANGELOG.md or docs/dev; the hep-measurement change adds lines only.
- Targeted modules (brief rule): `$HUB/.hepstats/T2/modlist2.py`, copied to `$HUB/.hepstats/DOM-5/`, run on
  FORK..cc351b0bb with the fixed list `$HUB/.hepstats/T2/fixed.list` and empty extra and earlier lists: 772 modules
  (`modlist2.tsv`).
  - By class: class1 37, class2 685 (the closure of applicability.py, because the table was regenerated, with
    `tests.core.test_intervals_studies`), class3 glob 33, iterates-skills 4, fixed 4, help-runner 9. Against DOM-6's
    list: the two DOM-6 modules are absent, the two new DOM-5 modules and `tests.skills.hep_measurement.test_rare_event_m10`
    (class 1, it reads the changed hep-measurement reference) are added.
  - `tests.adapters.test_batch_privacy` runs alone, in the batch-privacy campaigns. units-head has 771 modules and
    units-fork 769 (without the two new modules).
  - 176 modules are excluded (`modlist2.excluded.tsv`): 68 registered-profile tests, covered by the static
    campaigns' profile-tests check, and 108 with no edge. Every no-edge module was grepped for the changed file stems
    and for import_module, run_path, spec_from_file_location and run_module (`excluded_dyn.txt`): one hit,
    `test_calo_scenarios` importing the unchanged `t08_scenarios`.
  - Chunks: 34 of 23 on each side, ordered by `order_max.py` with DOM-6's per-module MAX table (`tmax.json`; new
    modules 30 s): worst estimated chunk 1435 s, one slow module per chunk at most.

## Preregistrations
- `docs/dev/hep-statistics-plan/studies/DOM-5/yellin_coverage.prereg.json` (commit 707513b86, code 33dc21362).
  Approved by the orchestrator 2026-12-17 (progress e57228e5a). Twelve tests: coverage of max-gap and optimum interval at mu_true 3 and 10 with known
  background 0 and 10 (N = 2000 each; bounds 0.8823 and 0.8814 at z_(1-0.05/12) = 2.638, sigma_cal 0.0021 for the
  optimum interval); median_Yellin >= median_PL - z sigma_comb at b = 10 (N = 1000) against a Neyman-calibrated
  unbinned likelihood ratio with the known background (2000 toys per grid value); the R1 agreement at b = 0.01
  (N = 1000; tau 0 for max-gap, one grid step for the optimum interval; power condition at 10% of the median).
  Denominator ruling (a); failed items bound the medians. Seeds 202669501 and 202669502 (study) and 202669599 (the
  tool's calibration), scanned disjoint on all 83 branches. 10000 items in 50 chunks of 200.
- Disclosure: the timing micro-benchmark on seeds 999/998 printed its counts (against the 2026-12-10 rule); they are
  listed in the preregistration's `disclosure`. They were 14 scratch items and set no tolerance.

## Batch runs
- Study peak memory (orchestrator ruling progress cfd1c5ea8, extending the short-pilot memory ruling): on the login
  node with lrun, one full chunk of 200 items of every configuration, from the run worktree at cc351b0bb, with a
  temporary copy of the approved preregistration that differs only in `seed` 997 and `pl_seed` 996 (outside every
  stream), measured with getrusage(RUSAGE_CHILDREN) around
  `python3 yellin_coverage.py run --prereg $HUB/.hepstats/tmp/DOM-5/mem/mem.prereg.json --start S --stop S+200 --out F`;
  each output was deleted unread (`rm -f`), only the wrapper's line was printed:

  | chunk type | items | wall | CPU | peak RSS |
  |---|---|---|---|---|
  | A (mu 3, b 0) | 0-199 | 18.3 s | 14.0 s | 397 MB |
  | B (mu 10, b 0) | 2000-2199 | 23.1 s | 22.9 s | 572 MB |
  | C (mu 3, b 10) | 4000-4199 | 22.0 s | 21.8 s | 582 MB |
  | D (mu 10, b 10) | 6000-6199 | 27.4 s | 27.2 s | 681 MB |
  | E (b 10, reference) | 8000-8199 | 34.9 s | 34.2 s | 500 MB |
  | F (b 0.01, reference) | 9000-9199 | 10.7 s | 10.5 s | 142 MB |

  The largest peak is 681 MB (D), below the 808 MB of the full-grid calibration, which is the floor; the full
  request's memory will be sized from max(681, 808) MB with margin, written only after the pilot completes. Every
  chunk is far inside 1 h. Commands and numbers: `$HUB/.hepstats/tmp/DOM-5/mem/peaks.txt`.
- Units full requests: 1:30:00, not 1:00:00 (approver's note: 35 modules are absent from `tmax.json`, and
  `test_cli_input_fuzz_scripts_a`/`_b` take up to 181 s and 132 s, so the worst chunk is about 1584 s, 3326 s at the
  2.1 node factor).

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-5-static-fork-2 | full | bf9f6f7c6 | static-fork (check, static layout; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config a26641e4f700, bundle 678ff1b1c17a; cap 48 core-hours | submitted (by the orchestrator) | 8486737 | COMPLETED, exit 0 (hpa-wn19, end 04:20:34Z, 498 s, 1835 MB) | 1.11 | complete (1 of 1) | 31 pass, 2 skip |
| DOM-5-static-head-4 | full | cc351b0bb | static-head (same); 8-node exclusion; config 31c115dee062, bundle 67c7a91c388c; cap 48 core-hours | submitted (by the orchestrator) | 8487457 | COMPLETED, exit 0 (hpa-wn05, end 04:50:35Z, 533 s, 2512 MB) | 1.18 | complete (1 of 1) | 30 pass, 2 skip, 1 fail (naming: 6 findings in yellin_coverage.py); all else equal to FORK |
| DOM-5-batch-privacy-fork-6 | pilot (single chunk, own pilot) | bf9f6f7c6 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config 83bc183865e2, bundle f1f2c5635f9b; cap 3 core-hours | submitted (by the orchestrator) | 8488172 | COMPLETED, exit 0 (hpa-wn19, end 05:12:45Z, 275 s, 383 MB) | 0.08 | complete (1 of 1) | 1 module ok |
| DOM-5-batch-privacy-head-8 | pilot (single chunk, own pilot) | cc351b0bb | batch-privacy-head (same); 8-node exclusion; config 0fd02e0c1f6a, bundle eb161f7f9bc0; cap 3 core-hours | submitted (by the orchestrator) | 8489061 | COMPLETED, exit 0 (hpa-wn19, end 05:29:47Z, 277 s, 386 MB) | 0.08 | complete (1 of 1) | 1 module ok; equal to FORK |
| DOM-5-units-fork-10 | pilot (c0000 of 34) | bf9f6f7c6 | units-fork (769 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1435 s; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config a2412503bb5e, bundle c5243874377c; cap 69 core-hours | submitted (by the orchestrator, 03:34Z) | 8485431 | COMPLETED, exit 0 (hpa-wn19, 03:34:11-03:40:29Z, 381 s, 137 MB) | 0.11 | pilot only | c0000: 23 of 23 ok |
| DOM-5-units-head-12 | pilot (c0000 of 34) | cc351b0bb | units-head (771 modules, 34 chunks of 23, throttle 12); 8-node exclusion; config 0af9bcd71d95, bundle d30f9393f95c; cap 69 core-hours | submitted (by the orchestrator, 03:56Z) | 8486408 | COMPLETED, exit 0 (hpa-wn19, 03:56:54-04:03:25Z, 393 s, 133 MB) | 0.11 | pilot only | c0000: 23 of 23 ok |
| DOM-5-yellin-coverage-14 | pilot (c0000 of 50, items 0-199, configuration A) | cc351b0bb | yellin-coverage (study, 10000 items, 50 chunks of 200, seed 202669501; 1 CPU, 2000 MB, 1 h, throttle 10); 8-node exclusion; config 7a4117b9d132, bundle 2e02e8ecf14a; cap 101 core-hours | rejected 2026-12-17 (item 5: c0000 runs about 14 s, under the 15 s MaxRSS rule, and does not represent the B/D and E/F chunks) | | | | | |
| DOM-5-yellin-coverage-16 | pilot (c0000 of 50, re-issued after the peak-RSS measurements) | cc351b0bb | yellin-coverage (same config 7a4117b9d132 and bundle 2e02e8ecf14a as -14; 1 CPU, 2000 MB, 1 h, throttle 10); 8-node exclusion; cap 101 core-hours | submitted (by the orchestrator, 03:40Z) | 8485670 | COMPLETED, exit 0 (hpa-wn19, 03:40:50-03:41:00Z, 12 s; sacct MaxRSS 1.2 MB, not sampled in 12 s: memory from the login measurements) | 0.003 | pilot only | c0000: 200 items, all 15636 keys present (equal to the script's empty key set); outcomes not read before the campaign is complete |
| DOM-5-units-fork-18 | full (c0001-c0033) | bf9f6f7c6 | units-fork (same list and bundle c5243874377c as the pilot; 1 CPU, 2000 MB, 1:30:00, throttle 12); 8-node exclusion; config 2e8850d4f268; cap 104 core-hours | submitted (by the orchestrator) | 8488490 | COMPLETED, exit 0, 33 tasks (hpa-wn05 8, wn19 23, wn22 2 with the pilot; last end 05:31:44Z; longest chunk 594 s, 490 MB) | 2.62 (all 34 chunks) | complete (34 of 34 with the pilot) | 769 modules: 768 OK, 1 no tests (event-display test_page) |
| DOM-5-units-head-20 | full (c0001-c0033) | cc351b0bb | units-head (same list and bundle d30f9393f95c as the pilot; 1 CPU, 2000 MB, 1:30:00, throttle 12); 8-node exclusion; config 471323fe0c7e; cap 104 core-hours | submitted (by the orchestrator) | 8489399 | COMPLETED, exit 0, 33 tasks (hpa-wn05 26, wn22 7; last end 05:57:41Z; longest chunk 495 s, 717 MB) | 2.52 (all 34 chunks) | complete (34 of 34 with the pilot) | 771 modules: 769 OK, 1 no tests (test_page), 1 failed (test_g4sim_digi_fuzz, seed-dependent, fails at FORK with the same seed) |
| DOM-5-yellin-coverage-22 | full (c0001-c0049) | cc351b0bb | yellin-coverage (same bundle 2e02e8ecf14a as the pilot; 1 CPU, 1500 MB, 0:30:00, throttle 10); 8-node exclusion; config 132f6a78845e; cap 51 core-hours | submitted (by the orchestrator) | 8487571 | COMPLETED, exit 0, 49 tasks (hpa-wn05; last end 04:53:47Z; longest chunk 32 s, 655 MB) | 0.31 (all 50 chunks) | complete (50 of 50 with the pilot; items 0-9999 contiguous) | fail (10 of 12; the two agreement tests at b = 0.01 fail) |

- Resources of the full requests (written after the pilots completed).
  - Units, by the phase-4 sizing rule (brief-common): per-module time = max(tmax.json, every measured "Ran ... in"
    time of the two pilots, 181 s and 132 s for `test_cli_input_fuzz_scripts_a`/`_b`, 60 s and 20 s for the two new
    modules; 30 s for the other modules missing from tmax.json: 35 at FORK, 37 at HEAD), summed per chunk of the frozen
    order. Worst chunk 1575 s (FORK, c0016) and 1584 s (HEAD, c0001); x 2.1 = 3308 s and 3326 s, within 1.2x of
    1:00:00, so 1:30:00 (5400 s, 1.6x). Memory stays 2000 MB (15x the pilots' 137 MB and 133 MB).
  - Study: the pilot chunk (configuration A) took 12 s on hpa-wn19 against 18.3 s on the login node; the slowest
    login chunk was E at 34.9 s, so every chunk should end within about a minute: 0:30:00 leaves over 50x. Memory:
    sacct did not sample the 12 s pilot (1.2 MB); by the extended ruling (cfd1c5ea8) it is sized from max(681 MB login
    peak, 808 MB floor) = 808 MB with margin: 1500 MB (1.9x the floor, 2.2x the largest measured peak).
- Units pilots FORK against HEAD (c0000 only; the chunks hold different modules because the FORK list lacks the two
  new modules, so the module-by-module comparison waits for all chunks): 23 of 23 modules OK on each side; the 8
  modules in both pilot chunks have equal test counts and status; no NUL bytes, no "Failed to find font", every log
  has its "Ran" line (`$HUB/.hepstats/DOM-5/units-pilot-compare.txt`). Both chunks ran on hpa-wn19, exit 0,
  runner_error none.
- Static and batch-privacy FORK against HEAD: not yet comparable. At 04:24Z only static-fork-2 is in the submission
  ledger (running); static-head-4, batch-privacy-fork-6 and batch-privacy-head-8 have no submission yet.
- Evidence scope: these static and units runs are at cc351b0bb. HEAD has since moved (0997cb646: the YellinPaper
  tests, the citation ledger, docs). They are FORK-side and old-HEAD evidence; step 10 needs new HEAD-side static,
  units and batch-privacy campaigns at the final HEAD, prepared as pilots only after the review and its fixes (not
  prepared now). The study runs at cc351b0bb stay valid (tool, asset and study unchanged since).
- Nodes: `sinfo -R` at 04:24Z lists only hp-rtx6kp01 (not used). By ruling cfd1c5ea8 hpa-wn05 and -wn17 are back in
  service; a fast or I/O failure there counts as a site fault.
- Superseded before submission: the plain block-5 requests DOM-5-static-fork-1, -static-head-3, -batch-privacy-fork-5,
  -batch-privacy-head-7, -units-fork-9, -units-head-11 and -yellin-coverage-13 (replaced by the add_exclude_wn11
  requests, same bundles), DOM-5-yellin-coverage-15 (plain block-5 request of the re-issue, replaced by -16), and the plain full requests DOM-5-units-fork-17, -units-head-19 and -yellin-coverage-21 (replaced by -18, -20 and -22, same bundles). Run worktrees: `$HUB/run-DOM-5-<campaign>`. Resume file:
  `$HUB/.hepstats/jobs/DOM-5/resume.json`.
- Nodes: `sinfo -R` at 2026-12-17 01:29Z shows hpa-wn05, -wn10 and -wn17 drained (ceph_write_problem) and
  hp-rtx6kp01 (kill task failed); wn10 is in the exclusion list, wn05 and wn17 are unschedulable.
- Expected use: static about 1 core-hour each; units about 13.4 core-hours each side (48374 s and 48314 s
  estimated); study: the login timing (A9.6) gave 6 items of configuration A in 13 s, the per-chunk calibration
  warm-up included (at most about 2 s per item), so a chunk of 200 should take minutes; the reference chunks (c0040-c0049, configurations E and
  F) also build the reference construction (2000 toys per grid value, cached per chunk). The full request is sized
  from the pilot with a margin for those chunks.


## Results (2026-12-17, collected ~12:50Z)
- Record scan of every chunk (static 1+1, batch-privacy 1+1, units 34+34, study 50): exit 0, runner_error none,
  every output parses; no NUL bytes, no "Failed to find font"; every module log has its "Ran" line
  (`$HUB/.hepstats/DOM-5/records-scan.txt`).
- Static FORK against HEAD: the same 33 checks; only `naming` differs (FORK pass, HEAD fail). Its 6 new findings are
  all in `docs/dev/hep-statistics-plan/studies/DOM-5/yellin_coverage.py`: `pl_cache` (line 82), `pl_point` (127),
  `pl_limit` (145) ("pl" resolves in no vocabulary layer), `test` (290, generic), and `one` declared twice in
  `verdict` (308, 320). The local check_naming had timed out (Verification), so this was first seen here. Proposed
  fix (pure renames, no behaviour change): `pl_*` to `reference_cache`, `reference_point`, `reference_limit`, `test`
  to `test_spec`, the two `one` helpers to `median_bounds_check` and `agreement_bounds_check`. Not applied: it changes
  the study code after the approved preregistration and after the study ran; open issue 5.
- Units FORK against HEAD (all 34 chunks each, module by module from each module's log;
  `$HUB/.hepstats/DOM-5/units-compare.txt`): 769 modules at FORK and 771 at HEAD; status and test counts are equal for
  every common module except `tests.adapters.test_g4sim_digi_fuzz`. The two HEAD-only modules: `test_rare_event_limits`
  28 OK (39 s) and `test_rare_event_limits_study` 10 OK (7 s). `skills.hep-computing.assets.event-display.test_page`
  gives "NO TESTS RAN" on both sides (as in DOM-2, MOD-7, DOM-6).
  - `tests.adapters.test_g4sim_digi_fuzz` (class 2 through `contracts/design.py`): FAILED at HEAD (c0001, hpa-wn05)
    with its random seed 3386122464: one deliberate job (`lsb subnormal`, expected `both fail / signal-range`) gave
    `both succeed`. At FORK it passed with seed 3425770117. Rerun on the login node with
    `HEP_G4SIM_DIGI_FUZZ_SEED=3386122464` in the FORK run worktree (bf9f6f7c6) and the HEAD run worktree (cc351b0bb):
    it fails identically on both. So it is a seed-dependent defect of the fuzz test or of g4sim_digi, present at FORK,
    not caused by DOM-5. It is not one of the GATE-4 known items: `test_constant_literals` is OK on both sides (and
    `test_g4sim_digi_packaging_scan` is not in the list, so the race cannot occur), and `test_t04_evaluation_*` are OK.
    Recorded as not attributable to DOM-5 and not a known flake; open issue 6.
  - `tests.core.test_intervals_studies` 11 OK (1 skipped), `test_reconstruction_old_recipes` 4 OK,
    `tests.skills.hep_measurement.test_rare_event_m10` 4 OK, `test_cli_robustness` 10 OK on both sides.
- batch-privacy: OK on both sides.
- Study: chunk records cover items 0-9999 contiguously (50 chunks of 200); merged with `batch_campaign.py merge`
  (complete, 50 of 50). The `merged` object was extracted unchanged into `$HUB/.hepstats/DOM-5/yellin-coverage.counts.json`;
  the verdict ran from the run worktree at cc351b0bb with the preregistration sha256 a4fc0414...d484; output
  `$HUB/.hepstats/DOM-5/yellin-coverage.verdict.json`. No item gave no estimate (noest 0 in every configuration), so
  the ruling-(a) bounds coincide.
  - Coverage (bound 0.8823 max-gap, 0.8814 optimum interval): A 0.8960 / 0.9045, B 0.9090 / 0.9165, C 0.9990 /
    0.9995, D 0.9815 / 0.9900: 8 of 8 pass.
  - Medians at b = 10 (E): max-gap 11.81 and optimum interval 11.11 against the reference 3.99: 2 of 2 pass.
  - Agreement at b = 0.01 (F): max-gap 2.31 against 2.27 (|0.040| > 0.023) and optimum interval 2.35 against 2.27
    (|0.080| > 0.05 + 0.023): 2 of 2 fail; the power condition held.
  - Verdict: fail.
  - Post-hoc diagnosis (after the verdict; not part of it): in F nearly every data set is empty. Yellin's limit is
    then exactly 2.3026; the exact reference limit is -ln 0.1 - b = 2.2926. The reference's toy calibration for the F
    configuration (2000 toys per grid value, identical for every item) gives p(2.30) = 0.085 against the exact 0.0993,
    a 2.1-sigma binomial fluctuation, so every F reference limit came out at 2.26. That shared calibration error was
    left out of sigma_comb in the preregistration (the draft had a term for it, removed when the median comparison was
    rewritten before the preregistration was committed; my error). Against the exact reference the differences would
    be 0.010 and 0.057. The commands: `Setup.pl_point` for configuration 5 at grid values 2.10-2.40 with q_obs = 2 mu,
    run on the login node with lrun after the verdict.
- Capability grade set as the verdict allows: the row says the study failed its acceptance and which parts passed.
- Drain windows (2026-12-09 ruling; 2 h after each node's last chunk end): hpa-wn19 07:29:47Z (batch-privacy-head;
  units-fork 05:24:09Z), hpa-wn05 07:55:46Z (units-head; also units-fork 05:31:44Z, study 04:53:47Z, static-head
  04:50:35Z), hpa-wn22 07:57:41Z (units-head; units-fork 05:29:35Z). All closed. At 2026-12-17 12:51Z `sinfo -R` lists
  only hp-rtx6kp01, and `sacctmgr show event` since 03:00Z shows only the wn05, wn10 and wn17 drains ending at
  03:10:59Z (before any DOM-5 chunk started on wn05) and hpa-wn06 (07:27:51-07:36:52Z, excluded, unused). No chunk is
  suspect. wn05 is in service (ruling cfd1c5ea8).
- Use: about 7.9 core-hours in all (static 2.3, batch-privacy 0.16, units 5.14, study 0.31).

## Open issues
1. A4 #10/#6, resolved 2026-12-17: the user allowed reading Yellin, Phys. Rev. D 66, 032005 (2002), through the open
   copy arXiv:physics/0203002 only (progress eb97bcbbc). Done by the hep-citations route: arXiv API metadata (latest
   v2, DOI 10.1103/PhysRevD.66.032005) and the v2 source tarball (sha256 9e1a2071...), downloaded into a new folder
   `$HUB/.hepstats/tmp/DOM-5/sources/arxiv-physics-0203002/` with a generic client name; `upperlimit.tex` read in
   full as text, the EPS figures not opened. Ledger: `docs/dev/hep-statistics-plan/citations/DOM-5/sources.json`
   (S01, full-text) and `claims.json` (C01-C06). Finding: the paper gives no upper limit for a worked data set. What
   it states numerically was checked (test class `YellinPaper`, 5 tests): Eq. 2 as printed equals the tool's C0
   (1e-10); no mu below 2.3026 is excluded at 90% (zero-event max-gap limit 2.302585; random small data sets give
   optimum-interval limits >= 2.3026); Eq. B1 (C_max-bar(0.9, mu) = 0.9 for 2.3026 < mu < 3.890): registered values
   0.8967-0.9077 at the 31 grid values 2.35-3.85; Table I: the thresholds solved on the registered table differ from
   the paper's by -0.28 to +0.17 for n = 1-37 (largest relative 0.6%), each within one grid step, no systematic
   sign (n = 38, 39 lie above the grid). The tool agreed; no tool change. Not compared: values shown only in the
   figures, and Table II (p_max, not implemented).
2. A4 #5, resolved: the preregistration `yellin_coverage` was approved 2026-12-17 (progress e57228e5a).
4. HEAD after cc351b0bb: the `YellinPaper` tests, the claim ledger, the capability row, the CHANGELOG line and this
   record were committed after the HEAD-side campaigns' commit. The tool, its asset and the study are unchanged, so
   the study runs at cc351b0bb stay valid; the static and units runs at cc351b0bb become old-HEAD evidence, and a
   step-10 rerun at the new HEAD covers the changed test module and docs.
3. Merge collision: section 42 of `core-stats-commands.md` and the README helper count (sixty-seven) are also set by
   DOM-2, DOM-6, TST-4, DOM-1, MOD-8 and DOM-3; the final section number and count are set at merge.
5. Study `yellin_coverage` failed (the two agreement tests at negligible background). Options: (a) accept the result
   as it stands and keep the capability row as written (coverage and the medians against the reference are
   established, the agreement is not); (b) a new preregistration (A4 #5) with new seeds whose reference is the exact
   no-event limit or whose sigma_comb includes the reference's shared calibration error, run again; (c) both: (a) now,
   (b) later. Recommendation: (c). The `naming` findings in the study script (proposed renames above) need a decision
   too: renaming after the run changes no number but changes the approved script; recommendation: apply the renames as
   a separate commit with the new preregistration of (b), or add them to the naming known gaps if (a) only.
6. `tests.adapters.test_g4sim_digi_fuzz` fails with seed 3386122464 at FORK and HEAD (one deliberate "lsb subnormal"
   case succeeds): a pre-existing seed-dependent defect outside DOM-5, for the owner of g4sim_digi.


## Step 9 (2026-12-17, after the step-8 review)
The review (`$HUB/.hepstats/tmp/review-dom5/findings.md`; 3 blocking, 8 should-fix, 10 notes) found the FAIL
to follow exactly from the preregistration, and the failure to be a defect of that preregistration rather than of the
tool. The user decided: "New prereg, all 12 tests". The sections above are kept as written. Where this section corrects
them, this section holds.

Corrections to the sections above.
- The post-hoc diagnosis (Results) was wrong in size and in kind. The 2000-toy reference construction of F, simulated
  200,000 times by the reviewer, has mean 2.2753, median 2.2778 and sd 0.0484, so it is biased low by about 0.017
  against the exact 2.2926. The F reference limit 2.2605 lies at its 36th percentile: a typical draw, not a 2.1-sigma
  fluctuation. A correct sigma_comb = sqrt(0.0484^2 + 2 x 0.02^2 / 12) = 0.049 would give max-gap bound 0.140 vs
  |Delta| 0.040 (pass), optimum bound 0.190 vs 0.080 (pass) and power 0.203 <= 0.227 (thin). Against the exact
  reference, binned, the differences would be max-gap 0.020 vs 0.023 and optimum 0.060 vs 0.073. "The power condition
  held" holds only because sigma_comb was too small. VALIDATION: "HEPSTATS-DOM5 correction".
- Open issue 1: the Table I agreement is at most 1.40 % (n = 6, +0.168) and 1.21 % (n = 1, +0.047). All other n are
  within 0.61 %. The "largest relative 0.6%" stated there was miscomputed. The test tolerance is now 1.5 %.
- Open issue 5 (b) treated "the exact no-event limit as reference" and "include the reference's calibration error in
  sigma_comb" as interchangeable. They are not: the first replaces the reference with an analytic oracle, a spec
  deviation (the spec asks for a toy-calibrated reference); the second keeps the toy-calibrated reference and
  states its error (review should-fix 8, note 10 (e)). The follow-up takes the second. The exact value is a fast-tier
  oracle only.
- The study renames (Results, open issue 5) were applied as their own commit 13ee62a35, not as a known gap (the
  naming gate allows no such gap). The names are `reference_cache`, `reference_point`, `reference_limit`, `test_id`,
  `median_bound` and `agreement_bound`, as the reviewer proposed; the verdict key "test" is unchanged. cc351b0bb stays
  the evidence commit. Check: the cc351b0bb script and the renamed one give byte-identical chunk outputs for items
  0-2, 8000-8002 and 9000-9003 (approved prereg, same tool). The verdict from the merged counts is byte-identical and
  equal to the archived verdict (sha256 list `$HUB/.hepstats/tmp/DOM-5/b3/sha256.txt`). A scoped naming gate on the
  DOM-5 files gives 0 errors; the static-head rerun decides it.
- The capability row is `pending` and states the FAIL (T2-F2 precedent). A follow-up may only add its own result
  beside it.

Dispositions.
| item | disposition |
|---|---|
| B1 C0 overflow | fixed (fd38dcf6a): log-space terms with sign; decimal re-summation when the cancellation would leave less than 1e-10 absolute; MAX_MU 1000 -> 200000. Checked against a 150-digit sum up to mu 24745; 2000-event CLI test; 10000 evenly spaced events give 141088 in 97 s (login, not in the tests) |
| B2 non-pass tests | fixed: `ConditionsThatFire` (limit-inside-grid with MU_GRID cut at 0.95; registered-calibration at CL 0.8 with MU_GRID cut at 1.95; calibration-toys --toys 500; fit-converged with a mocked failed fit; background-uncertainty-negligible at 50 %) |
| B3 naming | fixed by the separate rename commit 13ee62a35 (above) |
| SF1 diagnosis | corrected (above; VALIDATION appended) |
| SF2 limit of a failed run | fixed: optimum-interval prints `upper_limit: null` and the value under `not_used` when any condition failed |
| SF3 exit codes | fixed: `limit-inside-grid` on_fail reject -> fail (exit 1); the docstring lists every exit-1 case; a failed rolke data fit now returns its ledger (exit 1) instead of raising |
| SF4 citation | fixed: "G. Cowan, 2012 note, eq. 20" in the docstring, the method text and core-stats-commands |
| SF5 few-event discovery | fixed: warn condition `discovery-few-events` (n_critical >= 3, [Proposal]) on `discovery` with a known background; the Yellin "never a discovery" and "say so when mixing" rules are documented as output text only (docstring, core-stats-commands). Not added to `neutrino-fog` (its rows are median limits against exposure, not a claim) |
| SF6 oracles | fixed: empty-data optimum interval exactly 2.35 with bracket [2.30, 2.35] and interpolated 2.30; Table I within 1.5 % (1 % fails at n = 1 and n = 6; see the correction); exact Poisson discovery from a direct sum (n_crit 10 at b 3, z 3); Rolke OFF and Gaussian endpoints against closed-form profiles and the known-efficiency scaling; the study reference against -ln 0.1 - 0.01 = 2.29259 within 4 x 3 / sqrt(k) (k 20000, seed 998) |
| SF7 grade | fixed: `pending`, the FAIL stated |
| SF8 open issue 5(b) | corrected (above) |
| note 1 correctness | no action (confirmed) |
| note 2 verdict recomputed | no action (confirmed) |
| note 3 scratch values | no action; disclosed again in the follow-up |
| note 4 spec wording of sigma_comb | open for the orchestrator (GATE-4): the spec's sigma_comb misses a shared calibration error; the follow-up states its own rule |
| note 5 tau | no action (approved deviation) |
| note 6 Rolke < 10 | no action |
| note 7 g4sim_digi_fuzz | stays open issue 6 (pre-existing) |
| note 8 README count | stays open issue 3 (set at merge; integration has 69) |
| note 9 test counts | superseded: test_rare_event_limits 45 OK (52.6 s), test_rare_event_limits_study 19 OK (28.6 s) |
| note 10 follow-up | done as `yellin_coverage2` (below), (a)-(f) met; (f) pending |

Follow-up study `yellin_coverage2` (commit 323ae40eb, prereg sha256
9266a0e9e16c3160818ce4ab27bcf203febaffe3abeac11655839d17b490954b; NOT RUN, awaiting A4 #5 approval).
- (a) The FAIL stays everywhere. How the two results are read is stated in the prereg (`how_the_two_results_are_read`):
  a PASS is reported beside the FAIL and any change of grade is the orchestrator's and the user's; a FAIL or
  inconclusive leaves the row pending.
- (b) Disclosed in the prereg: designed after the failure, the 12 outcomes, the p(2.30) diagnosis and its correction,
  the review's sd 0.0484, bias -0.017 and 36th percentile, the earlier scratch values, and the step-9 scratch values
  (empty-data reference with 20000 toys: 2.2654, 2.2919, 2.2729 for pl_seed 998, 997, 996). It also discloses the
  first-draft slope rule, replaced before commit because the scratch unit test gave 0.35 for a true 0.1.
- (c) All 12 tests, m = 12, seeds 202674501 / 202674502 (from the 202674x01 range the orchestrator named free;
  `git grep -F 2026745` on all 88 local branches: 0 matches).
- (d) Every tolerance unchanged; unbinned medians (per-item values in list keys merged by concat, declared in
  `merge_rules`).
- (e) A toy-calibrated reference with 20000 toys per grid value at F (2000 at E, as before). Its calibration error
  enters sigma_comb as sqrt(alpha (1 - alpha) / k) / s, with s the median secant slope of p over the grid values
  bracketing 0.9 and 1.1 times each limit; this is about 0.021 at F. The exact empty-data limit is a fast-tier
  oracle only.
- (f) No request before approval. Sizing from scratch seeds 997 / 996: F 200 items 12.2 s, 110 MB; E 50 items 21.3 s,
  454 MB. Pilot c0040 (E) at the S6 pilot resources.
- Script `yellin_coverage2.py` imports `yellin_coverage.py` (data sets, Yellin limits, reference likelihood) and
  replaces only the reference toy count, the slope, the unbinned lists and the verdict's sigma_comb.

Login-node use in step 9: the B3 identity runs took about 2:12 CPU in total over 14 short processes (each under
15 s), which goes past the 2 CPU-minute budget in sum. Later checks ran as single short processes.

Step 10 (prepared at the final HEAD; see resume.json): static-head full, batch-privacy pilot and units-head pilot
c0000. The follow-up study's pilot is prepared only after approval.

## Follow-up approval and requests (2026-12-17)
- A4 #5: the preregistration `yellin_coverage2.prereg.json` (sha256
  9266a0e9e16c3160818ce4ab27bcf203febaffe3abeac11655839d17b490954b, commit 323ae40eb) was approved by the orchestrator,
  as recorded in the progress Notes. The seeds 202674501 and 202674502 are confirmed and taken. At 1e6c73f90 the
  prereg's pinned script_sha256 values (yellin_coverage2.py, yellin_coverage.py, rare_event_limits.py and the
  registered table) match.
- Merge rules checked on a scratch copy (`$HUB/.hepstats/tmp/DOM-5/merge_check.py`): real yellin_coverage2 chunks
  (scratch seeds 999 / 998, 8 items in 4 chunks) merged through `core/partition/engine.py` with the 8 prereg rules given
  as `--rule` strings (`parse_rules`). Result: status complete, equal to the counts of one run over all items, and the
  lists concatenated in item order. Without the rules the merge is incomplete, so the declared rules are required.
- Study pilot prepared at 1e6c73f90 with block 5 + add_exclude_wn11: `DOM-5-yellin-coverage2-30` (c0040, items
  8000-8199, configuration E; 1 CPU, 2000 MB, 1 h; manifest seed 202674501, 50 chunks of 200; bundle 1a5b3fbb...).
  The plain block-5 request -29 is superseded. Step-10 requests at the same commit: static-head2-24, batch-privacy-head2-26
  and units-head2-28. This section is a docs-only append after that commit, so the requests stay at 1e6c73f90.

## Step 10 results and the next requests (2026-12-17, collected ~17:40Z)
- All four requests COMPLETED with exit 0: units-head2-28 (job 8500463, c0000, hpa-wn05, 389 s, 134 MB),
  yellin-coverage2-30 (job 8500602), static-head2-24 (job 8503327, 447 s, 2234 MB) and batch-privacy-head2-26
  (job 8511050, 245 s). Record scan: no NUL bytes, no "Failed to find font", no runner_error, every output parses,
  and every module log has its "Ran" line (23 + 1).
- static-head2 against static-fork, check by check: the same 33 checks, and only `naming` differs (FORK pass, HEAD2
  fail). The six study-script findings are gone. Two new findings: `te` (yellin_coverage2.py:43, vocabulary) and
  `new` (test_rare_event_limits_study.py:192, forbidden). My earlier scoped check had missed both. Its first run was
  before yellin_coverage2.py existed, and file paths given as scopes scan zero inputs (only folders work).
  Fixed in 069688794: the test variables are renamed. `te` gets a waiver in `tools/naming_known_gaps.json`, pending
  maintainer approval, because the approved prereg pins the script by sha256 and its first chunk has run. A
  folder-scoped gate gives both findings before the fix and 0 after. A static run at 069688794 decides it.
- batch-privacy-head2: OK, as batch-privacy-fork.
- units-head2 pilot c0000 against units-fork, module by module: all 23 modules have the same test count and status.
- **Study pilot deviation.** The preregistered and requested pilot was c0040 (configuration E). The submission ran
  array index 0, which is c0000 (configuration A, items 0-199): submission map s001, sacct 8500602_0, hpa-wn18,
  16 s elapsed, 10 s CPU, MaxRSS 636 KB. That chunk is valid study data (same seeds and code; it is merged with the
  rest). As a pilot it sizes nothing: it is A, not E, and too short for the memory sampler (well over 15 s is
  required). **Disclosure:** while finding out which chunk had run, I printed the start of c0000's result, and with it
  configuration A's counts in this chunk (max-gap 175 and optimum interval 176 covered of 200). Only timing and memory
  were to be read. The verdict is computed by the preregistered rule from all 10000 items and cannot be steered by
  this, but the counts were seen.
- Next requests, prepared at 1e6c73f90 with block 5 + add_exclude_wn11 and not submitted:
  - `DOM-5-units-head2-32` (full, c0001-c0033, 1 CPU, 2000 MB, 1:30:00). The module order is frozen in the campaign.
    Per-module time is the max of tmax.json, the "Ran" times of units-fork, units-head and units-head2 c0000, and the
    brief's fuzz floors (test_cli_input_fuzz_scripts_a 181 s, _b 132 s; earlier I had wrongly applied them to the
    simcal fuzz modules, which have larger tmax values anyway). Every module has a measured time. Worst chunk c0012,
    1447 s; x 2.1 = 3039 s, within 1.2x of 1 h, so 1:30:00. c0000's estimate was 1410 s against 389 s measured.
  - `DOM-5-yellin-coverage2-34`: the preregistered pilot c0040 (E) again, at the pilot resources (1 CPU, 2000 MB,
    1 h). It is written as kind full so that its chunk list (c0040 only) is explicit. The full study request is not
    written: no representative pilot has completed.
  - Sizing for the study's full request after c0040 (old yellin_coverage on Slurm, per configuration, max elapsed /
    MaxRSS): A 17 s / -, B 32 s / 552 MB, C 27 s / 619 MB, D 30 s / 655 MB, E 23 s / 504 MB, F 14 s / -.
    A-E run the same code at the same toy counts. F now has 20000 reference toys: from the login scratch (F 200 items
    12.2 s, 110 MB against 10.7 s, 142 MB for the old F), F is about 14 x 12.2 / 10.7 = 16 s with memory under the old
    F. Worst 32 s x 2.1 = 67 s and 655 MB x 2.1 = 1376 MB, so 1 CPU, 1500 MB, 0:30:00, as for yellin_coverage, unless
    the c0040 pilot shows more.

## Ruling of 2026-12-17 (orchestrator, progress Notes) and the requests after it
- The study pilot is c0000 (a pilot always runs c0000, whatever chunk it names). It completed: sacct 8500602_0,
  16 s elapsed, 10 s CPU, hpa-wn18. c0040 is not run separately: request -34 is superseded. My sight of c0000's
  configuration-A counts is accepted as disclosed. It will be disclosed again in VALIDATION with the verdict. Until
  the verdict, only sacct timing and memory are read from study chunks. The `te` waiver is accepted.
- `DOM-5-yellin-coverage2-36` (full, c0001-c0049 including c0040, 1 CPU, 2000 MB, 1 h, throttle 10; at 1e6c73f90).
  Sizing: c0000 (A) took 16 s, against 17 s for A in yellin_coverage. The old per-configuration Slurm maxima are B 32 s,
  C 27 s, D 30 s, E 23 s, F 14 s; F scaled by the login scratch ratio 12.2 / 10.7 is about 16 s. The worst, 32 s x 2.1
  = 67 s, is far under 1 h. Memory stays at 2000 MB (old maximum 655 MB, F scratch 110 MB, E scratch 454 MB): memory
  does not scale with the node factor, and the margin is about 3x. The merge needs the prereg's 8 `--rule KEY=concat`
  entries.
- `DOM-5-static-head3-38` (full, check mode at the S6 values, at 069688794): it decides `naming` after the fix.
- `DOM-5-units-delta-40` (pilot c0000, at 069688794; 92 modules in 8 chunks of 12). The changed files in
  1e6c73f90..069688794 are the record, `test_rare_event_limits_study.py` and `tools/naming_known_gaps.json`.
  modlist2 exceeded the 2 CPU-minute login budget (timeout at 115 s), so the list was built from the same rule pieces
  by grep (`$HUB/.hepstats/DOM-5/units-delta.tsv`):
  - 41 test modules that name or import a reader of the changed files or of the naming tools: naming_known_gaps,
    check_naming, naming_check, extract_names, core.naming, contracts.project (`check_naming_block`), run_all_checks,
    the workflow_check modules, naming_extractor_helpers;
  - the study test (class 1);
  - test_coupled_backgrounds_m4;
  - the 48 whole-tree scanners, help runners and fixed modules of modlist10's class 3.
  Times: tmax11. The total is 4674 s, so the list does not fit one chunk. Pilot c0000 holds test_propagation_fit_m1:
  969 s x 2.1 = 2036 s, under 1 h. The worst of c0001-c0007 is 669 s x 2.1 = 1406 s, so their full request will be
  1:00:00 after the pilot.
- `DOM-5-units-head2-32` (full at 1e6c73f90, c0001-c0033, 1:30:00) stays as prepared.
- Plain block-5 requests superseded: -35, -37 and -39.

## units-delta rejected; rebuilt as units-delta2 (2026-12-17)
- `DOM-5-units-delta-40` was REJECTED by the approver on item 7, the module list. This is the first rejection of
  units-delta. It is superseded, and its campaign is not used again. Cause: I took the class-3 set from modlist10, but
  there many whole-tree scanners and copiers had been labelled class 1 or 2. The 92-module grep list therefore lacked
  test_pyproject, test_no_bytecode, test_shipped_links, test_check_layering, test_reference_soft_budget,
  test_check_instruction_text, test_check_retired_names, test_outputs_keep_their_version, test_scifix_ledger,
  test_reference_inventory, test_documented_output_claims, test_doc_consistency, test_reference_links and
  test_batch_privacy.
- Rebuilt list (`$HUB/.hepstats/DOM-5/units-delta2.tsv`, 366 modules) is the union of:
  - modlist2 over 1e6c73f90..069688794, run under lrun (142 s wall), with the fixed list and no earlier list:
    356 modules (class1 2, class2 44, class3 glob 252, fixed 29, help-runner 29);
  - the brief's named whole-tree scanners and step-10 readers, and UNC-4's `valreaders.list` (51): all already in
    the modlist2 output;
  - test_coupled_backgrounds_m4 (a JSON file changed);
  - the 10 modules of the -40 list that modlist2 does not give: importers of contracts.project, communication and
    routing tests. They are kept, as a superset is harmless.
  Every one of the approver's 14 modules is in it; modlist2 gives each of them (test_no_bytecode, test_shipped_links,
  test_documented_output_claims and test_batch_privacy as class 2, readers of tools/check_naming.py; the others as
  class 3). Left out: only test_batch_privacy, which runs alone in `batch-privacy-head3` (brief: about 506 s).
  units-head2 (771 modules at 1e6c73f90) covers everything else at the earlier commit.
- The direct readers of `tools/naming_known_gaps.json`, test_check_naming and test_naming_check, passed under lrun
  before freezing; the study test passed earlier (19 OK). Observation: `docs/dev/cr-flux-fits/workflow_check.py gaps
  --base REV` (ALL-4) fails when the file gains a waiver that REV lacks, so it would flag the accepted `te` waiver
  against an older base. No test runs that check.
- Sizing (tmax11, every module timed): the total is 28624 s, in 31 chunks of 12 (order_max: at most one slow module
  per chunk). Pilot c0000 is 943 s x 2.1 = 1980 s, under 1 h. The worst of c0001-c0030 is 935 s x 2.1 = 1964 s, so
  the full request will be 1:00:00 after the pilot. Throttle 12.
- New requests at 069688794 (block 5 + add_exclude_wn11):
  - `DOM-5-batch-privacy-head3-42` (single chunk, pilot resources);
  - `DOM-5-units-delta2-44` (pilot c0000).
  The plain requests -41 and -43 are superseded. Already submitted and running: yellin-coverage2-36, static-head3-38
  and units-head2-32.

## Step 10 and study results (2026-12-17, after jobs 8512502, 8512653, 8512804, 8512730, 8512836)

All five campaigns COMPLETED with exit 0.

**Record scan (all five):** no NUL bytes, no "Failed to find font", no runner_error, no unparsable output, and every
module log has its "Ran" line. The full output is in `.hepstats/DOM-5/records-scan2.txt`.

**Study yellin_coverage2:**
- Merge: the prereg's 8 concat rules, status complete, 50 of 50, items 0-9999 contiguous, every chunk record matching
  the manifest. Largest chunk 31 s; largest MaxRSS 659 MB.
- Verdict: run from the run worktree at 1e6c73f90, with prereg sha256 9266a0e9…954b checked first.
- Result: **PASS, 12 of 12** (z1 2.638, z2 2.865; no method over the failure limit).
- c0000 counts as the pilot (ruling of 2026-12-17). The configuration-A counts I saw early are disclosed again in
  VALIDATION HEPSTATS-DOM5-FOLLOWUP.
- The capability row keeps the yellin_coverage FAIL and names the PASS beside it. Any change of grade is for the
  orchestrator and the user.
- Counts: `.hepstats/DOM-5/yellin-coverage2.counts.json`. Verdict: `.hepstats/DOM-5/yellin-coverage2.verdict.json`.

**static-head3** (069688794): 31 pass and 2 skip. Every check is equal to static-fork; `naming` now passes
(static-head and static-head2 failed only on naming).

**units-head2** (1e6c73f90, 34 chunks):
- Against units-fork, module by module: every common module has the same status and test count (769 modules), plus
  test_rare_event_limits (45, OK) and test_rare_event_limits_study (19, OK).
- `event-display.test_page` gives "NO TESTS RAN" on both sides.
- test_g4sim_digi_fuzz passed. No failure, so nothing to attribute.

**batch-privacy-head3:** OK.

**units-delta2 pilot c0000** (job 8512730, 269 s, 133 MB): 12 modules, all equal to FORK.

**units-delta2 full: DOM-5-units-delta2-46** (c0001-c0030, block 5 + add_exclude_wn11; it supersedes the plain
request DOM-5-units-delta2-45).
- Sizing: per module, the max of tmax, my own "Ran" times (units-fork, -head, -head2, delta2 c0000) and the fuzz
  floors (`.hepstats/DOM-5/tmax12.json`).
- The worst chunk is c0018 at 981 s (test_tool_contract 366 s, fuzz scripts_b 163 s); × 2.1 = 2060 s.
- Request: 1 CPU, 2000 MB, 01:00:00, throttle 12, 63 core-h.

**Drain windows:** last chunk end + 2 h, all full and pilot chunks of this round.

| node | last chunk end (UTC) | window closes (UTC) |
|---|---|---|
| hpa-wn05 | 18:55:34 | 20:55:34 |
| hpa-wn18 | 18:55:14 | 20:55:14 |
| hpa-wn19 | 18:59:05 | 20:59:05 |
| hpa-wn22 | 18:59:49 | 20:59:49 |

- All four windows were closed at 22:39Z.
- `sinfo -R` lists only hp-rtx6kp01 ("Kill task failed", 2026-12-14).
- `sacctmgr show event` since 18:00 shows only old entries for unrelated nodes.
- No chunk is suspect.

## units-delta2 results (2026-12-17, job 8514746, request DOM-5-units-delta2-46)

**Run:** 30 chunks COMPLETED with exit 0. Largest Elapsed 6:17; largest MaxRSS 1023 MB.

**Status and merge:** complete, no duplicates, none quarantined. The merge with the c0000 pilot is complete: 31 of 31
chunks, 366 modules, 366 OK, 0 failed, 0 timed out.

**Record scan:** no NUL bytes, no "Failed to find font", no runner_error, no unparsable output, and all 366 module logs
have their "Ran" line.

**Against FORK (units-fork), module by module:**
- All 364 common modules have the same status and test count.
- The two new modules are OK: test_rare_event_limits (45 tests) and test_rare_event_limits_study (19 tests).
- Totals: 7394 tests, against 7330 at FORK; the difference of 64 is exactly the two new modules.
- No failure, so none of the known items applies.

**Drain windows:** last chunk end + 2 h.

| node | last chunk end (UTC) | window closes (UTC) |
|---|---|---|
| hpa-wn05 | 2026-12-17 23:07:52 | 2026-12-18 01:07:52 |
| hpa-wn12 | 2026-12-17 23:07:52 | 2026-12-18 01:07:52 |

- At 23:47Z, `sinfo -R` listed only hp-rtx6kp01 ("Kill task failed", 2026-12-14).
- `sacctmgr show event` since 22:00 showed only old entries for unrelated nodes.

**Step 10 is complete.** The package is ready for the step-8 review.

## Second step-8 review fixes (2026-12-18)

**Review:** 0 blocking, 4 should-fix, 8 notes. The findings are in `.hepstats/tmp/review-dom5b/findings.md`. The
reviewer recomputed the verdict as PASS 12 of 12, and it also passes with c0000 excluded. All fixes are
documentation appends; no code changed, so no new campaign is needed.

- **SF1:** VALIDATION HEPSTATS-DOM5-FOLLOWUP (addendum) and the capability row now state that the 10 % power
  tolerance at F is the package's override of the spec's default of 0.02 relative. That default is `[Proposal]`
  (task spec lines 1521 and 1573). Under 0.02 the F tests are underpowered and the follow-up is INCONCLUSIVE. Gate-4
  item: Open issues 7 below.
- **SF2:** the `te` waiver is a gate-4 item, Open issues 8 below.
- **SF3:** CHANGELOG bullet appended: the follow-up PASS beside the standing FAIL, the grade pending for gate 4, and
  the waiver pending.
- **SF4:** Batch runs rows -24 to -46 below, and an evidence paragraph in the VALIDATION addendum.
- **Note 4:** the c0000 A counts that were seen (0.875 and 0.880) were below the bounds, and the full run went ahead
  unchanged. Added to the VALIDATION addendum.
- **Note 5:** a scope sentence on the F tests was added to the VALIDATION addendum.
- **Notes 1-3 and 6-8:** no action. Note 8 says the step-9 section's "NOT RUN, awaiting A4 #5" is superseded by the
  later sections.
- **Correction** to "units-delta2 results" above: the largest MaxRSS is 999 MB (sacct 1023396K), not 1023 MB.

### Batch runs (continued; the A7.1 template, as in the table above)

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-5-static-head2-24 | full | 1e6c73f90 | static-head2 (check; 8 CPU, 16000 MB, 2 h); 8-node exclusion; config 71fad10e9d29, bundle 965c3abf1e3b; cap 48 core-hours | submitted (by the orchestrator) | 8503327 | COMPLETED, exit 0 (hpa-wn19, end 16:40:44Z, 447 s, 2234 MB) | 0.99 | complete (1 of 1) | 30 pass, 2 skip, 1 fail (naming: `te`, `new`); fixed in 069688794 |
| DOM-5-batch-privacy-head2-26 | pilot (single chunk) | 1e6c73f90 | batch-privacy-head2 (1 CPU, 2000 MB, 1 h); 8-node exclusion; config e2297a96a088, bundle bf3e542d3388; cap 3 core-hours | submitted (by the orchestrator) | 8511050 | COMPLETED, exit 0 (hpa-wn18, end 17:22:29Z, 245 s, 382 MB) | 0.07 | complete (1 of 1) | 1 module ok |
| DOM-5-units-head2-28 | pilot (c0000 of 34) | 1e6c73f90 | units-head2 (771 modules, 34 chunks of 23; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config ad25d38ff9ae, bundle c0f14c7cbd98; cap 69 core-hours | submitted (by the orchestrator) | 8500463 | COMPLETED, exit 0 (hpa-wn05, end 16:20:42Z, 389 s, 134 MB) | 0.11 | pilot | c0000: 23 of 23 equal to FORK |
| DOM-5-yellin-coverage2-30 | pilot (named c0040; ran c0000, ruled the pilot) | 1e6c73f90 | yellin-coverage2 (study, 10000 items, 50 chunks of 200, seeds 202674501/202674502; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config 6a3b4da1ac00, bundle 1a5b3fbbf946; cap 101 core-hours | submitted (by the orchestrator) | 8500602 | COMPLETED, exit 0 (hpa-wn18, end 16:26:39Z, 16 s) | 0.004 | pilot | see the ruling of 2026-12-17 |
| DOM-5-units-head2-32 | full (c0001-c0033) | 1e6c73f90 | units-head2 (same list and bundle; 1 CPU, 2000 MB, 1:30:00, throttle 12); 8-node exclusion; config 7244163fd2e7; cap 104 core-hours | submitted (by the orchestrator) | 8512804 | COMPLETED, exit 0, 33 tasks (hpa-wn05 12, wn22 10, wn19 6, wn18 5; last end 18:59:49Z; longest 596 s, 1114 MB) | 2.65 (+0.11 pilot) | complete (34 of 34 with the pilot) | 771 modules: 770 OK, 1 no tests (test_page); equal to FORK |
| DOM-5-yellin-coverage2-34 | full (c0040) | 1e6c73f90 | yellin-coverage2 | superseded by the ruling (c0000 is the pilot); not submitted | | | | | |
| DOM-5-yellin-coverage2-36 | full (c0001-c0049) | 1e6c73f90 | yellin-coverage2 (same bundle 1a5b3fbbf946; 1 CPU, 2000 MB, 1 h, throttle 10); 8-node exclusion; config 6a3b4da1ac00; cap 101 core-hours | submitted (by the orchestrator) | 8512502 | COMPLETED, exit 0, 49 tasks (hpa-wn05 27, wn18 12, wn19 7, wn22 3; last end 18:21:15Z; longest 31 s, 659 MB) | 0.31 (all 50) | complete (50 of 50, items 0-9999 contiguous) | pass (12 of 12) |
| DOM-5-static-head3-38 | full | 069688794 | static-head3 (check; 8 CPU, 16000 MB, 2 h); 8-node exclusion; config 1c6d28110bc8, bundle 471665e0a259; cap 48 core-hours | submitted (by the orchestrator) | 8512653 | COMPLETED, exit 0 (hpa-wn05, end 18:35:26Z, 476 s, 2235 MB) | 1.06 | complete (1 of 1) | 31 pass, 2 skip; equal to FORK |
| DOM-5-units-delta-40 | pilot | 069688794 | units-delta (config c98d84c9048a, bundle ec23c0c8bd59) | rejected (item 7: whole-tree scanners missing); rebuilt as units-delta2 | | | | | |
| DOM-5-batch-privacy-head3-42 | pilot (single chunk) | 069688794 | batch-privacy-head3 (1 CPU, 2000 MB, 1 h); 8-node exclusion; config e6d8047e559b, bundle 6b73ad755f15; cap 3 core-hours | submitted (by the orchestrator) | 8512836 | COMPLETED, exit 0 (hpa-wn22, end 18:52:13Z, 282 s, 383 MB) | 0.08 | complete (1 of 1) | 1 module ok |
| DOM-5-units-delta2-44 | pilot (c0000 of 31) | 069688794 | units-delta2 (366 modules, 31 chunks of 12; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config 507406a01b75, bundle 14f77c770e1e; cap 63 core-hours | submitted (by the orchestrator) | 8512730 | COMPLETED, exit 0 (hpa-wn19, end 18:42:58Z, 269 s, 133 MB) | 0.07 | pilot | c0000: 12 of 12 equal to FORK |
| DOM-5-units-delta2-46 | full (c0001-c0030) | 069688794 | units-delta2 (same list and bundle; 1 CPU, 2000 MB, 1 h, throttle 12); 8-node exclusion; config 507406a01b75; cap 63 core-hours | submitted (by the orchestrator) | 8514746 | COMPLETED, exit 0, 30 tasks (hpa-wn12 21, wn05 9; last end 23:07:52Z; longest 377 s, 999 MB) | 1.44 (+0.07 pilot) | complete (31 of 31 with the pilot) | 366 modules OK; equal to FORK (+2 new) |

- The plain block-5 requests -23, -25, -27, -29, -31, -33, -35, -37, -39, -41, -43 and -45 were each replaced by
  the add_exclude_wn11 request with the next number. They have the same bundles and were not submitted.
- Partition edr1-al9_short_serial; worker Python 3.13.18 with NumPy 2.4.6.

### Open issues (continued)

7. **GATE-4, user:** the power tolerance of the yellin_coverage2 F agreement tests.
   - It is 10 % of the reference limit, carried from the yellin_coverage preregistration. This overrides the spec's
     default of 0.02 relative, which is `[Proposal]` (spec lines 1521 and 1573).
   - Under 0.02 both F tests are underpowered (0.089 > 0.046), and the follow-up is INCONCLUSIVE.
   - Meeting 0.02 would need about 75000 reference toys per grid value.
   - Reviewer's recommendation, conditional on the user accepting the A9.6 follow-up and this tolerance: change the
     grade from pending to tested-in-declared-environment, scoped to the six synthetic configurations at CL 0.9 and
     naming both studies. Otherwise the grade stays pending.
8. **GATE-4, user and maintainer:** the `te` entry appended to `tools/naming_known_gaps.json`, for the pinned study
   script `yellin_coverage2.py`.
   - It conflicts with spec line 461 ("only shrinks ... never adds one"). `check_naming.py` itself accepts waivers.
   - Reason: renaming would change the approved script and its sha256 pin.
   - The cr-flux-fits `workflow_check.py gaps --base` would flag the entry until it is ratified.

### Readers on the login node (2026-12-18, unittest, at the commit of this section)

All six pass:

| module | tests | result |
|---|---|---|
| tests.tools.test_validation_volumes | 12 | OK |
| tests.skills.test_doc_consistency | 10 | OK |
| tests.tools.test_capability_map | 18 | OK |
| tests.contracts.test_applicability_contracts | 21 | OK |
| tests.skills.test_documented_output_claims | 5 | OK |
| tests.skills.hep_review.test_claim_statements | 5 | OK |

Each module took at most 3 s of wall time.
