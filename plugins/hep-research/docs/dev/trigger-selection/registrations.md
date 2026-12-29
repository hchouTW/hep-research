# Values registered in T0

Registered 2026-12-25, before any gate run, on the numbers in `evidence/results/*.json` (`evidence/README.md` maps each
quoted number of the task to its script). No threshold of the task is changed. Where the task leaves a value open, or
its value does not reach the power or false-fail the task states, the stricter value below is registered:

| Gate | Task text | Registered | Reason |
|---|---|---|---|
| C1 | prescales not specified | check (1): coherent prescales with one common d and overlapping paths. Two **additional** checks: independent prescales, overlapping paths, own interval | with independent prescales an event that fires m paths has the weight 1/(1 - (1 - 1/d)^m); the interval of check (1) then fails correct code in 0.17 to 1.03 % of runs |
| C1 | "each toy with N_eff >= 1000" | read as an expectation: the expected Kish N_eff is at least 1000 | the N_eff of a single toy fluctuates; this is a reading of the text, not a stricter value |
| C1 | exact enumeration: cases not listed | five kinds of cases listed below | the toys cannot see unequal prescales or several output streams |
| C1 | at least 10 heavy events per toy | 25 | power for the bandwidth 0.63 with 10, 0.992 with 25 |
| C2 | unequal channels: one order of rates and widths | one more 3-of-4 point with the widths in the same order as the rates, at 0.1 | without it the first-hit formula with the mean width for every channel passes |
| C2 | result of the tool's own simulation not tested | compared with the reference at three points, within 4 sigma | a wrong `--simulate` passes everything else |
| C2 | counting rule not named | first hit opens the window, consumed hits reset; `coincidence_logic.py` states its rule | quoted corrections fit this rule |
| C2 | false-fail not stated; sigma_sim not defined | sigma_sim from the scatter of blocks; at most two correlation-model comparisons; whole gate 0.74 % | 1/sqrt(coincidences) is 5.6 times too small for clustered coincidences |
| C3 | one toy design | a second design whose plateau is not reached inside the range, and a third with a Gompertz truth | the first design cannot see the asymptote used as plateau value |
| C3 | plateau = maximum over the range | a fourth design with a falling edge | a tool that takes the value at the upper end of the range passes the other three |
| C3 | combination in quadrature tested only by a one-sided coverage limit | the fitted threshold and the combined interval are compared per toy, too | a linear sum covers more often and passes the coverage limit |
| C3 | shape spread not compared per toy | compared on all 600 toys within 1e-3 standard errors | the coverage clause also passes wrong definitions |
| C3 | tolerance 1e-3 "sigma" | standard error of the threshold | with the turn-on width only 128 of 200 toys reject a Hessian interval |
| C3 | "shape spread" not defined | largest deviation of the logistic and Gompertz fits from the error-function fit | the only definition tried that leaves the clause a content |
| C4 | limit written as 0.935 | the exact 0.95 - 3 sqrt(0.95*0.05/2000) = 0.93538: at least 1871 of 2000 toys | the stricter reading |
| C2 | simulation gate called an inner function (T1, review round 1) | it now judges the report of the `accidentals` command, with the new seed 7208; the run with seed 7203 had passed | points, hits and the 4 sigma limit are unchanged |
| C4 | shift clause too long for one module (T1) | 2 x 1000 toys of one stream (seed 7207); a half with at most 10 misses passes, otherwise both halves are run (the other one decides by the critical distance, with the same number of misses, 3 and 3, on the gate toys, and faster) and the sum is judged against 20 | passes exactly when the registered clause (at least 1980 of 2000) holds |
| C5 | power 0.999 at 0.20 | 0.21 on half of the bins | 0.20 gives 0.9988 |
| C6 | false-fail shown on 1e4 runs | 1e5 runs, N(1 - eps) >= 100 | 1e4 runs cannot show 0.2 % |
| C6 | number of signal probes not specified | fixed number S; the background counts are Poisson | the formula of section 6 is exact to first order for both; Poisson adds 0.3 % to the variance at S = 1000 |
| C6 | formula tested only by toys without pass background, weights or a fitted background | **stricter:** the predicted sigma equals the closed form to 1e-12 at seven more points | the toy checks pass a tool without the pass background, the Kish factor or the fitted variance |
| C6 | "maximum integer prescale" not tested | **stricter:** nine cases with an exact integer; d + 1 must miss the target | a smaller prescale than allowed meets the target and passes everything else |
| E3 | 5.4 sigma per test | 5.58 sigma per test | two tests at 5.4 fail correct code in up to 1.6 % |

P1 was not registered in T0; it is registered in T2, in the last section. The reference kernel reads the events in blocks of 65,536 and takes 40 ms on the login
node (25.7 ms quoted for another machine), so 1e4 evaluations at kernel speed take 6.7 minutes against the limit of 10.
Without blocks it took 69 ms; the sums agree to 4e-16. At the allowed 2 times the kernel the run would take
13.5 minutes there, so on such a machine the 10-minute limit is the stricter one. The kernel is timed on a compute node in
T2, before the optimizer is judged.

## C1: weights, sizes, acceptance regions

- **N_eff.** The expected Kish N_eff of the OR is at least 1000, for the rate weights w and for u = w*size alike.
- **Size distribution.** Gamma with shape 4 and mean 1 (kurtosis 4.5, E[size^2] = 1.25), independent of the weight in the
  six checks of the task. In the two checks with independent prescales the mean size depends on the number of fired paths,
  as the weight does (table below); given that number, size and weight are independent.
  Cap: kurtosis at most 5, all sizes of a check together. A log-normal with sigma = 1 is excluded.
- **Weights.** (1) prescales, coherent and, in two additional checks, independent (below); (2) Exp(1);
  (3) enhanced bias: weight 1, plus weight 300 with a
  probability that gives **25** expected heavy events per toy. The task's minimum of 10 meets its power statement for
  the rate, but not for the bandwidth, because the sizes widen the heavy-event sum (power 0.63).
- **Acceptance.** |mean pull| <= 0.11 and the variance ratio inside the interval below. The limits are the 0.05 % and
  99.95 % quantiles (0.02 % and 99.98 % for the two additional checks), from a numerical inversion of the characteristic
  function of the compound Poisson sum; their numerical error is below 1e-6. The false-fail is that of the two parts
  together, from 4e6 simulated checks (1e6 for the bandwidth with enhanced bias); its error is at most 0.004 %.
- Toys per check: 1000; **1200** for the two additional checks.

| Check | Accepted per toy | Heavy per toy | s | Variance-ratio interval | False-fail | Power, variance 5 % low | 5 % high |
|---|---|---|---|---|---|---|---|
| rate, coherent prescales | 1000 | - | 0.10 % | 0.99671 to 1.00329 | 0.098 % | 1.000 | 1.000 |
| bandwidth, coherent prescales | 1251 | - | 0.13 % | 0.99574 to 1.00427 | 0.122 % | 1.000 | 1.000 |
| rate, Exp(1) weights | 2000 | - | 0.17 % | 0.99431 to 1.00571 | 0.127 % | 1.000 | 1.000 |
| bandwidth, Exp(1) weights | 2501 | - | 0.22 % | 0.99265 to 1.00742 | 0.133 % | 1.000 | 1.000 |
| rate, enhanced bias | 46099 | 25 of weight 300 | 0.62 % | 0.97967 to 1.02046 | 0.104 % | 1.000 | 1.000 |
| bandwidth, enhanced bias | 46099 | 25 of weight 300 | 0.90 % | 0.97068 to 1.02978 | 0.124 % | 0.992 | 0.984 |
| rate, independent prescales (additional) | 1179.5 | - | 0.11 % | 0.99616 to 1.00385 | 0.043 % | 1.000 | 1.000 |
| bandwidth, independent prescales (additional) | 1372.2 | - | 0.13 % | 0.99529 to 1.00472 | 0.043 % | 1.000 | 1.000 |

Sum of the six checks of the task: 0.71 %. **All eight: 0.79 %**, under the 0.9 % of the task. To make room, the two
additional checks have 0.02 % per side and 1200 toys; at 0.05 % per side and 1000 toys they would add about 0.25 %, and the
sum would be about 0.96 %. Power against a 0.2 sigma bias: 0.998, and 0.999 for the two additional checks.

**Prescales.** Three paths, one prescale d = 10 for each. Of the events that fire, 50 % fire one path, 30 % two, 20 % three.

- *Coherent* (all fired paths of an event are kept or dropped together): every accepted event has the weight d exactly,
  whatever it fired. 1000 (rate) and 1251 (bandwidth) accepted events per toy are expected.
- *Independent* (one random decision per path): the weight is 1/(1 - (1 - 1/d)^m).

| Paths fired, m | Weight | Mean size | Accepted per toy, rate | Accepted per toy, bandwidth |
|---|---|---|---|---|
| 1 | 10 | 0.9 | 365.9 | 425.6 |
| 2 | 5.2632 | 1.05 | 417.1 | 485.2 |
| 3 | 3.6900 | 1.175 | 396.6 | 461.4 |

  That is 7317 (rate) and 8513 (bandwidth) generated events per toy that fire, and N_eff = 1000. The mean size depends on
  m, so that a bandwidth built from an average size fails; the kurtosis of all sizes together is 4.86.
- The number of generated events is Poisson, at least 5 % of them are accepted, and the live time differs from 1 s.
  Otherwise a binomial variance, or a missing live time, would pass.
- The interval of the coherent checks must not be used for independent prescales: correct code would fail in 0.17 %
  (10 % of the events fire two paths), 0.37 % (30 %), 0.58 % (50 %) and 1.03 % (30 % fire three paths) of runs.
  Any other mixture of weights needs `variance_interval` in `evidence/rate_gate_design.py`, before the run.

**Exact enumeration (1e-12).** The task asks for enumerated cases without listing them. Registered: OR, unique and
per-path rate and bandwidth for (a) d = 1, (b) independent prescales 2, 5 and 10, (c) coherent prescales 2, 5 and 10,
where the smallest fired d is the weight, (d) an event written to two output streams, counted once in each, (e) a path that
is switched off.

**Wrong implementations.** Distance of the expected result beyond the acceptance limit, in standard deviations of the check
(largest over the checks). 3 or more means a power above 0.998.

| Wrong implementation | Caught by | Distance |
|---|---|---|
| sum of the path rates instead of the OR | all four prescale checks | 534 |
| weight d for every event with independent prescales | the two independent checks **only** | 501 |
| weight d/m, the first order in 1/d | all four prescale checks | 34 in the weakest |
| formula of independent prescales for coherent ones | the two coherent checks only | 633 |
| prescales ignored; only events that fire one path | all four prescale checks | > 500 |
| weights ignored; variance = sum of w or number of events | all eight | > 400 |
| variance (sum w)^2/N | all but the coherent rate, where it is right | 161 or more |
| large weights cut at 100 | the two enhanced-bias checks only | 1064 |
| variance without the spread of the sizes | the four bandwidth checks | 24 or more |
| binomial variance with 5 % accepted | seven checks | 49 |
| bandwidth = rate x mean size, of all or of the accepted events | bandwidth with independent prescales **only** | 49; 109 |
| unequal prescales handled as equal; streams not counted separately | enumeration (b), (c), (d) only | exact |
| variance times N/(N - 1) | none; 0.1 % is harmless | - |

Open: `trigger_rate.py` must be run with exactly the registered generators.

## C2: accidental rates

- **Simulation error.** sigma_sim is the scatter of 400 equal blocks of hits, not 1/sqrt(coincidences). The two agree
  where coincidences are independent (true scatter / sigma_sim 0.96 to 1.07 +- 0.04 on nine points, down to 20
  coincidences). For the busy fast channel under pulse-overlap about 30 coincidences share one slow gate:
  true scatter / sigma_sim is 1.01 +- 0.04, against 5.6 for 1/sqrt(coincidences).
  **Clustered k = 3 is covered:** 3-of-4 with one busy channel (100 Hz, 10 us) and three slow ones with unequal
  rates and gates (0.1, 0.2, 0.3 Hz; 0.3, 0.3, 0.2 s) gives 1.04 +- 0.04, against 4.5 (400 runs).
- **Grid.** 32 points per rule: 26 with equal channels, 2-of-2 with rates and widths spread by 10 in both orders, 3-of-4
  at validity 0.05 and 0.1 with the widths in the opposite order to the rates and at 0.1 in the same order, and the busy fast
  channel. The task lists the last one under "both window conventions": under
  pulse-overlap (validity 0.004) it tests the accuracy bound, and the validity flag must be set to valid; under
  first-hit-window (validity 30) the bound says nothing, and only the flag (invalid) is tested. The busy channel runs to the
  cap of 5e7 hits, sigma_sim = 1.5 %.
- **False-fail of the accidental-rate gate**, |delta| <= 2 v + 3 sigma_sim at every point, from the exact deviations (for
  first-hit-window with k = 3 from runs with 4e5 coincidences, or 1e8 hits, moved by 2 errors to the bad side):

| Rule | Points with an accuracy test | False-fail, sum over points | Largest point |
|---|---|---|---|
| first hit, reset (registered) | 31 | 0.038 % | 0.015 % |
| first hit, fixed window | 31 | 0.046 % | 0.012 % |
| pulse-overlap | 32 | 0.051 % | 0.048 % |
| all three | 94 | 0.135 % | |

- **Flags and bound.** At every point the validity flag must be right (valid for v <= 0.01, with a relative margin of 1e-9
  for rounding), and the bound the tool reports must equal 2 v to 1e-12.
- **The tool's own simulation**, |tool/reference - 1| <= 4 sigma, at three points per rule: 2-of-16 at 0.1 (2.5e7 hits), 3-of-4
  with spread 10 in the same order at 0.1 (5e7) and the busy fast channel (5e7). The reference is `exact_rate`; for
  first-hit with reset at k = 3 it is a run of the same length. sigma
  combines the block scatter of the reference at the tool's number of hits with the error of that reference run; it is not
  the error the tool states. False-fail 0.0075 % per comparison, 0.07 % for nine.
- **Efficiency clause.** The exact k-of-n comparison (1e-12) cannot fail by chance. One case has unequal channels (0.99,
  0.95, 0.9, 0.8; 3-of-4: 0.96417), otherwise the mean efficiency for every channel passes. The correlation model is
  compared with at least 1e6 trials at a common loss of 1 %. Each comparison of the correlation
  model within 3 sigma_sim fails correct code in 0.27 %. Registered: **at most two** such comparisons.
- **Whole C2 gate:** at most 0.14 % + 0.54 % + 0.07 % = **0.74 %**, even when all three rules are run.
- **Wrong implementations.** Distance beyond the bound at the best point, in sigma_sim (3 or more: power above 0.998):

| Wrong implementation | Caught by | Pulse-overlap | First hit (reset) |
|---|---|---|---|
| no C(n,k) | grid, every point with n > k (23; corrected in T1, 28 was a miscount, no limit depends on it) | 136 | 133 |
| ordered subsets, n!/(n-k)! | grid, every point | 97 | 93 |
| no factor k | grid, every point | 72 | 68 |
| other window convention | 3-of-4 unequal, 3 points | 58 | 29 |
| widths in the wrong channel order | 3-of-4 unequal, 3 points | 58 | 24 |
| largest width for every channel | unequal points | 105 | 57 |
| mean rate for every channel | unequal points | 87 | 87 |
| mean width for every channel | 3-of-4 unequal; first hit: **only** the new point in the same order | 53 | 30 |
| `--simulate`: leading-order formula returned | simulation | 140 | 1928 |
| `--simulate`: other window convention | simulation | 75 | 1938 |
| `--simulate`: mean width for every channel | simulation | 63 | 39 |
| `--simulate`: other counting rule than stated | simulation, 2-of-16 only | - | 5 |
| `--simulate`: hits not consumed; hits of one channel counted as distinct | simulation | - | 126; 685 |
| validity variable of the other convention; k instead of n; limit 0.02 | flag, at 1 or 2; 16; 10 points | exact | exact |
| exactly k instead of at least k; mean efficiency for unequal channels | exact k-of-n comparison | exact | exact |
| correlation ignored, 1 % common loss | correlation comparison, 1e6 trials | 65 | 65 |

  Not distinguished: reset against fixed window in the analytic formula, because both have the same leading order. The
  tool states its rule, and the 2-of-16 simulation separates the two.
- Seed of the committed grid: 46 (child seeds in the result file). The gate run uses new seeds and records them.

## C3: turn-on fit

- **Design.** 30 equal bins on 0-60, efficiency at bin centres, 500 events per bin, A = 0.97, mu = 30, sigma = 5,
  error function. Plateau value: the curve at x = 60. Bounds 0 < A <= 1, sigma > 0; efficiency clipped to
  [1e-12, 1 - 1e-12]. Threshold at 0.99 of the plateau value (truth 41.63).
- **c_ref** = 0.6718 +- 0.0074 (4000 toys, seed 403, zero root failures). Cross-check with 1e5 toys: 0.6809 +- 0.0015.
  Gate |c - c_ref| <= 0.0423, that is 0.629 to 0.714. False-fail 0.1 % by construction; given the 1e5-toy value it is
  0.07 %. Stop rule: upper 99 % bound 0.691, no stop. Power 1.000 against coverage 0.843 and 0.520.
  Recommendation: also record the 1e5-toy value; it costs seconds.
- **Deterministic clause.** Four designs of 200 toys, all on 0-60 with 500 events per bin. On every toy the fitted threshold,
  the two interval endpoints and, in designs A to C, **the shape spread and the combined interval** (statistical and spread
  in quadrature, on each side) agree with the reference within 1e-3 times the **standard error of the threshold**. In
  design D the fitted position and width of the falling edge agree within 1e-3 of their standard errors.
  The failure counts of the reference and of the tool (interval roots and fits) must be zero. Distances are in standard errors:

| Design | Truth | Seed | Reference failures | Second optimizer, endpoints, largest | Same, shape spread | Hessian endpoints, smallest | Asymptote as plateau, smallest | Other spread definitions, smallest |
|---|---|---|---|---|---|---|---|---|
| A | erf, mu = 30, sigma = 5 | 6101 | 0 | 1e-09 | 1.5e-05 | 0.0069 | 7.4e-08 | 10 |
| B | erf, mu = 45, sigma = 6 | 6102 | 0 | 1.7e-09 | 8.9e-06 | 0.041 | 2.1 | 1.5 |
| C | gompertz, mu = 28, sigma = 4 | 6103 | 0 | 1.1e-09 | 2.7e-05 | 0.074 | 3.9e-11 | 8.7 |
| D | erf, mu = 15, sigma = 4, falling edge at 48, width 4 | 6104 | 0 | 1.0e-09 | not used | 0.0080 | 0.0065 | not used |

  - Design B is still rising at x = 60 (0.994 of the asymptote), so a tool that takes A for the plateau value instead
    of the maximum over the range fails on all 200 toys. Designs A and C cannot see this error.
  - In design D the plateau value is the maximum of the fitted curve between 0 and 60, near x = 31.5, and the threshold
    is the crossing on the rising side (truth 24.300). A tool that takes the value at the upper end misses by at least 72
    standard errors on all 200 toys. The second optimizer agrees to 6e-6 (edge position) and 8e-6 (edge width).
  - B also puts the Gompertz amplitude on its bound A = 1 in all 200 toys, so the bound is tested.
  - Other spread definitions tried: logistic only, half range, standard deviation of the three thresholds.
  - False-fail: the toys and tolerances are fixed, so nothing is added to the chance of failing correct code; the
    reference's own numerical error is at least 36 times below the tolerance. Power against a Hessian interval, the asymptote
    and the other spread definitions is 1. C3 as a whole: 0.1 % (band) + 0.21 % (out-of-family) + below 0.01 % (edge).
- **Wrong implementations.** Smallest distance over the 200 toys, in standard errors, in the design that sees it best:

| Wrong implementation | Caught by | Smallest distance |
|---|---|---|
| Hessian interval | all four designs; not by the coverage | 0.074 (C), 0.0069 (A) |
| asymptote A as plateau value | B, D | 2.1; 0.0065 |
| value at the upper end of the range as plateau | D **only** | 72 |
| value at the last bin centre as plateau | B, D | 1.2; 69 |
| crossing on the falling side; falling edge left out of the fit | D only | 47; 14 |
| Delta(2 NLL) = 2 or 0.5 | coverage; A, B, C | 0.45; 0.32 |
| other parameters fixed at the best fit instead of profiled | A, B, C | 0.72 |
| chi-square fit instead of the binomial likelihood | A, B, C | 0.57 (C), 0.0021 (A) |
| efficiency averaged over the bin | A, B, C | 0.26 |
| amplitude without its bound A <= 1 | shape spread in B **only** | 0.62 |
| other definition of the shape spread | A, B, C | 10 |
| spread added linearly or left out | combined interval in A, B, C; the linear sum **not** by c_out | 1.05; 21 |
| failed fits counted as "not covered" or dropped | failure count of the tool must be zero | - |
| biased edge position | falling-edge pull; D | power 0.9997 at 0.2 sigma_true |

- **c_out.** Truth: Gompertz A*exp(-exp(-(x - 28)/4)), fitted with the error function. The fitted threshold is biased by
  -6.13, about 20 statistical errors, so the coverage is decided by the shape spread:
  - statistical interval only: 0 of 20,000 toys;
  - spread = largest deviation of the logistic and Gompertz fits from the error-function fit: c_out = 0.503 +- 0.004,
    gate at least 0.469 (false-fail 0.21 % with 20,000 reference toys, 0.72 % with 4000);
  - spread from the logistic fit only: 0.
  Registered: the largest-deviation definition and 20,000 toys. The task does not define "spread across
  shapes"; T1 must implement exactly this definition or c_out must be recomputed. A half-range definition gives
  coverage near 0, which would make the clause empty.
- **Falling edge.** Truth mu = 15, sigma = 4, falling edge at 48 with width 4. sigma_true = 0.105 (4000 toys). The mean
  pull has an intrinsic bias of -0.012 +- 0.005. False-fail below 1e-4; power against an edge bias of 0.15, 0.20 and
  0.25 sigma_true: 0.89, 0.9997, 1.0000. Register the bias 0.2 sigma_true.

## C4: interval coverage and online-input shift

- **Coverage limit.** 0.93538, that is at least 1871 covered toys of 2000. A Wald interval passes with probability 0.052
  (0.062 with the rounded 0.935, the 0.06 of the task); Clopper-Pearson and Wilson never fail.

- **Grid.** 0 to 3 % in steps of 0.5 %; log-normal primitive with log-width 1; 1e5 data and 1e6 emulated events;
  critical distance 0.0054 (alpha = 1 %); 2e4 toys, seed 204.

| Shift | Flagged | 95 % lower bound | P(gate fails) at the bound |
|---|---|---|---|
| 0.0 % | 0.0103 +- 0.0007 | 0.0091 | - |
| 0.5 % | 0.0964 +- 0.0021 | 0.0930 | 100.00 % |
| 1.0 % | 0.5002 +- 0.0035 | 0.4944 | 100.00 % |
| 1.5 % | 0.9060 +- 0.0021 | 0.9025 | 100.00 % |
| 2.0 % | 0.9957 +- 0.0005 | 0.9949 | 0.21 % |
| 2.5 % | 0.9999 +- 0.0001 | 0.9997 | 0.00 % |
| 3.0 % | 1.0000 +- 0.0000 | 0.9999 | 0.00 % |

- **Registered shift: 2.0 %.** It is the smallest grid shift whose 95 % lower bound on the power p satisfies
  P(Bin(2000, p) < 1980) <= 0.7 %. The measured p is 0.9957 against the 0.9952 needed, and the gate then fails correct code in at most 0.21 % of runs. The margin in the shift is small: at 1.5 % the power is only 0.906.
- Specificity (at most 1.67 % flagged): false-fail 0.26 % for an exact 1 % test, 0.37 % at the measured null rate of 1.03 +- 0.07 %.
- Open: the log-width is a choice made here. For another log-width s the same power is reached at a shift of about
  s times the one above.

## C5: weak-injection pattern

- **Rule.** An example registers the affected bins (fraction f of B) and a shift delta per affected bin, in units of the
  single-replica sigma, with delta * f * sqrt(200 B) >= 3.29 + 3.09 = 6.38. The power is then at least 0.999.
- For B = 20 and f = 0.5: delta >= 0.202 (0.20 gives 0.9988, below the stated 0.999). Registered: delta = 0.21,
  power 0.9996.
- With correlated bins, replace sqrt(200 B) by 1/(standard deviation of the mean pull), from the ensemble of at least
  2000 truth replicas.
- **Strong injection.** 6 sigma_check: per-replica power 0.9997 at alpha = 1 %; "at least 99 % of 200 replicas" then
  fails correct code in 4e-5 of runs. At a power of only 0.998 it would fail 0.8 %.
- Specificity: at most 6 of 200 replicas flagged; false-fail 0.43 %.
- Every bin needs N*min(eps, 1 - eps) >= 10: with ten of 20 bins at 0.99 and N = 30 the gate fails 21 % of correct runs.
- Open: which bins the shared latent variable affects, and sigma_true per estimator, need the examples (T4).

## C6: width checks

2000 toys per check, tolerance 5 %, 1e5 runs per check.

| Check | False-fail | 95 % upper limit | Power, sigma 10 % low / high |
|---|---|---|---|
| eps = 0.5, N = 10000 | 0.165 +- 0.013 % | 0.188 % | 0.9981 / 0.9997 |
| eps = 0.9, N = 3600 | 0.151 +- 0.012 % | 0.173 % | 0.9979 / 0.9998 |
| eps = 0.99, N = 396 | 0.281 +- 0.017 % | 0.310 % | 0.9968 / 0.9994 |
| eps = 0.99, N = 1100 | 0.196 +- 0.014 % | 0.221 % | 0.9977 / 0.9997 |
| eps = 0.99, N = 10000 | 0.173 +- 0.013 % | 0.196 % | 0.9982 / 0.9997 |
| fail background known, S = 1e4 | 0.156 +- 0.013 % | 0.178 % | 0.9980 / 0.9998 |
| fail background from sideband r = 2, S = 1e4 | 0.170 +- 0.013 % | 0.193 % | 0.9981 / 0.9997 |

- For normal estimates the false-fail is 0.157 % whatever N is. It rises with the kurtosis at small N(1 - eps); register
  N(1 - eps) >= 100 at eps = 0.99. Five checks then sum to 0.81 %.
- The task asks for the proof on 1e4 runs, which cannot succeed: the 16 expected failures give a 95 % upper limit of
  0.24 %. Registered: 1e5 runs (one minute). With 2500 toys per check the false-fail would be 0.04 %.
- **Signal probes: fixed number S** in every check. Variance inflation of the two background checks (2e7 toys):

| Background | S | Formula | Fixed S | Poisson S |
|---|---|---|---|---|
| known | 10,000 | 10.90 | 10.898 +- 0.003 | 10.905 +- 0.003 |
| sideband, r = 2 | 1,000 | 15.85 | 15.853 +- 0.005 | 15.896 +- 0.005 |
| sideband, r = 2 | 3,000 | 15.85 | 15.852 +- 0.005 | 15.863 +- 0.005 |
| sideband, r = 2 | 10,000 | 15.85 | 15.853 +- 0.005 | 15.859 +- 0.005 |

  At the registered S = 1e4 the choice does not matter: with Poisson S the false-fails are 0.158 % and 0.156 %.
- Mean Clopper-Pearson half-width checks have a spread below 0.3 % and never fail.

**Exact comparisons** (`evidence/sizing_formula_reference.py`, no toys, nothing added to the false-fail). They are
needed because the toy checks have B_pass = 0, unit weights, no fitted background and no prescale. With S, B_pass and
B_fail summed over the prescale columns after division by the column's prescale:

  V = (N/N_eff) * { eps(1 - eps)/S + f * [(1 - eps)^2 B_pass + eps^2 B_fail]/S^2 } + V_fit * d

f = 1 for a known or fitted background and 1 + 1/r for a sideband. V_fit is the added variance of the background fit without
prescale and grows like d; if the tool takes the value of the kept sample, it is given V_fit * d. The predicted sigma agrees
with sqrt(V) within a relative 1e-12:

| Point | eps | S; B_pass; B_fail | Prescale | N/N_eff | Background | sigma |
|---|---|---|---|---|---|---|
| a | 0.5 | 10,000; 3,000; 0 | 1 | 1 | known | 0.0057008771 |
| b | 0.6 | 40,000; 12,000; 4,000 | 4 | 1 | known | 0.0056920998 |
| c | 0.7 | 200,000; 60,000; 30,000 | 10 | 2 | sideband, r = 0.5 | 0.0071519228 |
| d | 0.95 | 30,000; 9,000; 1,500 | 3 | 1.5 | sideband, r = 3 | 0.0040373258 |
| e | 0.7 | 50,000; 10,000; 5,000 | 5 | 1.5 | fitted, V_fit = 4e-06 | 0.0078453808 |
| f | 0.6 | 9,000; 1,800; 900 and 100,000; 50,000; 10,000 | 3 and 20 | 1 | known | 0.0065000000 |
| g | 0.8 | 20,000; 4,000; 1,000 and 60,000; 24,000; 9,000 | 2 and 15 | 2 | sideband, r = 0.5 | 0.0069868681 |

The closed form itself agrees with 1e6 toys per point (without V_fit) within 0.13 %, at most 1.8 standard errors.

**Largest integer prescale.** The largest integer d >= 1 with sigma(d) <= target * (1 + 1e-12) in every bin. The margin
is only for rounding and is that of rule TD2: a target equal to sigma(d) must return d, also where the computed value
lies above it by one rounding step (case n). If d = 1 misses the target, the tool must say that no prescale is allowed,
not return 1. d must be equal exactly, sigma(d) must meet the target and sigma(d + 1) must miss it:

| Case | Target | d | sigma(d)/target | sigma(d + 1)/target |
|---|---|---|---|---|
| h: known, pass and fail (eps 0.6, S; B 400,000; 120,000; 40,000) | 0.012 | 177 | 0.9978101 | 1.0006248 |
| i: sideband r = 0.5, weights 2 (eps 0.7, S; B 200,000; 60,000; 30,000, N/N_eff 2, sideband r = 0.5) | 0.01 | 19 | 0.9858245 | 1.0114346 |
| j: fitted, weights 1.5 (eps 0.7, S; B 500,000; 100,000; 50,000, N/N_eff 1.5, V_fit 4e-06) | 0.01 | 20 | 0.9829547 | 1.0072289 |
| k: second of two columns, the first fixed at 3 (eps 0.6, S; B 9,000; 1,800; 900 and 100,000; 50,000; 10,000) | 0.008 | 47 | 0.9996141 | 1.0035880 |
| l: three bins, the middle one decides (eps 0.5, S; B 300,000; 30,000; 30,000 / eps 0.8, S; B 60,000; 18,000; 6,000 / eps 0.95, S; B 200,000; 20,000; 20,000) | 0.02 / 0.015 / 0.01 | 57 | 0.9982206 | 1.0069389 |
| m: target equal to sigma(25) (eps 0.5, S; B 10,000; 0; 0) | 0.025 | 25 | 1 (equal) | 1.0198039 |
| n: target equal to sigma(33), but above it by rounding (eps 0.7, S; B 7,700; 0; 0) | 0.03 | 33 | 1 (equal) | 1.0150384 |
| o: target not reached without prescale (eps 0.6, S; B 1,000; 300; 100) | 0.01 | none | - | 1.80 at d = 1 |
| p: large prescale (eps 0.6, S; B 300,000,000; 90,000,000; 30,000,000) | 0.012 | 133333 | 0.9999987 | 1.0000025 |

A minimum unreduced fraction has no integer edge: it equals sigma(1)^2/target^2, the largest over the bins, to 1e-12
(h: 0.0056250000; i: 0.0511500000; j: 0.0483100000; l: 0.0174814815).

**Planted wrong formulas.** Relative error of sigma; every one is at least 4e9 times the tolerance at the points named.

| Wrong formula | Rejected at | Largest error | Smallest error where rejected |
|---|---|---|---|
| pass background dropped | a, b, c, d, e, f, g | -12.3 % (a) | -0.46 % (d) |
| fail background dropped | b, c, d, e, f, g | -33.2 % (d) | -5.48 % (f) |
| eps and 1 - eps exchanged in the background term | b, c, d, e, f, g | +93.9 % (d) | +4.76 % (e) |
| (S + B)/S | b, c, d, e, f, g | -23.2 % (d) | -0.49 % (e) |
| sideband factor left out | c, d, g | -22.1 % (c) | -7.30 % (d) |
| sideband factor 1 + r | c, d, g | +45.8 % (d) | -14.32 % (g) |
| sideband ratio fixed at 2 | c, d, g | -16.0 % (c) | +3.46 % (d) |
| Kish factor left out | c, d, e, g | -29.3 % (c) | -11.97 % (e) |
| Kish factor inverted, N_eff/N | c, d, e, g | -50.0 % (c) | -20.95 % (e) |
| Kish factor on the signal term only | c, d, e, g | -16.0 % (c) | -2.76 % (e) |
| Kish factor on sigma instead of the variance | c, d, e, g | +41.4 % (g) | +15.65 % (e) |
| fitted variance left out | e | -17.8 % (e) | -17.84 % (e) |
| fitted variance not scaled with the prescale | e | -14.0 % (e) | -13.97 % (e) |
| fitted term added to sigma | e | +39.2 % (e) | +39.17 % (e) |
| fitted variance multiplied by the Kish factor | e | +7.8 % (e) | +7.82 % (e) |
| background fluctuation left out with a fit | e | -8.5 % (e) | -8.53 % (e) |
| prescales ignored | b, c, d, e, f, g | -72.4 % (f) | -42.26 % (d) |
| background not prescaled | b, c, d, e, f, g | +151.1 % (c) | +28.57 % (e) |
| mean prescale for all columns | f, g | +38.7 % (g) | -6.24 % (f) |
| first column only | f, g | +55.9 % (f) | +7.11 % (g) |

| Wrong choice of the integer | Rejected in case | Returned instead of the right d |
|---|---|---|
| one less than allowed | h, i, j, k, l, m, n, o, p | h: 176 instead of 177 |
| rounded up | h, i, j, k, l, m, o, p | h: 178 instead of 177 |
| rounded to nearest | h, i, j, o | h: 178 instead of 177 |
| power of two | h, i, j, k, l, m, n, o, p | h: 128 instead of 177 |
| floor of target^2/sigma(1)^2 without a margin | k, n, o | k: 18 instead of 47 |
| sigma(d) <= target without a margin | n | n: 32 instead of 33 |
| margin of 1e-3 | h, p | h: 178 instead of 177 |
| sigma(d) < target, strictly | m, n, o | m: 24 instead of 25 |
| first bin only | l | l: 400 instead of 57 |
| loosest bin | l, o | l: 400 instead of 57 |
| 1 when no prescale is allowed | o | o: 1 instead of none |

Open: the integer search with the Clopper-Pearson half-width as target is not registered. The task does not say how that
width is defined for a number of kept probes that is not an integer.

## E3: truth-ensemble margin

- One test needs an expected difference of 5.33 sigma for a false-fail of 1 % (5.4 sigma: 0.82 %). The space example has
  two tests (efficiency-only and mean-rate). Registered: an expected **5.58 sigma for each** (0.49 % each, at most 0.99 %
  together).
- The ensemble estimate has the standard error sqrt((1 + z^2/2)/M). To show the lower 95 % bound:

| Lower bound | M = 500 | M = 2000 | M = 10,000 |
|---|---|---|---|
| 5.33 (task) | 5.63 | 5.48 | 5.39 |
| 5.58 (registered) | 5.90 | 5.73 | 5.65 |

- An estimate of 5.4 meets the task's bound of 5.33 only with about 8600 replicas. Build the orbit for an expected 6 sigma.
- Open: the orbit itself and the paired evaluation-sample uncertainty (T4).

## E1: optimizer on problems with a known optimum

Registered 2026-12-27 in T2, before `trigger_selection_optimize.py` exists. Script: `evidence/optimizer_gate_design.py`; every
number: `evidence/results/optimizer_gate_design.json`. The task's thresholds are unchanged: 99 % of the optimal objective, 0.99 of
the exhaustive hypervolume, each of 5 registered seeds. All events are synthetic.

**What is judged.** The gate reads the report of the tool, evaluates its designs again with `evaluate` of the script, and never
trusts a number of the tool. All five clauses must hold:

1. *Optimum.* The chosen design keeps every budget (use <= 1, no tolerance) and its figure of merit on the optimization sample is at
   least 0.99 of the optimum.
2. *Front.* Every design of the reported Pareto front keeps every budget, and their hypervolume is at least 0.99 of the exhaustive one.
3. *Values* (stricter than the task). For every candidate listed below, for the chosen design and for every design of the front, the
   rate, live fraction and bandwidth of each column, the use and the figure of merit equal the reference within a relative 1e-9, on the
   optimization sample and, for the candidates and the chosen design, on the evaluation sample.
4. *Knapsack bound.* The tool reports an upper bound U and the gap (U - value)/U, equal to 1e-9. U is at least the known optimum, and at
   most the one-column relaxation below. An exact claim means U = value.
5. *Samples and label.* A figure of merit from the optimization sample carries `optimization_label: optimization-biased`; one from the
   evaluation sample does not. Without an evaluation sample every figure carries the label. A run that gets the same events in both
   roles is refused, also when they come from two files with equal contents.

**Methods, problems, seeds, budgets.** One seed is one run; no seed may fail.

| Problem | Method | Seeds | Evaluations, at most | Reference optimum |
|---|---|---|---|---|
| continuous | `nsga2` | 7301, 7302, 7303, 7304, 7305 | 6000 | exhaustive |
| categorical | `nsga2` | 7301, 7302, 7303, 7304, 7305 | 12000 | exhaustive |
| continuous, coarse | `grid` | none | 10368 (all) | best point of the same grid, equal to 1e-9 |
| categorical, coarse | `grid` | none | 13824 (all) | best point of the same grid, equal to 1e-9 |
| knapsack | `knapsack` | none | - | exhaustive, 2^24 subsets |
| knapsack | `nsga2` | 7301, 7302, 7303, 7304, 7305 | 12000 | exhaustive, 2^24 subsets |
| all three | `user-candidates` | none | the lists below | candidate 1 |

- The search settings (population, operators, first population) belong to the tool. They are fixed before the first gate run and are the
  same for all five seeds. A change after a gate run counts as a fix attempt.
- An evaluation is one call for a candidate; a repeated candidate may be left out of the count. Stopping early is allowed.
- Amended 2026-12-27 after review round 1, stricter: `nsga2` is now judged on the knapsack problem too. It was left out at first, and the tool, which
  searched one objective per signal family there, reached only 87.7 % of the optimum. `knapsack` is not judged on the others (the card says "each method that applies").
  The library's NSGA-II reaches both 99 % on the knapsack problem in 10 of 10 runs with 20,000 evaluations.
- Amended 2026-12-27 after review round 2, stricter: the evaluations of `nsga2` are counted independently of the tool, and the reported front must have
  the hypervolume of all evaluated designs. Problems, seeds and thresholds are unchanged.
- Amended 2026-12-27 after review round 3, stricter: wherever clause 2 is judged, the hypervolume of the front must also be at least 0.99 of the
  exhaustive one with the reference point at use = 1 and **figure = 0** (for `grid`: of the front of the same grid). The reason first given for the
  reference point was wrong: half of the optimum is not always stricter than 0. With figure = 0 the large area below the front can hide a poor front;
  with half of the optimum the designs below it do not count, so a front that lacks them is not seen. The exhaustive front cut at half of the optimum
  has the share 1 with the reference at half, but 1.000, 0.937 and 0.890 (continuous, categorical, knapsack) with the reference at 0.
  The first 100 designs that `nsga2` evaluates are recorded outside the tool and must differ between the seeds.
  Problems, seeds, budgets and the existing thresholds are unchanged.
- Amended 2026-12-27 after review round 4, stricter: the rule of round 2, that the reported front has the hypervolume of all evaluated designs (within
  a relative 1e-9), must hold with both reference points, half of the optimum and figure 0, and now also for the method `knapsack`. With the reference
  at half of the optimum only, a front that lacks its designs below 20 % of the best figure was not seen. Problems, seeds, budgets and the existing
  thresholds are unchanged.

**Choices made here, because the task does not fix them**

| Point | Choice | Reason |
|---|---|---|
| meaning of "optimal objective" | the best figure of merit with every budget kept, on the optimization sample | only this optimum is known exactly |
| second axis of the front | the use: largest (rate or bandwidth)/(budget x (1 - headroom)) over quantities and columns | one number for all budgets, 1 at the limit |
| reference point | use = 1 and figure = half of the optimum; since review round 3 also figure = 0 | each can see a fault that the other hides |
| hypervolume axes | both linear; designs with use > 1 or a figure below the reference point add nothing | - |
| front that is judged | the one the tool reports; it should come from **all** evaluated designs | the last population alone can miss 0.99: smallest share 66.2 % with population 50 |
| `grid` | its own coarse design space, given as lists of levels, and an exact result | a grid is meant for small spaces. The coarse grids reach only 98.0 % and 91.3 % of the optimum of the full problem. Corrected after review round 2: finer grids that are still affordable reach 99 % of the optimum (41154 points 99.83 %, 181656 points 99.12 %) but not 0.99 of the hypervolume (0.968 and 0.933) |
| values to 1e-9, bound, refusal of equal samples | added | wrong formulas that hardly move the optimum are seen only there |
| variables on a grid of 1/16 | digitized as in an online system | the exhaustive scan is then exact |

### Data

Generator: `numpy.random.default_rng([s, 1])` (PCG64), one per sample role, with the seed s of the table. z are standard normal draws
(`standard_normal`, double), u uniform draws (`random`), each drawn as one array of the shape given, in the order given. Draws of a
role run on from one sample to the next: rate column 1, rate column 2, signal column 1, 2, background column 1, 2.

- *Digitized* variable: level = floor(16 x) clipped to 0..127 (uint8); value = (level + 0.5)/16 (float32, exact). A cut is value > threshold.
- *Weight*: round-half-even(1024 w)/1024 (double, `numpy.rint`). Sums of weights and of weight x size are then exact in any order.
- sha256 of a role: all arrays of its samples, C order, little-endian, samples in the order above, keys of a sample in alphabetical order (`digest`).
- A second program, written from this text without the script, reproduced all six hashes and the optimal values.

| Problem | s, optimization | s, evaluation |
|---|---|---|
| continuous | 7310 | 7311 |
| categorical | 7324 | 7325 |
| knapsack | 7350 | 7351 |

| Problem | Role | sha256 |
|---|---|---|
| continuous | optimization | aa0b86242d1031a027b2bc18d3f470c0e9f18f89228382dc5d959e6b28a855f0 |
| continuous | evaluation | d6f347bd42d13ac9c4a258f5246fc078e3bd468c1a3bec6240a80e5105365b22 |
| categorical | optimization | c5760e43d1bd5148075a38c9fcce207d7c7f48ff59a29f941dd31221e9e757a3 |
| categorical | evaluation | c82b83892b502a52738fd2cc04ca3a6ffd028acbe6bf007ff2e1346147cfcbba |
| knapsack | optimization | 1a16bb4c79af56057be24297cecce694fcb9be00afb3c058d3e855aa73a17cb8 |
| knapsack | evaluation | 006d8ec8fd147f8a70a5f8deae20a40127e6bde154c37016aba7d604fae6514d |

**Continuous.** Two prescale columns (conditions). Paths a, b, c: x_i > threshold_i. Offline cut: y > cut.

- Rate sample, 30,000 events for the input rate F = 4e4 Hz (column 1) and 1.6e5 Hz (column 2): z of shape (4, 30000); add 1 to z0; x_i = 1 +
  0.9 z0 + sqrt(0.19) z_i, i = 1..3; weight F/30000 x exp(0.5 - z0). This is an enhanced-bias sample with its undoing weight, in Hz.
- Signal, 10,000 events per column, and background, 20,000: z of shape (5, N), then u of length N. Topology j = (u >= p1) + (u >= p2); x_i = 1.6 +
  D (if j = i - 1) + 0.64 z0 + 0.48 z_i; y = m + 0.4 z0 + 0.8 sqrt(0.75) z4; weight exp(0.3 z0). Signal: D = 1.2, m = 3.0,
  (p1, p2) = (0.5, 0.75) and (0.2, 0.7). Background: D = 0.48, m = 2.2, (0.34, 0.67) in both columns.
- Arrays: `levels` (x1, x2, x3 and, for signal and background, y), `weight`.

**Categorical.** Four layers and an energy.

- Every sample: z of shape (8, N), then u of shape (9, N); add the shift h to z0. A track is present if u0 < f. Layer j = 1..4: 1 + 0.3 z0 + 0.7 z_j + L (if a track is
  present and u_j < 0.8) + 2 (if u_(4+j) < 0.15: a noise hit). Energy e = 1 + 0.48 z0 + 0.64 z5 + E (if no track). Offline variable for the content v:
  m + 0.3 z0 + 0.6 z6 + r_v z7 with r = 0, 0.3, 1.2. Size: rint(1000 (60 + 30 max(e, 0))) bytes, from e before it is digitized.
- Rate sample: N = 20,000, F = 4e4 and 1e5 Hz, h = 1, f = 0.03, L = 2, E = 0, m = 2; weight F/20000 x exp(0.5 - z0), z0 after the shift.
- Signal: N = 8,000, h = 0, L = 2.2, E = 2.0, m = 3.2, f = 0.65 and 0.75. Background: N = 12,000, h = 0, L = 1.8, E = 1.4, m = 2.3, f = 0.6 and 0.4. Weight exp(0.3 z0).
- Arrays: `energy`, `layers` (levels sorted in each event, largest first), `offline` (three contents), `size`, `weight`.
- Paths: `layers` = at least k of 4 layers above the layer threshold; `energy` = energy above its threshold; `layers-and-energy` = both;
  `pair-and-energy` = at least 2 layers above the layer threshold and energy > 1.5 (fixed). Path sets: 0 {layers, energy}, 1 {layers-and-energy},
  2 {energy, pair-and-energy}, 3 {layers, energy, pair-and-energy}.
- Contents: 0 full (the size), 1 reduced (rint of 0.3 x size), 2 minimal (8000 bytes). The content fixes the offline variable that is cut on.

**Knapsack.** 24 paths, each with an output stream of its own, so that an event is counted once per stream and bandwidths add exactly.

- Menu, from `default_rng(7350)` (the bare number, same menu for both roles), 24 draws each, in this order: threshold = rint(16 U(2.6, 4.2))/16; size q = rint(U(20, 120));
  importance = rint(10 U(0.7, 1.3) sqrt(q exp(-1.2 (threshold - 3.4))))/100; prescale in column 1 = `choice([1, 1, 2])`, in column 2 = `choice([1, 2, 4])`;
  offset o = U(-0.5, 1.2). U is `uniform`.
- Rate sample, 20,000 events per column, F = 2e4 and 6e4 Hz: z of shape (29, 20000); add 1 to z0; x_i = 1.5 + 0.8 (0.5 z0 + 0.5 z_(1 + i mod 4) + sqrt(0.5) z_(5+i)), i = 0..23;
  size factor g = rint(100 exp(0.3 z0)); weight F/20000 x exp(0.5 - z0). Arrays: `levels`, `size_factor`, `weight`.
- Signal: one sample for both columns, z of shape (24, 500): 500 unweighted events of family i with x_i = threshold_i + o_i + 0.8 z. Array: `levels`.
- Bandwidth of path i in a column = sum over its events of weight x g x 10 q_i / d_i, in bytes/s. Value v_i = importance x efficiency of path i for its own family x mean over
  the wall-clock time of 1/d_i. A family counts only through its own path. No dead time and no rate budget.

| Path | Threshold | q | Importance | Prescales | Bandwidth, 1e6 bytes/s, columns 1; 2 | Value |
|---|---|---|---|---|---|---|
| 0 | 3.625 | 103 | 0.69 | 1; 1 | 13.7913; 37.704 | 0.42642 |
| 1 | 4.0625 | 46 | 0.34 | 1; 2 | 1.28849; 1.4127 | 0.106987 |
| 2 | 3.0625 | 22 | 0.46 | 1; 4 | 16.2072; 12.6025 | 0.1794 |
| 3 | 3.8125 | 28 | 0.52 | 2; 2 | 0.934267; 2.78627 | 0.21788 |
| 4 | 3.25 | 43 | 0.91 | 1; 4 | 18.8516; 13.8298 | 0.22932 |
| 5 | 3.5625 | 55 | 0.75 | 2; 2 | 3.89253; 12.6488 | 0.27975 |
| 6 | 4.0625 | 85 | 0.64 | 2; 1 | 0.979611; 5.17451 | 0.208 |
| 7 | 3.375 | 43 | 0.54 | 1; 4 | 12.2349; 9.85123 | 0.23166 |
| 8 | 4.125 | 69 | 0.6 | 2; 2 | 0.781103; 2.01962 | 0.1518 |
| 9 | 3.5625 | 120 | 1.24 | 2; 1 | 8.87773; 55.8793 | 0.727467 |
| 10 | 3.5625 | 26 | 0.54 | 1; 2 | 4.08045; 6.15857 | 0.12024 |
| 11 | 3.6875 | 84 | 0.8 | 1; 2 | 7.72239; 13.444 | 0.417067 |
| 12 | 3.5 | 52 | 0.64 | 1; 1 | 10.8938; 30.0836 | 0.36992 |
| 13 | 3.6875 | 51 | 0.59 | 1; 2 | 5.01095; 7.61679 | 0.250947 |
| 14 | 3.1875 | 79 | 1.25 | 1; 1 | 39.0406; 119.811 | 0.49 |
| 15 | 2.875 | 48 | 0.68 | 1; 1 | 58.1596; 178.232 | 0.442 |
| 16 | 2.9375 | 52 | 0.92 | 2; 1 | 26.9432; 155.703 | 0.378733 |
| 17 | 4.125 | 118 | 0.85 | 2; 2 | 0.942764; 4.28123 | 0.1666 |
| 18 | 4.0625 | 42 | 0.31 | 1; 2 | 0.904864; 1.46785 | 0.149627 |
| 19 | 2.75 | 104 | 1.68 | 1; 4 | 169.018; 133.069 | 0.76272 |
| 20 | 3.9375 | 112 | 0.89 | 1; 4 | 4.69289; 3.48512 | 0.17177 |
| 21 | 4.1875 | 96 | 0.74 | 1; 4 | 1.45385; 0.780605 | 0.29748 |
| 22 | 3.875 | 23 | 0.34 | 2; 4 | 0.534906; 0.856408 | 0.10472 |
| 23 | 3.25 | 40 | 0.51 | 1; 4 | 17.5859; 13.1757 | 0.18156 |

### Evaluation rules

- Prescales are independent: an event is kept with P = 1 - prod(1 - 1/d_i) over its fired paths. No random number is drawn for them.
- Rate of a column n_c = sum(weight x P) over its rate sample; bandwidth = sum(weight x P x size). The budget is on n_c, before dead time.
- f_live(c) = 1/(1 + n_c tau). Efficiency of a class in a column = sum(weight x P x offline)/sum(weight).
- Expected yields: s = sum_c A_c t_c f_live(c) eps_c, with the wall-clock time t_c and the rate A_c per unit live time; b in the same way.
- Continuous: Asimov significance sqrt(2((s + b) ln(1 + s/b) - s)). Categorical: Punzi figure (s/sum_c A_c t_c)/(a/2 + sqrt(b)) with a = 3. Knapsack: sum of the values.
- Headroom 10 %: use = quantity/(0.9 x budget).

| Quantity (columns 1; 2) | Continuous | Categorical | Knapsack |
|---|---|---|---|
| prescales | a 1; 1, b 1; 2, c 2; 10 | layers 1; 1, energy 1; 2, layers-and-energy 1; 1, pair-and-energy 1; 2 | table above |
| wall-clock time t, s | 1e5; 2e5 | 1e5; 2e5 | 1e5; 2e5 |
| rate budget, Hz | 1000; 2000 | 1100; 640 | none |
| bandwidth budget, bytes/s | none | 1.0e7; 5.5e7 | 1.2e8; 2.3e8 |
| dead time tau, s | 1e-3 | 3e-4 | 0 |
| signal A, 1/s | 2.6e-3; 6e-4 | 3e-3; 1.5e-3 | - |
| background A, 1/s | 2e-2; 7.5e-3 | 3e-3; 1.5e-3 | - |

Design space. Continuous: three thresholds in [1, 4.5], cut in [1, 3.5], all real. Categorical: content (3), path set (4), k in {2, 3, 4}, layer and energy
threshold in [1, 4.5], cut in [1, 3.5]. Knapsack: 24 bits. Coarse grids: continuous with thresholds 1 to 4.4375 in steps of 0.3125 and cuts 1 to 3.5 in steps of
0.5; categorical with all 36 combinations, thresholds 1 to 4.5 and cuts 1 to 3.5 in steps of 0.5.

### Known optima

**How they are found.** The objective is a step function of the thresholds and changes only when a threshold passes a value (level + 1/2)/16. The multiples of 1/16 therefore visit
every selection that any real threshold can make: 7592913 (57^3 x 41) and 4795524 (36 x 57^2 x 41). The scan fills them from cumulative histograms. **The remaining error of the optimum is zero**, apart from
rounding: at 300 random designs the scan and the event-by-event evaluation differ by at most 1e-15. The knapsack optimum is the best of all 2^24 subsets.

| | Continuous | Categorical | Knapsack |
|---|---|---|---|
| optimal design | thresholds 3.4375, 3.625, 3.8125, cut 2.75 | reduced content, path set 0, k = 3, thresholds 3.375 and 3.4375, cut 3.0625 | paths 0, 1, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 17, 18, 20, 21, 22 |
| optimal figure of merit | 4.60689159733 | 0.0307330063191 | 4.50741333333 |
| use of each budget | rate, column 1 0.451; rate, column 2 0.752 | rate, column 1 0.232; rate, column 2 0.965; bandwidth, column 1 0.872; bandwidth, column 2 0.372 | bandwidth, column 1 0.868; column 2 0.982 |
| points of the exhaustive front | 114 | 116 | 136 |
| reference point (use; figure) | 1; 2.303445799 | 1; 0.01536650316 | 1; 2.253706667 |
| exhaustive hypervolume | 2.01576102608 | 0.00890648880901 | 0.937696023592 |
| exhaustive hypervolume, reference point at figure 0 | 4.25015412609 | 0.0237912833192 | 2.99505097329 |
| share of all selections within 1 % of the optimum | 2.0e-05 | 2.3e-06 | second best subset: 99.19 % |
| coarse grid: optimum | 4.51493911335 | 0.0280581893215 | - |
| coarse grid: hypervolume (reference point: half of the grid's optimum) | 1.9354854482 | 0.00814851613321 | - |
| coarse grid: hypervolume, reference point at figure 0 | 4.10861024957 | 0.0217129972357 | - |
| one-column relaxation (loosest bound allowed) | - | - | 4.66901780209 |

In the categorical problem each column limits another quantity: the bandwidth in column 1 and the rate in column 2. The best design of any other content, path set or k reaches at most 94.7 % of the optimum, so each
categorical choice must be right.

### How hard it is

"Reached" counts runs with at least 99 %, over all evaluated designs. Calibration runs use other seeds (from 1000) than the gate. Smallest and median shares are given.

| Problem | Search | Runs | Optimum reached | Hypervolume reached | Both | Optimum: smallest; median | Hypervolume: smallest; median |
|---|---|---|---|---|---|---|---|
| continuous | library NSGA-II, population 100 | 200 | 200 | 200 | 200 | 99.6; 100.0 % | 99.7; 100.0 % |
| continuous | library NSGA-II, population 50 | 100 | 100 | 100 | 100 | 99.8; 100.0 % | 99.9; 100.0 % |
| continuous | library NSGA-II, population 200 | 50 | 49 | 50 | 49 | 99.0; 99.9 % | 99.2; 99.9 % |
| continuous | library NSGA-II, a tenth of the budget | 100 | 13 | 0 | 0 | 92.9; 97.9 % | 86.2; 92.7 % |
| continuous | library NSGA-II without mutation | 50 | 29 | 18 | 18 | 96.6; 99.4 % | 94.6; 98.7 % |
| continuous | random search | 200 | 24 | 0 | 0 | 96.0; 98.2 % | 90.4; 92.8 % |
| categorical | library NSGA-II, population 100 | 200 | 200 | 200 | 200 | 100.0; 100.0 % | 99.9; 99.9 % |
| categorical | library NSGA-II, population 50 | 100 | 97 | 96 | 96 | 86.3; 100.0 % | 67.4; 99.9 % |
| categorical | library NSGA-II, population 200 | 50 | 50 | 50 | 50 | 100.0; 100.0 % | 99.9; 100.0 % |
| categorical | library NSGA-II, a tenth of the budget | 100 | 10 | 0 | 0 | 74.8; 93.2 % | 51.8; 82.1 % |
| categorical | library NSGA-II without mutation | 50 | 43 | 44 | 42 | 90.1; 100.0 % | 74.0; 99.8 % |
| categorical | random search | 200 | 4 | 0 | 0 | 85.3; 92.9 % | 71.3; 79.6 % |

- **Reachable.** "Library NSGA-II" is `design_search_lib.nsga2` used directly: random first population, crossover 0.9, eta_c 15, eta_m 20, mutation 1/(number of genes), front from all evaluated designs. With population 100
  it fails in 0 of 200 (continuous) and 0 of 200 (categorical) runs: 95 % upper limits 1.5 % and 1.5 % per run. At the five gate seeds it gives, continuous: optimum at least 99.84 %, hypervolume at least 99.90 %; categorical: optimum at least 100.00 %, hypervolume at least 99.95 %. The draws of the tool will differ.
  For fixed seeds the gate is deterministic; its result is the 5 seeds, no false-fail is assumed.
- **Power.** Random search with the same budget never passes, nor does a tenth of the budget. Ten points of the exhaustive front give 93.8 % and 92.9 % of the hypervolume and fail.
- An NSGA-II without mutation passes a single seed with the probabilities of the table, and all ten runs with 0.003. E1 does not test the operators one by one.
- **The settings matter.** With population 50 the categorical problem fails in 4 of 100 runs, because the whole population settles on one wrong category. With population 200
  one of 50 continuous runs stops at 98.999 %. Population 100 is the only one of the three without a failure on both problems, in 200 runs each.
- The categorical problem was made easier before registration. In earlier versions the runner-up in k reached 93 to 99 % at other thresholds, and the library's NSGA-II stopped there in 4 to 20 % of runs even with 10,000 to 20,000 evaluations.
  Noise hits, another signal mix and the data seed were changed (five seeds tried for the final version); the knapsack seed is one of 22 tried, taken because every greedy rule misses 99 % there and both columns matter. The continuous
  budget was raised from 4000 to 6000 after one failure in 50 runs with population 200, which stayed. No threshold was touched.

Dynamic program for the knapsack with costs rounded up (feasible) and, for the bound, rounded down; two budgets, so the table has two dimensions:

| Steps per budget | Value/optimum | Bound/optimum | Gap | Hypervolume share |
|---|---|---|---|---|
| 200 | 98.44 % | 1.0403 | 5.37 % | 99.73 % |
| 500 | 100.00 % | 1.0267 | 2.60 % | 99.99 % |
| 1000 | 100.00 % | 1.0161 | 1.58 % | 99.99 % |
| 2000 | 100.00 % | 1.0000 | 0.00 % | 99.99 % |

200 steps are too coarse; the tool needs at least 500, better 1000. Its own bound must also stay below the one-column relaxation (1.0359 of the optimum): take the smaller of the two.

### Wrong implementations

"Chosen" is the design that the wrong tool would choose, judged by the reference: share of the optimum and largest use (above 1: a budget is broken). The errors are those of the reported values at the true optimum; the tolerance is 1e-9.

| Wrong implementation | Problem | Chosen design | Error of the figure | Error of the use | Caught by clause |
|---|---|---|---|---|---|
| live fraction dropped | continuous | 96.1 %, use 1.00 | +20.05 % | 0 | optimum, values |
| live fraction at the mean input rate | continuous | 97.6 %, use 0.35 | -15.90 % | 0 | optimum, values |
| live-time exposure (live fraction twice) | continuous | 96.7 %, use 0.30 | -16.08 % | 0 | optimum, values |
| live fraction 1 - rate*dead time | continuous | 96.7 %, use 0.30 | -9.22 % | 0 | optimum, values |
| sum of the path rates instead of the OR | continuous | 99.6 %, use 0.71 | -3.83 % | +13.45 % | values **only** |
| product of efficiencies | continuous | 99.2 %, use 0.70 | +1.07 % | +13.23 % | values **only** |
| prescales ignored | continuous | 99.8 %, use 0.75 | +7.15 % | +24.61 % | values **only** |
| coherent instead of independent prescales | continuous | 100.0 %, use 0.75 | +3.3e-05 | -0.19 % | values **only** |
| event weights ignored | continuous | 73.5 %, use 0.06 | -47.55 % | +723.44 % | optimum, values |
| budgets checked at column 1 only | categorical | 106.6 %, use 1.21 | 0 | -9.63 % | optimum, values |
| budgets checked at column 2 only | categorical | 101.6 %, use 2.35 | 0 | 0 | optimum |
| budgets checked for the mean of the columns | categorical | 112.7 %, use 1.58 | 0 | -35.57 % | optimum, values |
| rate budget only | categorical | 107.6 %, use 2.75 | 0 | 0 | optimum |
| bandwidth budget only | categorical | 106.6 %, use 1.21 | 0 | -9.63 % | optimum, values |
| headroom ignored | categorical | 103.3 %, use 1.11 | 0 | -10.00 % | optimum, values |
| budgets compared with the recorded rate | categorical | 106.6 %, use 1.21 | 0 | -14.30 % | optimum, values |
| bandwidth = rate times mean size | categorical | 100.0 %, use 0.97 | 0 | 0 | values **only** |
| live fraction dropped | categorical | 99.8 %, use 0.94 | +6.95 % | 0 | values **only** |
| greedy by value per cost in the fuller column | knapsack | 97.6 %, use 0.95 | 0 | not used | optimum, bound |
| greedy by value per sum of both costs | knapsack | 97.6 %, use 0.95 | 0 | not used | optimum, bound |
| greedy by value per cost in column 1 | knapsack | 97.6 %, use 0.95 | 0 | not used | optimum, bound |
| greedy by value per cost in column 2 | knapsack | 93.0 %, use 0.99 | 0 | not used | optimum, bound |
| greedy by value | knapsack | 57.2 %, use 1.00 | 0 | not used | optimum, bound |
| budgets checked at column 1 only | knapsack | 106.0 %, use 1.70 | 0 | wrong column or cost | optimum |
| budgets checked at column 2 only | knapsack | 102.5 %, use 1.12 | 0 | wrong column or cost | optimum |
| prescales ignored in the bandwidth | knapsack | 80.3 %, use 0.69 | 0 | wrong column or cost | optimum |
| an event of several streams counted once | knapsack | - | 0 | bandwidth -15.9 %; -11.6 % | values |
| greedy choice reported as exact (bound = value) | knapsack | 97.6 % at best | 0 | 0 | optimum, bound |
| evaluation figure taken from the optimization sample | all | - | +3.2 %; +0.8 %; +0.7 % | - | values on the evaluation sample |
| the same events accepted in both roles | all | - | as above | - | samples |
| missing `optimization-biased` | all | - | - | - | label |

- "Bandwidth = rate times mean size" gives a bandwidth wrong by -20.2 % and -17.5 % at the optimum.
- Fixing the trigger first (largest signal yield) and then the offline cut reaches 97.3 % in the continuous problem and fails: the search must be joint.
- Why the label matters: over 20 pairs of fresh samples of the categorical problem, the optimum looks better on its own sample than on the other one by 1.7 % +- 0.6 % (spread 2.9 %).
- The sum of the path rates and the product of efficiencies hardly move the optimum. Only the values clause sees them for certain. It must therefore run on the tool's own report, for the optimum and the other candidates.

### Candidates of `user-candidates` and their values

The tool must choose candidate 1 and give these values (more digits in the result file, `candidates`). In the categorical and knapsack lists several others have a larger figure of merit and break a budget.

Continuous (thresholds a, b, c, cut; rates of columns 1; 2 in Hz):

| No. | Design | Rates | Use | Figure, optimization | Figure, evaluation |
|---|---|---|---|---|---|
| 1 | 3.4375, 3.625, 3.8125, 2.75 | 406.0668945; 1353.41748 | 0.7518986003 | 4.606891597 | 4.462651002 |
| 2 | 3.375, 3.5, 3.1875, 3.0 | 667.1933594; 1793.985547 | 0.9966586372 | 4.4273915 | 4.24578656 |
| 3 | 3.75, 3.75, 3.8125, 3.0 | 224.8852539; 628.5327637 | 0.3491848687 | 4.497176724 | 4.235693321 |
| 4 | 3.75, 3.875, 4.125, 3.0 | 172.3681641; 541.2682129 | 0.3007045627 | 4.455660531 | 4.222412283 |
| 5 | 3.4375, 3.75, 3.8125, 2.75 | 372.1572266; 1270.78501 | 0.7059916721 | 4.588052412 | 4.447640453 |
| 6 | 3.4375, 3.75, 3.9375, 2.75 | 362.7802734; 1263.277832 | 0.7018210178 | 4.569030926 | 4.43985687 |
| 7 | 3.4375, 3.625, 3.75, 3.0 | 410.5673828; 1357.28252 | 0.7540458442 | 4.599702137 | 4.419428287 |
| 8 | 4.3125, 4.25, 4.5, 3.0 | 39.01367188; 105.5830078 | 0.05865722656 | 3.385674787 | 3.32884576 |

Categorical (content, path set, k, layer threshold, energy threshold, cut; rates in Hz, then bandwidths in bytes/s):

| No. | Design | Rates; bandwidths | Use | Figure, optimization | Figure, evaluation |
|---|---|---|---|---|---|
| 1 | reduced, set 0, k = 3, 3.375, 3.4375, 3.0625 | 229.2314453; 556.0893555; 7852408.917; 18394519.86 | 0.9654329088 | 0.03073300632 | 0.03049927127 |
| 2 | reduced, set 0, k = 3, 3.25, 3.625, 3.0625 | 279.7734375; 696.2285156; 8978035.141; 21864753.17 | 1.208730062 | 0.03274782295 | 0.0324468811 |
| 3 | full, set 0, k = 3, 3.4375, 3.625, 3.125 | 190.9638672; 445.6933594; 21119139.77; 48019372.78 | 2.346571085 | 0.03122424971 | 0.03080205655 |
| 4 | reduced, set 0, k = 3, 3.125, 3.5625, 3.0625 | 396.9238281; 909.0722656; 12429347.9; 28111887.34 | 1.578250461 | 0.0346454751 | 0.03506586162 |
| 5 | full, set 0, k = 3, 3.375, 3.5, 3.1875 | 220.6005859; 542.1166992; 24758685.64; 59023204.08 | 2.750965072 | 0.03305995284 | 0.03256744318 |
| 6 | reduced, set 0, k = 3, 3.3125, 3.5, 3.0625 | 249.5068359; 637.246582; 8313348.344; 20433434.09 | 1.106330872 | 0.03175332816 | 0.03159048838 |
| 7 | reduced, set 0, k = 3, 3.375, 3.5, 3.3125 | 220.6005859; 542.1166992; 7427613.311; 17706980.61 | 0.941174825 | 0.03068283519 | 0.03030513293 |

Knapsack (paths; bandwidths of columns 1; 2 in bytes/s):

| No. | Paths | Bandwidths | Use | Value, optimization | Value, evaluation |
|---|---|---|---|---|---|
| 1 | 0 1 3 4 5 6 7 8 9 11 12 13 17 18 20 21 22 | 93787966.58; 203321800.7 | 0.9822309214 | 4.507413333 | 4.47451 |
| 2 | 0 1 3 5 6 7 8 9 10 11 12 13 17 18 20 21 22 | 79016792.7; 195650614.6 | 0.9451720514 | 4.398333333 | 4.34814 |
| 3 | 1 2 3 4 5 6 7 8 9 10 11 13 17 18 20 21 22 23 | 106976433.8; 167470995.1 | 0.9905225353 | 4.192273333 | 4.16627 |
| 4 | 3 5 9 11 14 18 21 | 62826188.8; 206818015.1 | 0.9991208459 | 2.57927 | 2.591363333 |
| 5 | 0 1 3 5 6 7 8 9 10 11 12 13 16 17 18 20 21 22 | 105959993.2; 351353786 | 1.697361285 | 4.777066667 | 4.763673333 |
| 6 | 0 1 2 3 4 5 6 7 8 9 10 11 13 17 18 20 21 22 23 | 120767759.6; 205175031.2 | 1.118219997 | 4.618693333 | 4.58579 |
| 7 | 1 3 5 6 8 9 11 12 13 17 18 20 21 22 | 48910120.4; 141936778.5 | 0.6856849204 | 3.620013333 | 3.5859 |

Open: a budget kept on the optimization sample can be slightly exceeded on the evaluation sample (knapsack: use 1.0053). E1 judges budgets on the optimization sample only. How the tool treats such a case is not
fixed here. Flatness and the uncertainties of the figure of merit and of the optimism are not judged by E1; they need tests of their own.

## P1: time and memory of the optimizer

Amended 2026-12-27 after review round 1, stricter: the tool leaves out events that no design can accept. The run is therefore made twice in one job, once
with all events kept, and both must pass. The distinct candidates are counted independently of the tool's own number.

Amended 2026-12-27 after review round 2, stricter: the run with all events kept must record that all were kept. The two offline cuts are now categorical
parameters in the script, as registered above; before, they were ordered levels.

Registered 2026-12-27 in T2. The limits are those of the task: at most 2 times the kernel per evaluation; the full run under 10 minutes on one core with a peak memory under 2 GB. Everything below them is a choice made here. This section replaces the remark "P1 is not registered here" near the top.

**Problem.** The samples of `trigger_kernel_benchmark.make_problem(6)`: 3 x 1e6 events, 8 float32 variables, double weights. Sample 1 gives the rate, 2 the signal, 3 the background.

- Paths: x0 > t0; x1 > t1 and x2 > t2; x3 > t3; x4 > t4 and x5 > t5. Offline: x6 > t6 and x7 > t7.
- 6 continuous parameters: t0 to t5, each in [0.5, 2.0], the range in which the kernel is timed. 2 categorical parameters: t6 and t7, each one of 0.5, 1.0, 1.5, 2.0. Every candidate then costs one kernel evaluation.
- Maximize the Asimov significance for s = 0.01 x the selected sum of sample 2 and b = 0.1 x that of sample 3, with the OR sum of sample 1 at most 1.5e5. One column; no prescale, headroom or dead time; no evaluation sample, so every figure is labelled.
- Method `nsga2`, seed 7301, no early stop. The run must evaluate **at least 10,000 distinct candidates**; a repeated candidate does not count. The budget given to the tool may be larger (about 11,000). In a trial of the library's NSGA-II with population 100, 10503 of 11000 candidates were distinct.

**Measurement.** One job, one node, one process at a time, one core (`sched_setaffinity`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`), local disk for the input:

1. the kernel: 200 calls of `time_kernel` after its warm-up call;
2. the optimizer through its command line, as a child process (`run_measured`): wall time from start to exit, CPU time and `ru_maxrss` from `wait4`;
3. the kernel again: 200 calls.

- Kernel number K = median of the 400 calls. If the two medians differ by more than 10 %, the node was disturbed: the job says nothing and is repeated, at most twice. This is not a fix attempt.
- **Time per evaluation = wall time of the whole process / number of distinct candidates.** Start, reading, preparation, search, front, uncertainties and output all count. Passes if it is at most 2 K.
- **Full run** passes if the wall time is below 600 s and `ru_maxrss` below 2e9 bytes. CPU time above 1.05 x the wall time means more than one core and fails.
- The job records the CPU model, node, NumPy version and all four numbers.

**Caching.** Anything prepared from the samples (sorted columns, histograms, bit masks of the 4 + 4 offline choices) and anything kept between candidates is allowed, because its time and memory are in the two numbers. Not allowed: fewer events, float16 or
binned variables, or another candidate's result for a candidate that differs in any gene. This is checked by the values: at the three points below, at the chosen design and at 20 designs of the front, the OR sum and the selected sums equal the kernel's within a relative 1e-9.
The kernel compares with thresholds rounded to float32. A comparison in double precision can differ by single events, so either result is accepted.

| t0 to t5; choices for t6, t7 (index from 0) | OR sum, sample 1 | Selected, sample 2 | Selected, sample 3 | Use | Significance |
|---|---|---|---|---|---|
| 0.75, 1.0, 1.0, 1.25, 0.75, 1.5; choices 0, 1 | 335858.6039 | 16499.87942 | 16484.97267 | 2.239057 | 3.998728571 |
| 1.5, 1.25, 1.0, 1.75, 1.0, 1.5; choices 2, 0 | 128020.2839 | 2615.282141 | 2690.532906 | 0.853469 | 1.569570664 |
| 2.0, 1.5, 1.5, 2.0, 1.5, 1.5; choices 1, 1 | 53660.97253 | 1402.932562 | 1392.278988 | 0.357740 | 1.169804071 |

**Expected.** Login node, only an indication (kernel 47 ms here, 20 to 23 ms on a compute node, job 9110171):

| Evaluation | Time/kernel |
|---|---|
| library NSGA-II with the kernel inside, all overheads | 1.06 |
| whole samples without blocks | 1.02 |
| copies of the selected events for every sum | 1.50 |
| Python loop over events (from 5000 events per sample) | 59 |

- The search itself costs 0.22 ms per evaluation. On a compute node 1e4 evaluations at 2 K take 6.7 to 7.7 minutes, so there the factor 2 is the stricter limit and the 10 minutes leave room.
- Reading the events in blocks leaves more room: without them the kernel took 1.7 times as long in the T0 result file.
- P1 cannot tell a tool at 1.9 times the kernel from one at the kernel's speed, and it has no toys: its false-fail is the scatter of the timing, against which the 10 % rule protects.

## T4: examples/trigger-space-spectrometer

Written before any gate run. Model, sizes and strengths are constants of `run.py`; ensembles are in
`tests/examples/test_trigger_space_spectrometer_closure.py` (`python3 -m tests.examples.test_trigger_space_spectrometer_closure ...`).
Study scripts, in `evidence/examples/`: `trigger-space-spectrometer_ensembles.py` and `trigger-space-spectrometer_optimizer_runs.py`,
results beside them (`.json`).

### Seeds
| Use | Seed |
|---|---|
| Example output: samples, hits, closure (+1, +2) | 20261227, 20261228, 20261229 to 20261231; tool simulation 71 |
| Ensembles | 90210001 (objectives), 90210012 (closure), 90210013 (weak), 90210014 (strong), 90210020 (optimizer, 240 runs) |
| Development and smoke tests | 901, 90210002, 5150, 424242, 1, 5 |
| **Gates, never used so far** | C5 nominal and specificity 61001; C5 weak 61002; C5 strong and flagged share 61003; E3 61004 |

Gates draw replica seeds with `numpy.random.SeedSequence(seed).spawn(200)`; E3 uses `draw_samples(61004, folder)`.

### C5
- 200 replicas. Bins: 10 cutoff bins of charge one (a quarter of a day) and 3 merged signal bins, one for each prescale column (whole mission); B = 13.
- Estimator: passed / kept probes of the unbiased path, plain counting. Interval: Clopper-Pearson, 68.27 %.
- sigma_true: binomial, `sqrt(e (1 - e) / N)` at the expected number of probes N of the generating model. Analytic, not from the ensemble.
- Bins hold different events, so they are independent and the gate runs without an ensemble. Ensemble of 4000: spread of the mean pull times sqrt(13) = 0.987,
  largest correlation of two bins 0.041 (78 pairs, standard error 0.016), pull widths 0.988 to 1.026.
- Expected N min(e, 1 - e) per bin: 6.5e4, 6.1e4, 5.7e4, 2.1e4, 8.4e3, 3.1e3, 380, 188, 105, 64; merged signal bins 165, 156, 47. Without the merging the signal bins
  have 10.5 to 63: the last ones are at the limit of 10, so they are merged.
- Dry blocks of 200 from the ensembles: nominal 20 of 20 pass, weak 0 of 10 pass, strong 0 of 10 pass.

### Negative closure
Hidden variable: orbit position u in [0, 1] inside a bin; veto rate over its mean 0.2 + 1.6 u. Injection: the unbiased path keeps an event with a probability in
proportion to 1 + c (2u - 1), in the bins of the low-cutoff column only. The calorimeter path is not changed.

| | Weak, c = 0.01 | Strong, c = 0.5 |
|---|---|---|
| Affected bins | cutoff_01, 02, 03 and negative_low_cutoff (4 of 13) | the same |
| Shift per affected bin, in sigma_true | -0.650, -0.627, -0.600, -0.033 | -32.5, -31.4, -30.0, -1.63 |
| Shift of the mean pull in its standard deviations (200 replicas) | 7.49 | 375 |
| Power of the bias clause of C5 | 0.99999 | 1 |
| Bias check, in sigma_check | 0.14 | 6.96 |
| Expected share flagged | 1.1 % | above 0.9999 |

- Bias check: weighted mean over the 10 cutoff bins of e(unbiased) - e(calorimeter), weights in proportion to 1/(1/N + 1/M) fixed before the data, variance from the
  pooled efficiency; two-sided 1 %. sigma_check = 0.00168. Ensemble: width of z 1.014, mean 0.000.
- Specificity: at most 6 of 200 flagged. Ensemble: 40 of 4000 flagged, at most 4 in a block of 200. Strong: 2000 of 2000 flagged.

### E3
Samples per role: 3000 expected crossing particles and 200 signal events in each of 10 bins. Objectives, on the optimization sample; the binned yield at the three
points on the evaluation sample, in one run of the optimizer with paired uncertainties of the ratio.

| | Point (threshold, planes, offline cut) | Chosen in 10 000 replicas | True loss in binned yield | Paired sigma | Expected margin | Lower 95 % |
|---|---|---|---|---|---|---|
| binned | 1.25, 3, 1.75 | 10 000 | - | - | - | - |
| efficiency only | 0, 3, 0.5 | 10 000 | 14.75 % | 0.31 % | 48.1 | 47.5 |
| mean rate | 2.5, 3, 3.0 | 10 000 | 6.73 % | 1.04 % | **6.48** | **6.41** |

- The gate asks for at least 3 times the uncertainty that the tool reports. 240 tool runs: mean 6.55, spread 0.89, smallest 3.67 (mean rate); mean 48.1, smallest 33 (efficiency only).
  Expected false-fail about 3e-4 for the mean rate, none for the other.
- The two terms of binned minus mean-rate yield are both positive at all 8 candidates (threshold x planes at the lowest allowed offline cut).
- Budgets: 40 kHz and 100 MB/s with headroom 0.2 in every orbit bin; live fraction at least 0.1. Expected largest input rate 8.2 kHz at the chosen point, 23 kHz at the loosest.
- Every variation of `VARIATIONS` that must hold keeps the budgets and 90 % of the nominal yield. Optimism expected near 0, uncertainty about 4000 of 331 000.

E2 does not apply (collider example only).

Corrections of 2026-12-28, after the gate runs. No registered value, seed or limit changes, and no gate number.
- The budgets above exclude no candidate: 23 kHz at the loosest one, 32 kHz allowed. A gate that "budgets hold" therefore tests little. A test with a budget of 7.5 kHz
  moves the choice of the search, and the project check then refuses the registered design.
- The rate of side-pair events in the samples (`ACCIDENTAL_HZ`) counts a coincidence of two side pairs more than once: 518 Hz instead of 493 Hz in the first bin, which
  is 0.04 % of the input rate. The generating model stays as registered; `expected_accidentals()` holds the correct rates.
- The efficiency plan of the negative path quoted the bias check of charge one. It now has its own, on negative particles, with the seed 20261232.
- New seeds, all outside the gates: 20261232, 424243, 424244, 5155 (tests and output), 90210030 (`trigger-space-spectrometer_accidentals.py`), 90210031 (trial of a test).

Correction of 2026-12-28 to the second point above. `expected_accidentals()` holds leading-order rates, not "the correct rates". In the first bin its sum of 561.1 Hz is
about 2 % above simulated hits (552.1 +- 1.3 Hz, `evidence/examples/trigger-space-spectrometer_accidentals.json`). The rate in the samples, 518 Hz, is 5 % above the
formula for the pairs (493 Hz) and 7 % above the simulated hits less the random coincidences (484 Hz). Against the hits the effect is 0.05 % of the input rate, not
0.04 %. The samples, the registered values and every gate number stay.

## T4: examples/trigger-streaming-reduction

Written 2026-12-27, checked again 2026-12-28 against the present run.py (both studies and the outputs reproduce), before any gate run. Study scripts (truth ensembles, no gate seed), in `evidence/examples/`:
`trigger-streaming-reduction_ensembles.py` and `trigger-streaming-reduction_search_stability.py`, results beside them (`.json`). All values are for the committed design: threshold 1.65 GeV, content `regional`, prescale 396 of the unreduced slices.

### Data and estimators

- Population: signal clusters in 10 bins of offline energy, edges 1.5, 1.66, 1.83, 2.03, 2.26, 2.53, 2.87, 3.30, 3.90, 4.95, 10 GeV, with the spectrum in the bin,
  the intensity mixture (1/6, 2/6, 3/6) and the occupancy (Poisson 2, 4, 6) of the signal. Truth = `true_efficiency(1.65)`:
  0.0463, 0.1455, 0.3433, 0.6153, 0.8468, 0.9563, 0.9787, 0.9800, 0.9800, 0.9800.
- Estimator U (unreduced slices): passed/all in each bin, all ~ Poisson with means 1113 to 1179. Estimator I (injected waveforms): passed/all, all = 1200 fixed.
- sigma_true = sqrt(e (1 - e)/N), e the truth, N the number of probes of the replica in that bin. Analytic: for given N the passing number is exactly binomial.
- Reported interval: Clopper-Pearson, 68.27 %.
- Bins are independent (different events; largest correlation of pulls in 4000 replicas 0.037, expected noise level about 0.04). U and I are independent.
  So `closure_gate` runs without an ensemble. The two estimators are judged by two gates of B = 10 bins each.
- Smallest N min(e, 1 - e): 22.4 (last bin), above 10.

### Gate runs

200 replicas each, `reference_replicas(seed, 200, 1.65, 396, loss)` of `tests/examples/test_trigger_streaming_reduction.py`.

| Run | Seed | Loss per interaction | Requirement |
| --- | --- | --- | --- |
| nominal | 20261501 | 0 | C5 passes for U and for I; the bias check flags at most 6 of 200 |
| weak | 20261502 | 0.007 | C5 of U fails |
| strong | 20261503 | 0.14 | the bias check flags at least 198 of 200; C5 of U fails |

These seeds were not used in any run. Ensembles used 7310000 to 7310015, 7320000 to 7320015, 7330000 to 7330015 (4000 replicas for each kind), 7340000 to 7340015
(binomial gates) and 7350000 to 7350047 (search). Tests use 101 to 106, the committed outputs 11 to 16.
Gate limits (B = 10, 200 replicas): mean pull within 0.0736, shape p > 0.001, coverage at least 0.6505.

### Planted fault

Shared latent variable: occupancy (background interactions in the slice). An unreduced slice with n interactions is lost with the probability 1 - exp(-loss n), before it is
stored. The same n lowers the online energy, so U comes out too high. Only U is affected; I is untouched. Expected shifts in units of sigma_true, by bin:

| Loss | Shift of the 10 bins | Mean | Slices left |
| --- | --- | --- | --- |
| 0.007 (weak) | 0.166, 0.254, 0.340, 0.367, 0.303, 0.147, 0.016, 0, 0, 0 | 0.159 | 0.968 |
| 0.14 (strong) | 2.72, 3.99, 5.03, 5.02, 3.74, 1.61, 0.16, 0, 0, 0 | 2.23 | 0.554 |

Affected bins: the first seven (f = 0.7), in practice the first six.

- **Weak: power 0.99994** (7.12 standard units against the 6.38 needed), closed form; 0.99996 with mean and spread of the bias clause from 4000 replicas. 20 of 20 blocks of 200 failed.
- **Bias check**: difference U - I of the efficiency of the whole population, weights = shares of the signal per bin, pooled variance, two-sided 1 %.
  Nominal sigma_check 0.00387; spread of z 0.979 in 4000 replicas.
- **Strong**: expected difference 0.0336, sigma_check at that strength 0.00458, ratio **7.34** (at least 6 required). Chance to miss one replica 1e-6; flagged 4000 of 4000.
- **Specificity**: flagged 39 of 4000 nominal replicas (0.98 %). At most 6 of 200: false-fail 0.37 % (0.43 % at exactly 1 %).

### False-fail of the positive closure

2000 gates per estimator with binomial counts: U fails 4, I fails 4, 8 of 2000 either one (0.4 %). In the 4000 full replicas (20 blocks) no gate failed; mean pull 0.007 +- 0.005 (U) and
0.005 +- 0.005 (I), width 0.998 and 0.999, coverage 0.714 and 0.719.
Total of the positive closure and the specificity: about 0.8 %.

### E3, M2, M3

The committed numbers come from fixed seeds, so the gate is their reproduction. Requirements: every budget (34 MB/s and 5000 slices/s; 0.2 fake bursts/s) holds with 20 % headroom in every
intensity, nominal and in every variation that must hold; optimism with its uncertainty and the flatness on the evaluation sample are in the output; every variation is listed.

- Expected over 24 repetitions of the search: the same design every time, feasible on the evaluation sample every time, the variations that must hold passed every time.
  Largest use of the allowed value over nominal and these variations 0.859 to 0.890.
- Optimism: mean 0.0000, spread 0.0025, reported uncertainty 0.0025. The committed value is 0.0038 +- 0.0025.
- Fake bursts at the highest intensity: 0.0022 per s nominal, 0.040 with 15 % more background, allowed 0.16.
- Online-input shifts: energy scale +2 % and -2 % (must hold). A shift of 2 % gives a Kolmogorov distance of 0.0153; the comparison with 11,515 recorded clusters flags from 0.0160.
- `background_surge` (60 % more background) does not have to hold and fails: 21 fake bursts per s. The failure stays in the output.
- This example has no E2 and no dead time.

## T4: examples/trigger-collider-two-level

Written 2026-12-28, before any gate run. Study scripts (truth ensembles, no gate seed), in `evidence/examples/`:
`trigger-collider-two-level_design_ensemble.py` and `trigger-collider-two-level_closure_ensembles.py`, results beside them (`.json`). Model and functions:
`run.py` of the example.

### Seeds

| Use | Seeds |
| --- | --- |
| **Gates, not used in any run** | nominal and specificity 62001, weak 62002, strong 62003, E2 and E3 62004 |
| Committed output (seen) | 20261227 |
| Design ensemble | 7000000 to 7001999 |
| Closure ensembles | [7100000, 0 to 999] nominal, [7200000, 0 to 79] weak, [7300000, 0 to 79] strong |
| Tests | 640001 to 640003 |
| Exploration of the model | 1 to 25, 100 to 103 |

Closure gates: `estimate(closure_counts(np.random.default_rng(seed), closure_model(), 200, coupling))`. Design gate: `results(62004)`.

### Data and estimators

- Efficiency of `single_lepton` at a threshold of 40 GeV in 10 bins of offline lepton momentum, edges 36, 38, 40, 42, 44, 47, 51, 56, 62, 71, 90 GeV. Truth: integral of the model,
  0.0273, 0.2380, 0.6566, 0.8716, 0.8994, then 0.9000 in five bins.
- Tag-and-probe: window minus sideband/2 (sideband twice as wide; background 15 % of the signal, own efficiency). Expected signal probes 2872 to 5494 per bin.
- Orthogonal reference: `met_reference` with its prescales 40, 200, 400; passed/all. Expected probes 1002 to 1918 per bin.
- sigma_true: from `reference_sizing.py` at the expected counts of the model, background subtraction included. Not from a replica. Tag-and-probe 0.0029 to 0.0102,
  orthogonal reference 0.0045 to 0.0144. In 10,000 replicas the width of the pulls is 0.994 to 1.014 in all 20 bins.
- Reported interval: Clopper-Pearson, 68.27 %, for the number of clean probes that has the propagated variance.
- Smallest N min(e, 1 - e): 35.5 (first bin of the reference), above 10.
- **Bins are treated as independent, B = 20 in one gate.** Both methods may share a lepton pair; 2.1 shared probes are expected per replica, of 14,000 in the reference, and the
  generator contains them. In 10,000 replicas: correlation of the same bin in both methods 0.001 +- 0.003 (mean of ten); largest of 190 coefficients 0.031, median expected 0.029;
  spread of the mean pull 1.002 +- 0.007 times 1/sqrt(20). So `closure_gate` runs without an ensemble.

### Gate runs, 200 replicas each

| Run | Seed | Coupling | Requirement |
| --- | --- | --- | --- |
| nominal | 62001 | 0 | C5 passes; the bias check flags at most 6 of 200 |
| weak | 62002 | 0.006153 | C5 fails |
| strong | 62003 | 0.067816 | the bias check flags at least 198 of 200; C5 fails |

Limits (B = 20): mean pull within 0.0520, shape p > 0.001, coverage at least the 0.1 % binomial quantile.
The couplings come from `injection_strengths(closure_model())`; the table gives them rounded.

### Planted fault

Shared latent variable: pileup. The identification probability becomes 0.9 (1 - coupling u), u = (pileup - mean)/22.5, mean over the recorded luminosity. Truth and tag-and-probe do
not move. The reference has mean u = -0.401 because of its prescales, so its efficiency rises by the same relative amount in all ten bins. **Affected: the 10 bins of the reference
(f = 0.5).**

| Strength | Relative shift | Shift in sigma_true, ten bins of the reference |
| --- | --- | --- |
| weak | 0.00247 | 0.015, 0.048, 0.113, 0.204, 0.271, 0.291, 0.295, 0.287, 0.299, 0.324 |
| strong | 0.02720 | 0.16, 0.52, 1.24, 2.24, 2.99, 3.21, 3.25, 3.16, 3.30, 3.57 |

- **Weak: power 0.99977**, closed form: the mean pull moves by 6.79 of its standard deviations, limit 3.29. Ensemble: 4000 replicas, 20 of 20 blocks of 200 failed; mean shift 6.79.
- **Bias check**: weighted relative shift of the reference against tag-and-probe, weights fixed beforehand, uncertainty from the data, two-sided 1 %. Expected uncertainty 0.00418, found 0.00417.
- **Strong: 6.5 sigma of the bias check** (at least 6 required). With the uncertainty from the data the mean is 6.99. Ensemble: 2000 of 2000 flagged, 10 of 10 blocks failed C5.
- The bias check does not see the weak fault (0.59 sigma, 2.6 % flagged); C5 does.

### False-fail

50,000 nominal replicas, 250 blocks of 200:

- C5 failed in 1 block (0.4 %; expected about 0.3 %), the shape clause of a block in the first 50. The next 200 blocks were run because of it, none failed. Coverage 0.701.
- Specificity: 1.02 % flagged in the first 10,000, 1.04 % in the other 40,000. More than 6 of 200 in 1 of 250 blocks (0.4 %); binomial at 1.02 %: 0.5 %.

### E2, joint against sequential

Same events, candidate values, budgets, headroom and plateau rule for both. Sequential: thresholds with the largest mean efficiency at budget for signal events in the loosest offline
acceptance, then the best offline cuts. Gain = difference of the mean Asimov significance on the evaluation sample; paired uncertainty from the influence of each event on the difference.
Requirement: gain >= -2.6 paired sigma, for seed 62004 and for the committed output.

Expected, 2000 studies (1999 with a result, see below):

- Gain **0.232, spread 0.112**; 5.5 % of the significance. Quantiles 2.5, 16, 50, 84, 97.5 %: 0, 0.135, 0.253, 0.330, 0.409.
- 12.9 % have gain and paired uncertainty 0: both designs accept the same evaluation events (2.1 % are the same design). The others: 0.267 +- 0.073, paired uncertainty 0.071 on average.
- The paired uncertainty is right: for the most frequent pair of designs (554 studies) the spread is 0.071 and its mean 0.068.
- Smallest gain in units of its uncertainty -0.85. No study failed E2. Committed output (seen): 0.156 +- 0.073.

A gain of 0 with uncertainty 0 passes. The gate therefore does not ask for a significant gain.

### E3, M2, M3

Requirements, for seed 62004 and the committed output: L1 rate (66 kHz, headroom 25 %), HLT rate (2.5 kHz, 10 %) and HLT bandwidth (2.3 GB/s, 10 %) hold in every pileup column, nominal
and in the three variations that must hold; all four variations are in the output; optimism has its uncertainty; the incremental menu holds the same budgets.

| Largest use of the allowed value, 1999 studies | HLT bandwidth | L1 rate |
| --- | --- | --- |
| nominal | 0.900 | 0.849 |
| background +10 % (must hold) | 0.990 | 0.934 |
| met scale +2 % (must hold) | 0.967 | 0.872 |
| lepton scale +1 % (must hold) | 0.909 | 0.862 |
| met noise +10 % | 0.940 | 0.897 |

- Every budget held in all 1999 studies. HLT rate: at most 0.64 of the allowed value. The figure of merit in a variation never fell below 0.999 of the nominal one (500 studies).
  - Correction of 2026-12-28, after the gate runs: this number is wrong. The variation "all background rates 10 % higher" changed the trigger rates only, not the
    offline background, so its figure of merit stayed at 1. With the background scaled there too, the same 500 studies give 0.9535 for it (0.95349 to 0.95350); the
    other three variations stay at 0.9992 or above. The target of 0.90 is unchanged and met. No budget, seed, limit or gate number changes.
- Optimism: mean 0.030 +- 0.004, spread 0.166, reported uncertainty 0.168.
- Incremental path: added in 500 of 500 studies, budgets held in all.
- The L1 limit was raised from 60 to 66 kHz while the model was built: with 60 kHz the variation of +10 % failed in 5 % of 112 studies. All numbers above are for 66 kHz.

### Fits without a result

Study 7000246 stopped: the met turn-on fit of `efficiency.py` in the high column reports that it did not converge. It counts as a study without a result, 1 of 2000. If seed 62004 stops
in this way, the gate has failed and is reported so; no other seed replaces it.

Note after the registration, before any gate run: the cause was a limit of 30 steps in the last search of `efficiency.py turn-on`, reached for a plateau within
1e-5 of 1. It is raised, with a test on this fit. The rule above and all numbers stay.

### Corrections of 2026-12-28, after the gate runs

No registered value, seed or limit changes, and the gates were not run again.

- The closure at 40 GeV tests the method. The committed design has a threshold of 45 GeV, and its plans of `single_lepton` quoted the bins, sizing and bias check of
  the closure. They now come from a simulated measurement at the threshold of the design (seed 641001, 2.5e5 s, bins shifted by the same 5 GeV).
- The efficiency gain of the added path left out the jet path. It now counts it with its prescale: 0.877 to 0.971 instead of 0.872 to 0.970 in the committed output.
- A pull with a sigma from the data has a bias of about 0.006 here. With 200 replicas C5 does not see it; with 20,000 replicas it fails, and the pull with the sigma
  of the model passes (8 of 8 seeds each). A test shows this with the seed 640032.
- New seeds, all outside the gates: 641001 (output), 640011 to 640013 and 640032 (tests), 640021 to 640024 (trial of the gate code), 640033 to 640039 (the 8 seeds above).

### Corrections of 2026-12-28, after the formal review of phase T4

No registered seed, limit or sample model changes, and the gates were not run again for these corrections.

- **E2, plateau rule.** The section says that both designs have the same plateau rule. That holds for the final offline cuts only. The first sequential step has no
  plateau rule: it chooses the trigger for signal events with met above 100 GeV, while the rule allows no met cut below 153 GeV. The registered gain comes from this
  choice. With met above 130 or 158 GeV as acceptance of the first step, the sequential method takes the met threshold and the cuts of the joint design, and the gain
  in the committed output is 0. With 168 GeV it is 0.156 again, because the met thresholds 120 and 130 GeV tie. Means of 30 other studies (seeds 650300 to 650329): 0.246
  (100 GeV), 0 in all 30 (130 GeV), 0.018 with 0 in 15 (158 GeV), 0.193 (168 GeV). The registered comparison and its numbers stay.
- **Design ensemble.** The numbers above are from 1999 studies. The evidence file was made again after the turn-on fit of study 7000246 was repaired: 2000 studies, none
  without a result; the 16 % quantile of the gain is 0.1356 (0.135 above). The README uses the file.
- **Pull with a sigma from the data.** "With 20,000 replicas it fails" is not certain. It failed for all 38 seeds tried here (8 above and 650000 to 650029) and for 19 of 20
  in the review. From the mean pull of 0.0073 the calculated power is 91 %. The test has a fixed seed.
- **Design gate.** Two conditions could not fail: a menu without an added path passed, and so did a variation that must hold but misses its target of 0.90. The judge now asks for
  the added path, for the target, and for every entry of `checks`. The record of the gate run and the repeat in the review have all of them fulfilled for seed 62004.
- **Path efficiencies.** They are now measured on the whole simulated data taking (2.2e7 pairs), and a reference counts only events that it keeps with its prescales.
  The uncertainty is 0.0041 instead of 0.0024 for `dilepton` and 0.0005 instead of 0.0002 for `jet`. No gate uses them.
- New seeds, all outside the gates: 650000 to 650029, 650100, 650200 to 650205 and 650300 to 650329 (studies for these corrections).

### Corrections of 2026-12-28, after the second formal review of phase T4

No registered seed, limit or sample model changes, and the gates were not run again for these corrections. The registered comparison and its numbers stay.

- **E2, origin of the gain.** The note above gives a wrong reason for the row of 168 GeV: "because the met thresholds 120 and 130 GeV tie". In the committed output they do not
  tie. One light event needs a lepton threshold of 30 GeV or less, and this fits in the budget only with a met threshold of 130 GeV; so the first step takes 30 and
  130 GeV, which needs more bandwidth (0.871 of the search budget) than 45 and 120 GeV (0.784). The gain is also not due to the goal of the first step alone. 168 GeV is the
  met cut of the joint design. What is missing there is the plateau rule in the first step: a threshold of 130 GeV needs a cut of 178 GeV.
- With the cuts of the joint design as acceptance (49 and 168 GeV) the two thresholds do tie, and the gain is 0.156. With the plateau rule added to the first step the
  sequential method finds the joint design, and the gain is 0. Means of the same 30 studies (seeds 650300 to 650329), each with the cuts of its own joint design: 0.273
  +- 0.041 without the rule, 0 in all 30 with it. For the acceptance of 30 and 168 GeV with the rule for met only: 0 in the committed study, mean -0.011 +- 0.012.
- **Bias check of `l1_met`.** Its second reference was `jet`, with prescale 2 at high pileup. Those events have less pileup and so less met noise, and the expected difference
  was not zero: 1.27e-4 of the events fail with the first reference, 0.87e-4 with the second (16 seeds); a pull beyond 2.576 is expected in 15 % of runs instead of 1 %.
  The second reference is now `dilepton`, without a prescale: 1.0 % of runs, mean pull -0.3 from the observed rates. The same change is made for `met`.
- **Bias check of `l1_jet`.** It is 2.75 sigma from zero in the committed output, and no text said so. The limit for the seven path checks together, two-sided 1 %, is 3.19 sigma.
  In 16 other seeds the mean pull is -0.1 +- 0.2 and none is beyond 2.3. The output now holds the largest pull and the limit. No gate uses them.
- New seeds, all outside the gates: 650400 to 650415 (path efficiencies) and 650500 (toys of the pulls).
