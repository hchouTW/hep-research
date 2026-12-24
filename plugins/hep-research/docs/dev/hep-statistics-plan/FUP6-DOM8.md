# FUP6-DOM8 Couplings excluded only at the nominal nuisances in `interference-interval`

- Spec: FUP5-DOM8 "Open issues" 1, 5 and 6
- Branch / FORK: hepstats/fup6-dom8-grid / 4cd864963 (after release 0.87.0)
- Status: rule, tests and exploratory numbers done on the branch; no review, no preregistered coverage study, not merged

## Current state check
The expected counts are nu_k = b_k F_b + (g^2 S_k + g I_k) F_s. At FORK every grid value of g with a negative nu_k at the
nominal nuisances was left out, with a warning when a pull within 2 prior widths allows it.

What the engine does for the generation point (run at FORK, case J, 10% background nuisance):
- `core/stats/intervals.py` `_theta_gen` always hands over the nominal nuisances with the tested g; the conditional fit
  is made inside the generator of `model_spec.py`, which starts at that point.
- At a left-out g `run_model` refuses before that (`theta-inside-domain`: -ln L is infinite at the nominal nuisances),
  and the generator alone does not converge from there ("no toy is generated").
- Started at the tool's own conditional best fit, the generator returns the same point to 1e-10.
- A fit on the moving bound (no event in the bin that reaches 0) is refused by the generator from any start.

## Design
All in `skills/hep-statistics/scripts/resonance_search.py`; `core/` and the contracts are unchanged.
| Ensemble | Toys are generated at | Rule for a g excluded at the nominal nuisances |
|---|---|---|
| conditional-fluctuated-aux, conditional-fixed-aux | the conditional best fit on the data | tested when that fit converges (KKT rule on the moving bound included) and a pull within 2 widths allows g, or t <= the chi2_2 quantile of `--cl` |
| plug-in | `--theta-gen` | tested when a pull within 2 widths allows g, the `--theta-gen` point gives every nu >= 0 there, and the fit on the data converges |
| unconditional-prior | nuisances drawn from the prior | not tested, as before: half of the draws or more give a negative nu, which the generator would set to 0. A prior cut at nu >= 0 is another ensemble and needs a change in core |

- `_PulledModel` stands in for the model in such a run: for a tested g it puts the fitted nuisances into the generation
  point and draws the toys exactly there, with the builtin generator on a card whose nuisances are held. All other g,
  the background-only toys of CLs included, use the model itself.
- Limit of the test. A width limit alone is wrong: when the data pull the global fit too, t is small at a pull above 2
  widths. In the first 306 data sets below this happened twice (t = 0.01 and 2.23), so a first version with a fixed
  width was dropped. The family b + h S + g I has two free amplitudes, so t is asymptotically at most chi2_2 distributed
  and a g above its quantile is rejected in any case. g that need a pull with t certainly above it are not fitted
  (`_pull_limit`).
- What is not tested: an excluded interval without a tested value stays as it was. In one with tested values, every run
  of untested grid values is an untested interval (`grid.untested_g`). `_branches`, `_outer` and `_grid_warning` use these
  intervals, so a branch can run through the nominal bound but not across an untested grid value.
- New fields, only in such runs: `excluded_at_nominal` and `theta_gen` in the row, `grid.tested_at_pulled_nuisances`,
  `grid.untested_g`, `generation.excluded_at_nominal`, `tested_at_pulled_nuisances_g` in the evidence of
  `expected-yield-positive`. `positivity.excluded_g` stays nominal. The warning names only values within 2 widths that are
  still left out. A physical region that overlaps the nominal interval is still refused.
- CLs half-scans hold the new values in the order outward from g = 0; limits can lie beyond the nominal bound.

## Verification
`tests/skills/hep_statistics/test_resonance_pulled_grid.py`, 15 tests; 12 fail at FORK by assertion, 3 describe behavior that
stays. Oracles: SciPy minimization of a hand-written likelihood (t to 2e-5, generation point, also on the moving bound);
the exact p-value of a one-bin model from sums and quadrature; the symmetric pair g and -g - r.
Two old tests in `test_resonance_boundary_minimum.py` asserted the old rule:
- `test_warning_for_left_out_values_that_the_nuisances_reach`: its call with the nuisance now uses unconditional-prior,
  where the values are still left out; the assertions are the same.
- `test_an_end_of_g_range_beyond_the_bound_is_not_a_grid_value`: with the nuisance, g = 1.25 is now tested, so the largest
  tested g and the number left out are asserted as 1.25 and 1 instead of below 1.0 and 2.

Outputs against FORK, 560 random calls (generator seeds [20261224, i], i < 560; fc and cls, all ensembles, 0 to 2
nuisances, `interference-test`): 465 byte-identical, among them every run where FORK gave no warning. The other 95 had
the warning at FORK and test new values. In all 95 the old rows are unchanged, the exit code is the same and no toy failed.

Exploratory coverage (not a coverage claim): case J, 10% background nuisance, conditional-fluctuated-aux, CL 0.95, g_true
= 1.2319 (1 sigma_g below the bound), 200 toys, seeds 202612241 (data), 202612242 (fc), 202612243 (cls).
| 612 data sets | Data sets | fc covered | cls covered |
|---|---|---|---|
| new rule, all | 612 | 577 (0.943) | 577 (0.943) |
| g_true excluded at the nominal nuisances | 207 | 196 (0.947) | 195 (0.942) |
| old rule (those 207 cannot cover) | 612 | 381 (0.623) | 382 (0.624) |

Binomial error 0.009. Four runs gave no result and count as not covering (open issue 1); without them 577 of 608 = 0.949.
No failed toy or fit. In 4 of the 207 the pull needed is above 2 widths, all with t below 2.3. t agrees with the
independent minimizer of `boundary_limits.py` to 6e-9 in all 612. Data sets 0 to 305 ran on the draft with the fixed width,
which tests g_true in the same way (the two that differ in the rule were repeated with the final code).

## Nuisance scan range of +-8 widths (FUP5 open issue 5): not changed
+-16 (65 values) and +-24 (97 values) at the same step, against +-8:
| Data | Fits | Different results | Largest change of -ln L | Time per fit at 8, 16, 24 |
|---|---|---|---|---|
| ordinary (seed 77001) | 395 | 8 and 8 | below 1e-6 | 129, 130, 131 ms |
| background scaled by 0.2 to 4 (seed 77002) | 400 | 0 | 0 | 20, 20, 20 ms |
| every bin scaled at random (seed 77003) | 1499 | 1 and 1 | 1e-12 | 20, 20, 20 ms |

(Times on a loaded node.) It is cheap, but it changes ordinary results in the last digits, and none of the 1899 fits to
data that exclude the model found a deeper minimum with it. The missed minimum of the third FUP5 review was not reproduced
here, so a benefit is not shown.

## Open issues
1. **Runs refused since 0.87.0 at an allowed g (found here, not fixed).** When the conditional best fit at an allowed grid
   value lies on the moving bound, or g is within about 1e-5 of the nominal bound, the core generator does not converge
   and the whole run ends exit 2 ("conditional nuisances: the fit within the bounds did not converge ... no toy is
   generated"). Before 96a1c39c1 (BUILTIN-CONDITIONAL-TOYS) the toys came from the point where the fit stopped. Case J at
   an allowed g_true, 300 data sets each, seed 202612244: 68 refused at 0.3 sigma_g and 18 at 1 sigma_g below the bound
   (1% nuisance); 48 and 1 (10% nuisance). The tool can avoid it by giving `_PulledModel` these g as well. It was left
   because runs without a new grid value had to stay byte-identical.
2. An `OverflowError` traceback in the same core fit (`code4_factor`), 2 of 560 random calls, also at FORK.
3. Coverage of the new rule needs a preregistered study (the frozen FUP5 studies refuse to run with the changed tool).
   Proposal: case J and a signal nuisance, widths 1%, 5%, 10% and 20%, g_true at 0.3, 1 and 3 sigma_g below the bound and
   beyond the far end of the excluded interval; theta_true 0 and +-1; both conditional ensembles; one truth with a bin
   near 0 events; CL 0.95 and one truth at 0.99. A measured 0.12 s per toy (fc and cls, one nuisance, one core) gives
   about 71 core-hours per truth for 2140 data sets with 1000 toys: about 1000 core-hours for 14 truths. Issue 1 should
   be decided before the freeze, because its refused runs count as not covering.
4. An excluded interval between two neighbouring grid values still splits branches and stops outer ends without a warning
   (now in the docstring).
5. A g with a pull above 2 widths whose fit does not converge is left out without a warning.
6. The `reason` text of `expected-yield-positive` in the tool contract still says that g with a negative nu at the nominal
   nuisances is excluded; contracts were out of scope.
