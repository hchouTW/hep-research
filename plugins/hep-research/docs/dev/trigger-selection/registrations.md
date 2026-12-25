# Values registered in T0

Registered 2026-12-25, before any gate run, on the numbers in `evidence/results/*.json` (`evidence/README.md` maps each
quoted number of the task to its script). No threshold of the task is changed. Where the task leaves a value open, or
its value does not reach the power or false-fail the task states, the stricter value below is registered:

| Gate | Task text | Registered | Reason |
|---|---|---|---|
| C1 | at least 10 heavy events per toy | 25 | power for the bandwidth 0.63 with 10, 0.994 with 25 |
| C2 | counting rule not named | first hit opens the window, consumed hits reset; `coincidence_logic.py` states its rule | quoted corrections fit this rule |
| C3 | tolerance 1e-3 "sigma" | standard error of the threshold | with the turn-on width only 128 of 200 toys reject a Hessian interval |
| C3 | "shape spread" not defined | largest deviation of the logistic and Gompertz fits from the error-function fit | the only definition tried that leaves the clause a content |
| C5 | power 0.999 at 0.20 | 0.21 on half of the bins | 0.20 gives 0.9988 |
| C6 | false-fail shown on 1e4 runs | 1e5 runs, N(1 - eps) >= 100 | 1e4 runs cannot show 0.2 % |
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

| Check | mu | Heavy fraction | s | Variance-ratio interval | False-fail | Power, variance 5 % low |
|---|---|---|---|---|---|---|
| rate, unweighted | 1000 | 0 | 0.10 % | 0.9967 to 1.0033 | 0.098 % | 1.000 |
| rate, Exp(1) weights | 2000 | 0 | 0.17 % | 0.9943 to 1.0057 | 0.128 % | 1.000 |
| bandwidth, unweighted | 1251 | 0 | 0.13 % | 0.9957 to 1.0043 | 0.121 % | 1.000 |
| bandwidth, Exp(1) weights | 2501 | 0 | 0.22 % | 0.9927 to 1.0074 | 0.135 % | 1.000 |
| rate, enhanced bias, weight 300, 25 heavy per toy | 46099 | 5.423e-04 | 0.62 % | 0.9797 to 1.0204 | 0.107 % | 1.000 |
| bandwidth, enhanced bias, weight 300, 25 heavy per toy | 46099 | 5.423e-04 | 0.90 % | 0.9716 to 1.0299 | 0.142 % | 0.994 |

Sum of the six false-fails: 0.73 %, under the 0.9 % of the task. Power against a 0.2 sigma bias: 0.998 for all.
Open: `trigger_rate.py` must be run with exactly these generators; prescales in (1) multiply the variance by d and
keep the ratio, so the unweighted row covers them only if the expected number of **accepted** events is 1000.

## C3: turn-on fit

- **Design.** 30 equal bins on 0-60, efficiency at bin centres, 500 events per bin, A = 0.97, mu = 30, sigma = 5,
  error function. Plateau value: the curve at x = 60. Bounds 0 < A <= 1, sigma > 0; efficiency clipped to
  [1e-12, 1 - 1e-12]. Threshold at 0.99 of the plateau value (truth 41.63).
- **c_ref** = 0.6718 +- 0.0074 (4000 toys, seed 403, zero root failures). Cross-check with 1e5 toys: 0.6809 +- 0.0015.
  Gate |c - c_ref| <= 0.0423, that is 0.629 to 0.714. False-fail 0.1 % by construction; given the 1e5-toy value it is
  0.07 %. Stop rule: upper 99 % bound 0.691, no stop. Power 1.000 against coverage 0.843 and 0.520.
  Recommendation: also record the 1e5-toy value; it costs seconds.
- **Deterministic clause.** 200 toys, seed 6101. The tolerance is 1e-3 times the **standard error of the threshold**
  (0.31 on this design, 0.063 of the turn-on width). The reference agrees with a second optimizer within 1e-9; Hessian
  endpoints miss by at least 0.0069 on every toy, so the power is 1.
- **c_out.** Truth: Gompertz A*exp(-exp(-(x - 28)/4)), fitted with the error function. The fitted threshold is biased by
  -6.13, about 20 statistical errors, so the coverage is decided by the shape spread:
  - statistical interval only: 0 of 20,000 toys;
  - spread = largest deviation of the logistic and Gompertz fits from the error-function fit: c_out = 0.503 +- 0.004,
    gate at least 0.469 (false-fail 0.21 % with 20,000 reference toys, 0.72 % with 4000);
  - spread from the logistic fit only: 0.
  Registered: register the largest-deviation definition and 20,000 toys. Open: the task does not define "spread across
  shapes"; T1 must implement exactly this definition or c_out must be recomputed. A half-range definition gives
  coverage near 0, which would make the clause empty.
- **Falling edge.** Truth mu = 15, sigma = 4, falling edge at 48 with width 4. sigma_true = 0.105 (4000 toys). The mean
  pull has an intrinsic bias of -0.012 +- 0.005. False-fail below 1e-4; power against an edge bias of 0.15, 0.20 and
  0.25 sigma_true: 0.89, 0.9997, 1.0000. Register the bias 0.2 sigma_true.

## C4: online-input shift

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
