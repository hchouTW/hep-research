# DOM-2 Multi-era joint fit

- Spec: Part B §6.8 DOM-2 (A5.2 row 4.1, P2; dependencies R1, TST-1, both merged); rules: §2, §3.1-§3.8
  (applicability, ledger, guards, vocabularies), §4 R1 (R1 approximation rule and its DOM-2 default control), §5,
  §7.1-§7.4, §8
- Branch / FORK: hepstats/dom-2 / 49f2c40a0d01636cfde552c9b0c545a2eccc91de (main after the 0.81.0 release)
- Status: in progress (step 7 prepared: WAITING_JOBS for the static, units, batch-privacy and study-pilot requests
  below; the study preregistration era_coverage2 awaits approval, A4 #5)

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

## Independent review

## Test timings and optional modules
- `tests.skills.hep_statistics.test_multi_era_fit` about 43 s and `tests.skills.hep_statistics.test_multi_era_fit_study`
  about 27 s (login node, lrun). Neither needs pyhf or ROOT; the consistency tests need NumPy and SciPy (the
  missing-NumPy test simulates the absence). Not added to `tools/module_timings.json` or
  `tools/optional_modules.json` (brief).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-2-static-fork-2 | full | 49f2c40a0 | static-fork (check, static layout; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config a26641e4f700, bundle 93cd6985a379; cap 48 core-hours | not submitted | - | - | - | - | - |
| DOM-2-static-head2-18 | full | 48c9afd48 | static-head2 (same); 8-node exclusion (add_exclude_wn11); config 71fad10e9d29, bundle 9b133cb2c2cc; cap 48 core-hours | not submitted | - | - | - | - | - |
| DOM-2-batch-privacy-fork-6 | pilot (single chunk, own pilot) | 49f2c40a0 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion (add_exclude_wn11); config 83bc183865e2, bundle 838a42d5930a; cap 3 core-hours | not submitted | - | - | - | - | - |
| DOM-2-batch-privacy-head2-20 | pilot (single chunk, own pilot) | 48c9afd48 | batch-privacy-head2 (same); 8-node exclusion (add_exclude_wn11); config e2297a96a088, bundle 97509720cd05; cap 3 core-hours | not submitted | - | - | - | - | - |
| DOM-2-units-fork-13 | pilot (c0000 of 34) | 49f2c40a0 | units-fork (770 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1434 s); 8-node exclusion (add_exclude_wn11); config a2412503bb5e, bundle b20cf974888b; cap 69 core-hours | not submitted | - | - | - | - | - |
| DOM-2-units-head2-22 | pilot (c0000 of 34) | 48c9afd48 | units-head2 (772 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1436 s); 8-node exclusion (add_exclude_wn11); config ad25d38ff9ae, bundle 44fc2080b7f4; cap 69 core-hours | not submitted | - | - | - | - | - |
| DOM-2-era-coverage2-24 | pilot (c0000 of 22; needs the preregistration approved first, A4 #5) | 48c9afd48 | era-coverage2 (study era_coverage2, script era_coverage.py, 2200 items, 22 chunks of 100 (about 3.5 min each), seed 202666301, 1 CPU, 2000 MB, 1 h, throttle 10); 8-node exclusion (add_exclude_wn11); config fac88aaaa788, bundle c5177c23cbd1; cap 45 core-hours | not submitted | - | - | - | - | - |

- Superseded before submission: the plain block-5 requests DOM-2-static-fork-1, -static-head-3, -batch-privacy-fork-5,
  -batch-privacy-head-7, -units-fork-9, -units-head-11, -era-coverage-15, -static-head2-17, -batch-privacy-head2-19,
  -units-head2-21, -era-coverage2-23 (replaced by the exclusion requests); DOM-2-units-fork-10 and -units-head-12
  (exclusion requests written with kind full; re-requested as pilots, same config and bundle); DOM-2-static-head-4,
  -batch-privacy-head-8, -units-head-14 and -era-coverage-16 at f3201880a (check_naming found two forbidden names
  after the freeze; renamed in e806e6a9f, the preregistration superseded by era_coverage2, and the HEAD campaigns
  re-frozen at 48c9afd48). Their run worktrees
  `$HUB/run-DOM-2-{static-head,batch-privacy-head,units-head,era-coverage}` can be removed.
- HEAD for every HEAD-side campaign is 48c9afd48 (code, study, docs, inventory, CHANGELOG); the later record commit
  changes only this file. The module list at 48c9afd48 equals the one at f3201880a (modlist2 rerun,
  `modlist2.h2.tsv`).
- Nodes: `sinfo -R` 2026-12-16 ~17:40Z shows hpa-wn05, -wn10 and -wn17 drained (ceph_write_problem); wn10 is in the
  exclusion list, wn05 and wn17 are unschedulable.
- Expected use: static about 1 core-hour each, units about 13.5 core-hours each side (48430 s and 48370 s estimated),
  batch-privacy about 0.05 each, study about 1.2: about 30 core-hours in all, within the 2000 per package.

## Open issues
- A4 #5: the preregistration `studies/DOM-2/era_coverage2.prereg.json` (c02e62678, code e806e6a9f; it supersedes
  `era_coverage.prereg.json` (dc00fdccc), never run, after two names were renamed) awaits approval before its pilot
  DOM-2-era-coverage2-24 is submitted. Design: N = 2200 (binomial error at 68.27% <= 0.01 needs 2166; §7.1 minimum 1379
  for m = 6), chunks of 100 (about 3.5 min each), seed 202666301; coverage at 68.27% and 95% in A (reference era,
  sigma_era 0.02), B (own nuisance per era, 0.01), C (bins mode, partial correlation 0.5, widths 0.01/0.02), all
  unconditional-prior; the coverage control A-naive (A's data without nuisances; expected 0.44) must undercover;
  bias family "unbiased" (A, B, C; tau 0.1 sigma_ref; control: the zero prediction on the shifted ensemble S, true
  bias 0.36 sigma_ref) and family "shrinkage" (S: 1 sigma_era shift of 0.007, w2 = 0.406, prediction w2 delta,
  tau 20% relative; control: the unshrunk weight 1, the R1 default control for DOM-2). Estimated 1.2 CPU-hours.
  Recommendation: approve as written.
- The capability-matrix row says tested (fast tier) with no coverage claim until the study has run.
