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
- Status: done-ready-for-review (step 10 complete: study PASS; units, static and privacy FORK/HEAD equal; last
  drain window 15:19:39Z, hpa-wn15)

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
  - Guard (follow-up ac56a8717, review r1 C1, orchestrator ruling 2026-12-14 "GUARD"): with two to four linear
    factors (`EDGE_MAX_LINEAR`) every nonempty subset of their bounds is tried and the accepted candidate with the
    lowest -ln L kept; a free linear factor the stopped fit left below EDGE_GUARD_TOL restarts at nominal; a
    candidate is rejected when another linear factor ends below `EDGE_GUARD_TOL` = 1e-2 (an unexamined edge) or when
    the global refit's mu sum(s) exceeds `EDGE_MU_SIZE` (100) x (sum(n) + 1) (a runaway mu-hat: a linear signal
    factor going to 0 with mu -> inf has no minimum); with more than four linear factors such a fit stays failed.
    With one linear factor the candidate is the FORK-fix placement and the new checks are vacuous (no other linear
    factor; the mu bound is far above n / s), so its behaviour equals 14ac89744 (Verification).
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
- After the guard (ac56a8717): tests.core.test_shape_limit_innerfit 21 OK; at 14ac89744 (temporary-index export
  `r1_export`) the three probe-case tests fail by assertion and the mu-bound test errors (`r1_fails.txt`). Bit
  identity to 14ac89744: `bytecmp.py` with 14ac89744 as the reference (`bytecmp-r1.json`): 400 of 400 identical
  (cls runtime field masked); `_edge_fit` trace at the guard (`trace_guard_units.json`): 358 tests OK, 941 calls, 17
  acceptances in the same PriorTests case, the same counts as at 14ac89744.
- Ledger: `tools/scifix_ledger.py report` status passed; SHAPE-NUISANCE-BOUND not below minimum. `tools/scifix_advisories.py check`: 0 problems, 0 warnings after the regression_of ruling (Open issues). test_scifix_advisories, test_scifix_ledger, test_scifix_schemas: see the rerun below. Step-7 tools (check_wiring --since FORK, reference_inventory, capability_map, skill_scripts --check, check_layering, check_instruction_text, insert_interpreter_guard --check, build_applicability_table --check): all exit 0 (`step7-pre.txt`).
- Naming: `tools/check_naming.py --base BASE_COMMIT`: pass, no new findings, no stale gaps.
- Disclosure (study rules l.137/139): every pre-commit run is listed in the prereg's pilot_and_disclosure; no study
  stream (202665101-103) was run; no coverage, size or verdict was computed on any seed.
- Full checks: step-7/10 campaigns after review (Batch runs).

## Independent review
- Step 8 r1 (`$HUB/.hepstats/tmp/review-FIX-SHAPE-LIMIT-INNERFIT-r1/review-r1.md`, reviewed 14ac89744):
  ACCEPT-CONDITIONAL. Diagnosis confirmed (diag rerun; 353 single-linear-factor acceptances on 400 random cards
  within 1e-6 of SciPy). Handled in step 9 (orchestrator rulings 2026-12-14):
  - C1 (two or more linear factors: 7 of 833 acceptances not the constrained minimum, up to 3.4e-3 in -ln L;
    t = 336 two background norms, the wrong edge; t = 11/215/321/326/380/385 bn with a linear sn, runaway mu-hat
    155-6875 accepted): GUARD implemented (Design), ac56a8717. Tests MultiFactorGuard (t = 336 conditional at
    mu = 15, t = 215 and t = 11 global, the mu size bound) fail at 14ac89744 (3 by assertion, 1 error on the new
    argument; `r1_fails.txt`) and pass after. Reviewer probe rerun at the guard (`probe_r1copy.py`, the reviewer's
    script with the wrapper signature widened only; `probe-guard.json`): 400 cards, 883 acceptances, 29 rejections,
    0 errors, fix minus reference -8.9e-16 to 5.3e-7, none above 1e-6. Claims scoped to what the guard covers
    (ledger title, note and gaps; advisory remedy; CHANGELOG).
  - C2: the mc_stat (Barlow-Beeston-lite) residual edge failures are in Open issues.
  - C3: CHANGELOG and SFA-2026-084 bias/remedy scoped (shape-limit/significance/gof outputs; model_adapters
    toy_ensemble conditional ensembles and `_shape_conditional` can change where a conditional fit had failed
    silently); CHANGELOG clause for failed (exit 1) -> rejected (exit 2) as on P2.
  - N1: ledger note now "within 2.4e-8, never higher by more than 1.8e-15". N2: JointBoundBranch test (a synthetic
    -ln L whose mu = 0 conditional fit is accepted on the bound while -ln L falls with mu: boundary_kkt_violated
    recorded). N3: the summed counts are by design (LedgerPropagation tests it); no change. N4: noted (temporary
    index used throughout). N5: tests.core.test_intervals_studies is in the 21-module list at FORK, r1 and guard.

- Step 8 r2 (`$HUB/.hepstats/tmp/review-FIX-SHAPE-LIMIT-INNERFIT-r1/review-r2.md`, reviewed `git diff 14ac89744
  da1dfa0bf`): ACCEPT, no conditions. The reviewer reproduced the probe figures (883 acceptances, 29 rejections, fix
  minus reference -8.9e-16 to 5.3e-7), checked the largest accepted runaway ratio (mu sum(s)/(sum(n)+1) = 45.5,
  t = 395, a true finite minimum by profiles at fixed mu up to 1e5), ran its own byte comparison da1dfa0bf vs
  14ac89744 (105 of 105 identical, P2 and Pmc included), and confirmed the guard tests' parent behaviour at
  14ac89744. Classification of the 29 rejections (review r2, against SciPy; all conservative, the fit stays failed):
  (a) about 9 conditional fits whose true minimum is interior, well away from the edge (the stalled fit 0.1-7.6
  above in -ln L): correctly not a bound minimum; (b) 5 global fits whose minimum has the linear signal factor exactly
  0 (mu flat, no unique minimum): correct; (c) about 4 (t = 29, 117, 361, 386) whose minimum has a linear factor in
  (1e-4, 1e-2) next to the other factor's edge, rejected by EDGE_GUARD_TOL although possibly valid (Open issues,
  ledger gap); the rest runaway-mu global fits (SciPy ratio 460-1630): correct. Notes handled as record text only
  (the study commit's code stays fixed):
  - N1 (coupling of the constants): EDGE_MU_SIZE = 100 and EDGE_GUARD_TOL = 1e-2 are coupled. On a bound, the
    accepted signal events mu s f_s are about sum(n) at most, so with every free linear factor at or above 1e-2 the
    ratio mu sum(s)/(sum(n)+1) stays below about 100 n/(n+1); the cap mostly duplicates the guard, and binds only when
    shape nuisances shrink s strongly or the fitted signal exceeds n + 1 events at a factor near 1e-2 (then the fit
    stays failed, never wrong). A genuine minimum reached 45% of the cap in the probe. Change both constants together.
  - N2: the group (c) rejections are in Open issues and the ledger gaps (JSON, no code change).
  - N3: the classification above.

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
| FIX-SHAPE-LIMIT-FIT-shape-limit-fixed2-4 (-3 plain block 5, superseded) | pilot c0000 of 192 (card F) | 7da6980e3 | shape-limit-fixed2 (prereg + addendum 1; same items, chunks, seed, resources, throttle 10, exclude list) | | | | | | frozen 2026-12-14 10:10Z; config_hash ccceb1344348..., bundle 0b2dda3d8b8b... |
- Campaign shape-limit-fixed (request -2, job 8378495) closed by the orchestrator as superseded (tool changed after
  the prereg commit); shape-limit-fixed2 at 7da6980e3 (likelihood_limits.py equal to ac56a8717; differs from
  da1dfa0bf only in this record) runs the whole study.
- Pilot c0000: job 8378495, hpa-wn17, COMPLETED exit 0, elapsed 815 s (13:35), MaxRSS 41 MB (sacct). Under the
  orchestrator ruling of 2026-12-14 (review r1) the tool changed after the prereg commit, so this pilot is used for
  timing only: only elapsed, exit and memory were read; no limit, coverage or count of its chunk record was read.
  The full study runs c0000-c0191 at the guard's commit with the same seeds (prereg addendum 1).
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
- Not fixed (review r1 C2, conservative): on the Barlow-Beeston-lite (mc_stat) card Pmc of bytecmp,
  shape-significance stays incomplete with the same edge signature (theta about -1.6665, edge -1.6667, sigma 0.6) and
  the bound refit rejected (`$HUB/.hepstats/tmp/review-FIX-SHAPE-LIMIT-INNERFIT-r1/pmc.txt`): the closed-form
  MC-statistics profile changes the -ln L near the bound and the KKT or value check does not pass. Options: (a) a
  follow-up for mc_stat models; (b) leave recorded. Recommendation: (b).
- Not fixed (review r2 N2, conservative, rare): with two linear factors, a valid minimum that has one linear factor in
  (0, 1e-2) next to the other's edge is rejected by EDGE_GUARD_TOL and stays failed (about 4 of 29 probe rejections:
  t = 29, 117, 361, 386). Options: (a) a refined guard that examines such a factor's own edge before rejecting; (b)
  leave recorded. Recommendation: (b).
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
- 2026-12-14: prereg addendum 1 (`studies/FIX-SHAPE-LIMIT-INNERFIT/shape_limit_coverage_fixed.addendum1.json`):
  design unchanged; tool commit ac56a8717 (the guard) and why; pilot 8378495 at 1ddca7768 used for timing only (no
  chunk record read); no coverage read on 202665101-103; the full study runs c0000-c0191 as a new campaign
  shape-limit-fixed2 at the addendum's commit, same seeds. WAITING_PREREG (addendum) sent to main; campaign
  shape-limit-fixed to be closed with this reason.
- 2026-12-14, orchestrator (A4 #5, standing instruction): prereg addendum 1 (da1dfa0bf) APPROVED; checked that since
  0377fda1b only the addendum file was added under studies/. Campaign shape-limit-fixed closed in the ledger as
  superseded (reason: tool changed after the prereg commit; pilot 8378495 timing only). Next: pilot c0000 (card F) of
  shape-limit-fixed2, frozen at the commit that records this approval. Review r2 on the guard runs; code unchanged
  until its verdict.

### Step-7/10 campaigns (frozen 2026-12-14 at FORK d747843ae and HEAD 0f04cfffb; block 5, then add_exclude_wn11.sh; each plain block-5 request superseded by the next id)

| request | kind | commit | campaign | items / chunk | throttle | resources | cap (core-hours) |
|---|---|---|---|---|---|---|---|
| FIX-SHAPE-LIMIT-FIT-static-fork-6 (-5) | full (check) | d747843ae | static-fork | 1 / 1 | 1 | check job (8 CPU, 16000 MB, 2 h) | 48 |
| FIX-SHAPE-LIMIT-FIT-privacy-fork-8 (-7) | pilot (single chunk, own pilot) | d747843ae | privacy-fork | 1 / 1 | 1 | 1 CPU, 2000 MB, 1 h | 3 |
| FIX-SHAPE-LIMIT-FIT-units-fork-10 (-9) | pilot (c0000) | d747843ae | units-fork | 747 / 24 (32 chunks) | 12 | 1 CPU, 2000 MB, 1 h | 65 |
| FIX-SHAPE-LIMIT-FIT-static-head-12 (-11) | full (check) | 0f04cfffb | static-head | 1 / 1 | 1 | check job | 48 |
| FIX-SHAPE-LIMIT-FIT-privacy-head-14 (-13) | pilot (single chunk, own pilot) | 0f04cfffb | privacy-head | 1 / 1 | 1 | 1 CPU, 2000 MB, 1 h | 3 |
| FIX-SHAPE-LIMIT-FIT-units-head-16 (-15) | pilot (c0000) | 0f04cfffb | units-head | 748 / 24 (32 chunks) | 12 | 1 CPU, 2000 MB, 1 h | 65 |

- FORK static: no check run at d747843ae exists in any requests.jsonl or the ledger, so static-fork is requested.
- Module list (`$HUB/.hepstats/FIX-SHAPE-LIMIT-INNERFIT/step10/`): the unmodified common `modlist2.py` (sha256
  b91a9f1f681ff8d6..., byte copy of FIX-SHAPE-FACTOR-OVERFLOW's and T2-F3's) over `git diff --name-only d747843ae
  0f04cfffb` (13 files), with FIX-SHAPE-FACTOR-OVERFLOW's `fixed.list`, an empty extra file and `old.list` (63: that
  package's old.list (the 17 baseline modules, the 45 likelihood_limits readers, test_intervals_studies,
  test_syst_templates, the glob and tree-walk readers), this package's 21 baseline modules, the new test module,
  test_scifix_advisories, test_scifix_ledger, test_scifix_schemas and the 12 modules of `treewalk.list`
  (test_theory_routing, test_skill_scripts, test_cosmic_ray_flux, test_coupled_backgrounds_m4, the eight
  test_extract_names)). Output 751 rows (`modlist2.tsv`; 184 excluded, `modlist2.excluded.tsv`); 3 dropped because
  they are helpers, not test modules (tests.contracts.make_fixtures, tests.core.metamorphic_cases_t1, _t2; their
  importers are listed) -> units-head 748, units-fork 747 (without tests.core.test_shape_limit_innerfit). Against
  FIX-SHAPE-FACTOR-OVERFLOW's 745: plus test_four_part_t2f3, test_four_part_t2f3_toys (T2-F3, now in FORK) and the new
  module; tests.adapters.test_batch_privacy runs alone (privacy-*). Every listed module file exists at its commit.
  Chunks of 24 by `order_max.py` with `tmax_flat.json` (new module 25 s): estimated largest chunk 1485 s (HEAD), 1487 s
  (FORK), at most one module over 300 s per chunk; about 13 core-hours per side.

### Study pilot and full request (shape-limit-fixed2)
- Pilot c0000 (request -4): job 8378745, hpa-wn15, COMPLETED 0:0, elapsed 907 s (15:07), MaxRSS 39 MB, ended
  10:54:37Z; attempt a01, items 0-15; meta exit 0, no runner error or signal; no NUL byte in the campaign folder;
  `sinfo -R` shows no drain of wn15 at collection (2-h window to 12:54:37Z). Only timing and outcome kinds were read,
  as preregistered: card F 15 runs: ok 15, failed 0, rejected 0, incomplete 0, limit missing 0, inner failed-fit
  toys 0, not method-switched 0, inner bound minima 0, observed bound runs 0. No covered count was read.
- Sizing: an F chunk takes about 15 min (T2-F2: 79-1003 s per chunk over all cards), well under 1 h; resources kept.
- Full request FIX-SHAPE-LIMIT-FIT-shape-limit-fixed2-18 (-17 plain block 5, superseded): c0001-c0191, commit
  7da6980e3, the same config_hash ccceb1344348... and bundle 0b2dda3d8b8b... as the pilot, 1 CPU, 2000 MB, 1 h,
  throttle 10, cap 385 core-hours, add_exclude_wn11.sh. Estimate about 19-22 core-hours.

### Step-7/10 results so far (collected by block 7, 2026-12-14; scanned: no NUL byte, no "Failed to find font", every meta exit 0 with no runner error or signal, static stderr logs empty)
- static-fork-6 (job 8379023, hpa-wn21, ended 11:32:19Z) and static-head-12 (8379403, wn22, 12:02:26Z): 32 checks each,
  30 pass, 2 skip (claude-plugin-validate, codex-plugin-load), 0 fail; the same status for every check on both sides
  (`$HUB/.hepstats/FIX-SHAPE-LIMIT-INNERFIT/step10/static-compare.txt`).
- privacy-fork-8 (8379185, wn17, 227 s, 381 MB) and privacy-head-14 (8379487, wn20, 221 s, 388 MB):
  tests.adapters.test_batch_privacy OK on both sides.
- units-fork-10 pilot c0000 (8379251, wn22, 309 s, 268 MB) and units-head-16 pilot c0000 (8379513, wn17, 363 s,
  153 MB): 24 of 24 modules OK each.
- Full units requests (sized from the pilots: about 6 min for c0000 against an estimated largest chunk of 1487 s,
  inside 1 h; resources kept): FIX-SHAPE-LIMIT-FIT-units-fork-20 (c0001-c0031, d747843ae; -19 plain block 5
  superseded) and FIX-SHAPE-LIMIT-FIT-units-head-22 (c0001-c0031, 0f04cfffb; -21 superseded), the pilots' config
  hashes (a68d3a96e2d1..., 731cdce53f20...) and bundles, throttle 12, add_exclude_wn11.sh.
- Drain windows: wn21 to 13:32:19Z, wn17 to 14:20:58Z, wn20 to 14:10:37Z, wn22 to 14:02:26Z; wn21 and wn22 are in
  service and not excluded (ruling 2026-12-14: a fast failure there is a site fault). Recheck at the final
  collection.

### Disclosure (study blinding)
- 2026-12-14 (orchestrator): the submission approver of the study full request (shape-limit-fixed2-18) printed chunk
  record c0000 of shape-limit-fixed2 to verify it, so it saw that chunk's covered fields (card F, items 0-14). It put
  no value in its approval file or its report, and none reached this package or the orchestrator. This package read
  only the outcome kinds of that chunk (Study pilot section). The verdict's blinding is otherwise unaffected.

### Step-10 units results (collected and closed by block 7; compared 2026-12-14 13:11Z)

| request | kind | commit | campaign | Slurm job ids | states | merged | result |
|---|---|---|---|---|---|---|---|
| FIX-SHAPE-LIMIT-FIT-static-fork-6 | full (check) | d747843ae | static-fork | 8379023 (wn21) | COMPLETED | 1/1 | 30 pass, 2 skip, 0 fail |
| FIX-SHAPE-LIMIT-FIT-static-head-12 | full (check) | 0f04cfffb | static-head | 8379403 (wn22) | COMPLETED | 1/1 | 30 pass, 2 skip, 0 fail; equal to static-fork in all 32 |
| FIX-SHAPE-LIMIT-FIT-privacy-fork-8 | pilot (single chunk) | d747843ae | privacy-fork | 8379185 (wn17) | COMPLETED | 1/1 | OK |
| FIX-SHAPE-LIMIT-FIT-privacy-head-14 | pilot (single chunk) | 0f04cfffb | privacy-head | 8379487 (wn20) | COMPLETED | 1/1 | OK |
| FIX-SHAPE-LIMIT-FIT-units-fork-10, -20 | pilot c0000, full c0001-c0031 | d747843ae | units-fork | 8379251, 8379584 | 32 COMPLETED, attempt 1 | 32/32 | 746 OK, 1 not OK, 0 timed out |
| FIX-SHAPE-LIMIT-FIT-units-head-16, -22 | pilot c0000, full c0001-c0031 | 0f04cfffb | units-head | 8379513, 8379655 | 32 COMPLETED, attempt 1 | 32/32 | 747 OK, 1 not OK, 0 timed out |

- Scan (`$HUB/.hepstats/FIX-SHAPE-LIMIT-INNERFIT/step10/units-scan.txt`): 32 + 32 chunk metas exit 0 with no runner
  error or signal; every chunk ran its full module count (747 and 748); no NUL byte, empty module log, "Failed to find
  font", "No space left" or PermissionError in either campaign; chunk times up to 9:16.
- Per-module comparison (`step10/compare.py`, FIX-SHAPE-FACTOR-OVERFLOW's script; output `units-compare.txt`), pilots
  included: 747 modules in common with the same status and the same failing tests. The only not-OK module is
  skills.hep-computing.assets.event-display.test_page, which gives no unittest result line on both sides (known, not
  a package change). HEAD-only module tests.core.test_shape_limit_innerfit: OK, 21 tests. No HEAD-only failure;
  test_check_layering and test_t04_evaluation_tasks pass on both sides.
- Nodes (units, all four jobs): hpa-wn15 44 chunks, wn12 16, wn17 3, wn22 1. Drain check at 13:11:30Z (`sinfo -R`
  empty for these nodes; `sacctmgr show event` since 2026-12-14 00:00: only the drains that the admin ended at 02:20:12Z
  (wn12, wn17, wn21, ceph_write_problem) and wn22's hardware_issue that ended 04:05:40Z, all before any chunk of this
  package). 2-h windows after the last chunk end per node: wn22 13:50:11Z, wn12 14:46:14Z, wn17 15:02:43Z (units;
  privacy-fork 13:40:50Z), wn15 15:08:55Z, wn20 14:10:37Z (privacy-head), wn21 13:32:19Z (static-fork). The units
  evidence is provisional until 15:08:55Z; the orchestrator rechecks at the study collection.

### Study result (shape-limit-fixed2; verdict run 2026-12-14 ~13:40Z on the login node with the run worktree's script and prereg)
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FIX-SHAPE-LIMIT-FIT-shape-limit-fixed2-4 | pilot c0000 | 7da6980e3 | shape-limit-fixed2 | | 8378745 (wn15) | COMPLETED 0:0 | 0.25 | 1/192 | - |
| FIX-SHAPE-LIMIT-FIT-shape-limit-fixed2-18 | full c0001-c0191 | 7da6980e3 | shape-limit-fixed2 | | 8379035 (wn15 146, wn12 14, wn17 12, wn19 6, wn18 4, wn20 4, wn22 3, wn21 2) | 191 COMPLETED 0:0, attempt 1 | 18.57 | 192/192, closed 13:21:44Z | PASS |

- Evidence (A9.6): prereg 0377fda1b (sha256 86de724d8b33...) and addendum 1 da1dfa0bf; run commit 7da6980e3 (run
  worktree HEAD checked; prereg sha256 equal); config hash ccceb1344348..., bundle 0b2dda3d8b8b...; partition
  edr1-al9_short_serial, 1 CPU, 2000 MB, 1 h; Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1; 18.82 core-hours in total
  (chunk elapsed 1:20 to 17:05); merged `$HUB/.hepstats/jobs/FIX-SHAPE-LIMIT-FIT/shape-limit-fixed2.merged.json`
  (complete, 192/192, no problems, no provenance warnings); verdict
  `$HUB/.hepstats/FIX-SHAPE-LIMIT-INNERFIT/studies/shape_limit_fixed.verdict.json`.
- Scan (`studies/scan.txt`): 192 chunks, contiguous 0-2880, all a01, 192 metas exit 0 without runner error or signal,
  no NUL byte, all 384 logs empty, no Traceback, font, ENOSPC or PermissionError. The wn21 (2) and wn22 (3) chunks
  ran 13:36-14:17 each, full-length, no fast failure.
- Drains (checked 13:41:10Z): `sinfo -R` empty for these nodes; `sacctmgr show event` since 04:06Z: none for them.
  Windows (2 h after each node's last chunk): wn19 13:41:15Z, wn21 13:41:33Z, wn20 14:10:04Z, wn22 14:10:14Z, wn17
  14:26:02Z, wn18 14:29:49Z, wn12 15:16:39Z, wn15 15:19:39Z (the last one of the package; the units windows end by
  15:08:55Z). The evidence is provisional until 15:19:39Z.
- Verdict PASS (m = 3, threshold 0.935, 960 runs each): F 923/960 = 0.9615 (error 0.0062), S 934/960 = 0.9729 (0.0052),
  P 927/960 = 0.9656 (0.0059). Failure kinds: 0 failed, rejected, limit missing, not method-switched, not reached on
  every card; incomplete F 0, S 0, P 2 (2 inner toys with a failed fit), counted as not covering. Secondary, no
  verdict: unresolved F 6, S 11, P 10; coverage any status F 0.9615, S 0.9729, P 0.9677; MC-range upper end F 0.9938,
  S 0.9875, P 0.9896; inner_bound_minima F 0, S 34, P 1959; observed_bound_runs 0 on every card.

### Merge-time text for docs/capability-matrix.md and tests/core/test_step0_robust.py (orchestrator, at integration)
- New Capabilities row (after the profile-cls row; the registry key is its leading text up to the first colon):
  "| Toy-CLs upper limit of a multi-bin shape model with nuisances: `core/stats/likelihood_limits.py` `shape-limit
  --cls-toys` (CLs on a mu grid with common random numbers, inner fits refitted on a linear-normalization bound under
  KKT, MC range of the limit) | core | tested-in-declared-environment (Slurm E6, partition edr1-al9_short_serial
  (coverage), and Linux login node (fast tier), Python 3.13, NumPy 2.4.6, SciPy 1.17.1, 2026-12-14; hep-statistics
  FIX-SHAPE-LIMIT-INNERFIT) | contract `likelihood_limits.json` (applicability on shape-limit). Four-part set (§7.1):
  oracle, one bin with a known background reproduces the exact CLs limit (`test_stats_toy_cls`
  test_counting_matches_the_exact_cls_limit) and the reported limits match a third-party profile unless failed
  (`test_stats_f03_limit_oracle`); coverage, the preregistered study FIX-SHAPE-LIMIT-INNERFIT shape_limit_coverage_fixed
  (the T2-F2 design rerun on the fixed tool, Slurm jobs 8378745, 8379035; development record): 95% CL upper limits end
  to end through the command line with `--cls-toys 300`, cards of 5, 3 and 1 bins with Gaussian, log-normal and
  shape nuisances recentered on drawn auxiliary measurements, mu at the Asimov median expected CLs limit, 960 each,
  m = 3, every non-ok run counted as not covering: 0.962, 0.973, 0.966, all at least 0.935 (2 of 2880 runs incomplete,
  on the one-bin card); negative benchmarks, input and cap refusals and a non-minimum bound refit that stays failed
  (`test_applicability_tools` test_shape_limit, `test_shape_limit_innerfit` StillFailed and MultiFactorGuard); ledger,
  the boundary-minimum item names mu and the bound nuisances, fit-converged passes (`test_shape_limit_innerfit`
  LedgerPropagation) |"
- TESTED_ROWS (tests/core/test_step0_robust.py): add `"core/stats/likelihood_limits.py shape-limit": "Toy-CLs upper
  limit of a multi-bin shape model with nuisances:"`.
- Robust Step 0 table, row 4: `| 4 | `core/stats/likelihood_limits.py` | `shape-limit` | robust | ... |`.
- Paragraph after the T2 follow-up paragraphs: "FIX-SHAPE-LIMIT-INNERFIT (2026-12-14; T2-F2 follow-up (b), user
  2026-12-14 'do Follow-ups'): the inner toy-fit failures of `shape-limit --cls-toys` on the one-bin card were valid
  minima on the lower bound of a linear normalization factor, judged failed by the interior criterion; sci-fix
  SHAPE-NUISANCE-BOUND (S2, advisory SFA-2026-084) accepts such a fit under a first- and second-order KKT check. The
  T2-F2 design rerun on the fixed tool passes (F 0.962, S 0.973, P 0.966 against 0.935; 2 of 2880 runs incomplete,
  counted as not covering), so `shape-limit` is `robust` and 25 of the 26 tools are robust, 1 pending (`c90-fit`);
  VALIDATION HEPSTATS-FIX-SHAPE-LIMIT-INNERFIT-STUDY."
- If a reader of TESTED_ROWS counts the rows (test_matrix_section_lists_the_registry_as_robust), the counts follow
  from the table.
