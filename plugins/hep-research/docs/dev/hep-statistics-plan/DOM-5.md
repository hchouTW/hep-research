# DOM-5 Low-background and rare-event searches

- Spec: Part B §6.8 DOM-5 (P3; dependencies INF-1 and UNC-4, both merged; coordination: hep-measurement, reference
  overlap). Rules: §2, §3 (applicability, ledger, guards, vocabularies), §4 R1 (agreement and approximation rules) and
  R2, §5, §7.1-§7.4, §8.
- Branch / FORK: hepstats/dom-5 / bf9f6f7c68d79d196e0c4d833dc76b6482bf5e96 (main after PR #483).
- Status: WAITING_JOBS (pilots and check runs prepared, not submitted; see `## Batch runs`). The preregistration
  `yellin_coverage` is returned for approval (A4 #5); no run has used its seeds.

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
  reference), Yellin's p_max extension for a known background, and the paper's numerical examples (open issue 1).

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
- Tests (`tests/skills/hep_statistics/test_rare_event_limits.py`, 28 tests, 35 s with lrun on the login node, NumPy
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
  Approval: pending (A4 #5). Twelve tests: coverage of max-gap and optimum interval at mu_true 3 and 10 with known
  background 0 and 10 (N = 2000 each; bounds 0.8823 and 0.8814 at z_(1-0.05/12) = 2.638, sigma_cal 0.0021 for the
  optimum interval); median_Yellin >= median_PL - z sigma_comb at b = 10 (N = 1000) against a Neyman-calibrated
  unbinned likelihood ratio with the known background (2000 toys per grid value); the R1 agreement at b = 0.01
  (N = 1000; tau 0 for max-gap, one grid step for the optimum interval; power condition at 10% of the median).
  Denominator ruling (a); failed items bound the medians. Seeds 202669501 and 202669502 (study) and 202669599 (the
  tool's calibration), scanned disjoint on all 83 branches. 10000 items in 50 chunks of 200.
- Disclosure: the timing micro-benchmark on seeds 999/998 printed its counts (against the 2026-12-10 rule); they are
  listed in the preregistration's `disclosure`. They were 14 scratch items and set no tolerance.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-5-static-fork-2 | full | bf9f6f7c6 | static-fork (check, static layout; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config a26641e4f700, bundle 678ff1b1c17a; cap 48 core-hours | waiting | | | | | |
| DOM-5-static-head-4 | full | cc351b0bb | static-head (same); 8-node exclusion; config 31c115dee062, bundle 67c7a91c388c; cap 48 core-hours | waiting | | | | | |
| DOM-5-batch-privacy-fork-6 | pilot (single chunk, own pilot) | bf9f6f7c6 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config 83bc183865e2, bundle f1f2c5635f9b; cap 3 core-hours | waiting | | | | | |
| DOM-5-batch-privacy-head-8 | pilot (single chunk, own pilot) | cc351b0bb | batch-privacy-head (same); 8-node exclusion; config 0fd02e0c1f6a, bundle eb161f7f9bc0; cap 3 core-hours | waiting | | | | | |
| DOM-5-units-fork-10 | pilot (c0000 of 34) | bf9f6f7c6 | units-fork (769 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1435 s; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config a2412503bb5e, bundle c5243874377c; cap 69 core-hours | waiting | | | | | |
| DOM-5-units-head-12 | pilot (c0000 of 34) | cc351b0bb | units-head (771 modules, 34 chunks of 23, throttle 12); 8-node exclusion; config 0af9bcd71d95, bundle d30f9393f95c; cap 69 core-hours | waiting | | | | | |
| DOM-5-yellin-coverage-14 | pilot (c0000 of 50, items 0-199, configuration A) | cc351b0bb | yellin-coverage (study, 10000 items, 50 chunks of 200, seed 202669501; 1 CPU, 2000 MB, 1 h, throttle 10); 8-node exclusion; config 7a4117b9d132, bundle 2e02e8ecf14a; cap 101 core-hours | waiting: submit only after the preregistration is approved | | | | | |

- Superseded before submission: the plain block-5 requests DOM-5-static-fork-1, -static-head-3, -batch-privacy-fork-5,
  -batch-privacy-head-7, -units-fork-9, -units-head-11 and -yellin-coverage-13 (replaced by the add_exclude_wn11
  requests, same bundles). Run worktrees: `$HUB/run-DOM-5-<campaign>`. Resume file:
  `$HUB/.hepstats/jobs/DOM-5/resume.json`.
- Nodes: `sinfo -R` at 2026-12-17 01:29Z shows hpa-wn05, -wn10 and -wn17 drained (ceph_write_problem) and
  hp-rtx6kp01 (kill task failed); wn10 is in the exclusion list, wn05 and wn17 are unschedulable.
- Expected use: static about 1 core-hour each; units about 13.4 core-hours each side (48374 s and 48314 s
  estimated); study: the login timing (A9.6) gave 6 items of configuration A in 13 s, the per-chunk calibration
  warm-up included (at most about 2 s per item), so a chunk of 200 should take minutes; the reference chunks (c0040-c0049, configurations E and
  F) also build the reference construction (2000 toys per grid value, cached per chunk). The full request is sized
  from the pilot with a margin for those chunks.

## Open issues
1. A4 #10/#6: the acceptance item "Yellin limits agree with the paper's numerical examples" cannot be checked: network
   access is forbidden and the paper (Phys. Rev. D 66, 032005 (2002); arXiv physics/0203002) is not in the repository.
   What is checked instead: the closed form C0 against Monte Carlo, the exact zero-event limit, and (in the study) the
   coverage. Options: (a) the user supplies the paper's example numbers (for example its Table I limits), and a test
   is added; (b) the user allows reading the paper once (arXiv) to take the examples; (c) accept the substitute checks
   and state in the capability row that the paper's examples are not reproduced. Recommendation: (a) or (b); (c)
   until then (the row already says so).
2. A4 #5: approval of the preregistration `yellin_coverage` before the study pilot is submitted.
3. Merge collision: section 42 of `core-stats-commands.md` and the README helper count (sixty-seven) are also set by
   DOM-2, DOM-6, TST-4, DOM-1, MOD-8 and DOM-3; the final section number and count are set at merge.
