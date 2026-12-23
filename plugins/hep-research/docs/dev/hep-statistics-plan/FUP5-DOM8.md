# FUP5-DOM8 A minimum on the positivity bound in `interference-interval`, and a draft coverage study

- Spec: FUP4-DOM8 "Open issues" 2, option (b): a fix plus a new study (user 2026-12-23)
- Branch / FORK: hepstats/fup5-dom8 / e65755c82 (main, release 0.84.0)
- Status: two fixes, tests and records done on the branch, after one independent review of 7d500ed69; the study is a
  DRAFT and has not run; sign-offs open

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
- When it runs: on every free fit of a model with a possible bound (section "Second fix"), and on a conditional fit that
  found no minimum. The old fit runs first; its result is kept unless the search verifies a -ln L lower by over 1e-4.
- `core/stats` pins a stalled fit at every bound within 0.05 sigma. When that is the wrong set of bounds, the fit is
  repeated for every set of y = 0 and the two ends in g (`_active_sets`); the KKT acceptance is unchanged.
- A result still fails when any point lies below the lowest verified minimum.
- Same search for the conditional fits. A trial step with an overflowing response counts as outside the domain. A grid
  value on the bound to rounding moves inside by at most 1e-9.
- An end of `g_range` inside an excluded interval is not a grid value any more (337d849bb). Runs with `--theta-gen`
  keep it when the model is valid there; otherwise they are rejected with that value (exit 2).

## Second fix: a missed deeper minimum (orchestrator rulings, 2026-12-23)
The global fit started near g = 0 and at -r/2 only. Present since 0.82.0 (65575ed12), exit 0, no warning. Not only
g_hat but the accepted set was wrong:
- Data beyond an excluded interval. Case J, observed [102, 111, 126, 127, 86, 29, 18, 51, 83, 97] (Asimov at g = 4.5),
  fc, 20 toys, seed 5: g_hat 0.657, accepted 0.625 and 4.475, although g = 4.5 fits better by 2 dNLL = 121.9.
- Signal-dominated models with a near-mirror pair of minima. Case S: 485 of 1200 fits had the wrong sign of g_hat; the
  statistic was too small by at most 0.69.
- Constant I/S with a `g_range` that holds only the mirror minimum far from 0.

Fix (88fa4dd8f, efac4ec78): `_BoundSearch` scans -ln L over all of `g_range` (240 steps, 8 values and the ends of every
allowed interval), minimized over the widest nuisance. Every separate minimum that no converged fit explains gets a fit.
A lower point without a verified minimum fails the fit. One start per interval (the first patch) was dropped: it misses
near-mirror pairs inside one interval. Fitting from every well without this selection gave no other result in the
comparisons. Cost per fit against 7d500ed69: 1.2 to 1.6 times (I and J 5 to 9 ms, J with a nuisance 18 to 31 ms).

## Independent review of 7d500ed69
| Finding | Result | Test |
|---|---|---|
| 1 shallow converged minimum | confirmed, fixed | `test_interval_of_data_beyond_...`, `test_review_data_sets` |
| 2 minima on the bound of the far interval | confirmed, fixed (0 of 1500 at each of 3 g) | `test_toys_beside_the_bound_of_a_far_interval` |
| 3 minimum close to a kink | confirmed, fixed (0 of 1500) | `test_minimum_close_to_a_kink_of_the_bound` |
| 4 plug-in with a `g_range` end beyond the bound | confirmed, clean rejection | `test_plug_in_with_an_end_of_g_range_...` |
| found on the way: allowed interval below 0.05 sigma | fixed | `test_an_interval_shorter_than_the_stall_tolerance` |
| found on the way: last grid value rounds above `g_range` | fixed (ec63d2fb2) | `test_last_grid_value_that_rounds_...` |

## Warning for left-out grid values (orchestrator ruling, 2026-12-23)
The grid rule is unchanged. When nuisance values within 2 prior widths make every expected count >= 0 at a grid value
that was left out, `interference-interval` prints `excluded-g-reachable` with those values, and
`expected-yield-positive` lists them as evidence. It is a plain warning: a failed ledger condition would need a new
declared condition. Status, exit code and all other output are unchanged (tested against the run without it).

How often the rule leaves g_true out, case J, background nuisance, `boundary_limits.py left-out`: exact Phi(-nu_min /
(b width)), checked with 100,000 auxiliary values per line (seed 994401, no fits). sigma_g is recomputed per width.
| Width | 1 sigma_g below the bound: exact, drawn | 3 sigma_g below: exact, drawn |
|---|---|---|
| 0.01 | 0.06%, 0.05% | 0, 0 |
| 0.02 | 4.2%, 4.3% | 0, 0 |
| 0.05 | 21.0%, 20.9% | 0.54%, 0.56% |
| 0.10 | 33.0%, 32.8% | 8.0%, 8.0% |

## Result
Commits: e63a58872 (fix), b940ce503 (SciPy test), 337d849bb (`g_range` end), 88fa4dd8f (far minimum), 40f389514
(warning), 1508735f5 (SciPy test of the far minimum), efac4ec78 (search on every free fit), ec63d2fb2 (last grid value).
Numbers in VALIDATION HEPSTATS-FUP5-DOM8 and HEPSTATS-FUP5-DOM8-FAR.
- The boundary fix alone leaves completed FORK runs byte-identical (343 randomized runs, the calls of FORK's 36 tests).
- The second fix changes completed runs only through a lower -ln L, on the data or in toys. No other change was found in
  10,760 data sets and 540 command-line runs.
- The default 41-point grid of case I with 1000 toys: exit 0, 0 failed toys (FORK with 100 toys: exit 3, 14 failed).
- One old test changed: `Intervals.test_grid_edge_and_fit_on_bound` asserted exit 1 for this case; it now asserts the
  accepted fit.
- Sci-fix entry RESONANCE-POSITIVITY-BOUNDARY-MINIMUM (S2, C2 D2) and advisory SFA-2026-090 are drafts without a
  sign-off. S2: incomplete runs printed p-values and branches computed without the failed toys.
- Sci-fix entry RESONANCE-MISSED-GLOBAL-MINIMUM (proposed S1, C2 D2) and advisory SFA-2026-091: drafts, no sign-off. S1:
  a wrong interval with exit 0. Affected: 0.82.0, 0.83.0, 0.84.0, `interference-interval` and `interference-test`.
- The capability grade is unchanged and no coverage is claimed.

## Study (draft)
`studies/FUP5-DOM8/`, one script and two preregistrations; frozen only after the orchestrator's review.
| | `boundary_coverage` | `run_completeness` |
|---|---|---|
| Question | coverage at g_true; is the fit right | do the fits of whole default-grid runs give a result |
| Results | 17 truths x fc, cls (m = 34) | 7 truths x fc, cls (m = 14) |
| N | 2140 per truth, 1000 inner toys | 260 runs each, 1000 toys |
| Criterion | fc 0.935 to 0.965; cls >= 0.935; no failed fit check | at most 4 of 260 runs with a failed fit |
| Cost (login timing) | about 372 core-hours | about 327 core-hours |

- Truths near the bound: the four of FUP4-DOM8; g = 1.5 in case I (a default grid value); two with a 1% background
  nuisance (K); one with a 1% signal nuisance (L). Beyond the excluded interval: J at 4.08 and 4.5, K at 4.08, the
  review model tf1 (T) at 4.76 and 4.825. Four far from the bound.
- Fit check: g_hat and t of the first 200 data sets of every truth against an independent minimizer in the script; one
  disagreement fails the study.
- The completeness verdict is "fit-complete", not "pass". `cls-unresolved` is no criterion there, because nearly every
  CLs run on data away from g = 0 has such values by design; its share is printed beside the verdict. In the coverage
  study the test is at g_true, where it is not expected; there it counts as a run without an estimate.
- `run` refuses when the sha256 of the tool or a script differs from the preregistration.
- Verdict classes: an undefined complete-run coverage, or fewer than 476 complete runs, is "no-estimate", never
  "coverage". Every item stays in the denominator. fc and cls are evaluated independently.
- Seeds 202697101-202697317 and 202698101-202698307 are free in all 114 local refs. The ceph run worktrees could not be
  scanned (file-system fault).
- Exploratory toys and timing runs are disclosed in both files.

## Open issues
1. **Wide nuisances: the grid rule (user's decision).** g next to the bound is left out at nominal nuisances (table
   above). The tool now warns. Testing such g needs toys generated at pulled nuisances, a change of the construction.
2. **Earlier coverage studies used the old fit.** DOM-8 and FUP4-DOM8 results hold for the old statistic. Data and toys
   were treated alike, so this is not a coverage error by itself, but the corrected statistic is covered only by the
   draft study. S_gp10 is the truth where this matters most.
3. The scan has finite steps, so a missed minimum is not excluded by proof. No miss was found (VALIDATION -FAR).
4. CLs runs on data far from g = 0 stay incomplete as `cls-unresolved` (documented, not a fit failure).
