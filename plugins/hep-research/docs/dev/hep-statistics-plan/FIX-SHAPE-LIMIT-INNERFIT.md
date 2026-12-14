# FIX-SHAPE-LIMIT-INNERFIT shape-model fits on the lower bound of a linear normalization factor (T2-F2 follow-up option (b))

- Spec: T2-F2 record, Open issues "Open follow-up for the user (option (b), not started here)"
  (`docs/dev/hep-statistics-plan/T2-F2.md`, development record; source repository only), its review r1
  (`$HUB/.hepstats/tmp/review-T2-F2-r1/review-r1.md`, section 2), Part B section 7.1 item 2 (coverage of the
  four-part set); user 2026-12-14 "do Follow-ups" (authorises the tool change, A4 #8, v1-adjacent core code);
  orchestrator rulings 2026-12-14 (denominator (a); exclude list add_exclude_wn11.sh).
- Branch / FORK: hepstats/fix-shape-limit-innerfit / d747843ae07e5cb21787320f1d8bc41ecae6e9e0 (integration head:
  all T2 follow-ups, FIX-SHAPE-FACTOR-OVERFLOW and the two FIX packages merged)
- Batch alias: WP=FIX-SHAPE-LIMIT-FIT for every block-5/6 request (block 5 caps WP names at 24 characters); jobs
  folder `$HUB/.hepstats/jobs/FIX-SHAPE-LIMIT-FIT`, run worktrees `$HUB/run-FIX-SHAPE-LIMIT-FIT-<K>`.
- Status: in progress (fix and evidence committed; preregistration committed, WAITING_PREREG)

## Current state check
- Search commands: `grep -n 'def _fit_summary\|def cond\|def _glob_from\|def _factor\|INVALID' core/stats/likelihood_limits.py`;
  `grep -n 'def newton_fit\|def _verdict\|def boundary_minimum\|def boundary_kkt' core/stats/fit_diagnostics.py`;
  `grep -rn '_ShapeModel\|\.cond(' core skills --include=*.py` (other callers: core/stats/model_adapters.py:93/116,
  skills/hep-statistics/scripts/syst_templates.py:200/430); `grep -rlE 'likelihood_limits' tests` (47 modules);
  `grep -n boundary-minimum` over contracts and core.
- Found at FORK: `_fit_summary` (:1128) sets `incomplete` when any toy fit failed; `_ShapeModel.cond` (:1061) records
  `newton_fit`'s verdict; `_glob_from` (:1070) handles a bound only at mu = 0 (KKT by `boundary_minimum`);
  `_ShapeModel.nll` (:1033) is INVALID for a normalization factor outside (0, inf). A linear factor 1 + sigma theta
  (Gaussian or gamma constraint) therefore has an open lower end at theta = -1/sigma that the constraint does not
  forbid. `newton_fit`'s verdict (fit_diagnostics.py :211) evaluates central differences; at a point within h of
  that end they leave the domain (reason `invalid_domain_nearby`, with `line_search_stalled`).
- Diagnosis (no study seed, no coverage outcome; scripts and outputs in `$HUB/.hepstats/tmp/FIX-SHAPE-LIMIT-INNERFIT/`):
  - `diag1.py` at FORK: card P recentered on toy_seed(202665901, j), j < 40, shape-limit `--cls-toys 300`, with
    every failed toy fit recorded (`diag1.json`). 3 of 40 runs incomplete (j = 8, 13, 30; 15, 16 and 10 failed
    toys), 53 failed fits: 42 conditional (`q` -> `cond`; one inside `_glob_from`'s mu = 0 branch) and 11 global
    (`_glob_from`), all with reasons `invalid_domain_nearby` + `line_search_stalled`, all ending within 3e-4 in theta
    (factor below 1e-4) of the edge -1/sigma' of the recentered card (for example j = 8: sigma' = 0.2527, edge
    -3.95775, fits at -3.95774 to -3.95798; j = 13: edge -3.24017, global fits at mu 4.9-11, theta -3.2399). The
    cause: few events against a background whose recentered Gaussian width sigma' = 0.2 / (1 + 0.2 a) grows when the
    drawn auxiliary measurement a is negative; the data pull the background factor to 0.
  - Correct refusals? No. `verify_edge.py` compared each of those 53 fits, refitted on the bound by the fix, with
    SciPy bounded minimizers over the closed domain (minimize_scalar bounded for theta; L-BFGS-B with mu >= 0, theta >=
    edge from 24 starts): the reference minimum lies on the edge in 53 of 53; fix minus reference -2.4e-8 to +1.8e-15
    (`verify_edge.json`). The stopped fits were above the bound value by 3e-7 to 0.045 in -ln L. A valid fit exists:
    the failures were false.
  - FIX-SHAPE-FACTOR-OVERFLOW does not affect it: FORK contains it, and a linear factor cannot overflow.
- Differences from the T2-F2 reading: none; the record said the cause was not diagnosed.

## Scope
As specified: fix the tool so these inner fits succeed, without hiding real failures; keep every currently-ok output
bit-identical and show it; register a sci-fix (S2: a wrong status; advisory SFA-2026-084 assigned by main); rerun the
T2-F2 shape_limit_coverage design on the fixed tool with new seeds (prereg, WAITING_PREREG). Not in scope: hi/lo
normalizations (code0 with lo < 1, code4) whose factor can also reach 0, and log-normal ones (never 0); the
two-POI model `_TwoPoiModel` (contour).

## Design
- `core/stats/likelihood_limits.py` (fix b6edb739b):
  - `_factor_edge(d)`: for a sigma normalization with a Gaussian or gamma constraint, the smallest float theta whose
    factor `1.0 + sigma * theta` is still positive (so `nll` is defined there and only one ulp beyond it is
    INVALID); None otherwise. `_ShapeModel.edge` holds it per nuisance; `EDGE_FACTOR_TOL = 1e-3`.
  - `_ShapeModel._edge_fit(f, r, off)`, called only after `newton_fit` returned a failed fit (in `cond`, and in
    `_glob_from`'s final branch): the nuisances whose factor ended below EDGE_FACTOR_TOL are set on their edge, the other
    coordinates are refitted there (`newton_fit` verdict), and the point is accepted only when that refit converged,
    its -ln L is not above the stopped fit's by more than DNLL_TOL, mu >= 0, and `boundary_minimum` (first- and
    second-order KKT, one-sided from the feasible side, `free_verified`) is ok. Otherwise the failed fit is returned
    unchanged and recorded as before. No side effect unless accepted.
  - `_glob_from`'s mu = 0 branch: when the conditional fit at mu = 0 ended on nuisance bounds (theta equal to the edge),
    `boundary_minimum` judges mu = 0 together with those bounds; otherwise the call is the FORK call.
  - Output (additive, only when such a minimum occurred; Q6): `fit_diagnostics.nuisance_bound_minima` =
    {context: {regime counts, parameters}, criterion}, for shape-limit, shape-significance and shape-gof
    (`_fit_summary(..., bound_minima)`); `criterion` of `fit_diagnostics` unchanged. shape-limit's
    `boundary-minimum` ledger item names the nuisances too when an observed fit used a bound (one item, mu and the
    nuisances, regime counts summed; the applicability layer keeps one item per name). No contract, schema,
    vocabulary, applicability or capability-map change.
- Behaviour change only where FORK had a failed fit (A4 #8, authorised): such runs become ok, or reach another
  declared outcome. Seen: the wide-Gaussian PriorTests card (background width 0.7): failed -> ok, limit unchanged;
  card P2 of bytecmp (linear signal normalization 0.3 at large mu): failed -> rejected "the expected limit lies beyond
  the scan range" (the signal factor may reach 0 within 3.3 sigma, so q saturates; previously its fits failed).
- Sci-fix ledger `SHAPE-NUISANCE-BOUND` (append): S2, C2 (independent implementation: SciPy bounded minimizers;
  closed-form oracles), D2 (8 parent records, all by assertion), no mutants. Advisory `SFA-2026-084` (introduced
  9f1ee4a9f, 0.6.11; outputs only), registered in tests/tools/test_scifix_advisories.py and
  tests/tools/fixtures/advisory_matrix.json (own lines after 081; 083 of FIX-TAIL-ENVELOPE-FAILED merges into the
  same lines).
- Tests `tests/core/test_shape_limit_innerfit.py` (fast tier, about 21 s, 16 tests): FactorEdge; Oracle (closed
  forms: conditional n = 0 on the bound, global mu-hat = n/s on the bound, the mu = 0 branch with the nuisance on its
  bound, the wide-Gaussian card ok with the FORK limit); IndependentMinimizer (SciPy, skipped without it);
  BoundCounts (new output); StillFailed (negative benchmarks: interior minimum lower than the bound, KKT violated,
  factor far from 0, log-normal card); ToyClsRun (card P j = 8 at --cls-toys 300: ok, 0 failed toys, 16 bound
  minima); LedgerPropagation (CLI: fit-converged pass, one boundary-minimum item naming mu and bn); StudyScript
  (study at small N, smoke seed 202665911).
- Study (A9.6): `docs/dev/hep-statistics-plan/studies/FIX-SHAPE-LIMIT-INNERFIT/` `shape_limit_coverage_fixed.prereg.json`
  (T2-F2 shape_limit_coverage copied unchanged: cards F, S, P, mu_true 1.56/1.49/4.89 (recomputed, equal at FORK
  and fix), N 960, m 3, threshold 0.935, --cls-toys 300, 192 chunks of 15 with F first; failure policy per ruling
  2026-12-14 (a), every non-ok run not covering; new seeds 202665101-202665103; secondary counts
  inner_bound_minima, observed_bound_runs), `shape_limit_coverage_fixed.py` (T2-F2's loop plus the two counts) and
  `toy_cls_coverage_common.py` (byte copy of T2-F2's, sha256 0b57cc9c72cd...). Pilot c0000 = card F, the costliest.
  Cost: T2-F2 18.8 core-hours for the same design; estimate 19-22.
- Seeds: block 202665001 and up; study 202665101-103; diagnosis and smoke toy_seed(202665901, j),
  toy_seed(202665902 + k, j), 202665911. Scan 2026-12-14 over 72 hepstats/* branches: no number in
  202665000-202665999 in any prereg.

## Verification
- Baseline (FORK, login node, lrun, worktree at FORK): 21 targeted modules (`$HUB/.hepstats/FIX-SHAPE-LIMIT-INNERFIT/baseline/units.list`:
  the 17 of FIX-SHAPE-FACTOR-OVERFLOW plus test_shape_factor_overflow, test_stats_toy_cls, test_four_part_t2f2,
  test_intervals_studies): 358 tests OK, 5 skipped, 281 s (`baseline/units.txt`). Static FORK side: to be run as a
  static-fork check campaign at d747843ae (step 7/10).
- Tests: tests.core.test_shape_limit_innerfit 16 OK at HEAD (21.5 s). Parent records (`parent_fails.txt`; test file
  copied into a full checkout of d747843ae made with a temporary index): the 8 evidence tests fail by assertion;
  FactorEdge, StillFailed and BoundCounts error on API new in the fix; StudyScript skips (no study folder at FORK).
- Bit identity:
  - Trace (`edge_trace.py`, `trace_head_units2.json`): the 21 modules at the fix, 358 tests OK, 5 skipped; 941
    `_edge_fit` calls (each after a failed fit), 17 accepted, all in
    tests.core.test_stats_likelihood_limits.PriorTests.test_a_wide_lognormal_differs_from_a_wide_gaussian (wide
    Gaussian card: FORK status failed with 17 failed observed fits, fix ok, the same limit 4.741938550901152; the
    test compares limits only and passes on both); mu = 0 branch with nuisance bounds: 0. Every other test ran
    the FORK code path.
  - CLI (`bytecmp.py`, `bytecmp.json`, `bytecmp-cls.json`): stdout sha256 FORK vs fix on cards F, S, P (recentered
    smoke draws toy_seed(202665902 + k, j)) and five variants (log-normal, gamma, hi/lo, two-norm P2, mc_stat):
    shape-limit without toys and with --toys 200, shape-significance and shape-gof with --toys 100: 352 runs, every
    run that was ok at FORK identical; the differing ones were all not ok at FORK (P2 and Pmc). shape-limit
    --cls-toys 100 (48 runs): compared with `toy_cls_runtime_estimate_s` masked (a wall-clock estimate that differs
    between two runs of the same commit): 48 runs (P 30, S 15, F 3), all ok at the parent, 48 identical with the wall-clock field `toy_cls_runtime_estimate_s` masked (it differs between two runs of the same commit; an unmasked first pass differed in exactly that field).
- Ledger: `tools/scifix_ledger.py report` status passed; SHAPE-NUISANCE-BOUND not below minimum. `tools/scifix_advisories.py check`: 0 problems, 0 warnings after the regression_of ruling (Open issues). test_scifix_advisories, test_scifix_ledger, test_scifix_schemas: see the rerun below. Step-7 tools (check_wiring --since FORK, reference_inventory, capability_map, skill_scripts --check, check_layering, check_instruction_text, insert_interpreter_guard --check, build_applicability_table --check): all exit 0 (`step7-pre.txt`).
- Naming: `tools/check_naming.py --base BASE_COMMIT`: pass, no new findings, no stale gaps.
- Disclosure (study rules l.137/139): every pre-commit run is listed in the prereg's pilot_and_disclosure; no study
  stream (202665101-103) was run; no coverage, size or verdict was computed on any seed.
- Full checks: step-7/10 campaigns after review (Batch runs).

## Independent review

## Step 0 default tools

## Test timings and optional modules
- tests.core.test_shape_limit_innerfit: 21.5 s (lrun, login node; 16 tests). Needs SciPy for 2 tests (skipped
  without). No pyhf or ROOT.

## Deferred metamorphic tests
- none (T1 integrated; shape-limit has its T2 metamorphic case bins-shape-limit).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FIX-SHAPE-LIMIT-FIT-shape-limit-fixed-2 (-1 plain block 5, superseded) | pilot c0000 of 192 (card F) | 1ddca7768 | shape-limit-fixed (2880 items, chunks of 15, seed 202665101; 1 CPU, 2000 MB, 1 h, edr1-al9_short_serial; throttle 10; cap 385 core-hours; 8-node exclude list wn06-09, wn23, wn24, wn10, wn11) | | | | | | frozen 2026-12-14 09:26Z |
- Request -2: config_hash 5b0b0a0e0e5c..., bundle d63912d3e1d8... (frozen by block 5 then add_exclude_wn11.sh with
  THROTTLE=10). resume.json: `$HUB/.hepstats/jobs/FIX-SHAPE-LIMIT-FIT/resume.json`. Run worktree
  `$HUB/run-FIX-SHAPE-LIMIT-FIT-shape-limit-fixed` at 1ddca7768 (the commit that records the approval; it differs
  from the prereg commit 0377fda1b only in this record).

## Open issues
- A4 #5: the preregistration `studies/FIX-SHAPE-LIMIT-INNERFIT/shape_limit_coverage_fixed.prereg.json` needs
  approval before any request. Recommendation: approve as written (the approved T2-F2 design, new seeds, ruling
  (a) failure policy).
- 2026-12-14 main: advisory id SFA-2026-084 assigned; ledger id SHAPE-NUISANCE-BOUND (S2) accepted; diagnosis and fix
  direction accepted.
- Not fixed (recorded): a hi/lo normalization whose factor reaches 0 (code0 with lo < 1, or code4) still fails
  such a fit; `_TwoPoiModel` (contour) has the same open edge for its sigma normalizations. Options: (a) a
  follow-up extending `_factor_edge` to code0 hi/lo and the two-POI model; (b) leave recorded. Recommendation: (b)
  until a study needs it.
- 2026-12-14 (asked main): SFA-2026-084's introduced commit 9f1ee4a9f fixed F01, F02 and F03 together.
  SHAPE-NUISANCE-BOUND records regression_of ["F01", "F03"], the two real causes. Because F02 (toy-tail bounds) is
  not listed, tests.tools.test_scifix_advisories StricterCheck.test_regression_of_another_fix_is_a_warning_until_recorded
  fails. Options: (a) also list F02, with a note that the shared commit is the only link; (b) leave it for a
  maintainer; (c) change the check. Recommendation: (a).
- 2026-12-14 orchestrator ruling (standing instruction "auto continue with recommendation"): option (a).
  regression_of is ["F01", "F02", "F03"]; the entry's note says F02 is listed only because the introducing commit
  9f1ee4a9f also fixed it (the cause is F01's domain rule plus F03's verdicts). No tool or test change. Open item
  (reported to the user by the orchestrator): tools/scifix_advisories.py regression_warnings attributes regressions
  per commit, not per advisory, so one commit that fixed several advisories makes every one of them a required
  regression_of link.
- 2026-12-14: preregistration committed at 0377fda1b (`shape_limit_coverage_fixed.prereg.json`, sha256 86de724d8b33...;
  script and harness in the same commit); evidence commit a89ac0203; fix b6edb739b. WAITING_PREREG sent to main.
  After approval: study campaign K=shape-limit-fixed (WP alias FIX-SHAPE-LIMIT-FIT), pilot c0000 (card F) first.
- 2026-12-14, orchestrator (A4 #5, standing user instruction "auto continue with recommendation"): preregistration
  0377fda1b (`shape_limit_coverage_fixed.prereg.json`, sha256 86de724d8b33...) APPROVED. Checks: the design keys
  equal T2-F2's, the harness is byte-identical, seeds 202665101-103 appear only in this prereg, the disclosure is
  complete. Next: pilot c0000 (card F) of campaign shape-limit-fixed (WP alias FIX-SHAPE-LIMIT-FIT), frozen at the
  commit that records this approval. Step-8 review r1 runs on 14ac89744; fix and tests unchanged until its verdict.
