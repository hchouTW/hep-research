# FUP5-DOM8 A minimum on the positivity bound in `interference-interval`, and a coverage study

- Spec: FUP4-DOM8 "Open issues" 2, option (b): a fix plus a new study (user 2026-12-23)
- Branch / FORK: hepstats/fup5-dom8 / e65755c82 (main, release 0.84.0)
- Status: two fixes, tests and records done on the branch; independent reviews of 7d500ed69, 9944cf9de and db2370c9f
  (accepted); the study was frozen and run on 2026-12-23: coverage PASS, fit-complete, fits-agree;
  all three sci-fix entries (SFA-2026-090, -091, -092) signed off by the maintainer 2026-12-23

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
- Rule at the return of every free fit: it fails when any point at which -ln L was evaluated lies more than 1e-4 below
  the result (`_Watched`).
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
This version was not enough; see "Second review".

## Independent review of 7d500ed69
| Finding | Result | Test |
|---|---|---|
| 1 shallow converged minimum | confirmed, fixed | `test_interval_of_data_beyond_...`, `test_review_data_sets` |
| 2 minima on the bound of the far interval | confirmed, fixed (0 of 1500 at each of 3 g) | `test_toys_beside_the_bound_of_a_far_interval` |
| 3 minimum close to a kink | confirmed, fixed (0 of 1500) | `test_minimum_close_to_a_kink_of_the_bound` |
| 4 plug-in with a `g_range` end beyond the bound | confirmed, clean rejection | `test_plug_in_with_an_end_of_g_range_...` |
| found on the way: allowed interval below 0.05 sigma | fixed | `test_an_interval_shorter_than_the_stall_tolerance` |
| found on the way: last grid value rounds above `g_range` | fixed (ec63d2fb2) | `test_last_grid_value_that_rounds_...` |

## Second review (of 9944cf9de) and third part of the fix (8e112edee, 57bcbc864, f63572f8a)
| Finding | Result | Test |
|---|---|---|
| 1 result above an evaluated point, exit 0 (up to 9779 in -ln L) | confirmed, fixed | `test_barrier_next_to_the_end_...`, `test_no_result_above_an_evaluated_point` |
| 2 outer branch ends are no bounds | confirmed (J45: outer 4.5625, 4.60 accepted); fixed later, see "Outer branch ends" | `test_resonance_outer_ends.py` |
| 3 study verdict PASS without a fit check | confirmed, fixed | `test_no_pass_without_the_fit_check`, `test_unchecked_data_sets_are_counted` |
| 4 imprecise fits at many events | confirmed (0.002 to 0.005 at 2e5 to 2e6 events), fixed | `test_wide_range_and_many_events` |
| 5 grid too coarse around g_hat | confirmed, warning `grid-too-coarse` | `test_grid_too_coarse_is_reported` |
| 6 study files | done: hash of `fit_diagnostics.py`, DRAFT refused, third preregistration | `test_refuses_a_draft`, `test_high_count_fit_check` |
| 7 overclaims in the records | corrected | none |

Causes of finding 1: an event in the bin that reaches 0 at the end of an allowed interval makes -ln L infinite there and
puts the minimum right beside the end. The scan point at the end was infinite, so any fit seemed to explain its well, or
the descent left the well. Changes, all in `_BoundSearch`:
- Scan points at the end move inside; the descent starts from the best point on a logarithmic distance from the end.
- Extra scan points in g where a bin's yield equals its count or is lowest. Every minimum lies between those values, so
  a wide `g_range` is covered where the data matter.
- Where the fixed difference steps of `core/stats` exceed 0.02 standard errors, the fit runs in units of the standard
  error on a likelihood summed as small terms. There g is counted from the start point when both ends of the
  interval are far away (the difference steps grow with the coordinate). Elsewhere the first fit is unchanged
  and its result is kept.
- With nuisances, g and a signal nuisance can be nearly interchangeable. Newton steps with exact derivatives go to the
  floor of that valley; the ordinary fit and verdict of `core/stats` then run in the coordinates of the exact Hessian,
  also at an end of `g_range`. This likelihood is compared with the model card's at every result.
- Cost per fit against 9944cf9de: 1.1 to 1.2 times without a nuisance (I and J 6 to 10 ms), 1.1 to 1.5 times with
  one (J 22 to 45 ms).

Range compared with independent minimizers: up to 1e7 events, `g_range` up to +-100, up to two nuisances (VALIDATION
-FAR). Above 1e7 events the tool warns (`event-count-unchecked`).
The limit has a reason: with nuisances the fit keeps a relative distance of 1e-12 from the bound, which costs about
1e-11 per event in -ln L. Above 1e7 events that passes the 1e-4 tolerance, and some fits on the bound fail (loudly) or
end up to 0.003 too high.

## Third review (of db2370c9f): accepted
The fit did not change after it. Limits confirmed, with numbers in VALIDATION -FAR:
- A separate, deeper minimum with a nuisance more than about 8 prior widths from its nominal value can be missed with
  status ok (scan range +-8). Seen only on data that exclude the model.
- A very narrow allowed interval can make the fit fail loudly (exit 1), as at 0.84.0.
- Fits at a fixed g have no rule like that of the free fit; rarely t is slightly too high (at most 0.064 seen).

## Outer branch ends (user decision, 2026-12-23; 2102bda67)
An outer end is the next grid value that was tested and rejected, clipped as before to `g_range` and to the excluded
intervals. Before (0.82.0 to 0.84.0) it was half a step out, where the allowed region can go on.
- Next value unresolved (CLs, accepted None): it does not bound the branch. The end goes on to the next rejected value,
  also across another branch, or to the clip. The outer ranges of two branches can then overlap.
- One rejected value between two branches is the outer end of both. A branch of one value is widened on both sides.
- A separate accepted region between two rejected grid values is still not seen.
Only `allowed_branches_outer` changed (540 calls: 269 byte-identical, 271 differ in that field alone; VALIDATION
HEPSTATS-FUP5-DOM8-OUTER). Sci-fix entry RESONANCE-OUTER-BRANCH-END (proposed S1, C2 D2) and advisory SFA-2026-092 are
drafts without a sign-off. In a separate commit (7853e5235) the warning `grid-too-coarse` asks for more toys next to
an unresolved CLs value.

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
(warning), 1508735f5 (SciPy test of the far minimum), efac4ec78 (search on every free fit), ec63d2fb2 (last grid value),
8e112edee (barrier, many events, rule at the return), 57bcbc864 (grid and count warnings), f63572f8a (studies),
3ec20064c (records), db2370c9f (two identifiers renamed for the naming gate; 540 command-line outputs and 10,760 fits
identical), 2102bda67 (outer branch ends), 7853e5235 (warning text).
Numbers in VALIDATION HEPSTATS-FUP5-DOM8 and HEPSTATS-FUP5-DOM8-FAR.
- The boundary fix alone leaves completed FORK runs byte-identical (343 randomized runs, the calls of FORK's 36 tests).
- The second fix with its follow-ups changes completed runs only where -ln L is lower, on the data or in toys, apart
  from rounding below 1e-8 in toy fits, and by warnings. No other change was found in 10,760 data sets and 540
  command-line runs.
- The default 41-point grid of case I with 1000 toys: exit 0, 0 failed toys (FORK with 100 toys: exit 3, 14 failed).
- One old test changed: `Intervals.test_grid_edge_and_fit_on_bound` asserted exit 1 for this case; it now asserts the
  accepted fit.
- Sci-fix entry RESONANCE-POSITIVITY-BOUNDARY-MINIMUM (S2, C2 D2) and advisory SFA-2026-090 are drafts without a
  sign-off. S2: incomplete runs printed p-values and branches computed without the failed toys.
- Sci-fix entry RESONANCE-MISSED-GLOBAL-MINIMUM (proposed S1, C2 D2) and advisory SFA-2026-091: drafts, no sign-off. S1:
  a wrong interval with exit 0. Affected: 0.82.0, 0.83.0, 0.84.0, `interference-interval` and `interference-test`.
- The three entries were signed off by the maintainer on 2026-12-23, after these lines were written.
- Study result (VALIDATION HEPSTATS-FUP5-DOM8-COVERAGE): coverage PASS (34 of 34 results), whole runs fit-complete (0 of
  3640 with a failed fit), high-count check fits-agree. The near-bound limitation is reworded by the frozen decision
  rule; the capability grade is unchanged.

## Study
`studies/FUP5-DOM8/`, one script and three preregistrations; frozen only after the orchestrator's review.
| | `boundary_coverage` | `run_completeness` |
|---|---|---|
| Question | coverage at g_true; is the fit right | do the fits of whole default-grid runs give a result |
| Results | 17 truths x fc, cls (m = 34) | 7 truths x fc, cls (m = 14) |
| N | 2140 per truth, 1000 inner toys | 260 runs each, 1000 toys |
| Criterion | fc 0.935 to 0.965; cls >= 0.935; no failed fit check | at most 4 of 260 runs with a failed fit |
| Cost (login timing) | about 507 core-hours | about 441 core-hours |

Third file, `high_count_fit_check`: only the fit check, 200 data sets at each of five truths (1e7 events; `g_range`
+-100; 1e5 events with a nuisance), no coverage, minutes of computing. Any disagreement is a failure.

- Truths near the bound: the four of FUP4-DOM8; g = 1.5 in case I (a default grid value); two with a 1% background
  nuisance (K); one with a 1% signal nuisance (L). Beyond the excluded interval: J at 4.08 and 4.5, K at 4.08, the
  review model tf1 (T) at 4.76 and 4.825. Four far from the bound.
- Fit check: g_hat and t of the first 200 data sets of every truth against an independent minimizer in the script; one
  disagreement or failed data fit fails the study. Compared, left out by the grid and failed must add up to 200.
  More than 10 left out (5%): too few comparisons, no pass.
- A proven failure outranks missing data in all three verdicts; `inconclusive` comes only after the failures.
- The completeness verdict is "fit-complete", not "pass". `cls-unresolved` is no criterion there, because nearly every
  CLs run on data away from g = 0 has such values by design; its share is printed beside the verdict. In the coverage
  study the test is at g_true, where it is not expected; there it counts as a run without an estimate.
- A lost chunk is run again with the same indices and seeds, never replaced. `run_completeness` has 520 chunks of 7
  items, about 0.85 h each (`run_order` puts one run each of K and L into every chunk). Time limits come from a pilot
  (coverage chunk 0, completeness chunks 0 and 1); its items count, because their seeds and indices are the frozen
  ones.
- `run` refuses a status that does not start with FROZEN, and when the sha256 of the tool or a script
  differs from the preregistration. Hashed: every core file that the tool loads.
- Verdict classes: an undefined complete-run coverage, or fewer than 476 complete runs, is "no-estimate", never
  "coverage". Every item stays in the denominator. fc and cls are evaluated independently.
- Seeds 202697101-202697317, 202698101-202698307 and
  202698501-202698505 are free in all 114 local refs, and in the ceph repository: 445 commits
  of 890 worktrees and all refs, their uncommitted study files, and the job folders (text files below 3 MB).
- Exploratory toys and timing runs are disclosed in both files.

## Open issues
1. **Wide nuisances: warn only in this release (user, 2026-12-23).** g next to the bound is left out at nominal
   nuisances (table above); the tool warns (`excluded-g-reachable`) and does not test such g. A new grid rule needs toys
   generated at pulled nuisances, a change of the construction: separate later work.
2. **Earlier coverage studies used the old fit.** DOM-8 and FUP4-DOM8 results hold for the old statistic. Data and toys
   were treated alike, so this is not a coverage error by itself, but the corrected statistic is covered only by the
   FUP5-DOM8 study (passed). S_gp10 is the truth where this matters most.
3. The scan has finite steps, so a missed minimum is not excluded by proof (VALIDATION -FAR gives the range compared).
4. CLs runs on data far from g = 0 stay incomplete as `cls-unresolved` (documented, not a fit failure).
5. **Follow-up that needs a tool change:** the nuisance scan range of +-8 prior widths (third review); not changed now.
6. **Outer ends beside an interval excluded only at nominal nuisances** (fourth review): the outer end stops at that
   interval although the allowed region can continue into it, and no warning fires when the interval lies between two
   grid values. It follows from the declared nominal rule; the tool docstring should say so at its next change.

## Freeze
The orchestrator froze the three preregistrations on 2026-12-23 after four independent review rounds (7d500ed69,
9944cf9de, db2370c9f, 398eeeef6; the last two accepted). The merge of the study must use every chunk exactly once: the
list of chunk files is compared with the plan before `verdict`, because the outputs hold counts only.
