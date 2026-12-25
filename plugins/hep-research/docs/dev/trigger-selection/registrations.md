# Values registered in T0

Registered 2026-12-25, before any gate run, on the numbers in `evidence/results/*.json` (`evidence/README.md` maps each
quoted number of the task to its script). No threshold of the task is changed. Where the task leaves a value open, or
its value does not reach the power or false-fail the task states, the stricter value below is registered:

| Gate | Task text | Registered | Reason |
|---|---|---|---|
| C1 | prescales not specified | check (1): coherent prescales with one common d and overlapping paths. Two **additional** checks: independent prescales, overlapping paths, own interval | with independent prescales an event that fires m paths has the weight 1/(1 - (1 - 1/d)^m); the interval of check (1) then fails correct code in 0.17 to 1.03 % of runs |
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
| C5 | power 0.999 at 0.20 | 0.21 on half of the bins | 0.20 gives 0.9988 |
| C6 | false-fail shown on 1e4 runs | 1e5 runs, N(1 - eps) >= 100 | 1e4 runs cannot show 0.2 % |
| C6 | number of signal probes not specified | fixed number S; the background counts are Poisson | the formula of section 6 is exact to first order for both; Poisson adds 0.3 % to the variance at S = 1000 |
| E3 | 5.4 sigma per test | 5.58 sigma per test | two tests at 5.4 fail correct code in up to 1.6 % |

P1 is not registered here. The reference kernel reads the events in blocks of 65,536 and takes 40 ms on the login
node (25.7 ms quoted for another machine), so 1e4 evaluations at kernel speed take 6.7 minutes against the limit of 10.
Without blocks it took 69 ms; the sums agree to 4e-16. At the allowed 2 times the kernel the run would take
13.5 minutes there, so on such a machine the 10-minute limit is the stricter one. The kernel is timed on a compute node in
T2, before the optimizer is judged.

## C1: weights, sizes, acceptance regions

- **N_eff.** The expected Kish N_eff of the OR is at least 1000, for the rate weights w and for u = w*size alike.
- **Size distribution.** Gamma with shape 4 and mean 1 (kurtosis 4.5, E[size^2] = 1.25), independent of the weight.
  Cap: kurtosis at most 5. A log-normal with sigma = 1 is excluded.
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

  That is 7318 (rate) and 8513 (bandwidth) generated events per toy that fire, and N_eff = 1000. The mean size depends on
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
| no C(n,k) | grid, every point with n > k (at least 28) | 136 | 133 |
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
