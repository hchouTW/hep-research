# FUP5-DOM8 A minimum on the positivity bound in `interference-interval`, and a draft coverage study

- Spec: FUP4-DOM8 "Open issues" 2, option (b): a fix plus a new study (user 2026-12-23)
- Branch / FORK: hepstats/fup5-dom8 / e65755c82 (main, release 0.84.0)
- Status: fix, tests and records done on the branch; the study is a DRAFT and has not run; review and sign-off open

## Current state check
At FORK a fit fails when a bin without events has its best expectation at 0: the minimizer stalls at the edge of the
likelihood's domain. On the data the run ends exit 1; one such toy at any grid value ends it incomplete. FUP4-DOM8 got
no estimate at the four near-bound truths for this reason, and its verdict text called that "coverage".

## Design
All in `skills/hep-statistics/scripts/resonance_search.py` (`_BoundSearch`, `_Signed`); `core/` is unchanged.
- The bound: with background and signal responses F_b, F_s, bin k has nu_k >= 0 exactly when F_b / F_s >= rho_k(g) =
  -(g^2 S_k + g I_k) / b_k. The domain is F_b / F_s >= rho(g) = max_k rho_k(g).
- Without nuisances this is a set of fixed g intervals; each is a box for the bounded minimizer of `core/stats`.
- With nuisances one of them is replaced by y = (F_b / F_s - rho(g)) / s >= 0. Code 4 is strictly monotonic, so this is
  a smooth one-to-one change of coordinates wherever one bin sets rho; g is split where that bin changes. The moving
  bound becomes y = 0, and the first- and second-order KKT checks of `core/stats` apply unchanged.
- When it runs: only after the old fit found no minimum, or stalled below its best minimum, and a bin that can reach 0
  is empty or the stalled fit sits at an end of `g_range`. Otherwise the old result is returned untouched.
- A result still fails when any point lies below the lowest verified minimum.
- Same search for the conditional fits. A trial step with an overflowing response counts as outside the domain. A grid
  value on the bound to rounding moves inside by at most 1e-9.
- An end of `g_range` inside an excluded interval is not a grid value any more (337d849bb). Runs with `--theta-gen`
  keep it: such a run could complete before.

## Result
Commits: e63a58872 (fix), b940ce503 (SciPy test), 337d849bb (`g_range` end). Numbers in VALIDATION HEPSTATS-FUP5-DOM8.
- Completed FORK runs are byte-identical in every comparison (343 randomized runs and the calls of FORK's 36 tests).
- The default 41-point grid of case I with 1000 toys: exit 0, 0 failed toys (FORK with 100 toys: exit 3, 14 failed).
- One old test changed: `Intervals.test_grid_edge_and_fit_on_bound` asserted exit 1 for this case; it now asserts the
  accepted fit.
- Sci-fix entry RESONANCE-POSITIVITY-BOUNDARY-MINIMUM (S2, C2 D2) and advisory SFA-2026-090 are drafts without a
  sign-off. S2: incomplete runs printed p-values and branches computed without the failed toys.
- The capability grade is unchanged and no coverage is claimed.

## Study (draft)
`studies/FUP5-DOM8/`, one script and two preregistrations; frozen only after the orchestrator's review.
| | `boundary_coverage` | `run_completeness` |
|---|---|---|
| Question | coverage at g_true | do whole runs on the default grid finish |
| Results | 11 truths x fc, cls (m = 22) | 4 truths x fc, cls (m = 8) |
| N | 2000 per truth, 1000 inner toys | 250 runs each, 1000 toys |
| Pass | fc 0.935 to 0.965; cls >= 0.935 | at most 4 of 250 fit-incomplete |
| Cost (login timing) | about 151 core-hours | about 135 core-hours |

- Truths: the four of FUP4-DOM8 near the bound; g = 1.5 in case I (a default grid value); two near the bound with a 1%
  background nuisance (case K); four far from the bound.
- Verdict classes: an undefined complete-run coverage, or fewer than 476 complete runs, is "no-estimate", never
  "coverage". Every item stays in the denominator. fc and cls are evaluated independently.
- Seeds 202697101-202697311 and 202698101-202698304 are free in all 114 local refs. The ceph run worktrees could not be
  scanned (file-system fault).
- Exploratory toys and timing runs are disclosed in both files.

## Open issues
1. **A deeper minimum beyond the excluded interval can be missed, with exit 0. Present in 0.84.0, not fixed.** The
   global fit starts near g = 0 and at -r/2 only. Case J, observed [102, 111, 126, 127, 86, 29, 18, 51, 83, 97] (Asimov
   at g = 4.5), fc, 20 toys, seed 5: g_hat 0.657 and accepted 0.625 and 4.475, although g = 4.5 fits better by
   2 dNLL = 121.9. This fix makes it easier to meet: runs with such data that ended incomplete can now end ok with the
   wrong g_hat. A start in each allowed interval (28-line patch, tried) gives 4.499 and accepts only 4.475. It changes
   completed runs, so it needs a decision. Of 10,305 fits it changed 876, all with data generated beyond the interval.
2. **Wide nuisances.** The grid leaves values out at nominal nuisances. With a 10% background nuisance g_true 1 sigma_g
   below the bound is left out in 33% of the data sets (case J), 21% at 5%, 0.06% at 1%. The study uses 1% and does not
   test the wide case. Changing the rule needs a decision.
3. CLs runs on data far from g = 0 stay incomplete as `cls-unresolved`. This is documented and is not a fit failure.
4. Two nuisances were compared with brute force on 12 data sets only; the larger random comparison did not finish.
