# Values registered in T0

Registered 2026-12-25, before any gate run, on the numbers in `evidence/results/*.json` (`evidence/README.md` maps each
quoted number of the task to its script). No threshold of the task is changed. Where the task leaves a value open, or
its value does not reach the power or false-fail the task states, the stricter value below is registered:

| Gate | Task text | Registered | Reason |
|---|---|---|---|
| C1 | prescales not specified | one common prescale; mixed prescales need their own interval | the unweighted interval fails correct code in 4.8 % of runs with a tenth of the events at weight 10 |
| C1 | at least 10 heavy events per toy | 25 | power for the bandwidth 0.63 with 10, 0.994 with 25 |
| C2 | counting rule not named | first hit opens the window, consumed hits reset; `coincidence_logic.py` states its rule | quoted corrections fit this rule |
| C2 | false-fail not stated; sigma_sim not defined | sigma_sim from the scatter of blocks; at most two correlation-model comparisons; whole gate 0.68 % | 1/sqrt(coincidences) is 5.6 times too small for clustered coincidences |
| C3 | one toy design | a second design whose plateau is not reached inside the range, and a third with a Gompertz truth | the first design cannot see the asymptote used as plateau value |
| C3 | shape spread not compared per toy | compared on all 600 toys within 1e-3 standard errors | the coverage clause also passes wrong definitions |
| C3 | tolerance 1e-3 "sigma" | standard error of the threshold | with the turn-on width only 128 of 200 toys reject a Hessian interval |
| C3 | "shape spread" not defined | largest deviation of the logistic and Gompertz fits from the error-function fit | the only definition tried that leaves the clause a content |
| C4 | limit written as 0.935 | the exact 0.95 - 3 sqrt(0.95*0.05/2000) = 0.93538: at least 1871 of 2000 toys | the stricter reading |
| C5 | power 0.999 at 0.20 | 0.21 on half of the bins | 0.20 gives 0.9988 |
| C6 | false-fail shown on 1e4 runs | 1e5 runs, N(1 - eps) >= 100 | 1e4 runs cannot show 0.2 % |
| C6 | number of signal probes not specified | fixed number S; the background counts are Poisson | the formula of section 6 is exact to first order for both; Poisson adds 0.3 % to the variance at S = 1000 |
| E3 | 5.4 sigma per test | 5.58 sigma per test | two tests at 5.4 fail correct code in up to 1.6 % |

P1 is not registered here. The kernel takes 65 ms on the login node (25.7 ms quoted), so 1e4 evaluations at kernel speed
take 11 minutes there against the limit of 10. The kernel is timed on a compute node in T2, before the optimizer is
judged; if the limit cannot be met by a correct optimizer, the maintainer decides.

## C1: weights, sizes, acceptance regions

- **N_eff.** The expected Kish N_eff of the OR is at least 1000, for the rate weights w and for u = w*size alike.
- **Size distribution.** Gamma with shape 4 and mean 1 (kurtosis 4.5, E[size^2] = 1.25), independent of the weight.
  Cap: kurtosis at most 5. A log-normal with sigma = 1 is excluded.
- **Weights.** (1) 1, with prescales applied; (2) Exp(1); (3) enhanced bias: weight 1, plus weight 300 with a
  probability that gives **25** expected heavy events per toy. The task's minimum of 10 meets its power statement for
  the rate, but not for the bandwidth, because the sizes widen the heavy-event sum (power 0.63).
- **Acceptance.** |mean pull| <= 0.11 and the variance ratio inside the interval below (0.05 % per side, from the
  sufficient-statistics simulation; the table's false-fail is the union, measured on an independent half).

| Check | mu | Heavy fraction | s | Variance-ratio interval | False-fail | Power, variance 5 % low | 5 % high |
|---|---|---|---|---|---|---|---|
| rate, unweighted | 1000 | 0 | 0.10 % | 0.9967 to 1.0033 | 0.098 % | 1.000 | 1.000 |
| rate, Exp(1) weights | 2000 | 0 | 0.17 % | 0.9943 to 1.0057 | 0.128 % | 1.000 | 1.000 |
| bandwidth, unweighted | 1251 | 0 | 0.13 % | 0.9957 to 1.0043 | 0.121 % | 1.000 | 1.000 |
| bandwidth, Exp(1) weights | 2501 | 0 | 0.22 % | 0.9927 to 1.0074 | 0.135 % | 1.000 | 1.000 |
| rate, enhanced bias, weight 300, 25 heavy per toy | 46099 | 5.423e-04 | 0.62 % | 0.9797 to 1.0204 | 0.107 % | 1.000 | 1.000 |
| bandwidth, enhanced bias, weight 300, 25 heavy per toy | 46099 | 5.423e-04 | 0.90 % | 0.9716 to 1.0299 | 0.142 % | 0.994 | 0.984 |

Sum of the six false-fails: 0.73 %, under the 0.9 % of the task. Power against a 0.2 sigma bias: 0.998 for all.
**Prescales in check (1).** The registered design uses **one common prescale d for every path**, so that every accepted
event has the same weight d. d cancels in the variance ratio, and the two unweighted rows hold for any d, provided the
expected number of **accepted** events is 1000 (rate) and 1251 (bandwidth). They do not hold when accepted events carry
different weights: with a tenth of the accepted events at weight 10 they fail correct code in 4.8 % of runs.

For mixed prescales the interval comes from the actual weights: give the expected numbers of accepted events per toy
and their weights (1/P(kept) of each fired pattern) to `mixed_weight_acceptance` in `evidence/rate_gate_design.py`,
before the run. s = sqrt(sum(n w^4)/1000)/sum(n w^2). Not registered, as examples with N_eff = 1000 and prescales 1 and 10:

| Accepted events at weight 10 | Rate interval | Bandwidth interval |
|---|---|---|
| 10 % | 0.9945 to 1.0055 | 0.9929 to 1.0071 |
| 50 % | 0.9964 to 1.0036 | 0.9954 to 1.0046 |

Open: `trigger_rate.py` must be run with exactly the registered generators.

## C2: accidental rates

- **Simulation error.** sigma_sim is the scatter of 400 equal blocks of hits, not 1/sqrt(coincidences). The two agree
  where coincidences are independent (true scatter / sigma_sim 0.95 to 1.05 +- 0.04 on nine points, down to 20
  coincidences). For the busy fast channel under pulse-overlap about 30 coincidences share one slow gate:
  true scatter / sigma_sim is 1.01 +- 0.04, against 5.6 for 1/sqrt(coincidences).
- **Grid.** 31 points per rule: 26 with equal channels, 2-of-2 with rates and widths spread by 10 in both orders, 3-of-4
  at validity 0.05 and 0.1, and the busy fast channel. The task lists the last one under "both window conventions": under
  pulse-overlap (validity 0.004) it tests the accuracy bound, and the validity flag must be set to valid; under
  first-hit-window (validity 30) the bound says nothing, and only the flag (invalid) is tested. The busy channel runs to the
  cap of 5e7 hits, sigma_sim = 1.5 %.
- **False-fail of the accidental-rate gate**, |delta| <= 2 v + 3 sigma_sim at every point, from the exact deviations (for
  first-hit-window with k = 3 from runs with 4e5 coincidences, or 1e8 hits, moved by 2 errors to the bad side):

| Rule | Points with an accuracy test | False-fail, sum over points | Largest point |
|---|---|---|---|
| first hit, reset (registered) | 30 | 0.038 % | 0.015 % |
| first hit, fixed window | 30 | 0.047 % | 0.012 % |
| pulse-overlap | 31 | 0.059 % | 0.057 % |
| all three | 91 | 0.143 % | |

- **Efficiency clause.** The exact k-of-n comparison (1e-12) cannot fail by chance. Each comparison of the correlation
  model within 3 sigma_sim fails correct code in 0.27 %. Registered: **at most two** such comparisons.
- **Whole C2 gate:** at most 0.14 % + 0.54 % = **0.68 %**, even when all three rules are run.
- **Power.** Leaving out C(n,k) misses the bound by at least 29 sigma_sim at every point with n > k. A swapped convention
  changes the 3-of-4 formula by a factor of 0.46 or 2.16, against a bound of at most 0.23.
- Seed of the committed grid: 46 (child seeds in the result file). The gate run uses new seeds and records them.

## C3: turn-on fit

- **Design.** 30 equal bins on 0-60, efficiency at bin centres, 500 events per bin, A = 0.97, mu = 30, sigma = 5,
  error function. Plateau value: the curve at x = 60. Bounds 0 < A <= 1, sigma > 0; efficiency clipped to
  [1e-12, 1 - 1e-12]. Threshold at 0.99 of the plateau value (truth 41.63).
- **c_ref** = 0.6718 +- 0.0074 (4000 toys, seed 403, zero root failures). Cross-check with 1e5 toys: 0.6809 +- 0.0015.
  Gate |c - c_ref| <= 0.0423, that is 0.629 to 0.714. False-fail 0.1 % by construction; given the 1e5-toy value it is
  0.07 %. Stop rule: upper 99 % bound 0.691, no stop. Power 1.000 against coverage 0.843 and 0.520.
  Recommendation: also record the 1e5-toy value; it costs seconds.
- **Deterministic clause.** Three designs of 200 toys, all on 0-60 with 500 events per bin. On every toy the two interval
  endpoints **and the shape spread** agree with the reference within 1e-3 times the **standard error of the threshold**.
  The reference's failure count (interval roots and the three shape fits) must be zero. Distances are in standard errors:

| Design | Truth | Seed | Reference failures | Second optimizer, endpoints, largest | Same, shape spread | Hessian endpoints, smallest | Asymptote as plateau, smallest | Other spread definitions, smallest |
|---|---|---|---|---|---|---|---|---|
| A | erf, mu = 30, sigma = 5 | 6101 | 0 | 1e-09 | 1.5e-05 | 0.0069 | 7.4e-08 | 10 |
| B | erf, mu = 45, sigma = 6 | 6102 | 0 | 1.7e-09 | 8.9e-06 | 0.041 | 2.1 | 1.5 |
| C | gompertz, mu = 28, sigma = 4 | 6103 | 0 | 1.1e-09 | 2.7e-05 | 0.074 | 3.9e-11 | 8.7 |

  - Design B is still rising at x = 60 (0.994 of the asymptote), so a tool that takes A for the plateau value instead
    of the maximum over the range fails on all 200 toys. Designs A and C cannot see this error.
  - B also puts the Gompertz amplitude on its bound A = 1 in all 200 toys, so the bound is tested.
  - Other spread definitions tried: logistic only, half range, standard deviation of the three thresholds.
  - False-fail: the toys and tolerances are fixed, so nothing is added to the chance of failing correct code; the
    reference's own numerical error is at least 36 times below the tolerance. Power against a Hessian interval, the asymptote
    and the other spread definitions is 1. C3 as a whole: 0.1 % (band) + 0.21 % (out-of-family) + below 0.01 % (edge).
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
