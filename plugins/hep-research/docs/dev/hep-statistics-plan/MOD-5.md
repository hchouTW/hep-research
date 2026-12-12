# MOD-5 Nonparametric smoothing and background models

- Spec: Part B §6.4 MOD-5 (A5.2 row 3.1, depends on R1b, P2); rules: §4 R2 (R1 agreement rule), §3.5-§3.8
  (applicability, ledger), §7.1-§7.4
- Branch / FORK: hepstats/mod-5 / 3bb3e9403c071abc9083961d746c1cfc97897401 (hepstats/integration)
- Status: DONE_READY (step 7 complete): study verdict pass, FORK/HEAD static, privacy and units equal, step-10 readers
  695/695 as at the HEAD code commit; open gate-3 condition: kde graded demonstrated (no coverage study). Latest 2-h
  drain window of the evidence ends 2026-12-11T14:11:05Z (readers-final2b on hpa-wn11)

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
  the statistical error (explore1). The window exclusion was adopted at 09:47:26Z after the pilot.py toy means on
  the study's dijet40 configuration (gp 235.3, spline 236.4 at injected 250) had been seen; the Asimov value 246.4
  was read only afterwards (review r1 B2(c); the superseded prereg stated the order wrongly). Design decision for
  the user at the gate: the multiplicative log-quadratic reference and its window go beyond the spec (N11).
- Limitation (N6): the reference is fitted and then held fixed (its coefficient uncertainty is not propagated);
  `yield_scan` takes the hyperparameter grid from the template with the whole-range reference and the yields with
  the windowed one per mass.
- Signal absorption: GP length lower bound = 3 signal widths, spline knot spacing >= 2 widths ([Proposal]; the
  realized knot step, range / floor(range / spacing), is checked since r1 N1), refused below unless overridden;
  hyperparameters fitted with the signal column in the restricted likelihood (mu integrated), or on declared
  signal-free data (`hyperparameter_data`). The signal column is the effective guard; with it in the fit the length
  bound alone changes nothing measurable (review r1 probe), so the bound is the secondary guard, needed above all with
  `hyperparameter_data` (N2). The negative benchmark was replaced after the exploration output was seen (N2;
  disclosed in injection_recovery2.prereg.json).
- Hyperparameter uncertainty: posterior grid (15 points per GP axis, 41 for the spline) around the mode, widened from
  +-5 to 10 and 20 Laplace sd while the edge weight exceeds 1e-3; outputs are mixtures (law of total variance);
  unresolved posteriors (ESS < 5 or edge weight) fail.
- Counts: Poisson variance iterated twice at the posterior mode.
- Spurious signal: yields on a background-only template at declared masses (hyperparameters from the template
  without a signal column; at each mass the reference the fit would use); declared threshold (no default); refused
  above; the measured maximum always carried as `spurious_systematic`, `total_error` = hypot. A yield without the
  scan is incomplete (exit 3), and so is a fit reading a scan whose status is not ok (failed, incomplete, rejected,
  or refused for a condition other than the threshold; r1 B3). Template MC precision: error at the maximum above half the threshold needs
  `--mc-toys` (allowance = quantile 0.68 of toy maxima, [Proposal]).
- KDE: Gaussian, reflection, Silverman/Scott/fixed bandwidth, refusal below one signal width only with
  `--signal-width` (N5: documented), bias h^2 f''/2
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
  out otherwise. Profile test modules under hyphenated profile folders registered in profiles/registry.json are
  covered by the static campaigns' profile-tests:<id> checks at FORK and HEAD (user ruling 2026-12-07, TST-3 A4 #14):
  that is their exclusion reason where they are not in the list.
- Tests (login node, lrun, single-thread BLAS): `tests.core.test_nonparametric` and
  `tests.skills.hep_statistics.test_nonparametric_background` 39 OK together in 28.7 s;
  `tests.contracts.test_applicability_contracts` OK (106 s wall), `test_core_stats_guide` OK (after the dependency
  marker fix), `test_reconstruction_old_recipes` OK, `tests.skills.hep_statistics.test_cli_input_fuzz` OK (732 s
  wall under login-node load), `tests.skills.test_cli_robustness` OK (170 s).
- Login-node static checks at d270f5b1d's tree: check_layering ok, check_wiring --since FORK pass,
  check_instruction_text pass, insert_interpreter_guard --check ok, tool_contract.py on the new contract pass,
  reference_inventory regenerated (status ok), skill_scripts.py regenerated, capability_map.py --write (no errors).
  check_naming timed out on the login node (300 s): left to the static campaigns.
- Study, first version: `injection_recovery.prereg.json` (331572e1b, 09:56:28Z) was committed before the engine
  commit 37a02d3bf (10:14Z); no engine change happened in between (N10). Superseded, never run: its verdict needed a
  key it lacked (B1) and its disclosure was incomplete and misordered (B2).
- Study, current: `injection_recovery2.prereg.json` (0b202ab9f; applies to code commit 981707138; script
  `injection_recovery2.py`; seeds 202638101-202638108). Configurations: dijet40 (seen before the prereg: explored on
  the login node) and dijet4p36 (four-parameter dijet, 36 bins on [200, 272], signal 248 / width 2.5, injected 300;
  never run before the prereg, chosen by arithmetic only), each gp and spline x injected 0 and S: coverage m = 8,
  recovery m = 4. The strict R1 recovery bound (all 2200 runs, about 0.05 sd) and the two families (coverage,
  recovery, each at alpha 0.05) are deliberate (N7); whether recovery should instead be an approximation-rule case is
  a question for the user. Complete chronological disclosure in its `disclosure` field. Fast-tier test of the script:
  `tests.skills.hep_statistics.test_nonparametric_study` (run, merge, verdict, missing keys, prereg schema).
- After r1 (login node, lrun): `tests.core.test_nonparametric` 21 OK (22 s), `test_nonparametric_background` 20 OK
  (50 s; new: failed and incomplete scans, exit-3 template precision, metamorphic 1e-6), together 41;
  `test_nonparametric_study` 3 OK (about 10 to 32 s). Module list rebuilt at 0b202ab9f: 695 (the study test added); units-head2 694, units-fork2
  691 (unchanged list).
- Full checks: static-head2 and units-head2 campaigns at 0b202ab9f.

- Study verdict (2026-12-10, after collection 3): `injection_recovery2.py verdict` (script at 981707138, unchanged
  at HEAD) on the merged file of campaign injection-recovery2 (44 of 44 chunks, sha256 a87b8490964ce6e2; the merged
  counts equal the sum of the 44 chunk outputs) gives "pass" with no inconclusive reason; output
  `$HUB/.hepstats/MOD-5/verdict/injection_recovery2.verdict.json` (sha256 a25ce505cb94ad28). Every row, per C1:

  | configuration | seen | runs | failed | covered | coverage | pass | mean d | bound | power | recovery |
  |---|---|---|---|---|---|---|---|---|---|---|
  | gp_dijet40_s0 | yes | 2200 | 1 | 1624 | 0.7382 | yes | | | | |
  | gp_dijet40_s250 | yes | 2200 | 0 | 1597 | 0.7259 | yes | 0.094 | 2.051 | holds | yes |
  | spline_dijet40_s0 | yes | 2200 | 0 | 1577 | 0.7168 | yes | | | | |
  | spline_dijet40_s250 | yes | 2200 | 0 | 1583 | 0.7195 | yes | 0.289 | 1.913 | holds | yes |
  | gp_dijet4p36_s0 | no | 2200 | 0 | 1623 | 0.7377 | yes | | | | |
  | gp_dijet4p36_s300 | no | 2200 | 2 | 1591 | 0.7232 | yes | 0.507 | 2.556 | holds | yes |
  | spline_dijet4p36_s0 | no | 2200 | 0 | 1558 | 0.7082 | yes | | | | |
  | spline_dijet4p36_s300 | no | 2200 | 0 | 1558 | 0.7082 | yes | 0.676 | 2.426 | holds | yes |

  Threshold C - delta = 0.6527, binomial error at most 0.0097, z_coverage 2.498 (m = 8), z_recovery 2.498 (m = 4,
  two-sided), power tolerance 0.02 S (5.0, 6.0). No coverage or bias row fails, so C1 does not block the tested
  grade. Over-coverage 0.026 to 0.056: the spurious systematic is added in quadrature (conservative; the rule is
  one-sided).
- FORK/HEAD after collection 3: static-fork (8340585) and static-head3 (8342471) the same 32 statuses (30 pass, 2
  skip); test_batch_privacy 4 OK on both sides (8341100, 8342636; batch-privacy-head2-22 information only). Targeted
  modules: units-fork2 complete (690 OK; `skills.hep-computing.assets.event-display.test_page` "NO TESTS RAN", counted
  failed, as at FORK in other packages); units-head3 pilot c0000 28 OK, full run pending (units-head3-36).
- Content scans of all collected MOD-5 campaigns (scan_campaign.py, JSON validity, "Failed to find font"): clean; the
  only scan flag (units-fork2 c0020 TRUNC) is the event-display log ending in "NO TESTS RAN", not a truncation. 2-h
  rule: chunks ran on hpa-wn11, wn13, wn14, wn17; `sacctmgr show event` since 2026-12-09 shows no ceph_write_problem
  drain of these nodes after 2026-12-10T02:32Z, and the last chunk ended 18:31:17Z (checked 21:47Z), so no chunk is
  suspect.
- Units FORK/HEAD (after collection 5): units-fork2 (691) against units-head3 (non-failed chunks) plus units-head3b
  (the wn13 redo), module by module (status, test count, skip text from each log): the 691 common modules are
  identical; the three new MOD-5 modules are OK at HEAD (21, 20, 3 tests); the only non-OK module on both sides is
  the event-display test_page "NO TESTS RAN". Comparison output `$HUB/.hepstats/MOD-5/units-compare.txt`. 2-h rule:
  wn16, wn17, wn20 windows closed without a drain (checked 00:48Z); wn14 (units-head3b) closes 01:35Z, rechecked
  before DONE_READY. VALIDATION section HEPSTATS-MOD5-UNITS appended.
- Post-verdict docs (22745d60d): capability-matrix row graded tested (E6) for gp-fit, spline-fit and
  spurious-signal, kde stays demonstrated; VALIDATION section HEPSTATS-MOD5 appended.
  `tests.contracts.test_applicability_contracts` on the login node (lrun) after the grade change: 21 OK.

## Independent review
- Round r1 (step 8, 2026-12-10): REJECT. The engine math was verified correct. Blocking: B1 the verdict read a key
  missing from the prereg (KeyError) and the study script had no fast-tier test; B2 the prereg disclosure was
  incomplete and misordered (second pilot2 run, the truevar variant, explore1's fits, pilot.py absorb numbers, the
  window exclusion landed before the Asimov value was read and after the pilot toy means); B3 a failed or incomplete
  spurious-signal scan still let a fit return ok. Notes N1-N8, N10, N11. Fixes: 9612f5c20 (scan status carried,
  realized knot step, metamorphic 1e-6, exit-3 test, KDE docs, limitations, study script v2 and its test),
  981707138 (binomial check at the nominal level), 0b202ab9f (injection_recovery2.prereg.json: machine-readable keys,
  new seeds, supersedes, code commit, complete chronological disclosure, fresh configuration dijet4p36), f4825c168
  (record). All campaigns refrozen at throttle 12 (modules) and 10 (study).
- Round r2 (step 8, 2026-12-10): ACCEPT-CONDITIONAL. Record-only conditions C1 (verdict precedence), C2 (knot-step
  correction for dijet4p36), C3 (the crashed 10:45:35Z arithmetic check) and notes N-b to N-e, N7, recorded in
  f33280823 (see Open issues). The approver approved the 7 requests.
- Orchestrator decision after collection 1 (2026-12-10): keep injection-recovery2 at 0b202ab9f on condition that the
  renames of 2076edb83 do not change the study: c0000 rerun at 2076edb83 gives the identical result hash, and the
  import diff is renames only (d1e3e9264); batch-privacy-head3 refrozen at 2076edb83.
- Collection 3 (this commit): study verdict pass, FORK/HEAD static and privacy equal; the units comparison and the
  readers run are pending. No further independent review round yet.

## Test timings and optional modules
- `tests.core.test_nonparametric` 22 s, `tests.skills.hep_statistics.test_nonparametric_background` 50 s,
  `tests.skills.hep_statistics.test_nonparametric_study` 10-32 s on the loaded login node. All three modules need
  NumPy and SciPy (skip without them); none needs
  pyhf or ROOT. Not added to tools/module_timings.json or tools/optional_modules.json (brief).

## Deferred metamorphic tests
- None deferred: amplitude scaling (the spectrum times c: yield, error and spurious systematic times c, 1e-6) is in
  the CLI tests.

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
| MOD-5-static-head-4, -units-fork-6, -units-head-8, -batch-privacy-head-12, -injection-recovery-14 | | | | superseded after review r1 (code change; throttles above the 12-10 ruling) | | | | | |
| MOD-5-units-fork2-16 | pilot | 3bb3e9403 | units-fork2 (691 modules, 25 chunks of 28, throttle 12) | requested | | | | | |
| MOD-5-static-head2-18 | full | 0b202ab9f | static-head2 (check, static layout) | requested | | | | | |
| MOD-5-units-head2-20 | pilot | 0b202ab9f | units-head2 (694 modules: the FORK list plus the 3 new modules; throttle 12) | requested | | | | | |
| MOD-5-batch-privacy-head2-22 | pilot | 0b202ab9f | batch-privacy-head2 | requested | | | | | |
| MOD-5-injection-recovery2-24 | pilot | 0b202ab9f | injection-recovery2 (2200 items, 44 chunks of 50, throttle 10; pilot = c0000) | requested | | | | | |
| MOD-5-units-fork2-15, -static-head2-17, -units-head2-19, -batch-privacy-head2-21, -injection-recovery2-23 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| collection 1 (block 7) | | | | static-fork-2: 8340585_0 wn14 COMPLETED 464 s, 30 pass 2 skip 0 fail; static-head2-18: 8342157_0 wn13 COMPLETED 482 s, 28 pass 2 skip 2 fail (check_layering: 'ATLAS' in the reference, naming: 5 new names in nonparametric.py, both caused by MOD-5); batch-privacy-fork-10: 8341100_0 wn14 OK; batch-privacy-head2-22: 8342168_0 wn11 OK (same outcome); injection-recovery2-24 c0000: 8342150_0 wn11 COMPLETED 64 s, 84 MB, 50 runs per configuration, 0 failed, all 8 scans below threshold (counts only read) | | | | | |
| MOD-5-injection-recovery2-26 | full | 0b202ab9f | injection-recovery2 c0001-c0043 (same config hash and bundle as the pilot, throttle 10) | requested | | | | | |
| MOD-5-static-head3-28 | full | 2076edb83 | static-head3 (after the naming/layering fix) | requested | | | | | |
| MOD-5-units-head3-30 | pilot | 2076edb83 | units-head3 (the units-head2 list, 694 modules, throttle 12) | requested | | | | | |
| MOD-5-units-head2-20 | | | | superseded by units-head3-30 (code changed at 2076edb83 before it ran) | | | | | |
| MOD-5-injection-recovery2-25, -static-head3-27, -units-head3-29 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| hash check (orchestrator, 2026-12-10) | | 2076edb83 | injection-recovery2 c0000 rerun on the login node (lrun, job environment, the job's script command, cwd at the plugin root) from a clean extraction of 2076edb83 (6009 of 6009 tracked files, hashes checked) | | | | | | sha256 of the canonical JSON (sort_keys) of the collected c0000-a01.json "result" = sha256 of the local output = 34c26928e1f7ce5807ff0a4fc536d75fdea6b3d813f33b408332493b19c68b51: IDENTICAL; compared by hash only, no outcome read. git diff 0b202ab9f..2076edb83 on the files the study imports (core/stats/nonparametric.py, spurious_signal.py, toy_ensemble.py, core/simcal/vmodel_infer.py, the script and the prereg): only nonparametric.py changed, 13 lines, all renames (GRID_SPANS_SD, se_kernel, dS, lb, ZZ); no old name left. injection-recovery2-26 kept at 0b202ab9f |
| MOD-5-batch-privacy-head3-32 | pilot | 2076edb83 | batch-privacy-head3 (tests.adapters.test_batch_privacy alone; refrozen because the code changed) | requested | | | | | |
| MOD-5-batch-privacy-head3-31 | | | (plain block-5 request) | superseded by the 8-node exclusion request -32 | | | | | |
| MOD-5-batch-privacy-head2-22 | | | | information only: the HEAD evidence is batch-privacy-head3-32 | | | | | |
| collection 2 (block 7, 16:22Z) | | | | units-fork2-16 c0000: wn13, 15:25:28-15:27:10Z, exit 0, 28 modules ok, 0 failed, 0 timed out; scan_campaign: no problems (bad nodes wn12, wn22 only); 2-h recheck pending | | | | | |
| MOD-5-units-fork2-34 | full | 3bb3e9403 | units-fork2 c0001-c0024 (same list, config hash 732c32a5efaf and bundle 73706a2edb73 as the pilot; 8-node exclude list; throttle 12) | requested | | | | | |
| MOD-5-units-fork2-33 | | | (plain block-5 request) | superseded by the 8-node exclusion request -34 | | | | | |
| MOD-5-units-head2 campaign | | | | closed in the ledger by the orchestrator (information only) | | | | | |
| collection 3 (block 7, ~21:50Z) | | | | complete: units-fork2 (8342240 c0000, 8342597 c0001-c0024; wn11, wn13, wn14; 690 OK, 1 "NO TESTS RAN"), injection-recovery2 (8343157 c0001-c0043; wn13, wn17; merged 44/44), static-head3 (8342471 wn11, 30 pass 2 skip 0 fail), batch-privacy-head3 (8342636 wn14, OK); pilot done: units-head3-30 c0000 (8342871 wn13, 176 s, 28 OK). Closed in the ledger by block 7 after collection | | | | | |
| MOD-5-units-head3-36 | full | 2076edb83 | units-head3 c0001-c0024 (same list, config hash cbf29e2fb545 and bundle a78e8b43523e as the pilot; 8-node exclude list; throttle 12) | requested | | | | | |
| MOD-5-units-head3-35 | | | (plain block-5 request) | superseded by the 8-node exclusion request -36 | | | | | |
| collection 4 (units-head3 ended, state.json 23:04Z) | | | | units-head3-36 job 8346312: 21 of 24 chunks COMPLETED (wn16 18, wn17 1, wn20 2; c0018 last, ended 22:47:59Z), c0015, c0017, c0021 FAILED exit 120 on hpa-wn13 at about 22:34Z (array indices 14, 16, 20; empty Slurm logs, NUL bytes or truncated module logs). hpa-wn13 drained ceph_write_problem 22:37:33Z: the three are site faults (ruling 2026-12-08) and redone in units-head3b. No completed chunk ended on wn13 between 20:37:33Z and 22:37:33Z (c0000 ended 17:55:55Z, outside the window). units-head3 c0020 flag: the event-display "NO TESTS RAN" log. 2-h windows of the wn16, wn17, wn20 chunks run until 00:48Z: recheck before the comparison | | | | | |
| MOD-5-units-head3b-38 | pilot | 2076edb83 | units-head3b (redo of the wn13 failures; same list, manifest and resources as units-head3, only the campaign folder differs; 8-node exclude list; throttle 12; the pilot runs c0000) | withdrawn: orchestrator ruling 2026-12-10 ~23:30Z, the units-head3 pilot c0000 (same list, config content and resources) covers the redo under the 2026-12-09 ruling, as for CMB-1 | | | | | |
| MOD-5-units-head3b-40 | full | 2076edb83 | units-head3b c0015, c0017, c0021 (config hash 5f629d480ff3, bundle 84cd0ab813d0, the same as the pilot -38) | requested | | | | | |
| MOD-5-units-head3b-37, -39 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests -38, -40 | | | | | |
| collection 5 (units-head3b) | | | | units-head3b-40 job 8348141 on hpa-wn14: c0015, c0017, c0021 COMPLETED (283-375 s), 84 of 84 modules OK; scan clean. units-head3 and units-head3b closed in the ledger after the comparison | | | | | |
| MOD-5-readers-final-42 | pilot (c0000) | ff541b48b | readers-final (step-10 readers for the docs commits after 2076edb83; 695 modules, 20 chunks of 35 (last 30), 8-node exclude list, throttle 12, 1 CPU / 2000 MB / 01:00:00; config hash 56e6ece8f20a, bundle 8e82e78dacee) | REJECTED by the approver on item 5 (timing): with each module at its maximum over all timing sources, 9 chunks held two or more modules over 300 s; withdrawn | | | | | |
| MOD-5-readers-final-41 | | | (plain block-5 request) | superseded by the 8-node exclusion request -42 | | | | | |
| MOD-5-readers-final2-44 | pilot (c0000) | ff541b48b | readers-final2 (the same 695 modules, re-ordered by the approver's per-module maximum table `$HUB/.hepstats/tmp/approver-SEL-2b/tmax.json`, max with the HEAD-measured times; 32 chunks of 22 (last 13), at most one module over 300 s per chunk (30 such modules), about 1350 s per chunk at those maxima; 8-node exclude list, throttle 12, 1 CPU / 2000 MB / 01:00:00; config hash 8565e578e883, bundle a2d9ed7b770b) | requested | | | | | |
| MOD-5-readers-final2-43 | | | (plain block-5 request) | superseded by the 8-node exclusion request -44 | | | | | |
| collection 6 (readers-final2 pilot) | | | | readers-final2-44 c0000: job 8351519_0 on hpa-wn14, 02:31:56-02:37:13Z, 320 s, 150 MB, 22 of 22 modules OK; scan clean; no wn14 drain (checked 05:27Z), so its 2-h window and the units-head3b one (01:35Z) closed clean. Drains of 2026-12-11 (wn13 02:26, wn29 03:36, wn32 03:59, wn17 04:38, wn16 05:03) are more than 2 h after every MOD-5 chunk on those nodes | | | | | |
| MOD-5-readers-final2-46 | full | ff541b48b | readers-final2 c0001-c0031 (RES 1 CPU / 2000 MB / 01:00:00 from the pilot: the heaviest estimated chunk ran in 320 s; config hash 8565e578e883 and bundle a2d9ed7b770b as the pilot; 8-node exclude list; throttle 12) | requested | | | | | |
| MOD-5-readers-final2-45 | | | (plain block-5 request) | superseded by the 8-node exclusion request -46 | | | | | |
| collection 7 (readers-final2 full) | | | | readers-final2-46 job 8356961: c0001-c0031 COMPLETED 06:08-06:22Z (hpa-wn11, wn12, wn13, wn14); with the pilot 695 module logs: 694 OK and the event-display test_page "NO TESTS RAN" (as at FORK and in every earlier run); no NUL bytes in logs or outputs, valid JSON, no font error. Ceph incident 07:30-07:37Z drained wn12 (07:33:19Z) and wn13 (07:32:58Z): c0016, c0017, c0027, c0028 (wn12) and c0029, c0030 (wn13) ended within 2 h and are suspect, redone in readers-final2b. wn11 and wn14 not drained (windows closed 08:22Z) | | | | | |
| MOD-5-readers-final2b-48 | pilot (c0000 alone) | ff541b48b | readers-final2b (redo: exactly the 132 modules of readers-final2 c0016, c0017, c0027, c0028, c0029, c0030 in the same per-chunk layout, new c0000-c0005; at most one module over 300 s per chunk by the per-module maxima; dry run 6/6 exit 0; 8-node exclude list; config hash 4687ea75a711, bundle 67cc2c56a491) | requested | | | | | |
| MOD-5-readers-final2b-47 | | | (plain block-5 request) | superseded by the 8-node exclusion request -48 | | | | | |
| collection 8 (readers-final2b pilot) | | | | readers-final2b-48 c0000 (old readers-final2 c0016): job 8360032_0 on hpa-wn11, 11:04:27-11:08:49Z, 270 s, 130 MB, 22 of 22 OK; no NUL, no truncation, no timeout, no overlap with 07:20-07:50Z; wn11 not drained (2-h window to 13:09Z). Re-scan at 11:20Z of the 26 valid readers-final2 chunks (wn11, wn14; 563 module logs, outputs and Slurm logs): no NUL bytes, every log OK except test_page "NO TESTS RAN", no timeout, none overlapping 07:20-07:50Z | | | | | |
| MOD-5-readers-final2b-50 | full | ff541b48b | readers-final2b c0001-c0005 (old c0017, c0027, c0028, c0029, c0030; RES 1 CPU / 2000 MB / 01:00:00 from the pilot; config hash 4687ea75a711 and bundle 67cc2c56a491 as the pilot; 8-node exclude list) | requested | | | | | |
| MOD-5-readers-final2b-49 | | | (plain block-5 request) | superseded by the 8-node exclusion request -50 | | | | | |
| collection 9 (readers-final2b full) | | | | readers-final2b-50 job 8360232: c0001-c0005 COMPLETED on hpa-wn11, 12:04:01-12:11:05Z, 229-427 s, at most 373 MB, 110 of 110 OK; no NUL (records, outputs, Slurm logs), no truncation, no timeout, no overlap with 07:20-07:50Z; wn11 not drained (checked 13:15Z; latest 2-h window ends 14:11:05Z). readers-final2 and readers-final2b closed in the ledger | | | | | |

## Open issues
- Merge notes: `core/OWNERS.json` stats files, `core-stats-commands.md` Contents (appends 24), README script and
  reference counts (fifty-two, twenty-two), capability matrix rows, capability-map item list of fits-and-limits,
  `core/stats/applicability_table.json` (regenerate after merging siblings) may meet sibling edits.
- `[Proposal]` values: length factor 3, knot factor 2, reference window 3 widths, amplitude Half-Normal scale 3 x
  RMS, grid ESS 5 and edge 1e-3, KDE bias 5%, bandwidth >= 1 signal width, template precision 0.5 and allowance
  quantile 0.68.
- Disclosure: login-node explorations computed means and coverage fractions on dijet40 before the preregistration
  (the orchestrator rule of 2026-12-10 was read afterwards); the reference window and the recovery reference value
  were chosen after those outcomes; all runs and values, in order, are in injection_recovery2.prereg.json. The
  fresh configuration dijet4p36 is the evidence not tuned on.
- Differences from LHC practice (N8, also in the reference): one threshold kind per run (ATLAS accepts 10% of the
  expected signal OR 20% of sigma_stat), the MC relaxation as a quantile of toy maxima, the scan hyperparameters
  from the template without a signal column.
- Review r1 orchestrator decisions (reported to the user by the orchestrator): new prereg instead of editing, a
  fresh configuration, prereg before any request.
- Review r2 (ACCEPT-CONDITIONAL) record conditions:
  - C1, verdict precedence: the prereg's prose says "fail when any test fails", but `injection_recovery2.py` at the
    prereg's code commit 981707138 returns "inconclusive" whenever any inconclusive reason exists, also over a fail.
    Orchestrator ruling, written here before the verdict: the committed script decides the overall label; the
    verdict report lists every row with its own outcome (coverage_pass, recovery_pass, power_condition), and any
    failing coverage or bias row blocks the tested grade whatever the overall label.
  - C2, correction: the knot step is NOT unchanged for dijet4p36 (prereg disclosure and the earlier record text are
    wrong there): the old code (ceil) would use 15 intervals of 4.8 (1.92 widths, below the 2-width guard), the new
    code (floor) 14 intervals of 5.14 (2.06 widths). dijet40 is unchanged (15 intervals of 4.0). No evidence impact:
    dijet4p36 was never run under either code. The prereg's machine-readable content and code_commit are correct.
  - C3, disclosure: at 10:45:35Z the arithmetic script that chose dijet4p36 also tried a least-squares log-quadratic
    fit of the noiseless dijet4p36 b ("max log-quad resid", a check of how well the reference describes it); it
    crashed on ModuleNotFoundError (numpy) before printing anything, so no information was gained.
  - N-b: dijet4p36 is the gentler spectrum (falls by a factor 2.9 over its range, against 22 for dijet40; close to
    log-quadratic), so it is not untuned evidence for the steep-falling regime where the design was tuned; a later
    package may add a steep fresh configuration.
  - N-c: unit-test runs (t1-t3, the r1/r2 reruns) and the fast-test run (seed 11, two toys, dijet40, verdict
    inconclusive, nothing printed) used the dijet40 shape; they give software pass/fail only, no study outcomes.
  - N-d: a scan refused for the threshold that also fails template-mc-precision makes the fit incomplete rather than
    refused (deliberate).
  - N-e: the prereg's "N >= 2166" should read 2167 (the integer above 2166.2); N = 2200 meets it.
  - N7 stays recorded as deliberate: recovery uses the R1 agreement rule; changing it to the approximation rule would
    need a new prereg.
- After static-head2 (2 failures, both MOD-5's): 2076edb83 renames GRID_SPANS_SD, se_kernel, dS, self.lb, self.ZZ
  (check_naming new findings) and removes the experiment name from the reference (check_layering); behaviour is
  unchanged, so the study keeps running at 0b202ab9f (prereg code commit 981707138; the only later core change is
  these renames). Login node at 2076edb83: check_naming --base FORK pass (no new findings), check_layering ok, the
  three MOD-5 test modules OK, reference inventory ok. 2-h rule for the collected chunks: wn11, wn13, wn14 not
  drained at 15:22Z; recheck at the next collection (last end 14:17Z).
- After collection 3:
  - Gate 3 condition: the `kde` operation is graded demonstrated, not tested: it has oracle, negative benchmarks and
    ledger tests, but no coverage test of its bootstrap covariance. Reaching tested needs a preregistered KDE coverage
    study (a follow-up package or a MOD-5 extension; the user decides).
  - Readers run (R3a style: one `+`-joined token, dry-run argparse, at most about 35 modules per chunk with the slow
    modules spread) for the post-verdict docs (capability-matrix, VALIDATION, record): frozen after units-head3 is
    collected, because its comparison adds a VALIDATION section.
  - Run worktrees `$HUB/run-MOD-5-*` of closed campaigns are left for the orchestrator to remove (the package does not
    touch `$REPO`).
- Step-10 readers list (readers-final, frozen at ff541b48b): the changed files since the HEAD campaign commit
  2076edb83 are VALIDATION.md, docs/capability-matrix.md and this record. `modlist2.py` (copy in
  `$HUB/.hepstats/MOD-5/readers/`; FORK 2076edb83, HEAD ff541b48b, empty earlier list, the brief's fixed list) finds 29
  reader .py files (`modlist2.readers.tsv`: propagation_fit.py, the cr workflow checks, tools/check_wiring,
  check_ownership, reference_inventory, validation_volumes and others) and selects 695 modules: class 1 25, class 2 610
  (import closure into a reader; the closure search follows every edge, the via label is only the first found),
  class 3 60 (globs, --help runners, fixed list). That is the 694-module units list plus
  `tests.adapters.test_batch_privacy`. UNC-4's valreaders.list, R3a's readers-final2 list and the brief's step-10
  names add nothing present in this tree (test_simcal_engine, tests.skills.test_shipped_links and
  tests.tools.test_handoffs do not exist here). Excluded: 66 registered-profile modules (static profile-tests checks)
  and 122 with no edge. Each of the 122 was grepped for VALIDATION, capability matrix, hep-statistics-plan, MOD-5,
  sys.path.insert, import_module(, run_path, spec_from_file_location, subprocess and globs: none names a changed
  file; the only dotless import_module (`test_calo_scenarios` -> `t08_scenarios` -> `calo_recipe`) reaches no reader.
  Ordered by the per-module times measured in the HEAD runs (`order.py`, slowest first, balanced): 20 chunks, about
  555 s each, at most one module over 300 s per chunk (test_momentum_scale_fit c0000, test_propagation_fit_m1 c0001,
  test_cli_input_fuzz c0002). Dry-run proof (`readers/dryrun.py`, every chunk's command rendered from the frozen
  spec and manifest and passed through hepstats_job.main() with its real argparse and worktree checks, the module
  runner replaced by a recorder): 20 of 20 chunks exit 0, 695 modules covered once each
  (`$HUB/.hepstats/MOD-5/readers/readers-final.dryrun.txt`). Pilot c0000 first, then a full request for c0001-c0019.
- readers-final-42 rejection (item 5, timing): its chunking used only the HEAD-measured per-module times, so with the
  maxima over all sources 9 chunks held two or more modules over 300 s. readers-final2 uses the same 695-module list
  ordered by max(approver tmax.json, HEAD times) (`$HUB/.hepstats/MOD-5/readers/timing.max.summ`, `readers2.list`):
  32 chunks of 22, each of the 30 slow modules alone in its chunk, about 1350 s per chunk. Dry run
  (`readers/readers-final2.dryrun.txt`): 32 of 32 chunks exit 0, 695 modules covered once.
- Step-10 readers result (readers-final2 valid chunks on hpa-wn11 and hpa-wn14, 26 chunks, 563 modules, plus readers-final2b,
  6 chunks, 132 modules, replacing the six chunks on hpa-wn12 and hpa-wn13 drained at about 07:33Z on 2026-12-11): all
  695 modules ran at ff541b48b; 694 OK and `skills.hep-computing.assets.event-display.test_page` "NO TESTS RAN". Status,
  test count and skip text equal the HEAD code runs at 2076edb83 (units-head3, units-head3b, batch-privacy-head3) for
  every module, so the post-verdict docs changed no reader's result. Scans (NUL in records, outputs and Slurm logs,
  truncation, timeouts, overlap with the 07:20-07:50Z incident) clean, last re-scan 13:15Z.

