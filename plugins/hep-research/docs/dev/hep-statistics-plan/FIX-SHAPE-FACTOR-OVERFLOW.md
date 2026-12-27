# FIX-SHAPE-FACTOR-OVERFLOW shape-model normalization factor overflow (T2-F3 follow-up option (c))

- Spec: T2-F3 record, Open issues "Open follow-up for the user, not started (option (c))" (branch hepstats/t2-f3,
  `docs/dev/hep-statistics-plan/T2-F3.md`, development record; source repository only) and its review r1 section 3
  (`$HUB/.hepstats/tmp/review-T2-F3-r1/review-r1.md`); user 2026-12-14 "do Follow-ups" (authorises the fix, A4 #8:
  behaviour change for failing inputs only).
- Branch / FORK: hepstats/fix-shape-factor-overflow / 36878f9cf (integration head: T2-F2, T2-F4, T2-F5 and the two
  FIX packages merged; T2-F3 not merged)
- Status: done-ready-for-review (step 10 complete; last drain window, hpa-wn21, closes 07:57:53Z 2026-12-14)

## Current state check
- Search commands: `grep -n 'math.exp\|def _factor\|_factor(' core/stats/likelihood_limits.py`;
  `grep -n 'def newton_fit' -A40 core/stats/fit_diagnostics.py`; `grep -rlE 'likelihood_limits' tests --include=*.py`
  (45 reader modules); `grep -n '_bb_bin_w' core/stats/template_fit.py`; the T2-F3 record, review r1 probes
  (`crash_probe.py`, `scope_probe.py`) and MOD-1 record (:303, :402) with the MOD-1 review r2 tracebacks
  (`$HUB/.hepstats/tmp/review-MOD-1-r2/out/wbb_toys_*.err`).
- Found at FORK: `_ShapeModel._factor` (:961-966) returns `math.exp(d["sigma"] * t)` for a log-normal norm and
  `_interp_norm` (:815) `hi ** theta` / `lo ** (-theta)` for code1 (and code4 outside |theta| < 1). The domain checks
  `not self._factor(d, t) > 0.0` (`_ShapeModel.nll` :1033) and `not m._factor(d, x) > 0.0` (`_TwoPoiModel.nll` :1607)
  call it first. `newton_fit` (fit_diagnostics.py :254) catches exceptions only around the damped-Hessian solve
  (:269-274), not around `f(z)` (:278); `main` catches only `LikelihoodError`.
- Reproduced at FORK (login node, lrun): the T2-F3 crash card (F, j = 1191, recentered) with seed
  2243930772727726817 and `--toys 1000` or `--toys 100`: exit 1, `OverflowError: math range error`. The overflowing
  inner toy is index 97 (counts [2, 7, 0, 0, 0], aux [-0.79157, -0.45978, -2.65843, -1.14076]). With those data at
  FORK: `_q0_shape`, `_gof_stat(mu fitted)`, `q(mu)` for mu 0.5, 1, 2, 5 and `glob` raise; `cond(0)` and
  `_gof_stat(mu 0)` do not. Contour: a search over observed two-POI variants of card F (2000 patterns, generator seed
  202664001) found counts [0, 7, 0, 0, 0] (s2 [1, 1, 1, 1.70576, 0.2]) on which `contour` exits 1 with a traceback at
  FORK. Observed-data cards of the single-POI operations did not overflow (3000 patterns of card F, seed 202664002;
  review r1's 5 patterns), and `shape_gof` of the crash card with 1000 toys did not for tool seeds
  202664010-202664029: on the CLI those two operations reach the overflow only through specific toy data, which the
  model-level tests below drive directly.
- MOD-1's `template_fit.py wbb-toys` OverflowError: a different cause. It is raised by `a[j] ** 2` in
  `_bb_bin_w` (:590; the function starts at :563), the Barlow-Beeston bin solver, called from `_ll_w` inside `_bfgs_min`'s line search (:527) with a
  huge template yield; another function, another optimizer and another tool. Not the same small pattern; recorded
  here and in the ledger entry's gaps, not fixed (Open issues).

## Scope
As specified: fix `_factor` so that an overflowing factor gives an INVALID NLL, for all four operations; keep every
non-overflowing result bit-identical and show it; register the fix in the sci-fix ledger; preregister a rerun of the
T2-F3 shape_significance_toy_size2 design on the fixed tool; add a fast-tier regression test. The wbb-toys defect is
out of scope (other cause). T2-F3's branch is not edited (coordination below).

## Design
- `core/stats/likelihood_limits.py`: `_ShapeModel._factor` wraps the exp / `_interp_norm` evaluation in
  `try ... except OverflowError: return math.inf`; the domain checks of `_ShapeModel.nll` and `_TwoPoiModel.nll`
  become `not 0.0 < factor < math.inf`. For a factor the FORK expression computes without raising, the returned value
  is the same expression; the checks differ from FORK only for a factor equal to +inf (FORK: such a factor passed the
  check and made a mean inf or nan afterwards). No other function changes. `newton_fit` is unchanged: an INVALID
  trial point already makes it raise the damping and retry, and `_verdict` judges the end point as before.
- Severity: S4 (`robust-fix`: a crash becomes a declared outcome; no result of an input whose fits never
  overflowed changes); maintenance.md minimum C1 and D2. No advisory (only S1 and S2 need one; no SFA id needed).
- Ledger entry `SHAPE-FACTOR-OVERFLOW` in `docs/evidence/sci-fixes.json` (append): C1 (behavioral), D2 (8 parent
  records, failure "error"), no mutants.
- Tests `tests/core/test_shape_factor_overflow.py` (fast tier, about 11 s): Oracle (factor +inf and NLL INVALID for
  log-normal and code1 at overflow, two-POI NLL INVALID, finite factors equal the old expressions); CrashToyFits (toy
  97 through `_q0_shape`, `_gof_stat`, `q`); DeclaredFailureStates (main on the crash run --toys 100: (0, ok) or (3,
  incomplete); gof and limit CLI on the crash card; contour on the two-POI card: (0, ok), (1, failed) or (3,
  incomplete) with fit_diagnostics).
- Study (A9.6): `docs/dev/hep-statistics-plan/studies/FIX-SHAPE-FACTOR-OVERFLOW/`
  `shape_significance_toy_size_fixed.prereg.json` (the T2-F3 shape_significance_toy_size2 design copied unchanged:
  configurations S and F, N 1210 each, alpha 0.05, rule size, m 6, --toys 1000, chunk 100, failure policy
  count-as-rejection; new seeds 202664501-502; ruling 2026-12-14 (a) denominator; plus the crash criterion: 0
  crashed runs, else the verdict fails), `shape_significance_toy_size_fixed.py` (T2-F3's run, a verdict that adds the
  crash check) and `size_study_common.py` (byte copy of hepstats/t2-f3 c69e34ca4, last changed d392976cc).
- No contract, schema, vocabulary, applicability or capability-map change. CHANGELOG Unreleased entry and VALIDATION
  section HEPSTATS-FIX-SHAPE-FACTOR-OVERFLOW appended.
- Coordination with T2-F3 (not merged; its branch is not edited). At the merge of whichever lands second, after this
  package's study verdict, the orchestrator (block 3 conflict side) updates on the integration branch:
  (1) docs/capability-matrix.md, the T2-F3 row "Multi-bin discovery significance of a shape model with nuisances:
  `core/stats/likelihood_limits.py` `shape-significance`": the clause starting "open defect: an inner-toy fit with a
  log-normal normalization can raise an uncaught OverflowError in `_ShapeModel._factor` ..." through "(VALIDATION
  HEPSTATS-T2-F3; fix not started)" becomes "the inner-toy OverflowError of T2-F3 is fixed (robust-fix
  SHAPE-FACTOR-OVERFLOW; size rerun on the fixed tool, VALIDATION HEPSTATS-FIX-SHAPE-FACTOR-OVERFLOW-STUDY)";
  (2) the T2-F3 paragraph below the Robust Step 0 table: "The `shape-significance` row names an open defect (an
  uncaught OverflowError in an inner-toy fit; VALIDATION HEPSTATS-T2-F3)." becomes "The inner-toy OverflowError named
  in T2-F3 is fixed by FIX-SHAPE-FACTOR-OVERFLOW."; (3) T2-F3.md Open issues gate-3 carry item: closed with the study
  verdict. CHANGELOG and VALIDATION are append-only: T2-F3's defect bullets stay; this package's entries supersede
  them. The contour row (robust at FORK) keeps its grade: its declared failure state is now reached on the overflow
  input; shape-limit and shape-gof rows are not robust and get no grade change.

## Verification
- Baseline (FORK 36878f9cf, full checkout via temporary index at `$HUB/.hepstats/tmp/FIX-SHAPE-FACTOR-OVERFLOW/fork_export`;
  the first attempt with `git archive` dropped tests/ by export-ignore and errored on import, 17 errors, redone):
  `$HUB/.hepstats/FIX-SHAPE-FACTOR-OVERFLOW/baseline/units.txt`: 17 modules (list in
  `$HUB/.hepstats/tmp/FIX-SHAPE-FACTOR-OVERFLOW/units.list`: test_stats_likelihood_limits, _saturated_gof, _two_poi,
  _mc_statistics, test_numerical_guards, test_fault_injection, test_stats_p0_regressions, _edge_cases,
  _interpolation, _f03_limit_oracle, test_model_spec_consistency, test_effective_likelihood, test_stats_weighted_mc,
  tests.contracts.test_gate_adversarial, test_step0_robust, test_toy_ensemble_model, test_stats_toy_ensemble), 328
  tests OK, 4 skipped, 223 s. The full 45-module reader set sums to about 1000 s, above the 300 s login budget: it
  goes to the step-7 campaigns. Static checks: step-7 campaigns (FORK side as the sibling packages, gate-3 g2 c0004
  unless the approver asks for a static-fork run).
- Tests: `tests.core.test_shape_factor_overflow` 10 OK at the fix (lrun, 10.7 s); at FORK (the committed test file
  copied into the full checkout) 8 errors with OverflowError, 2 OK (test_finite_factors_unchanged,
  test_shape_gof_and_limit_on_the_crash_card) (`$HUB/.hepstats/tmp/FIX-SHAPE-FACTOR-OVERFLOW/parent_fails.txt`).
- Bit identity: the 17 modules at the fix under `factor_trace.py` (every `_factor` call also evaluated with the FORK
  expression): 328 tests OK, 4 skipped; 18,069,140 calls, fork_overflow 0, nonfinite 0, mismatch 0
  (`trace_head_units.json`). `bytecmp.py`: 31 CLI runs, stdout sha256 FORK vs fix: 30 identical, 1 different (F j
  1191: exit 1 vs 0) (`bytecmp.txt`). The fix on the crash run: exit 0, status ok, toys_failed 0 with --toys 100 and
  1000 (only status, exit and toys_failed read).
- Ledger: `tools/scifix_ledger.py report` status passed; SHAPE-FACTOR-OVERFLOW not below minimum.
- Naming: `tools/check_naming.py --base BASE_COMMIT` (Full checks).
- Disclosure (study rules l.137/139): every pre-commit run that touched shape-significance or the study code is listed
  in the preregistration's pilot_and_disclosure; no study stream (202664501-502) was run and no rejection count,
  size or verdict was computed on any seed.
- Full checks: step-10 campaigns, see Batch runs (static: 32 checks, same status FORK and HEAD; units: 745 modules, one HEAD-only error explained as a cross-chunk race and rerun OK; study verdict pass, 0 crashes).

## Independent review
- Step 8 r1 (`$HUB/.hepstats/tmp/review-FIX-SHAPE-FACTOR-OVERFLOW-r1/review-r1.md`, reviewed 29b08ffe8): ACCEPT-CONDITIONAL,
  no B findings; fix confirmed correct and minimal. Handled in step 9 (text and record only, no code change):
  - C1 (reader set under-scoped): the step-7/10 targeted-modules set is the full modlist2 output, not the 45 path
    readers: the unmodified common `modlist2.py` (byte-identical to T2-F3's step-10 copy) over FORK..HEAD with the
    common `fixed.list` and an `old.list` holding the 17 baseline modules, the 45 readers, the new test module and the
    brief's glob and tree-walk readers. The reviewer's run gave 745 modules (`modlist2.tsv`; 184 excluded,
    `modlist2.excluded.tsv`); the package's own run at the final HEAD is under Verification. tests.core.test_intervals_studies
    (orchestrator rule 2026-12-10) at FORK and at the fix, with tests.skills.hep_statistics.test_syst_templates, by
    the reviewer with lrun: 58 tests OK, 1 skipped on both (`units2_fork.txt`, `units2_head.txt`).
  - C2 (unnamed caller): `skills/hep-statistics/scripts/syst_templates.py` calls `_factor` in `Guard.bad_bins` (:243)
    and `_norm_min` (:430, the `--range` grid). An overflow there raised at FORK; at the fix the factor is +inf and the
    guard flags the point as non-positive (`not (isfinite(f) and f > 0)`), and `min` over the grid ignores inf unless
    the whole grid is inf; `_finite_json` sanitises inf. Benign, the same kind of change (a crash becomes a flag);
    finite factors unchanged. Named in the ledger note, a new CHANGELOG line (insertion) and VALIDATION
    HEPSTATS-FIX-SHAPE-FACTOR-OVERFLOW-R1.
  - N1: code4 at |theta| >= 1 is covered (same branch as code1); now said in the CHANGELOG addendum, the ledger title
    and VALIDATION -R1.
  - N2: the template_fit line is :590 at FORK (corrected above).
  - N3: model-level tests for shape-limit and shape-gof accepted by the reviewer; no change.
  - N4: the reviewer's multistart check (60 random starts, scipy Nelder-Mead and Powell) agrees with the backed-off
    fit of toy 97 to 5.7e-13 (global) and 1.3e-15 (mu = 0); cited in the ledger note and VALIDATION -R1.
  - N5 (for the merge): the T2-F3 capability row still quotes the pre-fix size figure of F (0.04628, crashes counted
    as rejections); at the merge the orchestrator replaces it with this package's rerun figure or marks it pre-fix,
    besides the clause replacement in Design.

## Step 0 default tools

## Test timings and optional modules
- tests.core.test_shape_factor_overflow: 11 s (10.7 s in unittest, lrun, login node). No pyhf or ROOT.

## Deferred metamorphic tests
- none (S4 robustness fix; the T1 suite is integrated).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FIX-SHAPE-OVERFLOW-shape-toy-fixed-3 (-1, -2 superseded) | pilot c0000 of 25 (card S) | 53074d5ca | shape-toy-fixed (2420 items, chunks of 100, seed 202664501; 1 CPU, 2000 MB, 1 h; throttle 10; 8-node exclude list wn06-09, wn23, wn24, wn10, wn11) | | | | | | frozen |
- Requests -1 (plain block 5) and -2 (throttle 25, above the study cap 10) are superseded by -3 (add_exclude_wn11.sh with
  THROTTLE=10); bundle c3a13a0b30bd..., config_hash cd53a7350841.... resume.json:
  `$HUB/.hepstats/jobs/FIX-SHAPE-OVERFLOW/resume.json`.
| FIX-SHAPE-OVERFLOW-shape-toy-fixed-3 | pilot c0000 | 53074d5ca | shape-toy-fixed | | 8375620 (hpa-wn15, 1:38, ended 02:18:56Z) | done | | | collected: S 100 toys, 100 ok, 0 crashed (no rejection or size read) |
| FIX-SHAPE-OVERFLOW-shape-toy-fixed-5 (-4 superseded) | full c0001-c0024 | 53074d5ca | shape-toy-fixed (1 CPU, 2000 MB, 2 h: F chunks about 21 min in T2-F3; throttle 10) | | 8375725 (all 24 on hpa-wn19, last ended 03:41:08Z) | done; merged and closed by block 7 | | yes | pass (final: wn15 and wn19 windows closed clean, 04:18:56Z and 05:41:08Z) |
| FIX-SHAPE-OVERFLOW-static-fork-19 (-18) | full | 36878f9cf | static-fork; 8 CPU, 16 GB, 2 h | | | | | | superseded, not submitted (orchestrator ruling 2026-12-14): the FORK static side is FIX-HEPDATA-EXPORT-O3O4-static-fork-4, the same commit 36878f9cf, config hash a26641e4... and command |
| FIX-SHAPE-OVERFLOW-static-head-7 (-6) | full | 802a8d251 | static-head (check --layout static --shards 1 --jobs 2; 8 CPU, 16 GB, 2 h); FORK side: FIX-HEPDATA-EXPORT-O3O4-static-fork-4 (same commit and config hash as -19; reused as T2-F2/F4/F5 reused gate-3 g2 c0004) | | | | | | frozen |
| FIX-SHAPE-OVERFLOW-privacy-fork-12 (-8, -9) | pilot (single chunk) | 36878f9cf | privacy-fork (tests.adapters.test_batch_privacy) | | | | | | frozen |
| FIX-SHAPE-OVERFLOW-privacy-head-13 (-10, -11) | pilot (single chunk) | 802a8d251 | privacy-head | | | | | | frozen |
| FIX-SHAPE-OVERFLOW-units-fork-15 (-14) | pilot c0000 of 31 | 36878f9cf | units-fork (743 modules, chunks of 24; 1 CPU, 2000 MB, 1 h; throttle 12) | | | | | | frozen |
| FIX-SHAPE-OVERFLOW-units-head-17 (-16) | pilot c0000 of 31 | 802a8d251 | units-head (744 modules, chunks of 24) | | | | | | frozen |
- Pilot scan of shape-toy-fixed c0000 (2026-12-14): no NUL byte in the campaign folder, stdout and stderr logs empty, meta
  exit 0, runner_error null, item range 0-100; only the outcome kinds and crash counts were read (S: 100 ok, 0 crashed,
  0 failed inner toys). hpa-wn15 had no drain event; its 2-h window closes at 04:18:56Z (checked again at collection).
- Step-7/10 module set (review r1 C1): the unmodified common `modlist2.py` (sha256 b91a9f1f681ff8d6..., as T2-F3's)
  over `git diff --name-only 36878f9cf 802a8d251` with T2-F3's `fixed.list`, an empty extra file and `old.list` (59:
  the 17 baseline modules, the 45 likelihood_limits readers, the new test, test_intervals_studies, test_syst_templates
  and the 12 glob and tree-walk readers of T2-F3's old.list: test_skill_scripts, the eight test_extract_names,
  test_theory_routing, test_cosmic_ray_flux, test_coupled_backgrounds_m4). Output 748 rows; 3 dropped as not test
  modules (tests.contracts.make_fixtures, tests.core.metamorphic_cases_t1, _t2: helpers, whose importers are in the
  list) -> 745, the same set as the reviewer's run at 29b08ffe8. tests.adapters.test_batch_privacy runs alone
  (privacy-*); units-head is the other 744, units-fork 743 (without the new test module). Excluded 184
  (`modlist2.excluded.tsv`: profile test modules covered by the static profile-tests checks, and "no edge" modules,
  as in T2-F3). Chunks of 24 by T2-F3's `order_max.py` and `tmax_flat.json` (new module 18 s): estimated largest
  chunk 1492 s, at most one module over 300 s per chunk; about 12.8 core-hours per side. Files in
  `$HUB/.hepstats/FIX-SHAPE-FACTOR-OVERFLOW/step10/`.

## Open issues
- 2026-12-14: the preregistration `shape_significance_toy_size_fixed.prereg.json` (sha256 01d064fec85e..., committed
  58f306094) is APPROVED by the orchestrator under the user's standing instruction "auto continue with your
  recommendation" (A4 #5): design unchanged from T2-F3 shape_significance_toy_size2, new seeds 202664501-502, the added
  crash criterion; disclosure item (5), the FORK/HEAD byte comparison on T2-F3 stream items, accepted (those streams
  belong to the concluded T2-F3 study). Pilot: chunk c0000 (block 5 `submit --pilot` takes the first chunk; items
  0-99 are card S, the cheaper card). The costliest card F starts at item 1210 (chunks c0012-c0024); the item order and
  chunking are fixed by the preregistration, so the pilot cannot be an F chunk without a change to it. F timing is
  known from T2-F3 (about 21 min per 100-run chunk, jobs 8374511/8374515) and the full request asks 2 h per chunk.
- Correction (2026-12-14): the commit messages of 28fbb40b0 and 58f306094 say check_naming exited 0; that was the exit
  of a `tail` pipe. The real run found `tmp` (forbidden name) in tests/core/test_shape_factor_overflow.py:60, renamed
  `scratch_dir` in the next commit (test bodies unchanged).
- Not fixed here (recorded, other cause; **done 2026-12-26**, sci-fix TEMPLATE-FIT-YIELD-AT-ZERO): `core/stats/template_fit.py` `wbb-toys` with nuisances raises OverflowError
  in `_bb_bin_w` (`a[j] ** 2` at a huge BFGS line-search yield; MOD-1 record :303, :402; at FORK the line is :590). Options: (a) a separate fix
  package that makes `_ll_w` / `fneg` return the existing 1e300 penalty when the per-bin solver overflows (S4, with
  template_fit byte-identity evidence); (b) leave it recorded. Recommendation: (a).
- 2026-12-14, orchestrator ruling (a): block 5 accepts WP names of at most 24 characters (this one has 25), so every
  block-5/6 request of this package uses the batch alias WP=FIX-SHAPE-OVERFLOW (jobs folder
  `$HUB/.hepstats/jobs/FIX-SHAPE-OVERFLOW`, run worktrees `$HUB/run-FIX-SHAPE-OVERFLOW-<K>`); the blocks are not
  changed. Study campaign K=shape-toy-fixed, MODE=study, ITEMS 2420, CHUNK 100, SEED 202664501, exclude list by
  add_exclude_wn11.sh. Pilot c0000 (card S) accepted; the full request sizes the F chunks at 2 h (T2-F3 measured about
  21 min).
- Study shape_significance_toy_size_fixed (campaign shape-toy-fixed, verdict run 2026-12-14 04:00Z on the login node
  with the run worktree's script and preregistration, output `$HUB/.hepstats/FIX-SHAPE-FACTOR-OVERFLOW/dev/verdict-shape-toy-fixed.json`).
  Content scan: no NUL byte, all stdout/stderr logs empty, no "Failed to find font", 25 metas exit 0 with no runner
  error or signal, 25 chunk records with contiguous item ranges 0-2420. Verdict pass: rejection rate at 0.05 S 0.05620
  (68/1210, binomial error 0.0066), F 0.05372 (65/1210, 0.0065), bound 0.065; crash check pass (S 0, F 0 crashed);
  outcomes S and F 1210 ok each, 0 failed, rejected, incomplete, p missing; 0 failed inner toys. Recorded asymptotic
  p (no verdict): S 0.05289 / 0.00083, F 0.04545 / 0.00165 at 0.05 / 0.00135. Used as evidence only after the 2-h
  drain windows close clean (hpa-wn15 04:18:56Z, hpa-wn19 05:41:08Z; `sacctmgr show event` and `sinfo -R` then).
- Check campaigns collected by the orchestrator (block 7), all on hpa-wn19, scanned 2026-12-14: no NUL byte, empty
  logs, no "Failed to find font", meta exit 0 without runner error. static-head-7 (job 8376030, ended 04:00:23Z):
  checks 30 pass, 2 skip, 0 fail; privacy-fork-12 (8376079, 04:09:15Z) and privacy-head-13 (8376092, 04:17:52Z): 1
  module ok each; units-fork-15 pilot c0000 (8376112, 6.6 min, ended 04:28:42Z) and units-head-17 pilot c0000
  (8376142, 6.8 min, ended 04:41:51Z): 24 modules ok each. Drain windows (2 h after the last chunk on wn19) close at
  06:41:51Z for these, 05:41:08Z for the study. FORK static side: FIX-HEPDATA-EXPORT-O3O4-static-fork-4 (job 8376109).
- Units fulls frozen: FIX-SHAPE-OVERFLOW-units-fork-21 (c0001-c0030, 36878f9cf; -20 plain request superseded) and
  units-head-23 (c0001-c0030, 802a8d251; -22 superseded), 1 CPU, 2000 MB, 1 h (pilot chunks 6.6-6.8 min; estimated
  largest chunk 1492 s), throttle 12, add_exclude_wn11.sh.
- Static comparison (step 10): static-head-7 (802a8d251, job 8376030) against the FORK side
  FIX-HEPDATA-EXPORT-O3O4-static-fork-4 (36878f9cf, job 8376109, `$HUB/.hepstats/jobs/FIX-HEPDATA-EXPORT-O3O4/static-fork/`):
  32 checks each, the same status for every check (30 pass, 2 skip: claude-plugin-validate and codex-plugin-load,
  both skipped on both sides), 0 fail.
| FIX-SHAPE-OVERFLOW-units-fork-21 (-20) | full c0001-c0030 | 36878f9cf | units-fork | | 8377211 (23 chunks on hpa-wn21, 8 on wn19, pilot included) | done, closed 05:41:38Z | | | 742 ok, 1 not OK (event-display test_page, as at HEAD) |
| FIX-SHAPE-OVERFLOW-units-head-23 (-22) | full c0001-c0030 | 802a8d251 | units-head | | 8377346 (19 chunks on hpa-wn21, 12 on wn19, pilot included) | done, closed 05:59:52Z | | | 742 ok, 2 not OK (event-display test_page; test_check_layering race, rerun OK) |
- Step-10 units scan (2026-12-14 06:4xZ): 62 chunk metas exit 0 without runner error or signal; no NUL byte, no
  non-empty stdout/stderr log, no "Failed to find font", no PermissionError, ENOSPC or "No space left" in either
  campaign; chunk times 139-686 s, every chunk with its full module count (no fast failure; the hpa-wn21 chunks show
  no site-fault sign). Drain events (`sacctmgr show event` from 2026-12-14 00:00, `sinfo -R` at 06:43Z): hpa-wn21
  DRAIN ceph_write_problem 2026-12-13 19:56:15 to 2026-12-14 02:20:12 (the admin undrain, before any chunk of this
  package ran there); none on hpa-wn15 or hpa-wn19. Windows: wn15 04:18:56Z and wn19 05:41:08Z (study) closed clean,
  wn19 06:41:51Z (check campaigns) closed clean; wn21 runs to 07:57:53Z (last chunk ended 05:57:53Z) and is checked
  again by the orchestrator at collection.
- Per-module comparison (`$HUB/.hepstats/FIX-SHAPE-FACTOR-OVERFLOW/step10/compare.py`, T2-F3's compare with the
  campaign names changed; output `units-compare.txt`): 743 modules in common, the same status and failing tests
  except tests.tools.test_check_layering (HEAD c0002: ERROR test_shipped_plugin_is_clean, FileNotFoundError on
  `core/simulation/_probe_scan_g4sim_digi.py`, the probe file that tests.tools.test_g4sim_digi_packaging_scan creates
  and deletes in the shared run worktree, read by the layering scan of a concurrent chunk; not a package change; rerun
  on the login node in the units-head run worktree at 802a8d251 with lrun: 28 tests OK,
  `step10/rerun-check-layering-head.txt`). skills.hep-computing.assets.event-display.test_page gives no unittest
  result line on both sides (same at FORK). HEAD-only module tests.core.test_shape_factor_overflow: 10 OK. The known
  flake test_t04_evaluation_tasks did not appear. test_batch_privacy: OK on both sides. Static: 32 checks, same status.
