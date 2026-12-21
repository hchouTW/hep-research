# FUP4-DOM9 Amplitude-fit bias: cause, correction, third study

- Spec: Part B §6.8 DOM-9, §7.1 (four-part set), A9.6 (outcome-motivated study); user 2026-12-19 "fix Open items
  recorded at gate 4", decision "DOM-9: further bias study"; brief-common "Post-phase-4 follow-ups"
- Branch / FORK: hepstats/fup4-dom9 / cb5eef14f (main 0.82.0)
- Status: DONE_READY_FOR_REVIEW (2026-12-21 03:1xZ; step 10 complete: readers-final 45/45 equal to units-head; the
  wn24 2-h recheck at 04:54:29Z is pending). Earlier: WAITING_JOBS FUP4-DOM9-readers-final-28 (job 8641085; path
  readers at e059b45cc done, 110 + 5 OK). Before: WAITING_APPROVAL (step 10, 2026-12-21; step-8 ACCEPT-COND, step-9 fixes in
  e059b45cc). Earlier: DONE_READY_FOR_REVIEW (2026-12-21). Study FUP4-DOM9-recovery3 verdict pass (13 clean original + 12 redo2
  chunks, 2500 toys per configuration); units FORK vs HEAD on the clean set: 0 differences; amplitude_and_angular.py
  graded tested-in-declared-environment; review field of AMPLITUDE-FIT-FINITE-SAMPLE-BIAS written (user sign-off
  2026-12-20 19:39Z, conditional on this verdict). Superseded status lines: see Batch runs.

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
- sci-fixes.json readers at f302217a2 (approver condition (a); the tip's gap-string edit), lrun on the login node,
  2026-12-20 19:0xZ: tests.tools.test_scifix_ledger, tests.tools.test_scifix_schemas, tests.tools.test_scifix_advisories,
  tests.skills.hep_measurement.test_coupled_backgrounds_m4, tests.core.test_properties,
  tests.core.test_simulation_s1_evidence, tests.adapters.test_g4sim_digi_scifix_oracles: 103 tests OK (546 s wall
  under login-node load; about 70 s in the units jobs). Output `$HUB/.hepstats/tmp/FUP4-DOM9/scifix-readers-f302217a2.txt`.
  The record commit after it changes no JSON or code; the run is repeated at the final HEAD before done.

- Study FUP4-DOM9-recovery3 (2026-12-21 01:5xZ, login node; inputs and checks under "Collection 2026-12-21"):
  verdict **pass**. Every one of the 21 pairs passes the failed-fraction, bias, width, coverage and power conditions;
  sizing ok. Amplitude mean pulls: small MC -0.0144, +0.0188, +0.0165, +0.0119; large MC +0.0106, +0.0040, -0.0095,
  +0.0467 (re_P, im_P, re_NR, im_NR). Widths 1.013-1.025, coverage 0.666-0.672. Other configurations: mean pulls
  -0.045 to +0.011, widths 0.983-1.033, coverage 0.662-0.698. No failed run. MC effect ok: small-MC
  sigma_mc/sigma_stat 0.639-0.906 with stat-only widths 1.205-1.367; large MC 0.128-0.181. Full table in VALIDATION
  HEPSTATS-FUP4-DOM9-STUDY3; verdict JSON `$HUB/.hepstats/tmp/FUP4-DOM9/recovery3-verdict.json`, merged counts
  `recovery3.merged.json` (sha256 0174cc804addcb09...), assembly log `recovery3-assemble.txt`. Prereg approval note
  (ii) is cited next to the verdict in VALIDATION. Note (iii): no test fails on the re_NR Wald offset (+0.017 /
  -0.010).
- Disclosures (approval conditions -13 (e), -19 (e), -24), verbatim as recorded in Batch runs:
  - (i) The numbers seen were the merged original study-recovery3 counts of all 25 chunks, the 12 suspect chunks
    included:

- Disclosure (prereg rule, before the verdict): in this collection the agent printed the merged study counts of
  amplitude-small-mc and amplitude-large-mc (covered, sums of z and z^2, per parameter) and part of chunk c0003's
  counts while checking the file structure, before the suspect chunks were found. No verdict, mean pull, width or
  coverage was computed from them, and nothing in the prereg, the redo campaign or the verdict rule depends on them.

    Review finding F1 (step 8, 2026-12-21): redo2 reproduced every chunk bit for bit, so the counts printed at
    18:4xZ (covered, sum z and sum z^2 of both amplitude configurations over all 25 original chunks) are exactly
    the inputs of the 8 decisive amplitude rows. The amplitude part of the verdict was therefore visible before the
    redo ran and before the input rule was fixed. It does not affect the verdict: the prereg, toy count, seeds,
    tests and decision rule were all fixed in 39bc42e41 before any run; the toys are deterministic; and every
    possible input set (originals, redo or redo2 for any chunk) gives identical counts, so no choice could change
    the result.

  - (ii)

- Disclosure (prereg rule, before the verdict): while listing the pilot folders the agent printed the redo2 c0000
  chunk file, which shows the c0000 result counts (the same counts as the clean original c0000, already covered by
  the earlier disclosure of the merged counts). No verdict, pull, width or coverage was computed from them, and the
  full chunk list, the verdict inputs and the verdict rule are fixed by the approval conditions, so nothing depends
  on them. To be copied into VALIDATION.md with the earlier disclosure.

  - (iii) wn05/wn12:

- Node drains (`scontrol show node` Reason stamp and `sinfo -R`; `sacctmgr show event`): hpa-wn05 DRAIN
  ceph_write_problem 2026-12-20T07:32:55Z (sacctmgr lists no 12-20 event for wn05; its last event is the 12-16/17
  drain); hpa-wn12 DRAIN ceph_write_problem 09:45:28Z (sinfo -R), sacctmgr event 09:49:32Z. The earlier time is used.
  At 18:47Z no node of edr1-al9_short_serial outside the 8-node exclude list is schedulable (only wn06-wn11, wn23,
  wn24 are idle, mixed or allocated), so the redo requests will queue.
- Two-hour rule (2026-12-09 ruling (a)), chunk end times from the attempt meta files and sacct:
  - study-recovery3: c0005-c0010, c0015-c0019, c0021 ran on wn05 and ended 07:14:04-07:19:37Z, 13-19 min before the
    wn05 drain: 12 suspect. c0000 (wn05, ended 01:19:14Z) and the 12 wn12 chunks (ended by 07:19:17Z, 2 h 26 min
    before the wn12 drain) are clean.
  - units-head: c0001-c0049 ran on wn12 and ended 07:47:26-07:57:25Z, within 2 h of 09:45:28Z: 49 suspect (with
    the sacctmgr time 09:49:32Z, 12 of them would fall outside by under 2.1 min; the earlier time is used). c0000
    (wn12, 01:57Z) is clean.
  - units-fork: 29 done chunks on wn12 ended 07:28:54-07:38:38Z (at least 2 h 06 min before the wn12 drain); c0000
    (wn05, 01:35Z) clean. 20 FAILED on wn05: c0013 exit 120 after 200 s (07:28:56-07:32:16Z, log cut inside
    test_design_search_j16), c0022-c0040 FAILED exit 0 signal 53 after 2-3 s (07:32:17-07:32:58Z, no logs): site
    faults at the drain (A9.8; 2026-12-08 and 2026-12-09 rulings).

    Note (2026-12-21, review finding F4): the line "At 18:47Z ... will queue" above is as of 18:47Z on
    2026-12-20. After the user's node probes the exclude list became [hpa-wn07, hpa-wn23] (re-freeze ~20:00Z).
    The redo2 jobs then ran on hpa-wn06 (pilots) and hpa-wn24 (fulls).

- Final-HEAD readers at 4e9a8f502 (the verdict, grade and review-field commit; the record commit after it changes
  only this file), lrun on the login node, 2026-12-21 ~02:0xZ. The 7 sci-fixes.json readers
  (tests.tools.test_scifix_ledger, tests.tools.test_scifix_schemas, tests.tools.test_scifix_advisories,
  tests.skills.hep_measurement.test_coupled_backgrounds_m4, tests.core.test_properties,
  tests.core.test_simulation_s1_evidence, tests.adapters.test_g4sim_digi_scifix_oracles): 103 tests OK (220 s),
  output `$HUB/.hepstats/tmp/FUP4-DOM9/scifix-readers-4e9a8f502.txt`. The capability-matrix and VALIDATION readers
  tests.contracts.test_applicability_contracts, tests.skills.test_doc_consistency,
  tests.skills.test_documented_output_claims, tests.skills.test_reference_links and tests.tools.test_shipped_links: 47 tests OK (10 s), `doc-readers-4e9a8f502.txt`.
  `tools/scifix_ledger.py report`: AMPLITUDE-FIT-FINITE-SAMPLE-BIAS is no longer in unsigned_s1. Not rerun after
  the docs edit: the rest of the step-10 reader set (UNC-4 valreaders.list, e.g. test_batch_privacy at about
  506 s, over the lrun budget). This is for the orchestrator to decide.

- Path readers at e059b45cc (approval FUP4-DOM9-readers-final-28, binding condition), 2026-12-21 ~02:5xZ. These
  ran on the login node in a temporary detached worktree at e059b45cc, removed afterwards (the tip after e059b45cc
  changes only this record).
  - Command: `lrun python3 -m unittest -v tests.tools.test_scifix_ledger tests.tools.test_validation_volumes
    tests.adapters.test_adapter_declarations tests.adapters.test_calo_stated_text
    tests.adapters.test_photon_likelihood_stated_text tests.core.test_step0_robust tests.tools.test_check_ownership
    tests.tools.test_pyproject tests.tools.test_ci_plan`, with PYTHONDONTWRITEBYTECODE=1. Result: 110 tests OK in
    81 s. The units-head / units-head-redo2 counts are 23 + 12 + 3 + 11 + 7 + 5 + 10 + 13 + 26 = 110, all OK.
    Output with a trailer line naming the modules: `$HUB/.hepstats/tmp/FUP4-DOM9/path-readers9-e059b45cc.txt`.
  - Found by the exclusion review below and run the same way: tests.skills.hep_review.test_claim_statements (it
    globs docs/*.md, so it reads capability-matrix.md). 5 tests OK, the same as units-head-redo2.
    Output: `path-readers-extra-e059b45cc.txt`.
- Step-10 reader rule (brief "Step-10 readers", 2026-12-08). The files changed after the units-head commit
  39bc42e41 are VALIDATION.md, docs/capability-matrix.md, CHANGELOG.md, docs/evidence/sci-fixes.json and this
  record; no code or test file changed. The reader set is:
  - every path and name reader of those files;
  - the brief's whole-tree scanners, VALIDATION path readers and doc checkers;
  - UNC-4 valreaders.list.
  Coverage at the final commits: 12 modules at 4e9a8f502 (the 5 doc readers again at e059b45cc), the 9 + 1 path
  readers above at e059b45cc, and the 45-module campaign readers-final at e059b45cc.
  Other modules that name those files, by a scan of every test_*.py at e059b45cc for the file names and for
  *.md / *.json globs, are excluded with these reasons:
  - Docstring or comment mentions only, with no read: tests.core.test_four_part_step0 (capability-matrix.md),
    tests.core.test_noise_aware_verdicts, tests.skills.hep_statistics.test_cutflow_factorization and
    test_propagation_fit_dom4 (VALIDATION.md labels), tests.contracts.test_f_s12_misc_tof_tail_sensitive,
    tests.skills.hep_detector.test_f_s12_g4bench_heavy_particles and test_f_s12_g4bench_highland_kinematics
    ("scifix:" source labels, not sci-fixes.json), tests.core.test_simcal_chain_rule_oracle (entry ids in a
    docstring), and tests.skills.hep_statistics.test_amplitude_bias_correction and test_amplitude_and_angular
    (they name FUP4-DOM9 in docstrings; they ran at 39bc42e41, and their code and data are unchanged since).
  - The ~55 hep_statistics and core modules that load studies under docs/dev/hep-statistics-plan/studies/<other
    package>: they read neither this record nor studies/FUP4-DOM9.
  - Other *.json / *.md globs: their roots are examples/, contracts/, fixtures, kits, profiles, skills references
    and assets. None reaches the repository root, docs/*.md or docs/evidence/. (Exception: test_claim_statements,
    which reaches docs/*.md and was run above.)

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
| FUP4-DOM9-study-recovery3-9 | full (c0001-c0024) | 39bc42e41 | study-recovery3 (same freeze) | 10 | ≤ 51 (shared) | done: job 8625044, 24/24 exit 0; merged 25/25; 12 chunks suspect (see Collection); closed by the orchestrator |
| FUP4-DOM9-units-fork-10 | full (c0001-c0049) | cb5eef14f | units-fork (same freeze) | 12 | ≤ 101 (shared) | job 8625596: 29 done, 20 FAILED on hpa-wn05 (site fault), c0045 NUL-padded; closed 18:57Z with the reason |
| FUP4-DOM9-units-head-11 | full (c0001-c0049) | 39bc42e41 | units-head (same freeze) | 12 | ≤ 101 (shared) | done: 49/49 exit 0 on hpa-wn12, merged 50/50; c0001-c0049 suspect; closed by the orchestrator |
| FUP4-DOM9-study-recovery3-redo-13 | pilot (c0000) | 39bc42e41 | study-recovery3-redo (new freeze, config 33f43d690f73, bundle eb6b4930cb92; same prereg, seed, items 2500 x 100, resources) | 10 | ≤ 51 | superseded: submitted, then cancelled while pending (or failed) at the 2026-12-20 ~19:50Z stop; campaign closed, replaced by the redo2 campaign (A9.8, no in-place resubmit) |
| FUP4-DOM9-units-fork-redo-15 | pilot (c0000 = old c0013) | cb5eef14f | units-fork-redo (336 modules = old chunks c0013, c0022-c0040, c0045 in order, 21 x 16; config e2a745ac32a2, bundle 8ec2433b0b1f) | 12 | ≤ 43 | superseded: submitted, then cancelled while pending (or failed) at the 2026-12-20 ~19:50Z stop; campaign closed, replaced by the redo2 campaign (A9.8, no in-place resubmit) |
| FUP4-DOM9-units-head-redo-17 | pilot (c0000 = old c0001) | 39bc42e41 | units-head-redo (776 modules = old chunks c0001-c0049 in order, 48 x 16 + 8, race trio in c0048; config 0d685bd4e7cc, bundle 32c2ad74fad8) | 12 | ≤ 99 | superseded: submitted, then cancelled while pending (or failed) at the 2026-12-20 ~19:50Z stop; campaign closed, replaced by the redo2 campaign (A9.8, no in-place resubmit) |
| FUP4-DOM9-study-recovery3-redo2-19 | pilot (c0000) | 39bc42e41 | study-recovery3-redo2 (re-freeze, exclude [hpa-wn07, hpa-wn23] via add_exclude_v3.sh; config a89717a653ea, bundle 961967ae3f35; same prereg, seed, items, resources) | 10 | ≤ 51 | done: job 8636827_0, hpa-wn06, 131 s, 159 MB; result hash = original c0000 |
| FUP4-DOM9-units-fork-redo2-21 | pilot (c0000 = old c0013) | cb5eef14f | units-fork-redo2 (same list and chunks as units-fork-redo; config 52e204ee6c98, bundle 23ce4dcb3d91) | 12 | ≤ 43 | done: job 8636856_0, hpa-wn06, 200 s, 170 MB |
| FUP4-DOM9-units-head-redo2-23 | pilot (c0000 = old c0001) | 39bc42e41 | units-head-redo2 (same list and chunks as units-head-redo; config b2cdb7ea3468, bundle f228b5e6f2c2) | 12 | ≤ 99 | done: job 8636890_0, hpa-wn06, 203 s, 134 MB |
| FUP4-DOM9-study-recovery3-redo2-24 | full (c0005-c0010, c0015-c0019, c0021) | 39bc42e41 | study-recovery3-redo2 (same freeze) | 10 | ≤ 51 (shared) | done: job 8638198, hpa-wn24, 12/12 COMPLETED, max 133 s, 152 MB; hash-identical to the suspect originals |
| FUP4-DOM9-units-fork-redo2-25 | full (c0001-c0020) | cb5eef14f | units-fork-redo2 (same freeze) | 12 | ≤ 43 (shared) | done: job 8638226, hpa-wn24, 20/20 COMPLETED, max 256 s, 495 MB |
| FUP4-DOM9-units-head-redo2-26 | full (c0001-c0048) | 39bc42e41 | units-head-redo2 (same freeze) | 12 | ≤ 99 (shared) | done: job 8638253, hpa-wn24, 48/48 COMPLETED, max 273 s, 909 MB |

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
- Core hours (restated 2026-12-21, step-9 finding F2): reserved per campaign, the closed campaigns included: study-recovery3 51, units-fork 101, units-head 101, static-head 48; redo 51 + 43 + 99 (cancelled, still reserved); redo2 51 + 43 + 99. Package total ≤ 687 of 2000; with the step-10 check campaign readers-final (≤ 3), ≤ 690.

### Collection 2026-12-20 (resumed package agent, 18:4xZ)
- Node drains (`scontrol show node` Reason stamp and `sinfo -R`; `sacctmgr show event`): hpa-wn05 DRAIN
  ceph_write_problem 2026-12-20T07:32:55Z (sacctmgr lists no 12-20 event for wn05; its last event is the 12-16/17
  drain); hpa-wn12 DRAIN ceph_write_problem 09:45:28Z (sinfo -R), sacctmgr event 09:49:32Z. The earlier time is used.
  At 18:47Z no node of edr1-al9_short_serial outside the 8-node exclude list is schedulable (only wn06-wn11, wn23,
  wn24 are idle, mixed or allocated), so the redo requests will queue.
- Two-hour rule (2026-12-09 ruling (a)), chunk end times from the attempt meta files and sacct:
  - study-recovery3: c0005-c0010, c0015-c0019, c0021 ran on wn05 and ended 07:14:04-07:19:37Z, 13-19 min before the
    wn05 drain: 12 suspect. c0000 (wn05, ended 01:19:14Z) and the 12 wn12 chunks (ended by 07:19:17Z, 2 h 26 min
    before the wn12 drain) are clean.
  - units-head: c0001-c0049 ran on wn12 and ended 07:47:26-07:57:25Z, within 2 h of 09:45:28Z: 49 suspect (with
    the sacctmgr time 09:49:32Z, 12 of them would fall outside by under 2.1 min; the earlier time is used). c0000
    (wn12, 01:57Z) is clean.
  - units-fork: 29 done chunks on wn12 ended 07:28:54-07:38:38Z (at least 2 h 06 min before the wn12 drain); c0000
    (wn05, 01:35Z) clean. 20 FAILED on wn05: c0013 exit 120 after 200 s (07:28:56-07:32:16Z, log cut inside
    test_design_search_j16), c0022-c0040 FAILED exit 0 signal 53 after 2-3 s (07:32:17-07:32:58Z, no logs): site
    faults at the drain (A9.8; 2026-12-08 and 2026-12-09 rulings).
- Content scan (NUL bytes, "Failed to find font", log without a "Ran"/status line, empty or bad JSON) of every chunk:
  - study-recovery3: 134 files, no NUL, no font error, all JSON valid; logs empty (the study writes none); every chunk
    exit 0 with items 100 per configuration.
  - units-head: c0040 tests.skills.hep_authoring.test_review_expert_slot.log is 28 MiB with 29,360,005 NUL bytes after
    a complete "Ran 23 tests ... OK" (ceph corruption; c0040 is in the suspect set anyway).
  - units-fork: c0045 (wn12, ended 07:37:56Z) tests.tools.test_skill_scripts.log is 28 MiB of NUL padding after a
    complete "OK": suspect under (b), redone. c0013 truncated (the failed chunk).
  - Both sides: skills.hep-computing.assets.event-display.test_page reports "Ran 0 tests ... NO TESTS RAN" (the
    merged "modules_failed 1"), identical at FORK and HEAD, not a scan failure.
- Units comparison, provisional (head chunks c0001-c0049 are suspect, so this is not evidence): 472 modules are in both
  the clean units-fork chunks and units-head; status and test counts are equal for all of them except
  test_design_search_j16 (fork log truncated by the site fault, head OK 4 tests). Script and output:
  `$HUB/.hepstats/tmp/FUP4-DOM9/units_compare.py`, `units-compare-provisional.txt`. The module-by-module comparison
  is repeated on the clean set after the redo campaigns: units-fork (c0000 + 29 clean chunks + units-fork-redo) vs
  units-head (c0000 + units-head-redo).
- Study: the verdict is not computed. 13 clean chunks alone would be a post-hoc subset of the preregistered 2500 toys;
  the 12 suspect chunks are redone in study-recovery3-redo (same prereg 39bc42e41, seed 202669301, toy_seed streams;
  toys are deterministic, so the redo reproduces the same items). Its pilot is c0000 (items 0-99): a bitwise
  reproduction check of the clean original c0000. The full request will name c0005-c0010, c0015-c0019, c0021; the
  verdict then uses the 13 clean original chunks plus those 12 redo chunks (2500 toys per configuration, items
  0-2499 once each).
- Disclosure (prereg rule, before the verdict): in this collection the agent printed the merged study counts of
  amplitude-small-mc and amplitude-large-mc (covered, sums of z and z^2, per parameter) and part of chunk c0003's
  counts while checking the file structure, before the suspect chunks were found. No verdict, mean pull, width or
  coverage was computed from them, and nothing in the prereg, the redo campaign or the verdict rule depends on them.
- The 7 sci-fixes.json readers (approver condition (a) of requests -9, -10, -11): see Verification below; they are
  rerun at the final HEAD before done.
- Redo sizing (2026-12-18 ruling, own times replace tmax): worst units-head-redo chunk (old c0001) 505 s x 2.1 =
  1061 s; worst units-fork-redo chunk 195 s x 2.1 = 410 s; study chunks 2:34-3:34 measured; all inside 1:00:00, the
  original resources. Reserved core-hours: 51 + 43 + 99 = 193; package total ≤ 494 of 2000.
- Superseded plain block-5 requests: FUP4-DOM9-study-recovery3-redo-12, -units-fork-redo-14, -units-head-redo-16
  (replaced by the add_exclude_wn11 requests -13, -15, -17).

### Collection 2026-12-20 (resumed package agent, 23:2xZ): redo2 pilots
- Re-freeze: the site drained every node outside the old exclude list; after the user's node probes
  (nodeprobe-20261220T1949) the exclude list is [hpa-wn07, hpa-wn23] (add_exclude_v3.sh). The redo campaigns were
  re-frozen as new campaigns (A9.8) study-recovery3-redo2, units-fork-redo2, units-head-redo2; pilots
  FUP4-DOM9-study-recovery3-redo2-19, -units-fork-redo2-21, -units-head-redo2-23 approved (approvals/), each c0000.
- Pilots (state.json, sacct evidence): all three done on hpa-wn06, exit 0, COMPLETED. study c0000 job 8636827_0,
  21:54:57-21:57:04Z, 131 s, MaxRSS 159 MB; units-fork c0000 job 8636856_0, 21:58:22-22:01:38Z, 200 s, 170 MB;
  units-head c0000 job 8636890_0, 22:01:43-22:05:04Z, 203 s, 134 MB.
- Content scan (scan_campaign.py plus NUL / "Failed to find font" / empty / bad-JSON scan of outputs, chunks, logs,
  records): no NUL, no font error, all JSON valid; Slurm stdout/stderr empty as in the original campaigns; both units
  pilots have 16 module logs, all with a terminal status line. The one scanner flag (units-head-redo2 c0000
  skills.hep-computing.assets.event-display.test_page, "Ran 0 tests ... NO TESTS RAN") is the known identical
  FORK/HEAD result, not a truncation.
- Two-hour drain rule (earlier of `sinfo -R` reason time and `sacctmgr show event` start): at 23:20Z hpa-wn06 has no
  drain reason and no event since 18:00Z (state allocated). The window of the last pilot closes 00:05Z on 12-21, so
  wn06 is checked again at the full collection.
- Study pilot check (approval -19 condition (a)): sha256 of the canonical JSON (sorted keys, compact) of the "result"
  block, redo2 c0000 = original study-recovery3 c0000 = a2cf725f902f534dffad12fc596ad16b7a5b0d250dcf5a745dac07ac7cbbac6c
  (bitwise reproduction; the manifest hashes differ only through the campaign path).
- Disclosure (prereg rule, before the verdict): while listing the pilot folders the agent printed the redo2 c0000
  chunk file, which shows the c0000 result counts (the same counts as the clean original c0000, already covered by
  the earlier disclosure of the merged counts). No verdict, pull, width or coverage was computed from them, and the
  full chunk list, the verdict inputs and the verdict rule are fixed by the approval conditions, so nothing depends
  on them. To be copied into VALIDATION.md with the earlier disclosure.
- Full requests (b5_request_part.sh KIND=full from the existing freezes; block 5's config/freeze not re-run):
  FUP4-DOM9-study-recovery3-redo2-24 (c0005-c0010, c0015-c0019, c0021; config a89717a653ea),
  FUP4-DOM9-units-fork-redo2-25 (c0001-c0020; config 52e204ee6c98), FUP4-DOM9-units-head-redo2-26 (c0001-c0048;
  config b2cdb7ea3468). Resources as frozen (1 CPU, 2000 MB, 01:00:00; sizing above: worst chunk x 2.1 inside the
  limit); throttles 10/12/12; reserved core-hours 51 + 43 + 99 as in the pilots' approvals.
- After the full: content scan and drain check of every chunk; study verdict from the 13 clean original chunks plus
  the 12 redo2 chunks (items 0-2499 once each, checked by script before summing; per-chunk sha256 redo2 vs suspect
  originals, hash equality only); units comparison through the map files on the clean set (fork c0000 + 28 clean
  original chunks + units-fork-redo2; head c0000 + units-head-redo2); the wn05/wn12 disclosure into VALIDATION; the
  7 sci-fixes.json readers rerun with lrun at the final HEAD before DONE_READY.

### Collection 2026-12-21 (resumed package agent, 00:5xZ-01:5xZ): full redo2 and verdict
- Full jobs (sacct): study-recovery3-redo2 8638198 (12 chunks, ended 23:33:37-23:35:36Z 2026-12-20, max 133 s,
  152 MB), units-fork-redo2 8638226 (20 chunks, ended 23:35:20-23:39:25Z, max 256 s, 495 MB), units-head-redo2
  8638253 (48 chunks, ended 23:37:46-23:47:04Z, max 273 s, 909 MB). All ran on hpa-wn24, all COMPLETED with exit 0,
  one attempt each, no quarantine, duplicates or resets. Campaign states: study 13 done (pilot + 12), units-fork-redo2
  21 done, units-head-redo2 49 done. The pilots ran on hpa-wn06 (ended by 22:05:04Z).
- Two-hour drain rule (earlier of the `sinfo -R` reason time and the `sacctmgr show event` start). The last window
  closed at 01:47:04Z on 12-21. At 01:48:00Z hpa-wn06 (idle) and hpa-wn24 (mixed) had no `sinfo -R` reason and no
  sacctmgr event since 2026-12-20 00:00. The same query lists the wn12 12-20 event, so the query works. Earlier
  check: 00:51Z/00:54Z, the same result. No chunk is suspect.
- Content scan (`$HUB/.hepstats/tmp/FUP4-DOM9/content_scan_redo2.py` over outputs, chunks, records and submissions;
  plus `orchestrator-helpers/scan_campaign.py`). Files: study 69, fork 445 (336 module logs), head 1025 (776 module
  logs). No NUL, no "Failed to find font", no empty or bad JSON, Slurm logs empty. The only flag is units-head-redo2
  c0000 `skills.hep-computing.assets.event-display.test_page` ("Ran 0 tests ... NO TESTS RAN"), the known result
  identical at FORK and HEAD.
- Study assembly (`assemble_recovery3.py`, prints no counts). The inputs are the 13 clean original chunks
  c0000-c0004, c0011-c0014, c0020, c0022-c0024 and the 12 redo2 chunks c0005-c0010, c0015-c0019, c0021. Checks:
  each input done with exit 0; chunk ranges equal to the manifests; result items = stop - start; manifest seed
  202669301 = prereg; items 0-2499 each exactly once (0 bad). Per-chunk sha256 of the canonical `result`, redo2 vs
  the suspect originals: identical for all 12. The summed counts (2500 items) went to `recovery3.py verdict`
  unchanged, with the studies folder unchanged since 39bc42e41.
- Units comparison (`units_compare_redo2.py`, output `units-compare-clean.txt`), clean set only. FORK: units-fork
  c0000 plus the 28 clean original chunks (c0001-c0012, c0014-c0021, c0041-c0044, c0046-c0049), plus
  units-fork-redo2 c0000-c0020 paired through `units.fork-redo.map.json` (new to old: c0000 to c0013, c0001-c0019
  to c0022-c0040, c0020 to c0045). HEAD: units-head c0000 plus units-head-redo2 c0000-c0048 paired through
  `units.head-redo.map.json` (new cN to old cN+1). Every redo2 chunk's module set equals its mapped original's
  frozen list. FORK covers the 791 modules of units.fork.list and HEAD the 792 of units.head.list, each once.
  Result: 791 common modules, status and test counts equal (0 differences); only `test_page` (NO TESTS RAN) is
  not OK, the same on both sides; HEAD-only `test_amplitude_bias_correction` OK (9 tests).
- AMPLITUDE-FIT-FINITE-SAMPLE-BIAS: the entry was last changed in f302217a2 (06:50Z 2026-12-20), before the
  sign-off at 19:39Z, and the code is unchanged since ef5053957 / 0b7b7b436. Since the verdict passes, the review
  field {by: maintainer (hchouTW), date: 2026-12-20, scope: whole entry; C2 D2, below the S1 minimum (C3),
  accepted as recorded with the stated gaps} is added, with nothing else in the entry changed (as for ROLKE in
  f1f8a51cf). Its gap strings "not yet run at this entry" and "no maintainer sign-off" describe the entry as it was
  signed, and are left as recorded.
- Grade (decision rule): pass allows tested-in-declared-environment. The capability row is updated, a CHANGELOG
  Unreleased line is added, and VALIDATION has the new section HEPSTATS-FUP4-DOM9-STUDY3.

### Step 9: review fixes (step-8 review ACCEPT-COND, 2026-12-21; reviewer scripts in $HUB/.hepstats/tmp/review-fup4-dom9/)
- The reviewer recomputed the merged inputs, the verdict (pass, identical), the 2-h classification, the units
  comparison and the grade; all hold.
- F1 (MEDIUM), disclosure (i) incomplete: fixed. One added paragraph in VALIDATION HEPSTATS-FUP4-DOM9-STUDY3 and in
  Verification (after disclosure (i); existing lines unchanged). It states that the 18:4xZ counts are exactly the
  inputs of the 8 decisive amplitude rows, that the verdict was visible before the redo and the input rule, and why
  that does not affect it.
- F2 (MEDIUM), stale Batch runs table: fixed. -13/-15/-17 are marked superseded (submitted, then cancelled while
  pending or failed at the ~19:50Z stop). Rows added for -19/-21/-23 (pilots 8636827, 8636856, 8636890 on hpa-wn06)
  and -24/-25/-26 (fulls 8638198, 8638226, 8638253 on hpa-wn24). Core hours restated: package ≤ 687 of 2000, ≤ 690
  with readers-final.
- F3 (LOW): fixed. The capability-matrix amplitude row has ". " before "FUP4-DOM9 (2026-12-20".
- F4 (LOW): fixed. A note is appended after the verbatim (iii) paste in VALIDATION and in Verification; the
  verbatim text is unchanged.
- F5: no fix. Recorded under Open issues as a known gap (J mapping covered end to end by the study's widths and
  coverage).
- F6 (LOW): fixed. Full dotted module names in the Final-HEAD readers bullet, and a trailer line naming the modules
  appended to `scifix-readers-4e9a8f502.txt` and `doc-readers-4e9a8f502.txt`.
- Step 10: see "Step-10 readers campaign" below.

### Step-10 readers campaign (2026-12-21 02:2xZ)
- After the step-9 commit e059b45cc, the 5 capability-matrix and VALIDATION readers were rerun on the login node
  with lrun (tests.contracts.test_applicability_contracts, tests.skills.test_doc_consistency,
  tests.skills.test_documented_output_claims, tests.skills.test_reference_links, tests.tools.test_shipped_links):
  47 tests OK, `$HUB/.hepstats/tmp/FUP4-DOM9/doc-readers-e059b45cc.txt`. sci-fixes.json and code are unchanged since
  4e9a8f502, so the 7 sci-fixes.json reader results there stand.
- Remaining step-10 readers: UNC-4 `valreaders.list` (51) minus the 12 modules already run at 4e9a8f502 = 45
  modules (6 of the 12 are on valreaders.list), all on units.head.list. List file:
  `$HUB/.hepstats/FUP4-DOM9/readers-final.list`; the order is that of valreaders.list, and the race trio
  (test_check_layering, test_g4sim_digi_packaging_scan, test_constant_literals where listed) runs in the same
  single chunk.
- Sizing (2026-12-18 ruling: this package's own times replace tmax). Every module has an own time from units-fork,
  units-head, units-fork-redo2 or units-head-redo2. The largest is test_batch_privacy, 209 s own (tmax 152 s; the
  brief's 506 s was measured on the login node). The sum is 743 s; x 2.1 = 1560 s, inside 01:00:00, so 1 CPU /
  2000 MB / 01:00:00.
- Campaign readers-final (single chunk, check campaign, full from the start): block 5 with MODE=modules, ITEMS 45,
  CHUNK 45, SEED 1, RES "1 2000 01:00:00", KIND full, COMMIT e059b45cc. Then add_exclude_v3.sh (exclude [hpa-wn07,
  hpa-wn23], throttle 1, check-config, re-freeze). Request FUP4-DOM9-readers-final-28 (config e26985d07aa7, bundle
  683f1675a185, partition edr1-al9_short_serial, max_core_hours 3). The plain block-5 request
  FUP4-DOM9-readers-final-27 is superseded. Not submitted. The commit after e059b45cc changes only this record.

### Step 10 completed (2026-12-21 03:1xZ): readers-final collected
- Job 8641085_0 (request FUP4-DOM9-readers-final-28, bundle 683f1675a185, e059b45cc, 45 items, submitted by the
  orchestrator) ran on hpa-wn24 from 02:36:59Z to 02:54:29Z: COMPLETED, exit 0, 1050 s, MaxRSS 386 MB, state done.
  Chunk result: modules 45, ok 45, failed 0, timed out 0.
- Two-hour drain rule (earlier of the sinfo -R reason time and the sacctmgr show event start): at 03:07:26Z hpa-wn24
  had no sinfo -R reason and no sacctmgr event since 2026-12-20 00:00. The window closes at 04:54:29Z, so the
  recheck at or after 04:54:29Z is PENDING; the result is provisional until then.
- Content scan (`content_scan_redo2.py readers-final`, `scan_campaign.py`): 52 files, 45 module logs, no NUL, no
  "Failed to find font", no empty or bad JSON, every log has a status line, and the Slurm logs are empty.
- Comparison with units-head c0000 / units-head-redo2 (status line and test count), output
  `$HUB/.hepstats/tmp/FUP4-DOM9/readers-final-compare.txt`: the module set equals readers-final.list, and there are
  0 differences. The race trio (test_check_layering, test_g4sim_digi_packaging_scan; test_constant_literals is not
  on the list) did not race. Modules, with status, test count and time:
  - docs.dev.cr-propagation.test_workflow_check — OK 3 tests (0.4 s)
  - tests.adapters.test_acts_tracking — OK (skipped=35) 142 tests (11.5 s)
  - tests.adapters.test_batch_privacy — OK 4 tests (297.1 s)
  - tests.adapters.test_calo_records — OK 17 tests (0.1 s)
  - tests.adapters.test_cr_propagation — OK (skipped=17) 184 tests (88.2 s)
  - tests.adapters.test_g4sim_digi_assess — OK 29 tests (22.1 s)
  - tests.adapters.test_geant4_register — OK (skipped=3) 26 tests (8.6 s)
  - tests.adapters.test_literature_lookup — OK (skipped=1) 21 tests (1.4 s)
  - tests.adapters.test_photon_likelihood_records — OK 21 tests (0.1 s)
  - tests.contracts.test_crprop_degeneracy — OK 14 tests (0.5 s)
  - tests.contracts.test_crprop_transport_breaks — OK 9 tests (0.6 s)
  - tests.contracts.test_g3_observables — OK 7 tests (0.5 s)
  - tests.contracts.test_identity_and_versions — OK 23 tests (0.3 s)
  - tests.contracts.test_skill_names — OK 9 tests (0.2 s)
  - tests.core.test_resample_boundary_coverage — OK (skipped=1) 1 tests (0.0 s)
  - tests.core.test_simulation_toys — OK (skipped=8) 8 tests (0.0 s)
  - tests.examples.test_pbar_r2_setup1 — OK (skipped=2) 32 tests (0.9 s)
  - tests.integration.test_handoffs — OK 16 tests (7.1 s)
  - tests.skills.hep_detector.test_design_b2 — OK 7 tests (36.0 s)
  - tests.skills.hep_detector.test_geant4_b2_benchmarks — OK 20 tests (23.0 s)
  - tests.skills.hep_detector.test_hep_detector_audit — OK 51 tests (37.7 s)
  - tests.skills.hep_detector.test_reference_links — OK 2 tests (1.2 s)
  - tests.skills.hep_measurement.test_anisotropy_cl_range — OK 4 tests (1.3 s)
  - tests.skills.hep_measurement.test_cosmic_ray_helpers — OK 36 tests (18.2 s)
  - tests.skills.hep_measurement.test_reference_links — OK 3 tests (0.4 s)
  - tests.skills.hep_review.test_store — OK (skipped=1) 25 tests (21.4 s)
  - tests.skills.hep_statistics.test_modulation_series_fit_t2 — OK 37 tests (33.6 s)
  - tests.skills.hep_statistics.test_p2_fit_driver — OK 43 tests (16.7 s)
  - tests.skills.hep_statistics.test_p2_slim_fit — OK 23 tests (3.7 s)
  - tests.skills.hep_statistics.test_periodicity_refit_null — OK (skipped=2) 5 tests (25.3 s)
  - tests.skills.hep_statistics.test_propagation_fit — OK (skipped=3) 65 tests (102.0 s)
  - tests.skills.hep_statistics.test_propagation_fit_n2 — OK 23 tests (118.3 s)
  - tests.skills.hep_statistics.test_propagation_fit_n2_breaktoys — OK 8 tests (0.1 s)
  - tests.skills.hep_theory.test_cosmic_ray_phenomenology_th13 — OK 9 tests (0.0 s)
  - tests.skills.test_routing_tables — OK 4 tests (0.0 s)
  - tests.tools.test_check_instruction_text — OK 3 tests (6.3 s)
  - tests.tools.test_check_layering — OK 28 tests (6.4 s)
  - tests.tools.test_check_packaging_rules — OK 12 tests (7.0 s)
  - tests.tools.test_check_packaging_size — OK 28 tests (7.0 s)
  - tests.tools.test_check_retired_names — OK 3 tests (3.9 s)
  - tests.tools.test_check_wiring — OK 14 tests (2.4 s)
  - tests.tools.test_g4sim_digi_packaging_scan — OK 3 tests (28.9 s)
  - tests.tools.test_reference_inventory — OK 2 tests (11.7 s)
  - tests.tools.test_reference_overlap_error — OK 3 tests (0.2 s)
  - tests.tools.test_reference_soft_budget — OK 4 tests (11.6 s)
- Step-10 reader coverage at the final code and docs commit e059b45cc:
  - the 45 modules above (readers-final);
  - the 9 approval-named path readers: tests.tools.test_scifix_ledger, tests.tools.test_validation_volumes,
    tests.adapters.test_adapter_declarations, tests.adapters.test_calo_stated_text,
    tests.adapters.test_photon_likelihood_stated_text, tests.core.test_step0_robust,
    tests.tools.test_check_ownership, tests.tools.test_pyproject, tests.tools.test_ci_plan (110 tests OK), plus
    tests.skills.hep_review.test_claim_statements (5 OK), on the login node with lrun;
  - the 5 capability-matrix and VALIDATION readers (47 OK at e059b45cc).
  The 7 sci-fixes.json readers ran at 4e9a8f502 (103 OK); sci-fixes.json and the code are unchanged since then.
  Exclusion reasons: see Verification ("Step-10 reader rule").

## Open issues
- The Wald pull offset of re_NR (+0.03 at N 2000) stays; at the study tolerance (z_b SE about 0.065) each such
  test has a few-percent false-fail probability. A remedy would be a different interval (profile or score),
  a design decision (A4 #6), not taken.
- The MC part of the correction has no independent oracle (toys only).
- For the maintainer (open item): AMPLITUDE-FIT-FINITE-SAMPLE-BIAS is S1 at C2 D2, below the S1 minimum C3 (the
  Cox and Snell 1968 citation could not be verified offline, so its oracle has no locator; only the exhaustive
  oracle counts). The user is to be asked to sign off before release.
- 2026-12-20 19:39Z the user (maintainer) signed off AMPLITUDE-FIT-FINITE-SAMPLE-BIAS "accepted as recorded with
  the stated gaps". The review field is written only after the recovery3 verdict passes and the entry is unchanged
  in substance; if the verdict fails or the entry changes materially, the user is asked again.

- Known gap (step-8 finding F5, no fix): the J mapping of the covariance (J V J^T, J = 1 - db/dtheta) has no
  separate oracle beyond the rtol 1e-9 identity test. It is covered end to end by the study FUP4-DOM9-recovery3: the
  amplitude pull widths (1.013-1.025) and coverage (0.666-0.672) with the J-mapped total error pass.

## Independent review
