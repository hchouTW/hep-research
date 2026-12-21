# FUP4-BENCH Benchmarked items for L3, L4, L5 and the cross-cutting layer (gate-4 follow-up)

- Spec: Part B §7.7, §8; A6.1 item 2 (T3); A6.2 phase-4 gate condition 2 ("each layer has at least one benchmarked
  item"), NOT MET at gate 4 for L3, L4, L5 and cross-cutting (`$HUB/.hepstats/tmp/gate4-eval/gate4-conditions-0f4aa6111.md`
  section 2). User 2026-12-19: "fix Open items recorded at gate 4".
- Branch / FORK: hepstats/fup4-bench / cb5eef14fbe6e877205a038f02656956565a0c34 (integration = main 0.82.0)
- Status: DONE, ready for integration (2026-12-21). Step 8 r1 was ACCEPT-COND at 05725a741 and its conditions are
  met: F1 (readers-final recheck clean at 06:40Z), F2 (SFA-2026-086 narrowed, a0b3d407f) and F3 (decision cited).
  Step 10 is complete (readers-final 58/58 and readers-final2 test_batch_privacy, both equal to units-head).

## Current state check
- Read: T3.md (Scope, Q-T3-1 (a)/(b)/(c)), `studies/T3/layer_benchmarks.prereg.json` and `.result.json`,
  `tests/core/test_layer_benchmarks.py`, `docs/capability-matrix.md` "Benchmarked items per layer (hep-statistics T3)"
  (L3-L5 "open gate item", no cross-cutting row), T2.md (c90-fit pending: T2 c90_closure FAIL, bias -0.134 > 0.1),
  `studies/T2/c90_closure.prereg.json` and `.py`, VALIDATION-vol2 CRFLUX-R4 (rows, joint-form observed fit 836.35 d).
- Search: `grep -n 'def c90_fit\|_c90_jac\|transition_days' skills/hep-statistics/scripts/modulation_series_fit.py`;
  `grep -rln 'c90-fit\|c90_fit' tests examples docs/dev`; `grep -rn transition_days --include=*.py`.
- Differences from the spec / gate note: none beyond T3's. The repository holds no published record for L3 or L4
  (T3, confirmed).

## Scope
- L4 (option (a), download approved): `combine_measurements.py` (robust, T2) benchmarked on ONE public combination
  with inputs and covariance: CDF and D0, arXiv:1608.01881v1 (FERMILAB-CONF-16-298-E, INSPIRE 1479761), the
  Tevatron top-quark mass average from 12 inputs (BLUE). The ATLAS+CMS 2024 combination (arXiv:2402.08713v2) was
  looked at first and not used: its input correlation matrix is a figure only and the intra-experiment correlation
  model is in a HEPData record that is behind a browser challenge (403 for a generic client); the inclusive ttbar
  cross-section combination (arXiv:2205.13830) is a likelihood combination with asymmetric results, not a GLS.
- L5 (option (b)): fix the c90-fit closure (diagnosis below), rerun the preregistered T2-4 closure as a new study,
  then c90-fit is robust and CRFLUX-R4 (rows adopted unchanged) is its benchmark.
- L3 (option (a)): NOT FOUND, stopped for L3 as instructed (Open issues, Q-FUP4-BENCH-1). Nothing fetched or
  registered for L3.
- Cross-cutting: capability-matrix row with the user's ruling "not benchmarkable: guards and vocabularies, covered by
  their contract tests", naming those tests.

## Design
### L5: the c90-fit closure
Diagnosis (login node, no toys, `$HUB/.hepstats/tmp/FUP4-BENCH/dev/box_bias.py`):
- The noise-free truth table of T2-4 returns Delta t = 830.000 exactly (EDM 1.7e-29): no coding bias.
- The first-order (O(1/n)) bias of the joint least-squares Delta t at the truth (Box 1971; located statement:
  Patriota and Lemonte, arXiv:0812.3612v3 = Stat. Probab. Lett. 79 (2009) 1655, sec. 4 "Special models",
  B(beta_hat) = (D^T D)^-1 D^T xi_1, xi_1 = -(sigma^2/2) G'' vec{(D^T D)^-1}, agreeing with Cook, Tsai and Wei 1986
  Eq. (3); e-print source sha256 70cf2fcc...556d, read 2026-12-19 at full text) is -1.992 d = -0.088 of the Fisher
  sigma 22.61 d. The two closures measured -0.075 (T2-4) and -0.134 (T2), pooled about -0.10 +- 0.03, consistent
  with it. A true bias of -0.088 fails |bias| <= 0.1 at 600 toys with probability about 0.39, so the T2 FAIL is the
  estimator's first-order bias plus a 1-sigma fluctuation, not a bug.
Fix (sci-fix C90-FIT-DT-FIRST-ORDER-BIAS, see Step 9): the joint form reports Delta t = MLE - B(theta_hat), with B from
analytic second derivatives (`_c90_hess`, `c90_first_order_bias` in modulation_series_fit.py). Additive output fields
`stage1.transition_days_mle`, `transition_days_first_order_bias`, `bias_correction`, `shared.transition_days_mle`,
and `transition_days_mle` in closure toy rows. Stages 2 and 3 and every per-bin parameter stay the maximum-likelihood
chain (they use the MLE Delta t): their first-order biases at the truth are at most 0.007 sigma (t_half) and 0.025
sigma (C), so only Delta t is corrected. sigma(Delta t) stays the Hessian value. The per-bin form is unchanged (no
correction; still warned by stage1-joint-form). On the observed S42 record the reported Delta t moves by minus its
first-order bias (a few days, below 0.15 sigma), so released c90-fit numbers change: sci-fix entry and advisory.
Tests (written first; the three existing checks that pinned the reported Delta t to the MLE now pin
`transition_days_mle`, and the golden comparison maps the new output back to the MLE chain, which is unchanged):
- `tests/core/test_c90_bias.py`: Oracle (independent implementation of the located formula: the C90 model in exp
  form, every derivative by central finite differences, never the tool's helpers; on a synthetic 7-bin series and on
  the T2-4 truth; tolerance 1e-3 d; fail by assertion at FORK: 830.0 against 832.21 and 831.99); Invariants (time
  shift and common scale leave the correction unchanged; property); ToySmoke (300 toys, convergence only, fast);
  ToyClosure (SLOW, 20000 synthetic toys, seed 20261220 outside every study stream: corrected mean within 3 SE of the
  truth; negative control: MLE mean below truth by more than 3 SE and within 3 SE + 25% of the first-order
  prediction).
Closure study (A9.6; new decision-rule instance, so a new prereg): `studies/FUP4-BENCH/c90_closure_fob.prereg.json`
and `c90_closure_fob.py` (T2's script plus two additive MLE sums), T2's design, truth, start, 600 toys, 24 chunks of
25, pilot c0000, verdict rule unchanged; seed 202695001 (range 202695000-202695999; scan of 106 refs: max 202689999).
Expected pass probability about 0.98 if the residual bias is 0.

### L4: the Tevatron combination
- Fixture `tests/core/fixtures/tevatron_mtop_2016.json`: machine transcription of the TeX table cells (inputs by
  15 categories plus stat, Table II correlations, Table IV pulls and weights, the result 174.30 +- 0.35 +- 0.54 =
  0.65, chi2 10.8 / 11), source sha256 94ea4e7b...5489 (arXiv e-print of the only version), the correlation model as
  rules. Reading recorded in the fixture: the CDF-II Lxy input's background categories are in the l+jets channel
  (its sample); then the category covariance reproduces Table II within 0.0054 (one entry 0.0854 vs 0.08), 0.016
  without it. Fixture validation only; no combination was computed before registration.
- Registry `studies/FUP4-BENCH/layer_benchmarks_l4_l5.prereg.json` (extends the T3 pattern): FUP4-B-L4 windows m
  within 0.03 GeV of 174.30, sigma within 0.01 of 0.65, chi2 within 0.3 of 10.8, ndf 11, exit 0; FUP4-B-L5 the
  CRFLUX-R4 rows unchanged plus the closure verdict pass.
- Runner and test: `tests/core/test_layer_benchmarks_l4_l5.py` (after approval, before any run).

### Cross-cutting
A row in the matrix section "Benchmarked items per layer": not benchmarkable (user ruling 2026-12-19), with the
contract tests named.

## Verification
- Baseline: static-fork campaign (request FUP4-BENCH-static-fork-2; -1 superseded) at cb5eef14f, job 8601476_0,
  COMPLETED, 587 s, MaxRSS 2627 MB: 31 checks pass, 2 skip (claude-plugin-validate, codex-plugin-load), 0 fail.
- After (HEAD): static-head campaign (request FUP4-BENCH-static-head-6; -5 superseded) at c4a82ecb2, job 8602352_0,
  COMPLETED, 618 s, MaxRSS 2683 MB: 31 pass, 2 skip (the same two), 0 fail. Per-check statuses identical at FORK and
  HEAD. Content scan: check-run JSON parses, no NUL bytes, no "Failed to find font" in either log. Both campaigns
  merged and closed by the orchestrator (block 7, 2026-12-19 23:07Z).
- Tests (login node, lrun, working tree on cb5eef14f): test_c90_bias 5 tests OK (1 slow skipped);
  test_modulation_series_fit_t2, test_properties_step0, test_metamorphic: 116 OK after the test updates (3 failed
  before them, as expected: the reported Delta t pinned to the MLE in two oracle checks and the golden key set);
  test_fault_injection_step0, test_applicability_step0, test_step0_robust, test_python_api: OK.
- Parent records (FORK cb5eef14f in a detached worktree, test file copied in): Oracle synthetic FAIL (830.0 vs
  832.21), Oracle T2-4 FAIL (830.0 vs 831.99), Invariants ERROR (new key), ToySmoke OK, ToyClosure skipped (slow).
- Benchmarks (after the registry approval, at 8c83590c0, login node through lrun, deterministic):
  `python3 -m tests.core.test_layer_benchmarks_l4_l5 --report` -> `studies/FUP4-BENCH/layer_benchmarks_l4_l5.result.json`.
  FUP4-B-L4 PASS: m 174.2946 GeV (174.30 +- 0.03), sigma 0.6468 (0.65 +- 0.01), chi2 10.803 (10.8 +- 0.3), ndf 11;
  weights within 0.0044 of Table IV; Table II covariance instead: 174.311 / 0.645 / 10.80 (reported only).
  FUP4-B-L5 rows PASS: Delta t 839.97 d (MLE 836.35), sigma 30.54, rho -0.3343, tau 581.70, bins outside [21, 24],
  sum chi2 2571.6; FUP4-B-L5 verdict waits for c90_closure_fob.
  Disclosure: the registry says the category quadrature matches the totals within 0.006 GeV; the largest difference
  is 0.0067 (CDF-II all-jets; found by the fixture test written after the registration, whose check uses 0.01 with
  the rounding bound in a comment). The registry is not edited; L4's gated rows do not depend on it.
- unittest tests.core.test_layer_benchmarks_l4_l5: 3 OK, 2 s.
- c90_closure_fob (2026-12-20, after block 7 merged and closed the full, ledger 01:35:51Z): content scan of all 24
  chunks clean (no NUL, no empty or bad JSON, no font error, no Traceback in the submission logs); `sacctmgr show event`
  for hpa-wn05 and hpa-wn12 from 2026-12-19 20:00Z to 06:31Z: no event (no ceph_write_problem within 2 h of any chunk
  end). Verdict on the login node (lrun), script and prereg unchanged since 538e8cefe:
  `c90_closure_fob.py verdict --prereg ... --merged $J/c90-closure-fob.merged.json --pilot <c0000 result>`.
  The chunk file nests its sums under `result`, so the first call (with the whole chunk file) stopped with
  KeyError 'failed' before computing anything; the `result` object was then passed as --pilot (T2's command used
  "<c0000 result>" the same way). No rule or code changed.
  Result (`studies/FUP4-BENCH/c90_closure_fob.result.json`): failed-toy rule judged (pilot 0 of 25, threshold 38,
  failures 0); n_converged 600 of 600; bias -0.0199 (mean 829.551 d, sd 22.627 d); KS p 0.0427 (78 parameters);
  VERDICT PASS. Supplementary: Delta t pull mean -0.045, width 1.003; MLE bias -0.108 (predicted -0.088).
- FUP4-B-L5: PASS (rows pass, 8c83590c0; closure pass). L5 benchmarked. c90-fit (joint form) robust: new
  Capabilities row, Step 0 table row 8 robust, test_step0_robust TESTED_ROWS (PENDING_STUDY empty), matrix per-layer
  L5 row benchmarked; CHANGELOG bullet updated (own unreleased lines); VALIDATION section HEPSTATS-FUP4-BENCH-STUDY
  appended; sci-fix ledger note of C90-FIT-DT-FIRST-ORDER-BIAS gains the closure result (entry unsigned; severity,
  grades and evidence tests unchanged: C2/D2, below the S1 minimum C3 as stated in its gaps). Advisory SFA-2026-086
  unchanged (`tools/scifix_advisories.py check`: passed, 80 advisories).
- Login-node run after these edits (lrun): test_step0_robust, test_applicability_contracts, test_four_part_step0,
  test_scifix_ledger, test_scifix_advisories, test_doc_consistency, test_documented_output_claims (102 OK);
  test_validation_volumes, test_capability_map, test_scifix_schemas, test_layer_benchmarks, test_layer_benchmarks_l4_l5
  (OK); test_shipped_links, test_modulation_series_fit_t2, test_c90_bias, test_applicability_step0 (62 OK, 1 skipped:
  the slow ToyClosure).
- Step-7/10 targeted modules (2026-12-20): list by `$HUB/.hepstats/FUP4-BENCH/modlist2.py` (FUP4-DOM9's copy of the
  R10b/INF-3 v2 rule, unchanged: class 1 names a changed file; class 2 import closure, string-literal and folder-loader
  edges reach a changed .py or a reader; class 3 whole-tree scanners, globs, --help runners, the brief's fixed list
  `fixed.list`), FORK cb5eef14f to HEAD 35476f15e, every file of `git diff --name-only`: 793 modules at HEAD (50 class
  1, 689 class 2, 41 class-3 globs, 9 help runners, 4 fixed), 791 at FORK (test_c90_bias and
  test_layer_benchmarks_l4_l5 do not exist there). Excluded 185 (`modlist2.excluded.tsv`): 68 test modules of
  registered profiles (covered by the static campaigns' profile-tests checks, ruling 2026-12-07) and 117 "no edge".
  The 117 are the same set FUP4-DOM9 excluded as "no edge"; by hand, none of their files names any stem of the changed
  files (grep -wF over the 24 stems), and their dynamic imports and subprocess calls (40 files with import_module,
  sys.path.insert, run_path or subprocess) go to adapters, geometry, simulation and computing modules none of which is
  changed or reads a changed file. Included as required: test_coupled_backgrounds_m4 (JSON scanner),
  test_reconstruction_old_recipes, test_batch_privacy, test_intervals_studies, test_step0_robust and the step-10 reader
  set. Chunks by `order3.py` with FUP4-DOM9's `tmax-full.json` (absent: 60 s; the three racing modules pinned in
  c0049): worst chunk 294 s (c0000), x 2.1 = 617 s within 01:00:00. Slow tier: `slow-head`, a single chunk of
  tests.core.test_c90_bias with --slow (ToyClosure, about 260 s estimated). static-final at 35476f15e.
- Sci-fix ledger: entry C90-FIT-DT-FIRST-ORDER-BIAS (S1, C2/D2, below the S1 minimum C3: stated in its gaps; no
  review), source scifix:S2523, claim scifix:C2537 (index rows added), advisory SFA-2026-086 (`scifix_advisories.py
  check` passed). Harness updates (disclosed): SFA-2026-086 added to the two shipped-advisory sets of
  tests/tools/test_scifix_advisories.py and to tests/tools/fixtures/advisory_matrix.json (outputs_only); the fixed
  "today" of the source-ledger check in tests/tools/test_scifix_ledger.py moved from 2026-11-30 to 2026-12-19 (the
  first source read after that date; the check otherwise flags it as a future access date).
- Sign-off (user = maintainer, 2026-12-20 19:39Z, relayed by the orchestrator): review field of
  C90-FIT-DT-FIRST-ORDER-BIAS written as {by: maintainer (hchouTW), date: 2026-12-20, scope: whole entry; C2 D2,
  below the S1 minimum (C3), accepted as recorded with the stated gaps}. The entry last changed in 35476f15e
  (06:47Z), before the sign-off, so it is the entry as signed off. Nothing else in the entry changed; its gap "no
  maintainer sign-off (review)" is left as is, as in ROLKE-UNBOUNDED-END on the integration branch (and earlier
  signed entries). Login-node readers after the edit (lrun): test_scifix_ledger, test_scifix_schemas,
  test_scifix_advisories, test_simulation_s1_evidence, test_simcal_chain_rule_oracle, test_g4sim_digi_scifix_oracles,
  test_coupled_backgrounds_m4 (86 OK); test_run_required_backends, test_properties, test_shipped_links,
  test_check_packaging_size, test_reference_inventory, test_reference_soft_budget (OK); tests.skills.test_doc_consistency,
  test_documented_output_claims, test_reference_links, tests.integration.test_handoffs (37 OK). test_batch_privacy
  (a whole-tree scanner, about 506 s) was not run: step 10 runs it as a single-chunk campaign.
- Targeted run (lrun, after all edits): test_c90_bias, test_layer_benchmarks_l4_l5, test_modulation_series_fit_t2,
  test_properties_step0, test_metamorphic, test_fault_injection_step0, test_applicability_step0, test_step0_robust,
  test_python_api, test_capability_map, test_validation_volumes, test_scifix_schemas, test_advisory_signals: 217 OK
  (1 skipped, slow), 163 s; test_scifix_ledger, test_scifix_advisories OK. check_naming: no new findings; ruff core
  contracts clean; mypy: no issues (226 files).

## Independent review

## Step 0 default tools
c90-fit (Step 0, pending since T2): reported Delta t corrected (sci-fix). Grade pending on c90_closure_fob.
c90-fit graded robust (joint form) on the c90_closure_fob pass, 2026-12-20; all 26 Step 0 tools robust.

## Test timings and optional modules
tests.core.test_c90_bias 6.5 s; tests.core.test_layer_benchmarks_l4_l5 2 s (fast tier; the slow class about 260 s estimated, 13 ms per fit).

## Deferred metamorphic tests
None.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FUP4-BENCH-static-fork-2 | full | cb5eef14f | static-fork | submitted s001 | 8601476_0 | done (COMPLETED) | 1.30 | yes, closed | 31 pass / 2 skip / 0 fail |
| FUP4-BENCH-c90-closure-fob-4 | pilot | 538e8cefe | c90-closure-fob (study, throttle 10) | submitted s001 (-3 superseded) | 8602145_0 (hpa-wn12) | c0000 done (COMPLETED, 11 s) | <0.01 | | pilot only, results not read |
| FUP4-BENCH-static-head-6 | full | c4a82ecb2 | static-head (check) | submitted s001 (-5 superseded) | 8602352_0 | done (COMPLETED) | 1.37 | yes, closed | 31 pass / 2 skip / 0 fail, same as FORK |
| FUP4-BENCH-c90-closure-fob-7 | full (c0001-c0023) | 538e8cefe | c90-closure-fob (existing freeze, config 4d360ecf, bundle ad1cccb4, throttle 10, wn11 exclude list) | submitted s002 | 8610133 (wn05, wn12) | 23 done (COMPLETED, 6-29 s) | 0.09 (campaign) | yes, closed 01:35:51Z | closure PASS |
| FUP4-BENCH-units-fork-9 | pilot (c0000) | cb5eef14f | units-fork (791 modules, 50 chunks of 16, throttle 12; -8 superseded) | submitted s001 | 8625776_0 (hpa-wn05) | c0000 FAILED (exit 0, signal 53, 170 s, ended 07:32:10Z; wn05 drained ceph_write_problem 07:32:55Z) | <0.05 | no (site fault; to be closed) | site fault, redo units-fork2 |
| FUP4-BENCH-units-head-11 | pilot (c0000) | 35476f15e | units-head (793 modules, 50 chunks of 16, throttle 12; -10 superseded) | submitted s001 | 8626207_0 (hpa-wn12) | c0000 done (COMPLETED, 365 s, MaxRSS 335 MB, ended 07:46:49Z) | 0.10 | collected (to be closed) | SUSPECT (2-h rule: wn12 drain 09:45:28Z); 16/16 ok, not used; redo units-head2 |
| FUP4-BENCH-slow-head-13 | pilot (single chunk = own pilot) | 35476f15e | slow-head (tests.core.test_c90_bias --slow: ToyClosure; -12 superseded) | submitted s001 | 8626759_0 (hpa-wn12) | done (COMPLETED, 137 s, MaxRSS 113 MB, ended 07:53:33Z) | 0.04 | yes, closed 07:55:17Z | SUSPECT (2-h rule); 5 tests OK in 124 s, not used; redo slow-head2 |
| FUP4-BENCH-static-final-15 | full | 35476f15e | static-final (check; -14 superseded) | submitted s001 | 8626881_0 (hpa-wn12) | done (COMPLETED, 497 s, MaxRSS 1910 MB, ended 08:07:52Z) | 1.10 | yes, closed 08:09:50Z | SUSPECT (2-h rule); 31 pass / 2 skip / 0 fail, same as FORK/HEAD, not used; redo static-final2 |
| FUP4-BENCH-units-fork2-17 | pilot (c0000) | cb5eef14f | units-fork2 (redo of units-fork: same list, chunks, resources, throttle 12, wn11 exclude list; config 84936ce5, bundle 68272926; -16 superseded) | requested | | | | | |
| FUP4-BENCH-units-head2-19 | pilot (c0000) | 35476f15e | units-head2 (redo of units-head, same; config 02e7ac4b, bundle 545e765b; -18 superseded) | requested | | | | | |
| FUP4-BENCH-slow-head2-21 | pilot (single chunk = own pilot) | 35476f15e | slow-head2 (redo of slow-head, same; config 54ad3c90, bundle b6de3a35; -20 superseded) | requested | | | | | |
| FUP4-BENCH-static-final2-23 | full | 35476f15e | static-final2 (redo of static-final, same; config 69ae39e6, bundle 31588d75; -22 superseded) | requested | | | | | |
| FUP4-BENCH-units-fork2-24 | pilot (c0000) | cb5eef14f | units-fork2 (re-frozen with exclude_nodes [hpa-wn07, hpa-wn23]; config b5af338a, bundle 68272926; -17 superseded) | submitted s001 | 8637142_0 (hpa-wn06) | c0000 done (COMPLETED, 255 s, MaxRSS 360 MB, ended 22:32:41Z) | 0.07 | collected | 16/16 modules ok (168 tests) |
| FUP4-BENCH-units-head2-25 | pilot (c0000) | 35476f15e | units-head2 (re-frozen, same list; config ae88e5a4, bundle 545e765b; -19 superseded) | submitted s001 | 8637175_0 (hpa-wn06) | c0000 done (COMPLETED, 263 s, MaxRSS 304 MB, ended 22:36:01Z) | 0.07 | collected | 16/16 modules ok (168 tests), same modules and test counts as FORK |
| FUP4-BENCH-slow-head2-26 | pilot (single chunk = own pilot = whole campaign) | 35476f15e | slow-head2 (re-frozen; config ffd39879, bundle b6de3a35; -21 superseded) | submitted s001 | 8637212_0 (hpa-wn06) | done (COMPLETED, 132 s, MaxRSS 110 MB, ended 22:37:01Z) | 0.04 | yes (complete, 1/1) | test_c90_bias --slow: 5 tests OK in 128.4 s (ToyClosure ran) |
| FUP4-BENCH-static-final2-27 | full | 35476f15e | static-final2 (re-frozen; config 3ce568c0, bundle 31588d75; -23 superseded) | submitted s001 | 8637244_0 (hpa-wn06) | done (COMPLETED, 631 s, MaxRSS 1928 MB, ended 22:48:37Z) | 1.40 | yes (complete, 1/1) | 31 pass / 2 skip / 0 fail, per check (status and counts) identical to static-fork and static-head |
| FUP4-BENCH-units-fork3-29 | pilot (c0000) | cb5eef14f | units-fork3 (the 775 c0001-c0049 modules of units-fork2, re-chunked with tmax-canon.json: 49 chunks of 16, last 7; throttle 12; exclude [hpa-wn07, hpa-wn23]; config f0107b82, bundle e7b960dd; -28 superseded by the exclude-list re-freeze) | submitted s001 | 8638610_0 (hpa-wn24) | c0000 done (COMPLETED, 333 s, MaxRSS 136 MB, ended 00:10:22Z) | 0.09 | collected | 16/16 ok |
| FUP4-BENCH-units-head3-31 | pilot (c0000) | 35476f15e | units-head3 (the 777 c0001-c0049 modules of units-head2, same rule; config 91a2f8d2, bundle ed888eaa; -30 superseded) | submitted s001 | 8638719_0 (hpa-wn24) | c0000 done (COMPLETED, 295 s, MaxRSS 136 MB, ended 00:14:32Z) | 0.08 | collected | 16/16 ok; the 6 modules shared with FORK c0000 equal |
| FUP4-BENCH-units-fork3-32 | full (c0001-c0048) | cb5eef14f | units-fork3 (existing freeze, config f0107b82, bundle e7b960dd) | submitted | 8638610 array (41 chunks hpa-wn24, 8 hpa-wn05, incl. pilot) | 49/49 done (COMPLETED, max 730 s, MaxRSS max 794 MB; last end 02:56:19Z) | | collected | 775 modules: c0024 has the known NO TESTS RAN of event-display test_page, all else ok |
| FUP4-BENCH-units-head3-33 | full (c0001-c0048) | 35476f15e | units-head3 (existing freeze, config 91a2f8d2, bundle ed888eaa) | submitted | 8638719 array (41 chunks hpa-wn24, 8 hpa-wn05, incl. pilot) | 49/49 done (COMPLETED, max 742 s, MaxRSS max 1181 MB; last end 02:56:58Z) | | collected | 777 modules: same as FORK; 0 differences over the 791 common modules |
| FUP4-BENCH-readers-final-35 | full (single chunk, own pilot) | 1741cb8c2 | readers-final (58 step-10 reader modules; config e26985d0, bundle 259e4b4e; throttle 1; exclude [hpa-wn07, hpa-wn23]; -34 superseded) | submitted s001 | 8644764_0 (hpa-wn24) | done (COMPLETED, exit 0, 858 s, MaxRSS 394 MB, 04:23:14Z-04:37:30Z) | 0.24 | collected | 58/58 ok, equal to units-head |
| FUP4-BENCH-readers-final2-37 | full (single chunk, own pilot) | a0b3d407f | readers-final2 (tests.adapters.test_batch_privacy after the SFA-2026-086 narrowing; config e8871015, bundle 517a8c6e; -36 superseded) | submitted s001 | 8647678_0 (hpa-wn24) | done (COMPLETED, exit 0, 343 s, MaxRSS 393 MB, 06:28:41Z-06:34:22Z) | 0.10 | collected, closed (coordinator) | 4 tests OK, equal to readers-final and units-head |

Two-hour rule and content scan of every done chunk (2026-12-20 19:30Z; `sacct -X`, `sinfo -R`, `sacctmgr show event`
for hpa-wn05/wn12 since 12-18). Drains (ceph_write_problem): hpa-wn05 07:32:55Z, hpa-wn12 09:45:28Z (sinfo reason
time; the event table records wn12 at 09:49:32Z and has no wn05 entry; the earlier time is used, so the cutoff is
07:45:28Z). No other drain of either node since 12-18.
- static-fork 8601476_0 (wn12, ended 12-19 22:37:58Z) and static-head 8602352_0 (wn12, 23:00:59Z): about 10.8 h before
  the drain, clean. Their FORK/HEAD comparison stands.
- units-head c0000 8626207_0 (wn12, 07:46:49Z, 1 h 58 min before the drain), slow-head 8626759_0 (07:53:33Z) and
  static-final 8626881_0 (08:07:52Z): SUSPECT under (a). Content scans are clean (no NUL, JSON parses, no truncated log,
  no "Failed to find font"); their results (16/16 modules ok; ToyClosure 5 tests OK in 124 s; static-final 31/2/0 per
  check identical to FORK and HEAD) are informational only and are not used as evidence.
- units-fork c0000 8625776_0 (wn05) FAILED after 170 s, ended 07:32:10Z, 45 s before the wn05 drain, no logs or records:
  site fault (2026-12-08 and 2026-12-09 rulings).
Redo campaigns (same lists, chunking, resources, throttle, commits and the add_exclude_wn11.sh list; `prep-redo.sh`):
units-fork2 and units-head2 pilots (c0000), slow-head2 (single chunk, own pilot), static-final2 (check, full). The
units full requests (c0001-c0049) are written only after both units pilots are clean. The old campaigns units-fork,
units-head (failed or suspect) are left for the orchestrator to close. The commits after 35476f15e change only this
record. Site at 19:30Z: with the exclude list, no node is schedulable (wn01, wn05, wn12-wn22, wn31 drained); the
requests wait for the drains to clear (user decision).

units-fork3/units-head3 (coordinator ruling on Q-FUP4-BENCH-2: option (a), 2026-12-20 ~23:41Z):
- Module set: the c0001-c0049 modules of the frozen units-fork2/units-head2 chunks, i.e. the units lists minus the
  16 c0000 modules already compared (pilots -24/-25, 16/16 equal; the coordinator appended their ledger close rows).
  FORK 791 = 16 + 775, HEAD 793 = 16 + 777; checked: no duplicates, c0000 and the new sets are disjoint and together
  give each list exactly once (`$HUB/.hepstats/FUP4-BENCH/units3.{fork,head}.list`). Same commits (cb5eef14f,
  35476f15e) and the same module-list rule as before.
- Chunking: `order3.py` with `tmax-canon.json` (max over every `$HUB/.hepstats/*/tmax.json`, fuzz floors, absent
  60 s; no package's own-times table; the 16 own pilot times it holds are for modules no longer in the set). 49
  chunks of 16 (c0048 holds 7, incl. the three racing modules); at most one module over 300 s per chunk. Worst chunk
  1060 s (c0000, both sides) x 2.1 = 2226 s against 01:00:00 = 3600 s (below 3600/1.2 = 3000 s), so 01:00:00 is kept.
  Totals 50083 s (FORK) and 50203 s (HEAD).
- Block 5 (`prep3.sh`), then `add_exclude_v3.sh`: resources 1 CPU / 2000 MB / 01:00:00, partition
  edr1-al9_short_serial, throttle 12, exclude_nodes [hpa-wn07, hpa-wn23], max_attempts 2, max_total_jobs 99,
  max_core_hours 99 per campaign (198 for the pair, within the 2000 package share). Run worktrees
  run-FUP4-BENCH-units-fork3/-head3 at the commits, clean (`status --porcelain --ignored` empty); the spec's --list
  equals the order file. Pilot requests: c0000 of each (FUP4-BENCH-units-fork3-29, FUP4-BENCH-units-head3-31);
  fulls (c0001-c0048) only after the pilots, from these freezes.
- Q-FUP4-BENCH-2 is DECIDED: option (a).
- Pilots (approved, submitted and collected by the coordinator): 8638610_0 and 8638719_0, both on hpa-wn24 (sacct
  accounting in state.json; meta host agrees), COMPLETED, exit 0, ended 12-21 00:10:22Z and 00:14:32Z. Two-hour rule:
  no sinfo -R reason and no sacctmgr event for hpa-wn24 at 00:51Z, 01:07Z, 02:15Z (coordinator) and 02:26Z (here),
  after both windows closed (02:10:22Z, 02:14:32Z): clean. Content scan (records, outputs, submission logs): no NUL
  bytes, JSON parses, no "Failed to find font", every log has its Ran and OK lines, quarantine empty.
- c0000 module by module: both 16/16 ok. The balanced chunking differs between the 775- and 777-module lists, so the
  two c0000 chunks share 6 modules; those match in test count and status (test_trials_method_euler 5,
  test_propagation_fit_m1 17, test_extract_names 1, test_capability_map 18, test_run_all_checks_git 2,
  test_scifix_schemas 3; all OK). The other 10 FORK c0000 modules (all OK, test_reference_values with 1 skip) and 10
  HEAD c0000 modules (all OK) sit in full chunks on the other side and are compared when the fulls are collected.
- Sizing of the fulls (c0001-c0048, 2026-12-21 02:30Z; 2026-12-18 ruling): own times are the max "Ran ... in" over
  this package's clean units campaigns (units-fork2/-head2 and units-fork3/-head3 c0000; `own-times-units3.json`,
  32 modules, 10 of them in each side's full chunks), replacing tmax-canon; tmax-canon for the rest; fuzz floors;
  absent 60 s (24 FORK, 26 HEAD). Worst chunk FORK c0001 1033 s, HEAD c0013 1034 s; x 2.1 = 2169 s / 2171 s against
  01:00:00 = 3600 s (below 3000 s), so the frozen 01:00:00 fits. Totals 48915 s / 49042 s. Memory: pilots 136 MB
  MaxRSS (runs of 5 min, so sampled), frozen 2000 MB kept. Requests by b5_request_part.sh KIND=full from the existing
  freezes (config hashes f0107b82 / 91a2f8d2 equal to the freezes): FUP4-BENCH-units-fork3-32 and
  FUP4-BENCH-units-head3-33, 48 chunks each, max_core_hours 99 each as frozen.

Units comparison, FORK cb5eef14f vs HEAD 35476f15e (2026-12-21 ~03:45Z; all clean chunks):
- Evidence set: units-fork2/units-head2 c0000 (16 modules each) plus units-fork3/units-head3 c0000-c0048 (775 / 777
  modules). Together each list is run exactly once: FORK 791 of 791, HEAD 793 of 793, nothing missing or extra.
- Nodes (sacct accounting in each campaign's state.json; meta host agrees): units-fork3 and units-head3 ran 41 chunks
  each on hpa-wn24 and 8 each on hpa-wn05; no chunk ran on hpa-wn08. Every attempt is the first one, COMPLETED,
  exit 0. Last chunk ends: wn24 02:56:19Z / 02:56:58Z, wn05 02:56:15Z / 02:55:48Z. Two-hour rule: no sinfo -R
  reason and no sacctmgr event since 12-21 00:00Z for hpa-wn05 or hpa-wn24 at 03:22Z (coordinator) and 03:46Z
  (here). The windows closed at 04:56:58Z. On the recheck at 05:34Z neither node had a sinfo -R reason or a sacctmgr
  event since 00:00Z, so the units3 evidence is FINAL.
  hpa-wn05 carries no reason now (its 12-20 07:32:55Z ceph_write_problem drain was cleared) and is not excluded.
- Content scan of every records/, outputs/ and submission-log file (`$HUB/.hepstats/tmp/FUP4-BENCH/cmp/cmp.py`):
  no NUL bytes, every JSON parses, no "Failed to find font", no Traceback or PermissionError in the submission logs,
  quarantine empty, every module log complete and one log per module in each chunk. The only module with a non-OK
  status is skills.hep-computing.assets.event-display.test_page in c0024 on both sides, "Ran 0 tests ... NO TESTS
  RAN". It is identical at FORK and HEAD and is the known result recorded by FUP4-DOM9 and FUP4-TESTS (a browser
  test script with no unittest cases). The log is complete, so it is not a content fault.
- Module by module (test count and final status line): 791 common modules, 0 differences, including the 10 + 10
  modules that ran only in one side's units3 c0000. HEAD only: tests.core.test_c90_bias (5 run, 1 skipped: the slow
  ToyClosure, run in slow-head2) and tests.core.test_layer_benchmarks_l4_l5 (3 OK). Both are new in this package,
  so they are absent at FORK. Tests: 14038 FORK and 14046 HEAD; the difference of 8 is these two modules. No timeout
  occurred. The race trio in c0048 passed on both sides. The slowest module is tests.contracts.test_tool_contract,
  590 s (under the 600 s module timeout).
- The parent worktree `$HUB/.hepstats/tmp/FUP4-BENCH/parent` (FORK, test file copied in) was removed with
  `git worktree remove --force`, because the untracked copied test needs --force.

Step 10: readers-final (2026-12-21).
- After the units-head commit 35476f15e, `git diff --name-only 35476f15e HEAD` lists only docs/evidence/sci-fixes.json
  (C90 review field, b99ff1cec) and this record. No code or test file changed.
- List rule (brief "Step-10 readers", 2026-12-08): the union of:
  - UNC-4's `valreaders.list` (51 modules). It already holds the path and name readers of sci-fixes.json
    test_scifix_ledger and test_scifix_advisories, the whole-tree scanners (test_handoffs, test_batch_privacy,
    test_check_packaging_size, test_reference_inventory, test_reference_soft_budget), the VALIDATION path readers,
    test_documented_output_claims, test_shipped_links, test_doc_consistency and test_reference_links.
  - Every other test module that names sci-fixes.json: test_scifix_schemas, tests.core.test_properties,
    test_simcal_chain_rule_oracle, test_simulation_s1_evidence and tests.adapters.test_g4sim_digi_scifix_oracles.
  - test_run_required_backends, because sci-fixes.json changed.
  - The JSON whole-tree scanner tests.skills.hep_measurement.test_coupled_backgrounds_m4 (DOM-10 lesson).
  That gives 58 modules (`$HUB/.hepstats/FUP4-BENCH/readers-final.list`). The scan covered every git-tracked test_*.py
  (978 files) for "sci-fixes"/"scifix", for "hep-statistics-plan"/"FUP4-BENCH", and for glob/rglob/os.walk.
- Exclusions, each with its reason:
  - tests.contracts.test_f_s12_misc_tof_tail_sensitive, tests.skills.hep_detector.test_f_s12_g4bench_heavy_particles
    and test_f_s12_g4bench_highland_kinematics: they match only "scifix:" source labels, not the sci-fixes.json file.
  - test_pyproject and test_subprocess_timeouts: the brief requires them only when test files change, and none did.
  - The 64 modules naming docs/dev/hep-statistics-plan. They read studies/<package>/ files or name records in
    docstrings; none reads this record. The five that name FUP4-BENCH (test_c90_bias, test_layer_benchmarks_l4_l5,
    test_properties_step0, test_step0_robust, test_modulation_series_fit_t2) read studies/FUP4-BENCH, which is
    unchanged since 35476f15e.
  - Other globs: the roots of profile tests are the profile folders. tests.skills.hep_review.test_claim_statements
    globs skills/**/*.md and docs/*.md, so it reaches neither docs/evidence nor docs/dev.
    tests.adapters.test_e6_harness_carried looks scripts up by name, and no file was added or renamed.
- Sizing: one chunk of all 58 modules (MODE=modules, as FUP4-DOM9 and FUP4-TESTS did). Own times come from units-head3
  or units-head2 at 35476f15e for all 58; test_batch_privacy took 198.6 s (c0007). The total is 917 s, x 2.1 = 1926 s,
  against 01:00:00 (`readers-final.sizing.txt`). Resources are the site defaults 1 CPU / 2000 MB / 01:00:00 with
  throttle 1 and add_exclude_v3.sh ([hpa-wn07, hpa-wn23]). A single chunk at the pilot resources is its own pilot
  (12-07 ruling), so KIND=full, as in the FUP4-DOM9 and FUP4-TESTS readers-final requests.
- Frozen at 1741cb8c2. That is the final HEAD for code, tests and the ledger; later commits change only this record.
  Block 5 (`prep-readers.sh`, ITEMS 58, CHUNK 58) ran, then add_exclude_v3.sh. The result: config e26985d0, bundle
  259e4b4e, throttle 1, max_total_jobs 3, max_core_hours 3, exclude [hpa-wn07, hpa-wn23]. The manifest has one chunk
  0-58, and the spec's --list equals readers-final.list. The run worktree run-FUP4-BENCH-readers-final is at
  1741cb8c2 and clean. Request FUP4-BENCH-readers-final-35 (kind full); -34 was block 5's own request before the
  exclude re-freeze and is superseded.
- Sizing note (approver of -35): the max own time over the FORK and HEAD campaigns sums to 1127 s for the 58 modules
  (x 2.1 = 2367 s), against the 917 s HEAD-only sum used above. Both fit 01:00:00. The chunk took 858 s of wall time
  and 822 s of summed "Ran ... in" times.
- Collection (2026-12-21 05:35Z): job 8644764_0, hpa-wn24 (sacct accounting in state.json; meta host agrees),
  COMPLETED, exit 0, one attempt, 858 s, ended 04:37:30Z. 58 modules, 58 ok, 0 failed, 0 timed out.
  - Two-hour rule: at 05:34Z hpa-wn24 has no sinfo -R reason and no sacctmgr event since 00:00Z. The window closes
    at 06:37:30Z; that recheck is PENDING.
  - Content scan (62 files: records, outputs, submission logs): no NUL bytes, no empty or bad JSON, no "Failed to
    find font", no Traceback or PermissionError, 58 complete logs (one per module of the list), quarantine empty.
- Comparison with units-head (units-head3 c0000-c0048, units-head2 c0000; same code, tests and fixtures: only
  sci-fixes.json and this record changed after 35476f15e): 58 of 58 equal in test count and final status line,
  skip counts included, 0 differences.
  - The all-skipped modules match: tests.core.test_resample_boundary_coverage 1 run, skipped=1, and
    tests.core.test_simulation_toys 8 run, skipped=8, the same as units-head2.
  - test_batch_privacy: 4 OK (336.6 s; units-head3 198.6 s).
  - The race pair in this chunk, test_check_layering (28 OK) and test_g4sim_digi_packaging_scan (3 OK), did not
    race, so no login-node rerun was needed.
  - No new failure.
- Step 10 is complete. Earlier, readers ran on the login node after the sign-off edit (b99ff1cec) and passed, and
  this campaign now covers the whole reader set at the final HEAD 1741cb8c2.
- Merge note: this branch adds advisory SFA-2026-086, which hepstats/integration does not hold (it has 085 and
  087-089). It also edits docs/evidence/sci-fixes.json, tests/tools/fixtures/advisory_matrix.json and
  tests/tools/test_scifix_advisories.py, appending at the list ends; resolve conflicts there by union, as for
  FUP4-DOM9.

Step-8 review r1 (05725a741, ACCEPT-COND; findings `$HUB/.hepstats/tmp/review-fup4-bench/findings.md`):
- F1 (readers-final window on hpa-wn24, closes 06:37:30Z): the coordinator rechecks it.
- F2 (fixed, orchestrator ruling). The `how_to_recognize` of SFA-2026-086 also matched unaffected outputs: per-bin
  outputs, and non-converged joint fits of the fixed version, which return before the correction and so write no
  transition_days_mle.
  - It now covers only converged joint-form outputs written before the fix:
    - a c90-fit JSON with status ok (fit.converged true), the top-level stage1 key absent or "joint", no
      fit.stage1.form, and fit.stage1.transition_days without transition_days_mle;
    - a c90-closure JSON with the top-level stage1 key absent or "joint", whose toy rows with converged true lack
      transition_days_mle.
    These markers are taken from `_c90_mark`, `c90_fit` and `_c90_fit_per_bin` in modulation_series_fit.py.
  - impact.trigger is narrowed the same way ("any converged c90-fit run in the joint form ..."), and modified is set
    to 2026-12-21.
  - The machine-readable predicates do not over-match: artifact_types is empty, and the advisory-matrix entry is
    {"outputs_only": true}. They are unchanged.
  - Checks, login node, lrun, py313 interpreter: `tools/scifix_advisories.py check` passed (80 advisories, no problems
    or warnings); tests.tools.test_scifix_advisories, test_scifix_ledger and test_scifix_schemas: 58 tests OK.
- F3: L3 as an open item is the user's gate-4 decision of 2026-12-19 (A4 #11), recorded in the progress Notes
  (progress.md, "2026-12-19 USER DECISIONS (gate 4, A4 #11): (1) benchmarks condition: accept L3, L4, L5 and
  cross-cutting as open items"). The FUP4-BENCH-specific "Keep L3 as open item" (Q-FUP4-BENCH-1, option (c)) is
  under Open issues.
- F4: the registry's statement that the category quadrature matches the totals "within 0.006 GeV" is exceeded by
  0.0067 GeV (CDF-II all-jets). This is disclosed under Verification, and the registry stays unedited. No gated L4
  row depends on it.
- F7: the L5 margin on Delta t shrinks from 8.65 d to 5.0 d. The corrected value is 839.97 d against 836.35 d
  (MLE); the L5 rows still pass at the registered tolerance. The reported Delta t is about -0.02 sigma (about
  1.3 SE) from the truth in c90_closure_fob, inside |bias| <= 0.1.
- F5, F6, F8, F9 (INFO), noted:
  - the C90 entry keeps its "no maintainer sign-off" gap beside the review field (as ROLKE and AMPLITUDE);
  - tau, rho and the covariance come from the uncorrected chain (documented in the tool and the entry);
  - merge with a merge commit so 63b11abc0 keeps its hash, and take the advisory test files by union.
- F10: the stale "Earlier: ..." wording is removed from the Status line.
- Step 10 after the advisory change:
  - Readers of SFA-2026-086: the advisory tool and its tests (test_scifix_advisories, test_scifix_ledger,
    test_scifix_schemas, run above), the JSON scanner test_coupled_backgrounds_m4, and the whole-tree
    scanners/doc checkers of readers-final.
  - Login-node run (py313, lrun) of test_coupled_backgrounds_m4, test_check_packaging_size, test_reference_inventory,
    test_reference_soft_budget, test_check_instruction_text, test_check_retired_names, test_check_packaging_rules,
    test_shipped_links, test_handoffs, test_doc_consistency, test_documented_output_claims, test_reference_links,
    test_check_wiring and test_reference_overlap_error: 116 tests OK. The race pair was run one after the other:
    test_check_layering 28 OK, test_g4sim_digi_packaging_scan 3 OK.
  - The other readers-final modules do not read docs/evidence/advisories (path readers of VALIDATION, adapters and
    fits), and their results at 1741cb8c2 stand.
  - tests.adapters.test_batch_privacy is a whole-tree scanner that reads the changed file and takes about 200-340 s,
    over the login-node budget. It goes into a single-chunk campaign, readers-final2, at the commit with the fix.
  - readers-final2 is frozen at a0b3d407f (`prep-readers2.sh`: block 5, then add_exclude_v3.sh). Settings: ITEMS 1,
    1 CPU / 2000 MB / 01:00:00, throttle 1, max_total_jobs 3, max_core_hours 3, exclude [hpa-wn07, hpa-wn23];
    config e8871015, bundle 517a8c6e. The run worktree is clean at a0b3d407f.
  - Sizing from own times: max 336.6 s (readers-final), x 2.1 = 707 s, within 01:00:00.
  - Request FUP4-BENCH-readers-final2-37 (kind full; a single chunk is its own pilot). -36 was block 5's own
    request and is superseded.
  - Compare with readers-final and units-head: 4 tests OK.
  - Result (collected and closed by the coordinator; confirmed here, 2026-12-21):
    - Job 8647678_0 on hpa-wn24 (sacct accounting in state.json; meta host agrees): COMPLETED, exit 0, one attempt,
      343 s, ended 06:34:22Z.
    - test_batch_privacy: 4 tests OK in 338.6 s, the same as readers-final (4 OK) and units-head3 (4 OK).
    - Content scan (5 files: record log, outputs, submission logs): no NUL bytes, JSON parses, no "Failed to find
      font", no Traceback or PermissionError, quarantine empty.
    - Two-hour rule: the window closed at 08:34:22Z. The coordinator's recheck at 08:37:09Z found no sinfo -R reason
      and no sacctmgr event for hpa-wn24 since 06:30Z: clean.
    - The readers-final window (06:37:30Z) was rechecked clean by the coordinator at 06:40Z (F1).
  - Step 10 is complete: every reader of the files changed after 35476f15e (sci-fixes.json, SFA-2026-086 and this
    record) matches units-head at the final HEAD a0b3d407f (code, ledger and advisory). Later commits change only this
    record.

Redo pilots and static-final2 (collected 2026-12-20; checked 23:24Z):
- All four ran on hpa-wn06 (re-admitted by the 12-20 node probe) and exited 0. Content scan of records/, outputs/ and
  the submission logs (`scan_campaign.py` plus a full pass): no NUL bytes, every JSON parses and none is empty, no
  "Failed to find font", every units/slow log has its "Ran ... in" and OK line, quarantine empty, stderr logs empty.
- Two-hour rule: at 23:24Z hpa-wn06 has no `sinfo -R` reason and no `sacctmgr show event` entry since 12-20 20:00Z.
  The windows close at 00:32:41Z (units-fork2), 00:36:01Z (units-head2), 00:37:01Z (slow-head2) and 00:48:37Z
  (static-final2) on 12-21. Recheck (coordinator, 12-21 00:51Z, 01:07Z and 02:15Z; and here at 02:26Z): hpa-wn06
  has no sinfo -R reason and no sacctmgr event, so all four are clean and the results below are FINAL.
- static-final2 vs static-head (and static-fork): 31 pass / 2 skip (claude-plugin-validate, codex-plugin-load) /
  0 fail; every check's status and counts identical. The 68 test modules of registered profiles excluded from the
  units lists are covered: they belong to 14 profiles whose profile-tests checks all pass (ams-02 8 modules, 238
  tests; synthetic-collider 2/12; detector-atlas 1/5; geometry-cases 1/5; cr-positron-phenomenology 2/10;
  cr-secondary-antiprotons 9/69, 6 skipped; cr-secondary-ratio 10/75; dis-parton-model 5/35; drell-yan-lo 6/40;
  heliospheric-modulation 6/29; higgs-bb-width 4/25; qcd-r-ratio 4/21; qed-benchmark 4/18; tmd-gaussian-lo 6/37).
- slow-head2: tests.core.test_c90_bias with --slow, 5 tests OK in 128.4 s (no skip: ToyClosure ran); this pilot is
  the whole campaign. Same outcome as the suspect slow-head run (124 s), which stays unused.
- units c0000: FORK and HEAD ran the same 16 modules, all ok, same test counts per module (168 tests).

Sizing of the units full requests (c0001-c0049) - NOT WRITTEN (2026-12-20 23:40Z):
- The 2026-12-18 rule: own times replace tmax; tmax for modules without an own time; fuzz floors; worst chunk x 2.1
  within the frozen 01:00:00. Own times exist only for the 16 c0000 modules (units-fork2/units-head2 pilots; the
  suspect units-head c0000 is not used; units-fork c0000 left no records), so c0001-c0049 are sized from tmax.
- The chunking of units-fork/units-head (and so of the frozen -fork2/-head2 campaigns) used `tmax-full.json`, which is
  FUP4-DOM9's table of its own measured times (all 789 entries "own (units-fork-13/units-head2-14 records ...)").
  The orchestrator ruling of 2026-12-21 (brief, R3B): another package's measured times never replace tmax;
  re-chunk into new campaigns, pilot first. With that table the worst full chunk is 242 s (x 2.1 = 509 s).
- With the packages' tmax tables instead (max over every `$HUB/.hepstats/*/tmax.json`; R5b/tmax.json and
  MOD-8/tmax.json give the same worst chunks) and the same frozen chunks: FORK worst c0027 1857 s (x 2.1 = 3900 s),
  HEAD worst c0047 2040 s (x 2.1 = 4284 s). Both exceed the frozen 01:00:00; the time limit is a frozen setting, so
  the fulls cannot be requested from the existing freezes (12-18 lesson: stop and ask, or a new campaign).
- Prepared, not frozen: `$HUB/.hepstats/tmp/FUP4-BENCH/rechunk/` - `tmax-canon.json` (own pilot times for the 16
  c0000 modules, else max over */tmax.json, fuzz floors; absent 60 s) and `order3.py` re-chunks of the same lists
  (16 per chunk, pinned racing modules in c0049): FORK worst 1018 s (c0002), HEAD worst 1019 s (c0005); x 2.1 =
  2140 s within 01:00:00 (below 1/1.2 of it). Totals 50332 s / 50452 s, about 14 core-hours each.

Sizing of the c90-closure-fob full request (FUP4-BENCH-c90-closure-fob-7, 2026-12-20; written with b5_request_part.sh
KIND=full from the existing freeze; nothing re-frozen):
- Pilot c0000 (sacct accounting in the campaign state only; no result file read): 11 s elapsed, MaxRSS 1.2 MB
  (under the 15 s sampling interval, so not a usable memory figure).
- Approver condition (pilot -4, item 5) and the 2026-12-17 short-pilot ruling: login-node peak RSS of one full chunk
  (25 toys) on a seed outside the study stream. Seed 999003 (not a study base: no occurrence in the repository or in
  any studies/ file; the study base is 202695001), on a temporary prereg copy
  `$HUB/.hepstats/tmp/FUP4-BENCH/mem/prereg-seed999003.json` (the committed prereg with only `seed` changed), from the
  detached run worktree `$HUB/run-FUP4-BENCH-c90-closure-fob` at 538e8cefe (PYTHONDONTWRITEBYTECODE=1; it stayed
  clean). hepstats_job.py refuses a prereg outside the run worktree's studies/, so the study script was run directly,
  as hepstats_job.py's study mode does in its subprocess:
  `lrun python3 $M/peak.py python3 <run>/docs/dev/hep-statistics-plan/studies/FUP4-BENCH/c90_closure_fob.py run
  --prereg $M/prereg-seed999003.json --start 0 --stop 25 --out $M/out/c.json` (peak.py: subprocess plus
  getrusage(RUSAGE_CHILDREN)). Result: exit 0, wall 28.6 s, peak RSS 106.7 MB. The output was deleted unread.
- Time: worst of the pilot (11 s) and the login run (28.6 s) times 2.1 = 60 s, far below 01:00:00. Memory: 107 MB
  peak, well under the frozen 2000 MB, so the frozen resources (1 CPU, 2000 MB, 01:00:00) are kept unchanged.
  Core-hours: 23 chunks x 2 attempts x 1 h = 46 within the frozen max_core_hours 49. Nodes (sinfo -R, 01:14Z):
  hpa-wn13 to wn22 drained (ceph_write_problem, 12-19 ~04:10Z); with the frozen exclude list only hpa-wn05 and
  hpa-wn12 are schedulable; a fast failure there is a site fault.
- Failed-toy rule: decided at the verdict from the pilot's failure count (`verdict --pilot`), read only then.

## Open issues
- Approvals (orchestrator, 2026-12-19, standing rule, recorded in the progress Notes): both preregistrations APPROVED
  at 538e8cefe as written: `studies/FUP4-BENCH/c90_closure_fob.prereg.json` and
  `studies/FUP4-BENCH/layer_benchmarks_l4_l5.prereg.json`. The files are not edited after approval (their approval
  field stays null; the approval is recorded here). L3 (Q-FUP4-BENCH-1) went to the user; L3 stays open meanwhile.
- Q-FUP4-BENCH-1 (L3, A4 #6/#10, 2026-12-19): no public record found that fits `sensitivity_and_gof.py gof`. The
  tool fits nonnegative yields of FIXED templates to binned Poisson counts and calibrates the saturated deviance with
  toys; a benchmark needs published per-bin counts, the published template shapes (or a fixed prediction) and a
  published goodness-of-fit (deviance, chi2 or p-value) of exactly that model without nuisance parameters. Searched:
  HEPData (not reachable: browser challenge, 403 for a generic client; not bypassed), arXiv/web searches for
  Baker-Cousins or saturated-likelihood GoF with tabulated counts; the closest hit (arXiv:2611.38127, a 2026 reanalysis
  of public CONUS+ spectra) uses reconstructed approximate counts and fixed means, not a primary record. Options:
  (a) the user names a record (for example a HEPData record of a search with observed counts, the background-only
  post-fit prediction per bin and a quoted background-only chi2/p-value; HEPData would need a browser download by
  the user, since it refuses generic clients); (b) benchmark another robust L3 tool instead: `split_consistency.py`
  on a public cosmic-ray flux time series (§7.7 lists it), only if a published consistency statistic exists for the
  same split, which needs its own search; (c) keep L3 an open gate item (A4 #11). Recommendation: (a) if the user
  knows a record, else (c). Not substituted silently.
  DECIDED (user, 2026-12-19, relayed by the orchestrator): "Keep L3 as open item", option (c). L3 stays a recorded
  open gate item; no further search, nothing fetched or registered for L3.
- Q-FUP4-BENCH-2 (A4 #14, 2026-12-20 23:40Z; DECIDED by the coordinator: option (a), units-fork3/units-head3 requested): units full requests. The frozen units-fork2/units-head2 chunks were
  balanced with FUP4-DOM9's measured times; under the 2026-12-21 ruling (another package's times never replace
  tmax) their worst full chunk x 2.1 is 3900 s (FORK) and 4284 s (HEAD), over the frozen 01:00:00. Options:
  (a) new campaigns units-fork3/units-head3 at the same commits with the prepared re-chunk
  (`$HUB/.hepstats/tmp/FUP4-BENCH/rechunk/`, worst 1019 s x 2.1 = 2140 s), same lists, resources, throttle 12 and
  the [hpa-wn07, hpa-wn23] exclude list, pilot c0000 each then full; close units-fork2/units-head2 after their
  pilots' windows close (their c0000 results stay as recorded); (b) new campaigns with the old chunks at 01:30:00
  (worst 4284 s, within 5400 s and just under 5400/1.2 = 4500 s; about 50 % more reserved core-hours);
  (c) write the fulls from the existing freezes as instructed, sized with DOM9's table (509 s), against the
  ruling. Recommendation: (a), the ruling's own remedy; nothing frozen or requested until decided.
