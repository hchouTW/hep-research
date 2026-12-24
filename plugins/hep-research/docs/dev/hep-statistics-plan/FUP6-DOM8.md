# FUP6-DOM8 Couplings excluded only at the nominal nuisances in `interference-interval`

- Spec: FUP5-DOM8 "Open issues" 1, 5 and 6
- Branch / FORK: hepstats/fup6-dom8-grid / 4cd864963 (after release 0.87.0)
- Second round: merged fix/toy-accept-rule (c71c1a3ac: p = (k + 1) / (n + 1), current main); the comparisons below are
  against that commit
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

- `_HeldModel` stands in for the model in such a run: for a tested g it puts the fitted nuisances into the generation
  point and draws the toys exactly there, with the builtin generator on a card whose nuisances are held. All other g,
  the background-only toys of CLs included, use the model itself.
- The conditional ensembles use it also at an allowed g where the core generator refuses (`_refused_points` asks the
  generator itself, so a g at which it converges is never touched). That happens when the best fit lies on the moving bound,
  or g is next to the nominal bound. `generation.tool_fit_g` lists every g with such toys, and the rows carry
  `theta_gen`. If the tool's fit does not converge either, the run fails as before (exit 1, `fit-converged`) and the
  evidence names the g.
- **Same generation point as the core rule intends?** Yes: the conditional best fit on the data within the allowed
  region. The core generator looks for the same minimum but starts at the nominal nuisances and knows only fixed bounds
  of a parameter, not the moving bound nu >= 0. In the 135 cases of the table below the point agrees with an
  independent minimizer to 2e-10 prior widths (-ln L to 4e-10); all 135 lie on the bound. On the bound a bin has nu = 0, so
  every toy has no event there.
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
- A g that needs a pull above 2 widths and whose fit fails is named in a second `excluded-g-reachable` warning and in
  `left_out_without_a_fit_g` of the evidence: t is unknown there. A g whose smallest pull alone gives t above the limit
  is not fitted and not named; it is excluded without a fit.
- CLs half-scans hold the new values in the order outward from g = 0; limits can lie beyond the nominal bound.

## Verification
`tests/skills/hep_statistics/test_resonance_pulled_grid.py` (13 tests, the grid rule, 149 s) and
`test_resonance_conditional_toys.py` (8 tests, the toys, 191 s). On fix/toy-accept-rule 10 and 7 of them fail by
assertion; the other 4 describe behavior that stays. Oracles: SciPy minimization of a hand-written likelihood (t to 2e-5,
generation point, also on the moving bound); the exact p-value of a one-bin model from sums and quadrature, at a g
excluded at the nominal nuisances and at an allowed g with the fit on the bound, where it is also 2 Phi(theta) in closed
form; the symmetric pair g and -g - r.
The first version was one module of 316 s. The exact p-value tests now generate toys at the tested g only, and two tests
of the grid use fewer toys where no assertion depends on them; no check was dropped.
Two old tests in `test_resonance_boundary_minimum.py` asserted the old rule:
- `test_warning_for_left_out_values_that_the_nuisances_reach`: its call with the nuisance now uses unconditional-prior,
  where the values are still left out; the assertions are the same.
- `test_an_end_of_g_range_beyond_the_bound_is_not_a_grid_value`: with the nuisance, g = 1.25 is now tested, so the largest
  tested g and the number left out are asserted as 1.25 and 1 instead of below 1.0 and 2.

Outputs against fix/toy-accept-rule, 560 random calls (generator seeds [20261224, i], i < 560; fc and cls, all
ensembles, 0 to 2 nuisances, `interference-test`):
| Runs | Before | Now |
|---|---|---|
| 459 | any result, failure or refusal | byte-identical |
| 95 | the old warning | new grid values tested; every old row and the exit code unchanged |
| 6 | exit 2, "no toy is generated" | a result: 4 exit 0, 2 exit 3 (incomplete); 3 of them also test new grid values |

No toy failed in the 101 runs that differ. No run is refused for a toy generator that does not converge any more. The two
runs of open issue 1 end in the same traceback on both sides and are among the 459. 40 plug-in runs are still
refused, as before, because the `--theta-gen` point gives a negative count at a grid value.

Runs refused at an allowed g_true (case J, conditional-fluctuated-aux, seed 202612244, 300 data sets per cell; "left" are
data sets where g_true is excluded at the nominal nuisances and the first rule applies):
| Nuisance width | g_true below the bound | left | refused before | refused now |
|---|---|---|---|---|
| 1% | 0.3 sigma_g | 101 | 68 | 0 |
| 1% | 1 sigma_g | 20 | 18 | 0 |
| 10% | 0.3 sigma_g | 129 | 48 | 0 |
| 10% | 1 sigma_g | 110 | 1 | 0 |

In each of the 135 the statistic on 20 toys converged for every toy. At the 705 g_true left to the core generator its point
agrees with the independent minimizer to 1.3e-6.

Exploratory coverage (not a coverage claim), all 612 data sets repeated: case J, 10% background nuisance,
conditional-fluctuated-aux, CL 0.95, g_true = 1.2319 (1 sigma_g below the bound), 200 toys, seeds 202612241 (data),
202612242 (fc), 202612243 (cls).
| Data sets | Number | fc covered | cls covered |
|---|---|---|---|
| all | 612 | 580 (0.948) | 579 (0.946) |
| g_true excluded at the nominal nuisances | 207 | 196 (0.947) | 195 (0.942) |
| all, if those 207 were not tested | 612 | 384 (0.627) | 384 (0.627) |

Binomial error 0.009 (0.016 for the 207). In the first round it was 577 and 577 (0.943) with four refused runs. These four
now have a result: two cover and two do not, in fc and in cls. The accept rule changes one more data set (fc, p = 0.050 to
0.0547). Every other p-value is the old one with k / n replaced by (k + 1) / (n + 1), so the toys are the same. No
failed toy or fit. In 4 of the 207 the pull needed is above 2 widths, all with t below 2.3. t agrees with the independent
minimizer of `boundary_limits.py` to 6e-9 in all 612. This repeat calls the same functions as the tool at g_true, not the
command line with a whole grid.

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
1. **`OverflowError` in the conditional fit of core (not changed, also at FORK; 2 of 560 random calls).** One bin with
   b = 90, 20% nuisance on the background, signal 30, 42 events observed, g = 1:
   ```
   in.json: {"background": [90.0], "observed": [42], "signal": [30.0], "interference": [0.0], "g_range": [-1.0, 1.0],
             "nuisances": [{"name": "k", "width": 0.2, "applies_to": "background"}]}
   resonance_search.py interference-interval --input in.json --construction fc --toys 2 --seed 1 --points 3 \
     --ensemble conditional-fixed-aux
   core/stats/model_spec.py:721 generator: th_gen = conditional(th, aux0)
   core/stats/model_spec.py:707 conditional: r = newton_fit(f, start)
   core/stats/fit_diagnostics.py:298 newton_fit: fz = f(z)
   core/stats/model_spec.py:705 f -> :679 nll -> :671 parts -> :624 expected
   core/stats/model_spec.py:482 code4_factor: return hi ** t
   OverflowError: (34, 'Numerical result out of range')
   ```
   Without the tool: `core/stats/toy_ensemble.py run-model --model card.json --ensemble conditional-fixed-aux --seed 1
   --toys 1` with a card of the same bin (background 90 with the 20% constrained-normalization, constant signal 30, 42
   observed) ends in the same line. The Newton fit tries theta = 107, 118, then 634345, and 1.2 ** 634345 overflows. Any
   binned-poisson card with a normalization nuisance and data far below the nominal expectation can meet it. The tool
   does not catch it: that would hide a fault that other users of the generator have as well.
2. Coverage of the new rule needs a preregistered study (the frozen FUP5 studies refuse to run with the changed tool).
   Proposal: case J and a signal nuisance, widths 1%, 5%, 10% and 20%, g_true at 0.3, 1 and 3 sigma_g below the bound and
   beyond the far end of the excluded interval; theta_true 0 and +-1; both conditional ensembles; one truth with a bin
   near 0 events; CL 0.95 and one truth at 0.99. A measured 0.12 s per toy (fc and cls, one nuisance, one core) gives
   about 71 core-hours per truth for 2140 data sets with 1000 toys: about 1000 core-hours for 14 truths. The
   `OverflowError` should be decided before the freeze: such runs give no result and count as not covering.
3. An excluded interval between two neighbouring grid values still splits branches and stops outer ends without a warning
   (now in the docstring).
4. The `reason` text of `expected-yield-positive` in the tool contract still says that g with a negative nu at the nominal
   nuisances is excluded; contracts were out of scope.
