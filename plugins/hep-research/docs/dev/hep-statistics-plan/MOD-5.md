# MOD-5 Nonparametric smoothing and background models

- Spec: Part B §6.4 MOD-5 (A5.2 row 3.1, depends on R1b, P2); rules: §4 R2 (R1 agreement rule), §3.5-§3.8
  (applicability, ledger), §7.1-§7.4
- Branch / FORK: hepstats/mod-5 / 3bb3e9403c071abc9083961d746c1cfc97897401 (hepstats/integration)
- Status: WAITING_JOBS (static and targeted-module campaigns at FORK and HEAD, study pilot)

## Current state check
- Search commands: `rg -n -i 'gaussian process|kriging|kde|kernel density|p-spline|spurious'` over the plugin
  (docs/dev/hep-statistics-plan excluded); `core/OWNERS.json`; `rg -n vmodel_infer`.
- Existing implementations found: `core/simcal/emulator.py` (universal kriging, REML correlation lengths) and
  `core/simcal/vmodel_infer.py` (`Objective`: restricted marginal likelihood of a squared-exponential GP with a
  Jeffreys measure and a Half-Normal amplitude weight); GP code in `adapters/cr-propagation` and hep-ml text. No
  stats-side GP, spline or KDE background tool; no spurious-signal code (the term appears only in hep-measurement
  prose). `core/simcal` is stewarded by hep-statistics, so reusing `vmodel_infer` from `core/stats` is
  core -> core (check_layering passes).
- Differences from the spec's "Current state": none in substance.

## Scope
- In: `skills/hep-statistics/scripts/nonparametric_background.py` (`gp-fit`, `spline-fit`, `spurious-signal`,
  `kde`), helpers `core/stats/nonparametric.py` and `core/stats/spurious_signal.py` (the latter standard library,
  for MOD-3 to share), tool contract `nonparametric_background.json` (1.2.0, applicability on all four operations),
  reference `references/nonparametric-background.md`, tests, the injection-recovery study.
- Out: choosing among parametric background families (MOD-3; it reuses `spurious_signal.py`); unbinned GP fits.

## Design
- Binned model y = r (F beta + g) + mu s + eps. r is a fixed log-quadratic reference (exp of a weighted quadratic fit
  to log y, bins within 3 signal widths of the mass left out, [Proposal]) so the GP models relative deviations; the
  fit runs in the scaled space y / r, where the model is the plain GP-plus-trend model and `vmodel_infer.Objective`
  is reused unchanged (test: Objective equality, and the scaled fit equals the GLS with kernel r_i r_j K_ij).
  Without the reference a single stationary amplitude on a steeply falling spectrum gave a spurious signal equal to
  the statistical error (exploration 1); without the window exclusion the reference followed part of the peak and
  the yield was biased low by about 2% on Asimov data (exploration 5).
- Signal absorption: GP length lower bound = 3 signal widths, spline knot spacing >= 2 widths ([Proposal]), refused
  below unless overridden; hyperparameters fitted with the signal column in the restricted likelihood (mu
  integrated), or on declared signal-free data (`hyperparameter_data`).
- Hyperparameter uncertainty: posterior grid (15 points per GP axis, 41 for the spline) around the mode, widened from
  +-5 to 10 and 20 Laplace sd while the edge weight exceeds 1e-3; outputs are mixtures (law of total variance);
  unresolved posteriors (ESS < 5 or edge weight) fail.
- Counts: Poisson variance iterated twice at the posterior mode.
- Spurious signal: yields on a background-only template at declared masses (hyperparameters from the template
  without a signal column; at each mass the reference the fit would use); declared threshold (no default); refused
  above; the measured maximum always carried as `spurious_systematic`, `total_error` = hypot. A yield without the
  scan is incomplete (exit 3). Template MC precision: error at the maximum above half the threshold needs
  `--mc-toys` (allowance = quantile 0.68 of toy maxima, [Proposal]).
- KDE: Gaussian, reflection, Silverman/Scott/fixed bandwidth, refusal below one signal width, bias h^2 f''/2
  relative to the peak density warned above 5% ([Proposal]), bootstrap covariance with the bandwidth re-selected.
- Registries: `core/OWNERS.json` stats files, `test_core_stats_guide` HELPERS, `test_cli_input_fuzz` NO_CLI,
  `test_cli_robustness` MISSING_FILE_ARGS, `test_reconstruction_old_recipes` LATER_CONTRACTS; capability-matrix
  row plus four applicability rows (T14 two-way check passes); capability-map item MOD-5 (fits-and-limits).
  No R6 row exemption added.

## Verification
- Baseline: campaigns static-fork and units-fork (see Batch runs).
- Targeted modules: rule of the brief (class 1 readers of changed files, class 2 import closure incl. readers of
  changed data files, class 3 whole-tree scanners and the fixed brief list), built by `$HUB/.hepstats/T2/modlist2.py`
  (FORK..d270f5b1d): 694 modules (`$HUB/.hepstats/MOD-5/modlist.tsv`; class1 36, class2 607, class3 51); the
  regenerated `core/stats/applicability_table.json` makes most of class 2. Lists `units-fork.list` (691: without the
  two new modules, absent at FORK, and without `tests.adapters.test_batch_privacy`, run alone as in INF-4) and
  `units-head.list` (693), ordered by `$HUB/.hepstats/T2/order.py` (estimated max chunk about 510 s). Nothing left
  out otherwise.
- Tests (login node, lrun, single-thread BLAS): `tests.core.test_nonparametric` and
  `tests.skills.hep_statistics.test_nonparametric_background` 39 OK together in 28.7 s;
  `tests.contracts.test_applicability_contracts` OK (106 s wall), `test_core_stats_guide` OK (after the dependency
  marker fix), `test_reconstruction_old_recipes` OK, `tests.skills.hep_statistics.test_cli_input_fuzz` OK (732 s
  wall under login-node load), `tests.skills.test_cli_robustness` OK (170 s).
- Login-node static checks at d270f5b1d's tree: check_layering ok, check_wiring --since FORK pass,
  check_instruction_text pass, insert_interpreter_guard --check ok, tool_contract.py on the new contract pass,
  reference_inventory regenerated (status ok), skill_scripts.py regenerated, capability_map.py --write (no errors).
  check_naming timed out on the login node (300 s): left to the static campaigns.
- Study: `studies/MOD-5/injection_recovery.prereg.json` committed first (331572e1b) before any study seed was run;
  pilot request one chunk.
- Full checks: static-head and units-head campaigns at HEAD.

## Independent review

## Test timings and optional modules
- `tests.core.test_nonparametric` plus `tests.skills.hep_statistics.test_nonparametric_background`: 28.7 s together
  on the login node (39 tests; each well under 60 s). Both need NumPy and SciPy (skip without them); none needs
  pyhf or ROOT. Not added to tools/module_timings.json or tools/optional_modules.json (brief).

## Deferred metamorphic tests
- None deferred: amplitude scaling (the spectrum times c: yield, error and spurious systematic times c) and the
  kind values/counts relation are in the CLI tests.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| MOD-5-static-fork-2 | full | 3bb3e9403 | static-fork (check, static layout) | requested | | | | | |
| MOD-5-static-head-4 | full | d270f5b1d | static-head (check, static layout) | requested | | | | | |
| MOD-5-units-fork-6 | pilot | 3bb3e9403 | units-fork (691 modules, 25 chunks of 28) | requested | | | | | |
| MOD-5-units-head-8 | pilot | d270f5b1d | units-head (693 modules: the FORK list plus the 2 new modules) | requested | | | | | |
| MOD-5-batch-privacy-fork-10 | pilot | 3bb3e9403 | batch-privacy-fork (tests.adapters.test_batch_privacy alone) | requested | | | | | |
| MOD-5-batch-privacy-head-12 | pilot | d270f5b1d | batch-privacy-head (the same) | requested | | | | | |
| MOD-5-injection-recovery-14 | pilot | d270f5b1d | injection-recovery (study, 2200 items, 44 chunks of 50; pilot = c0000) | requested | | | | | |
| MOD-5-static-fork-1, -static-head-3, -units-fork-5, -units-head-7, -batch-privacy-fork-9, -batch-privacy-head-11, -injection-recovery-13 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests above | | | | | |

## Open issues
- Merge notes: `core/OWNERS.json` stats files, `core-stats-commands.md` Contents (appends 24), README script and
  reference counts (fifty-two, twenty-two), capability matrix rows, capability-map item list of fits-and-limits,
  `core/stats/applicability_table.json` (regenerate after merging siblings) may meet sibling edits.
- `[Proposal]` values: length factor 3, knot factor 2, reference window 3 widths, amplitude Half-Normal scale 3 x
  RMS, grid ESS 5 and edge 1e-3, KDE bias 5%, bandwidth >= 1 signal width, template precision 0.5 and allowance
  quantile 0.68.
- Disclosure: login-node explorations computed means and coverage fractions before the preregistration (the
  orchestrator rule of 2026-12-10 was read afterwards); all are listed in the prereg's disclosure field.
