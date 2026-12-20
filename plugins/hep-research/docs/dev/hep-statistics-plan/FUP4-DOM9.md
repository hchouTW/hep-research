# FUP4-DOM9 Amplitude-fit bias: cause, correction, third study

- Spec: Part B §6.8 DOM-9, §7.1 (four-part set), A9.6 (outcome-motivated study); user 2026-12-19 "fix Open items
  recorded at gate 4", decision "DOM-9: further bias study"; brief-common "Post-phase-4 follow-ups"
- Branch / FORK: hepstats/fup4-dom9 / cb5eef14f (main 0.82.0)
- Status: WAITING_APPROVAL (full requests: study c0001-c0024, units-fork and units-head c0001-c0049); pilots and
  static-head done. Grade of
  amplitude_and_angular.py: experimental until the study verdict.

## Current state check
- DOM-9-recovery (FAIL) and DOM-9-recovery2 (FAIL: amplitude-small-mc re_NR +0.0710, amplitude-large-mc re_P
  -0.0765 against z_b SE 0.064-0.065) in DOM-9.md and VALIDATION HEPSTATS-DOM9-STUDY2. The tool reported the plain
  MLE of the ratio coefficients; no bias estimate anywhere (`rg -n -i 'bias' amplitude_and_angular.py`: only the
  sWeights text). Evidence ledger: no Cox-Snell or Firth source (`rg -i 'cox|snell|firth' docs/evidence`).
- Seeds: brief's next block 202666201 is taken (161 hits); the 202669xxx scan is in the preregistration.

## Scope
- Step A: N-scaling and truth dependence of the bias at non-study seeds; cause. Step B: principled correction with
  the four-part set; MLE kept as additive fields. Step C: a new preregistered study (third), pilot c0000 first.
- Not done: second-order bias, an sWeights expansion, a pull definition free of the Wald error-correlation offset
  (a design change: profile or score intervals), a fourth study.

## Design
- Step A (development code and npz in `$HUB/.hepstats/tmp/FUP4-DOM9/`, not committed; fast analytic replica of the
  fit, equal to the tool to 1e-6). Cox-Snell first-order bias from expectations over 4e5 phase-space points,
  sqrt(N) b / sigma for (re_P, im_P, re_NR, im_NR):

| Truth | re_P | im_P | re_NR | im_NR |
|---|---|---|---|---|
| study (1.2, 1.0, -3.0, 4.0) | -2.241 | -0.486 | -0.081 | -1.819 |
| P x 0.5 | -1.58 | -0.285 | 1.222 | -1.855 |
| P x 2 | -4.698 | 2.315 | 0.53 | -5.212 |
| NR x 0.5 | -2.385 | -0.53 | 0.369 | -2.16 |
| NR x 2 | -1.461 | -1.123 | -0.077 | -0.772 |
| NR rotated (1.2, 1, -4, -3) | 1.042 | -0.225 | -2.423 | 3.728 |
| P real (1.56, 0, -3, 4) | -2.122 | 0.292 | 0.327 | -1.594 |

  Toy mean pulls (raw -> corrected; total error; no J unless stated):

| Run | Raw | Corrected |
|---|---|---|
| N 2000, MC 4000, 7941 toys (SE 0.011) | -0.058, +0.003, +0.031, -0.034 | -0.021, +0.009, +0.025, +0.008 |
| same, estimator bias / toy sd | -0.037, 0.000, -0.003, -0.041 | +0.001, +0.006, -0.008, +0.003 |
| N 2000, MC 4000, 2500 toys, with J | -0.060, -0.021, +0.035, -0.036 | -0.027, -0.014, +0.029, -0.007 |
| N 2000, MC 1e5, 2490 toys | -0.068, -0.022, +0.032, -0.045 | -0.017, -0.013, +0.032, -0.002 |
| N 300, MC 600 / 15000 | re_P -0.199 / -0.158 | -0.086 / -0.029 |
| N 1000, MC 2000 / 50000 | re_P -0.113 / -0.058 | -0.057 / +0.015 |

  With J the widths are 1.000, 1.022, 1.005, 1.005 and coverage 0.69, 0.67, 0.68, 0.67 (without J the im_NR width
  was 0.957 at one run). Cause: the O(1/N) ML bias from the ratio parameterisation and the likelihood curvature,
  plus an O(1/N_MC) part (the normalization is a ratio of MC sums). The re_NR offset (+0.03) is not an estimator
  bias (-0.003 sd) but the O(N^-1/2) correlation of sigma^ with theta^ in a Wald pull; observed or expected
  information, at the MLE or at the corrected point, changes it by under 0.002. A correction cannot remove it.
- Step B: `amplitude_bias(model, th)` (chunked, 4096 events): b = -H^-1 E[g] + H^-1 E[V H^-1 g]
  - 1/2 H^-1 F'''[H^-1 Cov(g) H^-1], the second-order expansion of the estimating equation with data and MC events
  as two independent samples, plug-in sample moments; the MC part uses the ratio-estimator mean of grad ln S0;
  known weights in sandwich form; sWeights not corrected (reason in the output). `bias_jacobian` J = 1 - db/dtheta
  (central differences, step 0.05 sigma); `amplitude_uncertainties` maps stat and MC covariances to J V J^T and
  evaluates magnitudes, phases, fractions and the normalization at the corrected point. Outputs: `parameters`
  (corrected, default), additive `parameters_mle`, `uncertainty_mle`, `bias_correction` {applied, method, bias,
  bias_data, bias_mc_normalization, max_abs_bias_over_error, jacobian}; input `bias_correction` (bool, default
  true; non-bool exit 2); non-finite bias exit 1. The mc-integration share uses the MLE covariances. Op time at
  N 2000, MC 4000: 0.45 s (was 0.16 s). No contract change: the contract's input is the JSON file "(module
  docstring)", where `bias_correction` is documented; its outputs list names `parameters`, `uncertainty` and the
  other existing keys, whose names and kinds stay; the three new keys are additive and not listed (listing them
  would be a contract change, A4 stop rule). No new applicability condition.
- Default-output change (A4 #8, inside the user's 12-19 decision): sci-fix AMPLITUDE-FIT-FINITE-SAMPLE-BIAS (S1,
  C2, D2, below the S1 minimum C3: one qualifying kind, exhaustive; unsigned), advisory SFA-2026-087 (introduced
  0.82.0, b0d428442; SFA-2026-085 and -086 are taken, -086 on hepstats/fup4-bench: the number can collide if that
  branch merges first under another id rule).
- Files changed: `amplitude_and_angular.py`; tests `test_amplitude_bias_correction.py` (new),
  `test_amplitude_and_angular.py` (the Asimov test reads `parameters_mle`; the MC-influence refit uses
  `bias_correction` false); references `flavour-and-angular-analysis.md`, `core-stats-commands.md`; CHANGELOG
  Unreleased; VALIDATION HEPSTATS-FUP4-DOM9; capability-matrix amplitude row; `docs/evidence/sci-fixes.json`,
  `docs/evidence/advisories/SFA-2026-087.json`, `tests/tools/fixtures/advisory_matrix.json` and the two expected
  sets of `tests/tools/test_scifix_advisories.py` (outputs-only advisory; these lines will conflict with
  hepstats/fup4-bench's SFA-2026-086 at merge: keep both ids); `docs/reference-inventory.*`; study files
  `studies/FUP4-DOM9/recovery3.py`, `recovery3.prereg.json`.

## Verification
- Four-part set (`test_amplitude_bias_correction.py`, 9 tests, 3.5 s; under login-node load up to 20 s):
  - oracle, exhaustive (the counted kind): saturated 3-point model at N 4000, exact sampling mean of re c^ over all
    multinomial outcomes (excluded mass < 1e-9) vs the first-order data part, relative 1.4e-3 (required 1e-2);
  - consistency: Cox-Snell by finite-difference cumulants on a discrete population (40 points, 1627 events;
    data part by 1/R extrapolation, R 1 and 3), relative 5.8e-5 (required 2e-3); closed-form ratio bias
    0.0036667, relative 5e-7. Cox and Snell (1968), J. R. Stat. Soc. B 30, 248 is transcribed from its usual
    statement and was not checked offline (no locator); these two are not counted kinds;
  - properties: component-scaling equivariance (s 2.5), global phase and event order (1e-3 sigma);
  - negative: `bias_correction` false gives the MLE (emulates the parent); sweights uncorrected with its reason;
    "yes" exit 2; assumption ledger identical; covariance = J V J^T (rtol 1e-9).
- Parent records (cb5eef14f, full checkout by temporary index + the final test module): the three oracle tests
  fail by assertion (correction 0), the non-boolean test fails (exit 0), global phase ok, the rest error
  (KeyError 'bias_correction'). `$HUB/.hepstats/tmp/FUP4-DOM9/parent-run.txt`, `parent-run2.txt`.
- Disclosure: the test tolerances were fixed before the first run; after it, the FD step h (1e-4 -> 1e-3, round-
  off), the MC handling (1/R Richardson, the MC part is not negligible), a sign (off - on) and the sweights
  fixture (negative weight sum) changed. The exhaustive test was added after the others passed (ledger rule).
- `test_amplitude_and_angular` 35 OK (26 s); test_scifix_ledger, test_scifix_advisories, test_scifix_schemas 58 OK
  (8.8 s; first run: 3 failures, the advisory lists and an empty `regression_of`, fixed).
- Step 7 on the login node (`$HUB/.hepstats/FUP4-DOM9/after/step7-fast.txt`), all exit 0: reference_inventory
  (regenerated, --check pass), skill_scripts --check, capability_map --check, check_wiring --since FORK (no new
  gaps), check_instruction_text, check_layering, check_routing_static, insert_interpreter_guard --check (0
  changed), scifix_ledger report (this entry below_minimum C2D2 vs C3D2, unsigned_s1), scifix_advisories check
  (80, no problems), check_naming --base BASE_COMMIT (no growth). ruff core contracts and on the changed files:
  clean; mypy (lintenv): no issues in 226 files. Static and units campaigns: see Batch runs.

## Test timings and optional modules
- test_amplitude_bias_correction 3.5 s; test_amplitude_and_angular 26 s (login node). NumPy/SciPy as before.

## Batch runs
- Static baseline: FUP4-LAYER-static-fork-2 (cb5eef14f, config hash a26641e4f700), reused.
- Requests (block 5 + add_exclude_wn11.sh; 8-node exclude list; superseded plain requests -1, -3, -5, -7):

| Request | Kind | Commit | Campaign | Throttle | Reserved core-h | Status |
|---|---|---|---|---|---|---|
| FUP4-DOM9-study-recovery3-2 | pilot (c0000) | 39bc42e41 | study-recovery3 (25 x 100 toys, 1 CPU, 1:00:00) | 10 | ≤ 51 | done: job 8609438, hpa-wn05, 2:39, MaxRSS 151 MB (only sacct read) |
| FUP4-DOM9-units-fork-4 | pilot (c0000) | cb5eef14f | units-fork (791 modules, 50 x 16) | 12 | ≤ 101 | done: job 8609935, hpa-wn05, 8:02, 381 MB; 16/16 ok |
| FUP4-DOM9-units-head-6 | pilot (c0000) | 39bc42e41 | units-head (792 modules, 50 x 16) | 12 | ≤ 101 | done: job 8610950, hpa-wn12, 9:08, 376 MB; 16/16 ok |
| FUP4-DOM9-static-head-8 | full | 39bc42e41 | static-head (8 CPU, 2:00:00) | 1 | ≤ 48 | merged: 31 pass, 2 skip, 0 fail, equal to FUP4-LAYER-static-fork-2 |
| FUP4-DOM9-study-recovery3-9 | full (c0001-c0024) | 39bc42e41 | study-recovery3 (same freeze) | 10 | ≤ 51 (shared) | waiting for approval |
| FUP4-DOM9-units-fork-10 | full (c0001-c0049) | cb5eef14f | units-fork (same freeze) | 12 | ≤ 101 (shared) | waiting for approval |
| FUP4-DOM9-units-head-11 | full (c0001-c0049) | 39bc42e41 | units-head (same freeze) | 12 | ≤ 101 (shared) | waiting for approval |

- Targeted-modules list: modlist2.py (FUP4-LAYER copy) at 39bc42e41 against FORK: 792 modules (class1 45, class2 693
  (396 through core/stats/fit_diagnostics.py, 265 through examples/bc-usine-reproduction/run.py), class3 45,
  help-runner 9), every brief-listed scanner included (test_coupled_backgrounds_m4, test_handoffs,
  test_batch_privacy, test_check_packaging_size, test_reference_inventory, test_reference_soft_budget,
  test_pyproject, test_subprocess_timeouts, test_documented_output_claims, test_shipped_links,
  test_doc_consistency, test_reference_links, test_run_required_backends); the FORK list omits only the new
  test_amplitude_bias_correction. Chunks by order3.py (R5b v3) with tmax-full.json: 50 x 16, race trio in c0049,
  estimated worst chunk 294 s (c0000), total about 8,166 s per side. Files under `$HUB/.hepstats/FUP4-DOM9/`.
- Sizing of the full requests (own pilot times replace tmax): units worst chunk is c0000 (test_momentum_scale_fit
  457 s fork / 447 s head, against tmax 294 s), 457 x 2.1 = 959 s; study c0000 159 s x 2.1 = 334 s; both inside
  1:00:00, so the existing freezes (throttle 10 / 12, 8-node exclude list already set) are reused through
  b5_request_part.sh KIND=full; no re-freeze (the R7c rule: never re-freeze a submitted campaign), so
  add_exclude_wn11.sh was not re-run. Config hashes equal the pilots'.
- Context 2026-12-20: hepstats/integration is at 8dc32d3e1 (FUP4-LAYER merged); FORK stays cb5eef14f;
  SFA-2026-088/089 are taken by hepstats/fup4-reuse (this package uses 087).
- Study cost: about 6 core-hours (prereg `cost`); package total reserved ≤ 301 core-hours of 2000.

## Open issues
- The Wald pull offset of re_NR (+0.03 at N 2000) stays; at the study tolerance (z_b SE about 0.065) each such
  test has a few-percent false-fail probability. A remedy would be a different interval (profile or score),
  a design decision (A4 #6), not taken.
- The MC part of the correction has no independent oracle (toys only).
- For the maintainer (open item): AMPLITUDE-FIT-FINITE-SAMPLE-BIAS is S1 at C2 D2, below the S1 minimum C3 (the
  Cox and Snell 1968 citation could not be verified offline, so its oracle has no locator; only the exhaustive
  oracle counts). The user is to be asked to sign off before release.

## Independent review
