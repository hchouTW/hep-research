# FUP6-DOM8 Couplings excluded only at the nominal nuisances in `interference-interval`

- Spec: FUP5-DOM8 "Open issues" 1, 5 and 6
- Branch / FORK: hepstats/fup6-dom8-grid / 4cd864963 (after release 0.87.0)
- Second round: merged fix/toy-accept-rule (c71c1a3ac: p = (k + 1) / (n + 1), current main)
- Third round, after an independent review of 8ec51b302: no grid value is left out silently any more; merged
  fix/code4-overflow (19d604422), and the output comparison below is against that commit
- Status: rule and tests done, two independent reviews answered; the preregistered coverage study ran on 2026-12-25: PASS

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
| conditional-fluctuated-aux, conditional-fixed-aux | the conditional best fit on the data | tested when that fit converges (KKT rule on the moving bound included), if a pull within 40 prior widths allows g |
| plug-in | `--theta-gen` | tested when the `--theta-gen` point gives every nu >= 0 there and the fit on the data converges, at any pull |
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
- No limit on t or on the pull, for fc and cls alike. Two earlier limits were wrong:
  - a pull of 2 widths: when the data pull the global fit too, t is small at a larger pull (twice in the first 306 data
    sets below, t = 0.01 and 2.23);
  - t above the chi2_2 quantile of `--cl` (rounds 1 and 2): the review showed that it drops g the construction accepts.
    With conditional-fixed-aux the auxiliary values of the toys stay at 0 while the toys are generated at theta, so
    each t holds about theta^2 and is not chi2 distributed: one bin with b = 1000, S = 100, I = -700, 8% nuisance, 50
    events, g = 3.5 has t = 9.9 and an exact p of 0.42. In CLs a p_s+b below alpha is divided by CLb: in the two-bin
    example of the tests t = 9.28 (quantile 9.21 at CL 0.99) and CLs is about 0.02.
  For fc with conditional-fluctuated-aux the chi2_2 limit would only be an asymptotic argument. It was dropped there as
  well, to have one rule, although it costs run time (below).
- The 40 widths are a numerical cap (`MAX_PULL`) on whether a pull can allow g, not a statement about the data. The fit
  itself can go further: the review saw fitted pulls up to 110 widths, equal to an independent minimizer.
- What is not tested: an excluded interval without a tested value stays as it was. In one with tested values, every run
  of untested grid values is an untested interval (`grid.untested_g`). `_branches`, `_outer` and `_grid_warning` use these
  intervals, so a branch can run through the nominal bound but not across an untested grid value.
- New fields, only in such runs: `excluded_at_nominal` and `theta_gen` in the row, `grid.tested_at_pulled_nuisances`,
  `grid.untested_g`, `generation.excluded_at_nominal`, `tested_at_pulled_nuisances_g` in the evidence of
  `expected-yield-positive`, with a note that these g can be accepted. `positivity.excluded_g` stays nominal. A physical
  region that overlaps the nominal interval is still refused.
- Every grid value that is excluded at the nominal nuisances and not tested is named in the warning
  `excluded-g-reachable` with its reason: `no-fit`, `theta-gen`, `pull-cap` or `prior-draws`. The evidence holds all of
  them in `left_out_but_reachable_g`, by reason (a list before; `prior_widths` is gone).
- A CLs limit (observed or expected) that is interpolated between two grid values with an interval of untested g between
  them is named in `cls_limits.interpolated_across_untested_g` and in the warning `limit-across-untested-g`, also without
  nuisances. Its value does not change.
- CLs half-scans hold the new values in the order outward from g = 0; limits can lie beyond the nominal bound.

## Verification
In `tests/skills/hep_statistics/`:
| Module | Tests | Time | Fail by assertion |
|---|---|---|---|
| `test_resonance_pulled_grid.py` (grid, branches, warnings) | 12 | 168 s | 5 on 8ec51b302 |
| `test_resonance_conditional_toys.py` (generation points, refused runs) | 8 | 169 s | 7 on fix/toy-accept-rule (round 2) |
| `test_resonance_large_pulls.py` (the reviewed cases, two nuisances) | 7 | 150 s | 6 on 8ec51b302 |

Oracles: SciPy minimization of a hand-written likelihood (t to 2e-5, generation point, also on the moving bound, and with a
background and a signal nuisance); exact p-values of one-bin models by sums and quadrature for fluctuated and fixed
auxiliary values and plug-in; exact p_s+b and CLb of a two-bin model; the symmetric pair g and -g - r. In the background
and signal case both versions pass: it guards the code, it does not show a fault. The mutants `most =` and `sg = 1` in the
reach of the nuisances, toys with moved auxiliary values, and an empty list of untested intervals each fail a test.
Two old tests in `test_resonance_boundary_minimum.py` asserted the old rule:
- `test_warning_for_left_out_values_that_the_nuisances_reach`: its call with the nuisance now uses unconditional-prior,
  where the values are still left out; all of them are named now, not only those within 2 widths, and by reason.
- `test_an_end_of_g_range_beyond_the_bound_is_not_a_grid_value`: with the nuisance, g = 1.25 and the end g = 2 are now
  tested, so the largest tested g and the number left out are 2 and 0 instead of below 1.0 and 2.

Outputs against 19d604422, 560 random calls (generator seeds [20261224, i], i < 560; fc and cls, all ensembles, 0 to 2
nuisances, `interference-test`):

| Runs | What differs |
|---|---|
| 322 | nothing (byte-identical) |
| 182 | more tested grid values; 13 of them also name g beyond the cap, 2 name g that the plug-in point does not allow; 6 were refused before ("no toy is generated") and now have a result |
| 52 | warning or evidence only: g named as left out (51), or the evidence of a refused run (1) |
| 4 | limit across untested g named (2; a third run is in the row above), or the g_range end of a plug-in run now marked (2) |

No row that was given before changed in g, p, CLs or acceptance, no toy failed in the runs that differ, and every fit at an
excluded g converged, up to a pull of 37 widths. Against 8ec51b302, 342 more grid values are tested, and 113 of them are
accepted (with 12 toys per grid value, where fc at CL 0.95 cannot reject). 40 plug-in runs are still refused, as before,
because the `--theta-gen` point gives a negative count at a grid value that is allowed at the nominal nuisances or at an
end of g_range.

CPU time in s, fc, conditional-fluctuated-aux, case J, 41 points, 20 toys per grid value:
| Nuisance | 19d604422 | 8ec51b302 | now | grid values tested: 19d604422, 8ec51b302, now |
|---|---|---|---|---|
| 10% background | 18 | 34 | 76 | 26, 32, 42 |
| 1% background | 17 | 20 | 78 | 26, 27, 42 |
| 20% signal | 28 | 60 | 60 | 26, 42, 42 |
| 10% background and 5% signal | 34 | 91 | 103 | 26, 40, 42 |

The added grid values cost up to 6 times as much per toy as the others (1% case). The review found the reason: the ordinary starts
of the global toy fit begin at the nominal nuisances and stall on the moving bound, so the full search runs (10 descents
instead of 1); it ends in the right minimum.
With 1000 toys the 1% case would take about an hour instead of 15 minutes on one core.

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
minimizer of `boundary_limits.py` to 6e-9 in all 612. The third round changes none of the 612: g_true was tested in all of
them before, and the toys at a given g are the same (10 repeated with the final code, among them the 4 above 2 widths and
the 4 formerly refused: identical). This repeat calls the same functions as the tool at g_true, not the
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

## Study
`studies/FUP6-DOM8/`: `grid_rule_coverage.prereg.json` (FROZEN 2026-12-25, before any study data),
`grid_rule_coverage.py` (run, verdict), `grid_rule_coverage.sbatch`. Approved by the user on 2026-12-24 with 399 toys and
at most 600 core-hours.
- 14 truths x fc, cls; 2140 data sets each. g_true is taken through the functions of the tool in the order of
  `interference_interval`; 70 whole command-line runs per construction check that the printed set agrees with that decision.
- Eleven truths draw the auxiliary measurement with the counts (conditional-fluctuated-aux). The pull of the truth is
  standard normal there; theta_true = +-1 only makes the true background 10% higher or 20% lower. Three truths keep the
  auxiliary value at 0 (conditional-fixed-aux, coverage given that value, true pull +1, -1 and +3); only these test a
  shifted nuisance.
- Lower limits only, on exact binomial counts: 2002 of 2140 at CL 0.95 and 2104 of 2140 at CL 0.99 per truth and method;
  for the sums over truths at CL 0.95 fc needs 26335 of 27820 (13 truths) and cls 22276 of 23540 (11 truths). Family-wise
  error rate at most 0.047, without the two checks that allow no failure (fits, whole-grid runs).
- `control` and `empty_bin` are not in the cls sum: CLb is about 0.61 and 0.41 at the 95% point of t, so CLs overcovers
  there by design (about 0.975 and 0.9975) and would hide undercoverage elsewhere. Their per-truth cls tests can hardly
  fail. Changed before the freeze, after the independent review, from the design and draws at other seeds.
- Power: a single truth detects a coverage of 0.94 with probability 0.18 and 0.93 with 0.83. The sums detect 0.945 with
  0.88 (fc) and 0.81 (cls) and 0.94 with 1.0, as the mean coverage over the truths of the sum; a loss at one truth
  alone is mostly not seen there. At the 12 other truths CLb is 1 and the cls rule is the fc rule with other toys, so cls is
  no independent construction there.
- Covered means that g_true is in the allowed set, not that a whole run ends ok: CLs runs often end incomplete because
  CLs is unresolved at other grid values.
- Everything without an answer at g_true, an unresolved CLs or an exception included, is not covered. The fits of the
  first 100 data sets of every truth are compared with the independent minimizer of FUP5-DOM8.
- One JSON line per item, continued after a kill; the lines do not depend on the split into tasks.
- Exploratory shares, times and coverage of every truth are in the preregistration.

### Result (2026-12-25)
**PASS**, by the frozen script, run once after all 570 tasks had ended. fc 26460 of 27820 (0.9511), cls 22371 of 23540
(0.9503). Lowest: cls at `fixed_up1_near1`, 2007 of 2140 (0.938, needs 2002). Table and reading: VALIDATION
HEPSTATS-FUP6-DOM8-COVERAGE; output: `grid_rule_coverage.result.json`.

## Open issues
1. Closed: the preregistered study of the new rule passed (section Study, Result). Not studied: plug-in at these g, several
   nuisances, widths above 20%, pulls above 3.
2. An excluded interval between two neighbouring grid values still splits branches and stops outer ends without a warning
   (now in the docstring).
3. The `reason` text of `expected-yield-positive` in the tool contract still says that g with a negative nu at the nominal
   nuisances is excluded; contracts were out of scope.

## Independent review
Two rounds by a reviewer who did not write the code. Round 1 (8ec51b302): fits, toys and unchanged runs right; the chi2_2
limit dropped accepted g for fixed auxiliary values, in CLs and for plug-in. Round 2 (672507302): these are fixed, no fault
in fits or toys (599 rows, 463 of them above 5 widths, against SciPy); four reporting findings, fixed afterwards: a CLs limit next to
an unresolved value is named in `limit-across-untested-g`, the warning `tested-beyond-nominal-bound`, the wording of the
40-width cap, and an end of g_range that is on the bound to rounding. After these, 108 new random runs against 672507302:
71 identical, 37 with changed warnings or limit evidence only, no row, exit code or limit changed.
