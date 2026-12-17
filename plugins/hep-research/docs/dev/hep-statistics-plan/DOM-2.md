# DOM-2 Multi-era joint fit

- Spec: Part B §6.8 DOM-2 (A5.2 row 4.1, P2; dependencies R1, TST-1, both merged); rules: §2, §3.1-§3.8
  (applicability, ledger, guards, vocabularies), §4 R1 (R1 approximation rule and its DOM-2 default control), §5,
  §7.1-§7.4, §8
- Branch / FORK: hepstats/dom-2 / 49f2c40a0d01636cfde552c9b0c545a2eccc91de (main after the 0.81.0 release)
- Status: done (ready for merge into integration). Step 10 at b7dd64801 complete: static-head3, batch-privacy-head3
  and units-head3 equal to the FORK and HEAD2 runs apart from the expected differences; drain recheck clean (06:00Z);
  study era_coverage2 passes (VALIDATION HEPSTATS-DOM2; unchanged code paths)

## Current state check
- Search commands (worktree at FORK): `rg -l -i 'multi[-_ ]era|era_correlation|mix_period_responses|multi_era'` over
  the plugin (docs/dev, CHANGELOG, VALIDATION excluded), then the hits read: `examples/multi-era-fit/` (run.py,
  artifacts), `skills/hep-detector/scripts/mix_period_responses.py`, hep-statistics `time-series-inference.md`
  §"Multi-era joint fits", `contracts/schemas/ext_measurement_spec.json` (`systematics[].era_correlation`, `eras[]`),
  `skills/hep-statistics/scripts/split_consistency.py`, hep-detector `response-and-forward-folding.md`,
  hep-measurement `analysis-design.md`, `tests/examples/test_multi_era_fit.py`,
  `tests/skills/hep_statistics/test_multi_era_joint_fit_s6.py`, capability-matrix rows 61, 95, 158.
- Findings, matching the spec's "Current state": the example `examples/multi-era-fit/run.py` is a hand-written
  two-era Poisson ML fit (coverage 0.6887 over 6000 intervals from 1000 toys) that uses `mix_period_responses.py
  stack`; `stack` writes `{kind: "stacked-response", eras, n_reco, n_truth, row_blocks [{era, rows [a, b]}], matrix,
  weights_applied, ...}`; the time-series reference gives guidance only; `split_consistency.py` has the Gaussian
  mode (`overall.p_asymptotic`) and the TST-1 unbinned mode (`overall.p_value`), exit 0/1/2/3, NumPy and SciPy.
  No general multi-era tool exists. No other package has a multi-era tool in progress.

## Scope
- (a) as specified, narrowed: the era systematics are normalization nuisances per era (correlated, uncorrelated,
  partial, or free), and backgrounds per era are fixed inputs. Shape and migration era systematics are out of scope
  (they belong in the per-era responses or templates; a spec systematic with `effect` other than normalization is
  rejected with that message). No merge option exists (the pretest estimator the spec forbids).
- The tool consumes the `mix_period_responses.py stack` output only; nothing in hep-detector is moved or merged (R5b
  not triggered). One pointer sentence in hep-detector `response-and-forward-folding.md` (pre-approved Q4 append).

## Design
- Files: `skills/hep-statistics/scripts/multi_era_fit.py` (standard library; its `split_consistency.py` subprocess
  needs NumPy and SciPy), `contracts/tool_contracts/multi_era_fit.json` (1.2.0, operation `fit`, method
  `multi-era-joint-fit`), regenerated `core/stats/applicability_table.json`, tests
  `tests/skills/hep_statistics/test_multi_era_fit.py` and `test_multi_era_fit_study.py`, the study
  `docs/dev/hep-statistics-plan/studies/DOM-2/era_coverage.py` with `era_coverage2.prereg.json` (and the superseded,
  unrun `era_coverage.prereg.json`); registrations
  (CHANGELOG Unreleased, LATER_CONTRACTS, MISSING_FILE_ARGS, skill_scripts.json, capability matrix and map, README,
  skill-scripts.md, core-stats-commands.md section 42, time-series-inference.md tool bullet, reference inventory).
- Model: a `model-spec/1` card (builtin binned-poisson), one channel per era; samples `era/phi_j` (bins mode:
  phi_0 the POI, the other Phi_j nuisances with lower bound 0) or `era/norm` (normalization mode, fixed shape), and
  background samples; era modifiers `constrained-normalization` with code-4 hi = 1 + c, lo = 1 - c and Gaussian
  auxiliary constraints, or `free-normalization`. Scheme (`nuisance_scheme`): correlated -> one parameter `name`;
  uncorrelated -> `name@era`; partial -> Cholesky components `name#k` of D rho D with coefficients sigma_e L_ek
  (a non-positive-definite rho is rejected); free -> free normalization on the listed eras. Fits, Hessian and
  unified profile intervals by `core/stats/intervals.py`.
- Order in `run_fit`: exposure-applied-once, era-correlation-declared, era-correlation-positive-definite,
  truth-bins-identified, era-normalization-identifiable (refuse, return), free-era-nuisance, split-consistency (run
  before the fit; Gaussian per-era estimates with first-order systematic covariance, free eras excluded; or the
  TST-1 unbinned mode with events for every era and an integer seed), then always the joint fit: boundary-minimum,
  fit-converged, regular-mle (refuse), asymptotic-counts (warn), hessian-pd (fail), profile-bracketed (fail).
  A missing NumPy/SciPy in the consistency step gives status incomplete (`split-consistency-not-run`).
- Conditions (contract): exposure-applied-once, era-correlation-declared, era-correlation-positive-definite,
  truth-bins-identified reject; era-normalization-identifiable refuses; free-era-nuisance warns; split-consistency
  warns (threshold 0.01 `[Proposal]`, overridable; the same alpha is passed to `split_consistency.py`, so an override
  changes the test level and is recorded); boundary-minimum, fit-converged, hessian-pd, profile-bracketed fail;
  regular-mle refuses; asymptotic-counts warns (10 expected events `[Proposal]`). Shared conditions davies,
  ensemble-consistency and flip-flopping `applies: false` with reasons.
- `results[POI].sigma` is the half-width of the 68.27% profile interval; the inverse finite-difference Hessian is
  reported as `sigma_hessian` and `covariance`. Reason (found in testing): with a POI and a shared era nuisance at
  high counts the two directions are nearly degenerate and the finite-difference Hessian over-states sigma by about
  2% (0.020422 against the exact 0.020018 at sigma_era = 0.02, N = 1.4e6), while the profile interval is exact to
  the code-4 linearity.
- Design deviations (recorded for review): (1) regular-mle is `refuse`, not `route`: `tool_contract.py` forbids a
  `route_to` naming another script's operation; (2) asymptotic-counts is `warn`, not `route`/`calibrate` (no
  calibration input exists for this operation); (3) `intervals._hessian`, a private helper, is used for the
  covariance; (4) code-4 hi/lo factors are the linear approximation for per-era widths and the partial components
  (slope at 0 equal to c within 4e-4 relative up to c = 0.05, measured).

## Verification
- Baseline: static and units campaigns at FORK (below, `## Batch runs`), prepared with the HEAD ones.
- Tests (`tests/skills/hep_statistics/test_multi_era_fit.py`, 25 tests, 43 s with lrun on the login node):
  oracles (shrinkage bias / (w2 delta) for the reference-era and the own-nuisance-per-era parametrizations on Asimov
  data; closed-form MLE and profile interval for diagonal responses; a correlated nuisance adding in quadrature;
  the partial scheme against GLS; a single free era nuisance removing that era's information; era-order invariance;
  the `examples/multi-era-fit` responses stacked by `mix_period_responses.py stack`), consistency (unbinned mode,
  NumPy missing -> incomplete, inconsistent eras warned with `results` unchanged under a threshold override),
  negatives (exposure never applied, undeclared correlation, non-positive-definite partial correlation, POI without
  expected yield, every era free refused, malformed inputs, measurement-spec era_correlation supplied and checked),
  boundary (fit on a bound refused, low counts warned), ledger (artifact and gate summary, override recorded,
  written model validates and `intervals.py` reproduces the interval, declarations equal the contract, --help
  without NumPy).
- Shrinkage oracle on the login node (normalization mode, one bin, N1 = 1e6, N2 = 4e5, Asimov): bias / (w2 delta) =
  1.0048 (sigma_era 0.01, 1 sigma), 1.0024 (0.005), 1.0002 (0.002, 2 sigma), 1.0080 (own nuisance per era, 0.01),
  1.0011 (N = 1e4 each); the deviation is linear in delta, as the linear-Gaussian limit predicts.
- Fixes during testing: sigma from the profile interval (above); the split-consistency alpha is the condition's
  threshold (an input key `consistency.alpha` removed); three test tolerances set from the measured noise.
- Study test (`test_multi_era_fit_study.py`, 4 tests, about 27 s; it reads era_coverage2): seed 999 runs, partition
  independence, verdict
  on synthetic counts (pass, fail, inconclusive), required keys, the committed preregistration's derivations.
- Static checks on the login node: ruff (new files, core, contracts) clean; mypy (222 files) no issues;
  check_naming `--base BASE_COMMIT` pass after the renames of e806e6a9f (before: 2 new `naming.common.forbidden`,
  `obj` and `data`); check_wiring `--since FORK`, check_layering, check_instruction_text, measure_entrypoints
  `--no-cli`, check_routing_static exit 0; no removed lines against FORK in CHANGELOG.md, VALIDATION.md or docs/dev;
  `tool_contract.py` on the new contract
  pass; `build_applicability_table --check` ok; `capability_map --check` ok; `reference_inventory --check` pass
  (time-series-inference.md 24559 B, below the 24 KB soft budget); `skill_scripts.py` regenerated;
  `insert_interpreter_guard --check` ok; `test_multi_era_joint_fit_s6` and `test_reconstruction_old_recipes` OK.
  no path joins by string in the new scripts. The full static part and `test_intervals_studies` at FORK and HEAD
  run in the static and units campaigns below.
- Targeted modules (brief rule, `$HUB/.hepstats/T2/modlist2.py` copied to `$HUB/.hepstats/DOM-2/`,
  FORK..f3201880a, rerun FORK..48c9afd48 with the same 773 modules, fixed list `$HUB/.hepstats/T2/fixed.list`): 773
  modules (`modlist2.tsv`: class1 40, class2 683,
  class3 glob 33, iterates-skills 4, fixed 4, help-runner 9; class 2 includes the closures of applicability.py (the
  table was regenerated) and `tests.core.test_intervals_studies`). `tests.adapters.test_batch_privacy` runs alone
  (batch-privacy campaigns): units-head 772, units-fork 770 (without the two new modules). 175 excluded
  (`modlist2.excluded.tsv`): 68 registered-profile tests (the static campaigns' profile-tests check) and 107 "no
  edge"; every excluded module grepped for the changed file names and sys.path.insert/import_module/run_path/
  spec_from_file_location (`excluded_dyn.txt`, 121 hits): generic plugin-root insertions, the profiles'
  `test_missing_dependency` run_path of their own scripts, and own-skill script folders (hep-computing, hep-detector,
  hep-measurement, hep-ml, hep-theory, hep-statistics `periodicity_scan`, the pbar example); none reaches a changed
  file (`test_summary_uproot_c4` reads the hep-computing and hep-theory READMEs, unchanged).

- Step 9 (review fixes, db9cc8b8f, aa281a285, b7dd64801): `test_multi_era_fit` 30 tests OK (102 s, lrun); login-node
  run of every class-1 reader of the step-9 changes (modlist2 48c9afd48..b7dd64801, `$HUB/.hepstats/DOM-2/
  step9.class1.list`, 46 modules, `step9.login.summ`): 46 of 46 OK, 969 tests, 2152 s; the class-2 readers (the
  applicability-table closure) run in the units-head3 campaign. ruff, mypy (222 files), check_naming (pass),
  check_wiring `--since FORK`, check_layering, check_instruction_text, check_routing_static, capability_map
  `--check`, build_applicability_table `--check`, insert_interpreter_guard `--check`, reference_inventory `--check`
  (after regeneration), tool_contract on the contract: all pass; no removed lines against FORK in CHANGELOG.md,
  VALIDATION.md or docs/dev. The module list at b7dd64801 equals the earlier one (773 modules, `modlist2.h3.tsv`): no
  new test module, so units-head3 uses the same order and chunking (34 chunks of 23).

- Step 10 result (HEAD b7dd64801, after the step-8 review fixes): static-head3 (8481600) 31 pass, 2 skip, equal check
  by check to static-fork and static-head2; batch-privacy-head3 (8483479) 1 module ok as at FORK; units-head3
  (pilot 8485149, full 8485619) 772 modules, 771 OK and event-display test_page with no tests (as on both earlier
  sides); against units-head2 only test_multi_era_fit differs (25 -> 30 tests), against units-fork only the two
  HEAD-only modules and the FORK-only test_constant_literals race failure. Records clean (no NUL, no font errors, no
  truncated logs). Drain recheck by the orchestrator at 06:00Z: clean (`sinfo -R` no drain on wn05, wn17, wn18, wn19,
  wn21, wn22; no sacctmgr events since 03:11Z), covering every window (the last closed 05:54:27Z). The study was not
  rerun: its code paths are unchanged since e806e6a9f.

## Independent review
- Step 8, 2026-12-17, fresh-context reviewer (findings saved by the orchestrator at
  `$HUB/.hepstats/tmp/review-dom2/findings.md`): 0 blocking, 4 should-fix, 9 notes. The study verdict "pass" was
  reproduced number by number from the merged file (sha256 012ea4a4e6c0…, 22/22 chunks), a login rerun of c0021 was
  bit-identical (45/45 keys), the 29 DOM-2 tests passed, the thresholds equal the preregistration and the design
  deviations were judged justified.
- Dispositions (step 9):
  - S1 omitted `era_nuisances` silently gave a merged fit: fixed in db9cc8b8f (the key is required; an explicit `[]`
    warns the new condition `no-era-nuisance`; the inconsistency message says nothing absorbs the difference when there
    are no era nuisances); contract and table updated; tests added.
  - S2 a failed split-consistency run gave status ok, TimeoutExpired uncaught: fixed in db9cc8b8f (a run that was
    attempted and gave no p-value is incomplete, `split-consistency-failed`; the timeout is caught); tests added.
    Fewer than two testable eras is not an attempt and stays a warning.
  - S3 CHANGELOG said the study was not run: fixed in aa281a285.
  - S4 "fixed backgrounds" while the study had none: capability matrix says "no background (fixed backgrounds
    supported but not covered by the study)" (aa281a285); VALIDATION is append-only, so a correction note is appended
    after HEPSTATS-DOM2.
  - N5 race times: corrected in this record (Batch runs).
  - N6 0.946 -> 0.945 in the capability matrix (aa281a285; the VALIDATION table already had 0.9455).
  - N7 prereg 1379 label and stale "approval": recorded under Open issues only (the preregistration is frozen).
  - N8 time-series bullet: the `<plugin root>/...` path and the by-hand `split_consistency.py` guidance restored
    (aa281a285; the file is 24576 B, at the soft budget, no warning).
  - N9 unequal-width partial GLS oracle: added (`test_partial_correlation_with_unequal_widths_matches_gls`).
  - N10 asymptotic-counts message formatted before the None check: fixed (db9cc8b8f).
  - N11 hep-detector sentence rewritten: restored byte for byte; the pointer is a separate appended line (Q4 append).
  - N12 `validated_range` []: OK as is (limits in the capability row and VALIDATION).
  - N13 this section filled.
- Study evidence: the fixes touch only `run_split`, `consistency`, `run_fit` and the docstring of multi_era_fit.py;
  the study uses `load_stack`, `nuisance_scheme`, `build_card`, `joint_fit`, `poi_names` and `_cl_key`, all unchanged
  (diff 48c9afd48..b7dd64801), so the era_coverage2 result stands without a rerun.

## Test timings and optional modules
- `tests.skills.hep_statistics.test_multi_era_fit` about 43 s (30 tests and about 102 s after the step-9 tests) and
  `tests.skills.hep_statistics.test_multi_era_fit_study`
  about 27 s (login node, lrun). Neither needs pyhf or ROOT; the consistency tests need NumPy and SciPy (the
  missing-NumPy test simulates the absence). Not added to `tools/module_timings.json` or
  `tools/optional_modules.json` (brief).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-2-static-fork-2 | full | 49f2c40a0 | static-fork (check, static layout; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config a26641e4f700, bundle 93cd6985a379; cap 48 core-hours | submitted (by the orchestrator) | 8452642 | COMPLETED, exit 0 (439 s, 1994 MB; hpa-wn19, 18:46-18:53Z) | 0.98 | complete (1/1) | 31 pass, 2 skip (claude-plugin-validate, codex-plugin-load), 0 fail |
| DOM-2-static-head2-18 | full | 48c9afd48 | static-head2 (same); 8-node exclusion (add_exclude_wn11); config 71fad10e9d29, bundle 9b133cb2c2cc; cap 48 core-hours | submitted (by the orchestrator) | 8453129 | COMPLETED, exit 0 (433 s, 2227 MB; hpa-wn19, 18:58-19:05Z) | 0.96 | complete (1/1) | 31 pass, 2 skip, 0 fail: equal to static-fork check by check (33 checks) |
| DOM-2-batch-privacy-fork-6 | pilot (single chunk, own pilot) | 49f2c40a0 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion (add_exclude_wn11); config 83bc183865e2, bundle 838a42d5930a; cap 3 core-hours | submitted (by the orchestrator) | 8453895 | COMPLETED, exit 0 (223 s, 379 MB; hpa-wn19) | 0.06 | complete (1/1) | 1 module ok |
| DOM-2-batch-privacy-head2-20 | pilot (single chunk, own pilot) | 48c9afd48 | batch-privacy-head2 (same); 8-node exclusion (add_exclude_wn11); config e2297a96a088, bundle 97509720cd05; cap 3 core-hours | submitted (by the orchestrator) | 8454467 | COMPLETED, exit 0 (213 s, 378 MB; hpa-wn19) | 0.06 | complete (1/1) | 1 module ok, equal to fork; closed |
| DOM-2-units-fork-13 | pilot (c0000 of 34) | 49f2c40a0 | units-fork (770 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1434 s); 8-node exclusion (add_exclude_wn11); config a2412503bb5e, bundle b20cf974888b; cap 69 core-hours | submitted (by the orchestrator) | 8455114 | COMPLETED, exit 0 (290 s, 252 MB; hpa-wn19) | 0.08 | 1/34 | 23 of 23 modules ok |
| DOM-2-units-head2-22 | pilot (c0000 of 34) | 48c9afd48 | units-head2 (772 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1436 s); 8-node exclusion (add_exclude_wn11); config ad25d38ff9ae, bundle 44fc2080b7f4; cap 69 core-hours | submitted (by the orchestrator) | 8455877 | COMPLETED, exit 0 (270 s, 133 MB; hpa-wn19) | 0.08 | 1/34 | 23 of 23 modules ok |
| DOM-2-era-coverage2-24 | pilot (c0000 of 22; preregistration approved 2026-12-16 by the orchestrator under the user's standing rule, progress Notes 798c1da1b) | 48c9afd48 | era-coverage2 (study era_coverage2, script era_coverage.py, 2200 items, 22 chunks of 100 (about 3.5 min each), seed 202666301, 1 CPU, 2000 MB, 1 h, throttle 10); 8-node exclusion (add_exclude_wn11); config fac88aaaa788, bundle c5177c23cbd1; cap 45 core-hours | submitted (by the orchestrator) | 8456585 | COMPLETED, exit 0 (120 s, 39 MB; hpa-wn19, 19:57-19:59Z) | 0.03 | 1/22 | 100 runs per coverage test, 0 failed in every row (outcome counts not read) |
| DOM-2-units-fork-26 | full | 49f2c40a0 | units-fork full (c0001-c0033, throttle 12); 1 CPU, 2000 MB, 01:30:00; 8-node exclusion (add_exclude_wn11); config 2e8850d4f268, bundle b20cf974888b (as the pilot); cap 104 core-hours | submitted (by the orchestrator) | 8466862 | COMPLETED, exit 0, 33 tasks (hpa-wn18, wn19, wn22; last end 23:32Z) | 2.17 | complete (34/34 with the pilot) | 770 modules: 768 OK, 1 FAILED (test_constant_literals, a race, below), 1 no tests (event-display test_page) |
| DOM-2-units-head2-28 | full | 48c9afd48 | units-head2 full (c0001-c0033, throttle 12); 1 CPU, 2000 MB, 01:30:00; 8-node exclusion (add_exclude_wn11); config 7244163fd2e7, bundle 44fc2080b7f4 (as the pilot); cap 104 core-hours | submitted (by the orchestrator) | 8468066 | COMPLETED, exit 0, 33 tasks | 2.11 | complete (34/34 with the pilot) | 772 modules: 771 OK, 1 no tests (event-display test_page); equal to FORK apart from the two new modules and test_constant_literals |
| DOM-2-era-coverage2-30 | full | 48c9afd48 | era-coverage2 full (c0001-c0021, throttle 10); 1 CPU, 1000 MB, 00:30:00; 8-node exclusion (add_exclude_wn11); config 2b621002dc16, bundle c5177c23cbd1 (as the pilot); cap 23 core-hours | submitted (by the orchestrator) | 8469100 | COMPLETED, exit 0, 21 tasks (hpa-wn18 10, wn19 11) | 0.70 | complete (22/22 with the pilot); merged sha256 012ea4a4e6c0… | verdict pass (below) |
| DOM-2-static-head3-32 | full | b7dd64801 | static-head3 (step 10, after the review fixes; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config 1c6d28110bc8, bundle 5624a99e9cba; cap 48 core-hours | submitted (by the orchestrator) | 8481600 | COMPLETED, exit 0 (477 s, 2100 MB; hpa-wn19, 02:46-02:54Z) | 1.06 | complete (1/1) | 31 pass, 2 skip, 0 fail: equal check by check to static-fork and static-head2 (33 checks) |
| DOM-2-batch-privacy-head3-34 | pilot (single chunk, own pilot) | b7dd64801 | batch-privacy-head3 (1 CPU, 2000 MB, 1 h); 8-node exclusion (add_exclude_wn11); config e6d8047e559b, bundle 2ffecc80f81f; cap 3 core-hours | submitted (by the orchestrator) | 8483479 | COMPLETED, exit 0 (266 s, 394 MB; hpa-wn19) | 0.07 | complete (1/1) | 1 module ok, equal to batch-privacy-fork; closed |
| DOM-2-units-head3-36 | pilot (c0000 of 34) | b7dd64801 | units-head3 (772 modules, the same order and chunking as units-head2; 1 CPU, 2000 MB, 1 h; throttle 12); 8-node exclusion (add_exclude_wn11); config 0092343ddab5, bundle eb638bdc6494; cap 69 core-hours | submitted (by the orchestrator) | 8485149 | COMPLETED, exit 0 (364 s, 320 MB; hpa-wn05, 03:11:27-03:17:31Z) | 0.10 | 1/34 | 23 of 23 modules ok |
| DOM-2-units-head3-38 | full | b7dd64801 | units-head3 full (c0001-c0033, throttle 12); 1 CPU, 2000 MB, 01:30:00; 8-node exclusion (add_exclude_wn11); config d980b7fba1d3, bundle eb638bdc6494 (as the pilot); cap 104 core-hours | submitted (by the orchestrator) | 8485619 | COMPLETED, exit 0, 33 tasks (wn19 24, wn05 9; 03:39-03:54Z; MaxRSS 829 MB) | 2.58 | complete (34/34 with the pilot) | 772 modules: 771 OK, 1 no tests (event-display test_page); equal to units-head2 apart from test_multi_era_fit 25 -> 30 tests, and to FORK apart from the two new modules and test_constant_literals |

- Superseded before submission: the plain block-5 requests DOM-2-static-fork-1, -static-head-3, -batch-privacy-fork-5,
  -batch-privacy-head-7, -units-fork-9, -units-head-11, -era-coverage-15, -static-head2-17, -batch-privacy-head2-19,
  -units-head2-21, -era-coverage2-23 (replaced by the exclusion requests); DOM-2-units-fork-10 and -units-head-12
  (exclusion requests written with kind full; re-requested as pilots, same config and bundle); DOM-2-static-head-4,
  -batch-privacy-head-8, -units-head-14 and -era-coverage-16 at f3201880a (check_naming found two forbidden names
  after the freeze; renamed in e806e6a9f, the preregistration superseded by era_coverage2, and the HEAD campaigns
  re-frozen at 48c9afd48). Their run worktrees
  `$HUB/run-DOM-2-{static-head,batch-privacy-head,units-head,era-coverage}` can be removed.
- Collection 2026-12-16 ~22:18Z (A9.6): all seven jobs ran on hpa-wn19, exit 0, 0 quarantined; no NUL bytes or empty
  files in outputs and records (only the two empty static `stderr.log`); `sinfo -R` at 22:18Z shows wn05, wn10 and
  wn17 drained (17:14Z and earlier), wn19 not drained; the last 2-hour window (era-coverage2 c0000, ended 19:59:42Z)
  closed at 21:59:42Z, so no chunk is suspect under the drain ruling.
- FORK/HEAD: static-fork and static-head2 equal check by check (33 checks, 31 pass and the same 2 skips);
  batch-privacy fork and head2 both 1 module ok. Units: the full comparison follows the full runs.
- Resources of the full requests (sized from the pilots, within S6): units 1 CPU, 2000 MB, 1:30:00. The worst chunk
  estimate from the per-module MAX table is 1436 s, times the 2.1 node factor 3016 s; 1:30:00 leaves 1.8x over that
  (the c0000 pilots took 290 s and 270 s against their 1434 s and 1436 s estimates); memory 2000 MB is 8x the pilots'
  252 MB. Study 1 CPU, 1000 MB, 0:30:00: the pilot chunk took 120 s and 39 MB (2.1x is 252 s; 7x time headroom).
  Plain block-5 requests DOM-2-units-fork-25, -units-head2-27 and -era-coverage2-29 are superseded by the exclusion
  requests -26, -28 and -30 (same bundles as the pilots).
- Collection of the full runs (2026-12-16 23:52Z): 87 of 87 array tasks COMPLETED, exit 0, 0 quarantined. Every
  chunk record scanned (`$HUB/.hepstats/DOM-2/compare_units.py`, `compare_units.txt`): no NUL bytes, no "Failed to
  find font"; each units module log ends with "Ran N tests" and OK or FAILED, except
  `skills.hep-computing.assets.event-display.test_page` ("NO TESTS RAN", on both sides, as in MOD-7); the study
  outputs non-empty and NUL-free. Nodes hpa-wn18, wn19, wn22: not in `sinfo -R` at 23:52Z and no `sacctmgr show
  event` since 18:00Z. The 2-hour drain windows were still open at the collection: wn22 until 2026-12-17 01:18:32Z,
  wn18 until 01:28:48Z, wn19 until 01:32:43Z.
- Units FORK/HEAD, module by module (status and test count, all 34 chunks): FORK 770 modules (768 OK), HEAD 772 (771
  OK); only at HEAD `tests.skills.hep_statistics.test_multi_era_fit` (OK, 25) and `test_multi_era_fit_study` (OK, 4);
  one difference: `tests.core.test_constant_literals` FAILED (3 tests, 1 error) at FORK, OK at HEAD. Cause: its rglob
  scan opened `core/simulation/_probe_scan_g4sim_digi.py`, a file that `tests.tools.test_g4sim_digi_packaging_scan`
  creates and removes; that module ran in units-fork c0026 (array task 8466862_25, 22:49:23-22:54:38Z; array task
  _k runs chunk c(k+1)) while c0029 (8466862_28, 22:51:09-22:54:24Z) ran test_constant_literals in the same run
  worktree; the real overlap is test_constant_literals about 22:53:41-22:53:53Z against the packaging scan's probe
  file about 22:53:50.9-22:53:52.6Z (times corrected after review note 5). A race between concurrent chunks, at the
  FORK commit, unrelated to DOM-2. `tests.contracts.test_reconstruction_old_recipes` (class 1, the new contract in
  LATER_CONTRACTS): OK (4) at FORK and HEAD; `tests.core.test_intervals_studies`: OK (11) on both sides.
- Study verdict (login node, `era_coverage.py verdict` of the run worktree at 48c9afd48 on the merged file, exactly as
  the preregistration says; `$HUB/.hepstats/jobs/DOM-2/era-coverage2.verdict.json`): **pass**, no inconclusive
  reason, 2200 runs and 0 failed in every row. Coverage (m = 6, z 2.394; line 0.6527 at 68.27%, 0.935 at 95%):
  A 0.6786 +- 0.0100 and 0.9455 +- 0.0048; B 0.6764 +- 0.0100 and 0.9500 +- 0.0046; C 0.6827 +- 0.0099 and
  0.9541 +- 0.0045; control A-naive 0.4409 +- 0.0106 (undercovers, as required). Bias "unbiased" (m = 3, z 2.394):
  A -0.000224 (bound 0.00141), B -0.000186 (0.00152), C -0.045 events (0.546), power conditions met; control (zero
  prediction on S) error 0.00279 > bound 0.00116 and >= requirement 0.00163: rejected. Bias "shrinkage" (m = 1,
  z 1.96): S mean 0.002787 against w2 delta 0.002844, difference 0.0000563 <= bound 0.000871, power met; control
  (unshrunk, prediction 0.007) error 0.00421 >= requirement 0.00135: rejected. VALIDATION section HEPSTATS-DOM2
  appended; capability-matrix row raised to the study's result for these configurations.
- After these edits, the 29 modules that read `capability-matrix.md` or `VALIDATION.md` (746 tests, lrun, login
  node): OK (58 skipped); `capability_map --check` and `check_wiring --since FORK` pass.
- Step 10: the plain block-5 requests DOM-2-static-head3-31, -batch-privacy-head3-33 and -units-head3-35 are
  superseded by the exclusion requests -32, -34 and -36 (b7dd64801). The FORK-side runs and the study are not rerun.
- Step-10 collection (2026-12-17 03:21Z): the three jobs exit 0; static-head3 equal check by check to static-fork and
  static-head2; batch-privacy-head3 1 module ok as at FORK; units-head3 c0000 23 of 23 ok. Records scanned: no NUL
  bytes, no "Failed to find font", every module log ends with OK or FAILED (all OK); the only empty file is the
  static `stderr.log`. Nodes: hpa-wn19 (static, batch-privacy) and hpa-wn05 (units pilot). `sinfo -R` at 03:21Z lists
  no hpa node; `sacctmgr show event` shows wn05's drain ending 03:10:59Z (back in service, ruling cfd1c5ea8: wn05
  and wn17 not excluded), 28 s before the pilot started; no event for wn19. 2-hour windows open at the collection:
  wn19 until 04:54:30Z (static) and 05:05:54Z (batch-privacy), wn05 until 05:17:31Z (units pilot).
- Full request units-head3 c0001-c0033 (sizing): per-module estimate = max(the MAX table `tmax.json`, the
  measured "Ran ... in" times of units-fork, units-head2 and units-head3, and the approver's 181 s and 132 s for
  `test_cli_input_fuzz_scripts_a` and `_b`); 37 list modules are absent from tmax.json, all measured in these
  campaigns (the fuzz modules 139 s and 120 s here). Worst chunk c0004 1582 s, times the 2.1 node factor 3322 s
  (below 1 h, but with 8% headroom only), so 1:30:00 as in units-head2 (1.6x over that); the pilot took 364 s against
  its estimate of 1382 s; memory 2000 MB (6x the pilot's 320 MB). The plain block-5 request DOM-2-units-head3-37 is
  superseded by the exclusion request DOM-2-units-head3-38 (the last request for the campaign).
- units-head3-38 collection (2026-12-17 04:24Z): 33 tasks COMPLETED 0:0. Module by module (status and "Ran N"):
  against units-head2 only test_multi_era_fit differs (OK 25 -> OK 30); against units-fork only the HEAD-only
  test_multi_era_fit (OK 30) and test_multi_era_fit_study (OK 4), and test_constant_literals (FAILED 3 at FORK, OK 3
  here). The known race: c0026 (test_g4sim_digi_packaging_scan, task _25, wn05 03:47:09-03:54:27Z) and c0029
  (test_constant_literals, task _28, wn19 03:47:42-03:52:06Z) overlapped again, and test_constant_literals passed.
  test_reconstruction_old_recipes OK (4) and test_intervals_studies OK (11) as on both earlier sides. Records: no NUL,
  no "Failed to find font"; the only log without OK/FAILED is event-display test_page ("NO TESTS RAN", as at FORK and
  HEAD2). Drain check at 04:24Z: `sinfo -R` lists no hpa node; `sacctmgr show event` has no event on wn05 or wn19
  after 03:10:59Z. Windows close at 05:53:28Z (wn19, last end 03:53:28Z) and 05:54:27Z (wn05, last end 03:54:27Z);
  the pilot windows close at 04:54:30Z, 05:05:54Z (wn19) and 05:17:31Z (wn05). Final drain check pending.
- HEAD for every step-7 HEAD-side campaign is 48c9afd48 (code, study, docs, inventory, CHANGELOG); the later record commit
  changes only this file. The module list at 48c9afd48 equals the one at f3201880a (modlist2 rerun,
  `modlist2.h2.tsv`).
- Nodes: `sinfo -R` 2026-12-16 ~17:40Z shows hpa-wn05, -wn10 and -wn17 drained (ceph_write_problem); wn10 is in the
  exclusion list, wn05 and wn17 are unschedulable.
- Expected use: static about 1 core-hour each, units about 13.5 core-hours each side (48430 s and 48370 s estimated),
  batch-privacy about 0.05 each, study about 1.2: about 30 core-hours in all, within the 2000 per package.

## Open issues
- A4 #5 resolved: the preregistration `studies/DOM-2/era_coverage2.prereg.json` (c02e62678, code e806e6a9f;
  supersedes the unrun `era_coverage.prereg.json`) was approved on 2026-12-16 by the orchestrator under the user's
  standing rule (progress Notes 798c1da1b); unchanged since. Study results were read only after the campaign was
  complete (verdict pass).
- The capability-matrix grade covers the study's configurations only (normalization era nuisances, no background:
  fixed backgrounds are supported but not covered by the study; high counts); low counts and shape or migration era
  systematics remain outside it.
- Preregistration text (frozen, not edited; review note 7): `toy_count_derivation` labels the section 7.1 minimum
  1379 with the 95% formula, but 1379 is the 68.27% value (the 95% minimum is 1210; the toy count 2200 meets both);
  its `approval` field still reads "pending", while the approval is recorded in the progress Notes (798c1da1b) and here.
- Contract `validated_range` is `[]` (review note 12): left as is; the validated limits are stated in the
  capability-matrix row and in VALIDATION HEPSTATS-DOM2 and its correction note.
- `tests.core.test_constant_literals` and `tests.tools.test_g4sim_digi_packaging_scan` can race when they run at the
  same time in one worktree (seen at FORK in units-fork c0029); not a DOM-2 change, noted for the orchestrator.
  They overlapped again in units-head3 (c0026 and c0029, 2026-12-17 03:47-03:52Z) without failing.
- The record commit, the VALIDATION section and the capability-matrix row change after the last campaign commit
  48c9afd48 (documentation only).
