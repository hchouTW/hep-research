# Evidence package: independent reference scripts and reproduced numbers

Development record of the trigger-selection task (not shipped). Status: `synthetic`; every number is a simulation or
exact arithmetic.

The original evidence scripts are lost. These scripts were written new from the task text (v4.0) alone. A seed of an
original script therefore cannot reproduce its draws, even where the same seed is used here: agreement is judged
statistically. "Agrees" means within 2 combined standard errors, or equal to the quoted digits. Where the task states no
error, only the error found here counts (for coincidences the task's 0.7 %, see below). A quoted "about" or "at least" is
taken at its word. A value that meets none of these is given with its difference.
Where the task does not state a parameter, the row says which value is used, and several values are shown where the
result depends on it. Three such choices were made knowing the quoted numbers, so agreement there is weaker evidence:
the counting rule of overlapping windows, the opposite ordering of rates and widths in the 3-of-4 points (of five
arrangements tried, it alone gives 100-940 and 0.46-2.16), and the log-width 1 of C4. No threshold was changed.

## Running

`python3 <script>.py [--fast] [--processes 1..4] [--seed N] [--results-file results/<script>.json]`, with NumPy 2 and SciPy;
set `OMP_NUM_THREADS=1`. The committed `results/*.json` are full runs with the default seeds and hold every value
below. Child seeds are derived from the default seed inside each script. `slurm-needed.md` lists what is left for a job.

## Scripts and the original names they replace

| New script | Replaces | Content |
|---|---|---|
| `accidental_coincidence_simulator.py` | `accruns.py`, `acc3s.py`, `uneq2.py` (simulator part) | **Importable reference (a).** k-of-n accidental rate for per-channel rates and widths, both window conventions, streamed; sigma_sim from the scatter of blocks; exact rates (reset: k = 2 only); self-test |
| `accidental_rate_checks.py` | `acc.py`, `acc2.py`, `acc3.py`, `acc4.py`, `accruns.py`, `uneq.py`, `uneq2.py`, `uneqstat.py` | quoted accidental-rate numbers and the C2 grid |
| `k_of_n_efficiency_reference.py` | none (required by C2) | exact k-of-n efficiency in rationals; common-mode correlated model |
| `burst_window_rate.py` | `burst.py` | sliding window against fixed bins |
| `rate_gate_design.py` | `gates.py` (C1 part), `c1mix.py`, `c1m.py` | C1 false-fail and power |
| `turn_on_profile_reference.py` | `c3prof_f.py` (also `c3prof.py`, `c3prof_s.py`) | **Importable reference (b).** Profile-likelihood turn-on fit; counts root and fit failures |
| `turn_on_coverage_study.py` | `c3.py`, `c3h500.py`, `h50.py`, `c3num.py` | C3 coverage, c_ref, c_out, falling edge |
| `emulation_gate_design.py` | `online.py`, `ks.py`, `trigsel_gates_v31.py` (C4 part) | C4 interval coverage and Kolmogorov-Smirnov power |
| `closure_gate_design.py` | `c5.py`, `c5tp.py`, `c5small.py`, `c5_calib_v33.py`, `trigsel_gates_v31.py` (C5 part) | C5 calibration and injections |
| `sizing_gate_design.py` | `sb.py`, `sbside.py`, `trigsel_gates_v31.py` (C6 part) | C6 inflation, false-fail, power |
| `sizing_formula_reference.py` | none (required by C6) | **Importable reference (d).** Closed form of the sizing, exact comparison points, largest integer prescale, planted wrong formulas |
| `objective_margin_design.py` | none (arithmetic of E2 and E3) | margins and the f_live identities |
| `trigger_kernel_benchmark.py` | `bench.py` | **Importable reference (c).** P1 kernel |
| `optimizer_gate_design.py` | none (required by E1 and P1; written in T2, before the optimizer) | **Importable reference (e).** Three toy problems with exhaustive optima and fronts, the judge of E1, search difficulty, planted wrong implementations; the P1 problem and its measurement. Never imports the optimizer; uses the shipped `design_search_lib` for the difficulty study. About 17 minutes with 2 processes, 2.1 GB |
| `evidence_common.py` | none | command line, JSON, process pool |

## Numbers: coincidences and bursts

delta = simulated rate / leading-order formula - 1. The task does not say how overlapping windows are counted, and the
correction depends on it. "Reset" = every hit opens a window, and hits of a found coincidence are consumed; "fixed" =
no new window while one is open; "overlap" = up-crossings of the number of raised gates. Quoted numbers without a
stated error are given the task's 0.7 % (2e4 coincidences).

| Quoted | Where | Seed | Reproduced (reset; fixed; overlap) | Verdict |
|---|---|---|---|---|
| 2-of-2: -1.0 +- 0.6 % at 0.010 | C2 | 46 | -0.82; -1.45; -0.50, each +- 0.16 % (exact -0.99; -1.24; -0.75) | agrees with all rules |
| 2-of-2: -2.0 +- 0.6 % at 0.020 | C2 | 46 | -2.05; -2.32; -1.41, each +- 0.16 % (exact -1.96; -2.45; -1.49) | agrees with all rules |
| 2-of-32: mean -2.70 %, spread 0.37 over seeds 501-506 at 0.020 | sections 7, C2 | 501-506 | mean -2.93; -2.98; -2.03 +- 0.15 %; spread 0.46; 0.46; 0.43 (exact -2.86; -2.90; -1.95) | agrees with reset and fixed; the exact overlap value is off by 0.75 % (5 sigma) |
| 2-of-16: -13.1 % at 0.1 | C2 | 46 | -12.63; -13.27; -9.44 +- 0.17 % (exact -12.63; -13.22; -9.23) | agrees with reset and fixed only |
| 3-of-16: -11.9 % at 0.1 | C2 | 46 | -11.46; -13.98; -9.33 +- 0.17 % (exact: fixed -14.40, overlap -8.95) | agrees with reset only |
| 2-of-32: -3.2 % at 0.02 | Open Question 4 | exact | -2.86 % (reset) | a fluctuation of a single original run; superseded by the -2.70 % of C2 |
| relative error about -(0.7 to 1.6) n R tau | section 7 | 46 | grid of equal channels: overlap -0.64 to -0.98, fixed -1.13 to -1.52 (exact), reset -0.75 to -1.45 (exact for k = 2, simulated for k = 3) | similar range, but the edges differ: -0.64 to -1.52 against -0.7 to -1.6 |
| 3-of-3 at 0.05: about 1.4e4 coincidences, 0.85 % | C2 | 46 | 1.39e4 and 0.85 % from the leading-order formula and the hit cap; 1.34e4 and 0.87 % simulated | the quoted values agree with the formula; the simulated count is 4 % lower, as the correction requires |
| 3-of-4, spread 10, validity 0.01: 100-940 coincidences under the cap, sigma 3-10 % | C2 | exact | 102 (first-hit) and 937 (overlap), with rates and widths in opposite geometric order | agrees |
| swapped convention "off by 0.46-2.16" | C2 | exact | formula **ratios** 0.463 and 2.159 | agrees, but these are ratios, not relative errors (-0.54 and +1.16) |
| busy fast channel: sum(R tau) = 0.004, (sum R) max tau = 30, formula 30 times too high | sections 7, C2 | 4602 | 0.004, 30.0, 30.2 +- 0.4 | agrees |
| the simulation exceeds the formula at some points (unequal channels) | section 7 | 46 | only within errors (largest +0.8 +- 0.7 % at one of 94 points, true value -0.5 %) | not confirmed as a real excess |
| \|delta\| <= 2 v + 3 sigma_sim on the grid | C2 | 46 | holds at all 94 points that test the accuracy (32 points for each of the three rules, without the busy fast channel under the two first-hit rules, which tests only the flag), with sigma_sim from the scatter of blocks | agrees |
| sliding / fixed burst rate 6.5 at lambda tau = 2, m = 10 | section 7 | 61 | 6.59 +- 0.03 counting each burst once; 8.21 +- 0.03 counting up-crossings | not equal: 6.59 rounds to 6.6. Compatible if the original error was at least 0.04, and only when each burst is counted once |

## Numbers: C1

| Quoted | Seed | Reproduced | Verdict |
|---|---|---|---|
| s = 0.17 % for Exp(1), N_eff = 1000, mu = 2000 | exact | 0.173 % | agrees |
| weight 300, p = 1e-6, mu = 1090: about 1 heavy event in 1000 toys; Gaussian tolerance fails 0.5 %; power 0.001 | 401 | 1.09; 0.52 % for the variance part, 0.56 % with the bias part; 0.0009 | agrees; 0.5 % is the variance part, the union rounds to 0.6 % |
| Exp(1): a single check fails 0.14 % (bias 5e-4, variance 1e-3) | 401 | 0.127 % for the union (bias 5.0e-4, 5.0e-4 exact) | the two parts agree. The union is lower than the quoted 0.14 % by 0.013 %, compatible if the original error was at least 0.007 %; the two parts overlap, so it is below their sum of 0.15 % |
| variance part at 0.075 % per side: union 0.15-0.19 % (weights 300, 30, 10) | 401 | 0.152; 0.175; 0.186 % | agrees |
| power 0.98 against a 5 % variance underestimate, weight 300 | 401 | 0.976 (rate, 10 heavy events per toy) | agrees for the rate only; the **bandwidth** check has 0.63 at the same 10 heavy events (../registrations.md) |
| log-normal sizes, sigma = 1: nominal 0.05 % tail becomes about 0.2 % | 401 | 0.24 % (matched gamma), 0.23 +- 0.08 % (4000 simulated) | agrees |
| bias part: power 0.998 against 0.2 sigma | exact | 0.9978 | agrees |
| pull with reported sigma: skewed about -0.93/sqrt(N_eff) | 21 | Exp(1): -0.743/sqrt(N_eff), theory -0.75 | **disagrees** for Exp(1); the weight distribution of `gates.py` is not stated (the coefficient is -E[w^3]E[w]/(2E[w^2]^2): -0.5 unweighted, -4.8 for the weight-300 mixture, -0.90 for Exp(1) weights with the Gamma sizes of the bandwidth check) |
| ... and fails 1.8 % of correct implementations at N_eff = 2000 | 21 | Exp(1): 0.16 % with the +-0.11 band | **disagrees**: even a shift of -0.93/sqrt(2000) = -0.021 gives 0.24 % with this band. Not reproducible without the original weights and band. The conclusion (do not use this pull) holds for the weight-300 mixture |

## Numbers: C3

Design proposed here, because the task gives only bins, events and plateau: range 0-60, mu = 30, sigma = 5,
A = 0.97, efficiency taken at bin centres. Scans use 1e5 toys per point.

| Quoted | Seed | Reproduced | Verdict |
|---|---|---|---|
| Hessian coverage 0.662 +- 0.010 at 50 events per bin | 31 | 0.676 +- 0.0015 (three other designs: 0.678, 0.677, 0.674) | agrees (1.4 sigma) |
| Hessian coverage 0.665 +- 0.010 at 200 | 32 | 0.680 +- 0.0015 | agrees (1.5 sigma) |
| Hessian coverage 0.684 +- 0.013 at 500 | 33 | 0.680 +- 0.0015 | agrees |
| profile coverage at 500: 0.707 +- 0.027, 0.661 +- 0.012, 0.677 +- 0.019, "about 0.67 pooled" | 33; 403 | 0.681 +- 0.0015; 0.672 +- 0.007 (4000 toys) | agrees (the second is 1.7 sigma low) |
| profile 0.671 +- 0.009 and Hessian 0.673 +- 0.009 at 50 | 31 | 0.680 and 0.676, +- 0.0015 | agrees |
| "undercovers in the tail", a band around 0.6827 fails about 20 % | 31 | true coverage 0.676-0.681, at most 0.007 below nominal | the undercoverage is **mostly a fluctuation of the original runs**. With 0.662 taken as true, a 2.58 sigma band fails 28 %; with 0.680 it fails 1.3 % |
| asymmetry 0.6-0.9 % of sigma per side; Hessian endpoints miss by 0.006-0.009 sigma on every toy | 6101 | design A: mean shift 0.5 % and 1.1 %; larger miss per toy at least 0.0069; 200 of 200 toys miss by more than 1e-3 and 3e-3. Smallest, median and largest miss: 0.0069, 0.021, 0.059 | the size of the smallest miss agrees, the range 0.006-0.009 "on every toy" **does not**. The conclusion holds **if sigma is the standard error of the threshold**. If sigma is the turn-on width (error/width = 0.063), only 128 of 200 toys miss by more than 1e-3 |
| two optimizers agree to 6e-9 sigma | 6101 | 1e-9 | confirmed as a bound; other optimizers, so not the same number |
| Delta NLL mis-scaled by 2: coverage 0.84 or 0.52 | exact; 33 | 0.843, 0.520; 0.841, 0.520 | agrees |
| spurious stop about 9 % if the true value is 0.66 | exact | 9.1 % | agrees |
| out-of-family clause false-fail about 0.7 % | exact | 0.72 % with 4000 reference toys | agrees |

## Numbers: C4

| Quoted | Seed | Reproduced | Verdict |
|---|---|---|---|
| coverage at 1e-3, n = 1e4: CP 0.9755, Wilson 0.9627, Wald 0.9259 | exact | 0.9755, 0.9627, 0.9259 | agrees |
| Wald rejected with power 0.94 (passes with 0.06) | exact | passes with 0.052 at the exact limit 0.93538 (1871 of 2000), 0.062 at the rounded 0.935 (1870) | agrees for the limit 0.935, which the original must have used; the gate registers 0.93538 |
| KS power at a 2 % shift, log-normal: 0.99; 0.995 +- 0.003 | 204 | 0.9957 +- 0.0005 (log-width 1; the task does not state the width) | agrees with 0.995 +- 0.003; higher than the other quoted value 0.99, which has no error |
| exponential: 0.98 | 204 | 0.9874 +- 0.0008 | higher than quoted by 0.007: it rounds to 0.99. Compatible only if 0.98 is truncated, or came from about 1000 toys or fewer |
| binned chi-square: 0.23-0.67 | approximation | 0.72 (50 bins), 0.48 (100), 0.27 (200) | similar range, not equal: 0.27-0.72 against 0.23-0.67; the binning is not stated |
| p >= 0.9943 gives P = 0.67 %; point estimate at least about 0.9952 from 2e4 toys | exact | 0.67 % at 0.9943; estimate 0.9952 | agrees |
| specificity clause 0.26 % | exact | 0.26 % at exactly 1 %; 0.37 % at the measured null rate 1.03 +- 0.07 % | agrees |

## Numbers: C5 and section 10

Ten bins at 0.99 are given; the other ten are not. Values are for 0.50-0.95 evenly spaced (default), then all at 0.90,
then all at 0.50.

| Quoted | Seed | Reproduced | Verdict |
|---|---|---|---|
| coverage limit 0.6597 for B = 20 | exact | 0.65975 | agrees |
| false-fail 0.18 % (9 of 5000) at N = 1000 | 301 | 0.24; 0.17; 0.16 %, each +- 0.03 % (20,000 experiments) | agrees |
| power 0.998 against a common 0.1 sigma bias | 311 | 0.9995 +- 0.0006 (2000 experiments); arithmetic of the bias part 0.9988 | higher than quoted by 0.0015 (2.5 of its errors), and 0.9988 rounds to 0.999. Compatible if the original error was at least 0.0005 |
| Wald flagged 100 % at N = 200, 34 % at 1000 | 312 | 100 % for all; 35.6; 22.9; 49.0 %, each +- 1.1 % | agrees with the default bins; depends on the bins |
| sigma from data fails 20-100 % | 41 | N = 200: 100 %; N = 1000: 99-100 %; N = 5000: 23; 33; 15 % | the quoted range is reproduced for the first two choices of bins; the third goes down to 15 % |
| binomial sigma for background-subtracted tag-and-probe: pull width 1.89, 100 of 100 fail | 202 | 1.90; 1.93; 1.88 (B/S = 0.1, even split), 100 of 100 for all | 100 of 100 agrees; the three widths lie on both sides of 1.89, none is equal to it. The original bins are not stated |
| 22 % false-fail at N = 30, eps = 0.99 | 203 | 21.3 +- 0.9 % with 10 of 20 bins at 0.99; 99.8 % with all 20 | agrees for 10 of 20 bins |
| Wilson and Jeffreys 68 % cover about 0.37 at eps = 0.99, N = 100 | exact | 0.370 and 0.370 | agrees |
| weak injection: power 0.9988 at 0.20, 0.992 at 0.18 | exact | 0.9988, 0.9918 | agrees; 0.999 needs 0.202 (see below) |
| strong injection: per-replica power above 0.998 at 6 sigma | exact | 0.9997 | agrees |
| specificity limit 3.1 %, false-fail 0.43 % | exact | 3.11 %, 0.43 % | agrees |

## Numbers: C6, sizing, E2, E3, P1

| Quoted | Seed | Reproduced | Verdict |
|---|---|---|---|
| inflation 6.0 (even split) and 10.9 (all fail) at eps = 0.99, B/S = 0.1 | 201, 202 | 5.947 +- 0.002 (formula 5.951); 10.898 +- 0.003 (formula 10.90) | agrees (the formula values round to the quoted ones, the simulation is within 2 errors of the formula) |
| sideband r = 2: formula 15.85, simulation 15.87-15.91 | 406-411 | formula 15.85; fixed number of probes 15.853, 15.852, 15.853; Poisson number 15.896, 15.863, 15.859, each +- 0.005 (S = 1000, 3000, 10,000) | formula agrees. A Poisson number of signal probes explains the excess at S = 1000; the quoted excess at S = 10,000 stays unexplained |
| false-fail 0.03-0.20 % per eps | 32-36 | 0.165 (0.5), 0.151 (0.9), 0.196 % (0.99, N = 1100), each +- 0.013 %; 0.28 % at N = 396 | agrees for N(1-eps) of at least 11; the lower end 0.03 % is not reproduced for 2000 toys (normal limit 0.157 %) |
| power at least 0.997 against a 10 % error in sigma | 32-43 | 0.9975-0.9998 (0.9968 at N = 396) | agrees for N(1-eps) of at least 11; slightly below 0.997 at N = 396 |
| 3 failures in 3000: 95 % limit 0.26 % | exact | 0.258 % | agrees |
| E2: 2.6 sigma 0.47 %, 2 sigma 2.3 % | exact | 0.466 %, 2.28 % | agrees |
| E3: 0.82 % at 5.4 sigma, under 1 % at 5.33 | exact | 0.82 %, 0.99 % per test | agrees per test (two tests, see below) |
| f_live identities of sections 6 and 10 | 501 | both sides equal to 1e-14 on a synthetic orbit | agrees |
| P1 kernel 25.7 ms, peak 187 MB | 6 | median 40 ms, minimum 37 ms, peak 172 MB, in blocks of 65,536 events; 69 ms without blocks | other machine and other code: only the ratio matters |

## Example trigger-streaming-reduction

In `examples/`, run from any folder, each writes JSON to stdout. They import the model from the example and its test. No gate seed.

| Script and result | Content |
|---|---|
| `trigger-streaming-reduction_ensembles.py`, `.json` | 4000 replicas each without a fault, with the weak and with the strong one: pulls, coverage, power, bias check; false-fail of C5 from 2000 gates |
| `trigger-streaming-reduction_search_stability.py`, `.json` | 24 repetitions of the search with the variations: chosen design, optimism and its spread, largest use of a budget |

## Example trigger-space-spectrometer

In `examples/`, run from any folder. They use the example and the functions of `tests/examples/test_trigger_space_spectrometer_closure.py`. No gate seed.

| Script and result | Content |
|---|---|
| `trigger-space-spectrometer_ensembles.py`, `_ensembles_objectives.json` | 10,000 replicas: chosen points and paired margins (E3) |
| the same, `_ensembles_closure_nominal.json`, `_weak`, `_strong` | 4000, 2000 and 2000 replicas: pulls, coverage, bias check, C5 on blocks of 200 |
| the same, `_ensembles_power.json` | expected shift and power of C5 |
| `trigger-space-spectrometer_accidentals.py`, `.json` | simulated hits: observed accidentals, the estimate from delayed planes and the expected rates, in three bins |
| `trigger-space-spectrometer_optimizer_runs.py`, `.json` | 240 pairs of samples through the optimizer: paired differences and the uncertainties it reports |

## Example trigger-collider-two-level

In `examples/`, run from any folder. They import the model from the example. No gate seed.

| Script and result | Content |
|---|---|
| `trigger-collider-two-level_design_ensemble.py`, `.json` | 2000 whole studies: gain of the joint over the sequential design (E2), use of the budgets in every variation (E3), optimism, added path. About 25 minutes with 8 processes, in steps |
| `trigger-collider-two-level_first_steps.py`, `.json` | 30 whole studies: gain for other first steps of the sequential design, the last column of the table in the README of the example. About 2 minutes |
| `trigger-collider-two-level_closure_ensembles.py`, `.json` | 50,000 replicas without a fault, 4000 with the weak and 2000 with the strong one: pulls, correlations, coverage, bias check, and C5 on blocks of 200. About 3 minutes |

The registered design numbers are from 1999 studies: study 246 had no turn-on fit. The committed result was made after the fix of `efficiency.py`, with the
same seeds, and holds 2000. The other studies are the same.

Corrected on 2026-12-28: `smallest_relative_figure_in_a_variation` is 0.953 instead of 0.999. The variation with 10 % more background now changes the offline
background too. The variations of the 500 studies were computed again with the same seeds; every other number is the same.

## Not reproducible or not attempted

- The weights and band behind "-0.93/sqrt(N_eff)" and "1.8 %" (C1), and the excess of "15.87-15.91" at S = 10,000 (C6).
- The 3-of-4 values of `acc.py`: the task itself discards them and quotes none.
- Numbers of rejected earlier designs that the task mentions only in passing are not rerun.

## Corrections after review round 1

- sigma_sim was 1/sqrt(coincidences), about 6 times too small for clustered coincidences. All C2 results were rerun.
- The turn-on reference used a wrong gradient where the efficiency is clipped at 1e-12. Fits of the Gompertz shape to
  curves that rise late (design B) then failed to converge in about 1 % of toys. None of the results given before
  depended on it: the rerun coverages, c_ref and c_out are the same.
- The second optimizer stalled above the minimum in one of 200 Gompertz fits; it now takes the best of three starts.

## Corrections after review round 2

- C1: the unweighted interval was registered for one common prescale without saying that the prescales must be coherent. With
  independent prescales and overlapping paths correct code fails it in 0.17 to 1.03 % of runs. The registration now names
  the coherent case, and two checks with independent prescales have their own intervals.
- C1: the variance limits are now exact quantiles from the characteristic function. The lower limit of the bandwidth with
  enhanced bias was 0.9716, from 1e5 simulated checks; 0.072 % of correct runs lie below it. It is 0.97068.
- C3: no design had its plateau inside the range. Design D has a falling edge. The reference now gives the threshold and
  the profile interval for such a curve, checked by a constrained optimization of another kind.
- P1: the reference kernel was slow because it read each sample in one piece. The 11 minutes for 1e4 evaluations came from
  that kernel, not from the problem.
- C4 and C3: two verdicts said "agrees" where the numbers do not (exponential shift; range of the Hessian misses).
- C2: sigma_sim was only tested for clusters at k = 2. A clustered 3-of-4 case is added.
- Search for wrong implementations that pass (tables in ../registrations.md). It found gaps, now closed: the mean width for
  every channel, a wrong `--simulate`, and unequal k-of-n efficiencies (C2); the spread
  added linearly and the fitted threshold itself (C3); bandwidth from a mean size, unequal prescales and streams (C1).

## Corrections after review round 3

- C6: the toy checks cannot see the pass background, the Kish factor, a fitted background, the prescale columns or a prescale
  below the largest allowed one. Seven exact comparisons of sigma and nine cases for the integer are added in a new script. Each
  of 20 planted wrong formulas changes sigma by at least 0.46 % at a point that rejects it, and each of 11 wrong choices
  of the integer returns another prescale in at least one case. No toy result changes.
- Verdicts: every "agrees" was checked against the rule at the top. Thirteen labels were changed: the burst ratio, the
  common-bias power, and rows where a range, a bound or only part of the quoted numbers agrees. No number changed.
- C1: ../registrations.md now says that the size depends on the number of fired paths in the two checks with independent
  prescales, and lists the reading of N_eff >= 1000 as an expectation.

## Points of the task text that need a decision

1. **Counting rule of overlapping windows (sections 7, C2).** The quoted corrections belong to the first-hit rule with
   reset. Pulse-overlap gives a correction 30 % smaller. All rules pass the formula test of C2, which therefore cannot detect a tool
   that counts differently from what it states. The added 2-of-16 comparison of the tool's own simulation can. The tool
   should state its rule; `simulate(..., counting=...)` offers both.
2. **"sigma" in the deterministic C3 clause** must be registered as the standard error of the threshold. With the
   turn-on width the clause does not reject a Hessian interval on every toy.
3. **Weak injection.** "Power >= 0.999" and "delta about 0.20 (power 0.9988)" contradict each other: use 0.202 or more.
4. **E3 has two tests** (efficiency-only and mean-rate) at 0.82 % each, up to 1.6 % together, above the 1 % rule.
   An expected 5.58 sigma per test keeps the sum at 1 %.
5. **E3 margin.** An expected 5.4 sigma cannot show a lower 95 % bound of 5.33 with 2000 replicas; that takes about
   8600, or an estimate of at least 5.48.
6. **C6.** 1e4 runs cannot show a false-fail of at most 0.2 %: the true value is 0.16 %, and 16 failures give a 95 %
   limit of 0.24 %. 1e5 runs show it for every registered check with N(1-eps) of at least about 100.
7. **C1.** "Each toy with N_eff >= 1000" is read as the expected N_eff; the realized one fluctuates around it.
8. **C1 bandwidth.** 10 heavy events per toy give a power of only 0.63 for the bandwidth; 25 give 0.992.
9. **P1.** The kernel takes about 40 ms on the machine used here, so 10^4 evaluations at kernel speed take 6.7
   minutes, inside the 10-minute limit. At the allowed 2 times the kernel they take 13.5 minutes, so there the absolute limit
   is the stricter one: about 1.5 times the kernel.
10. **C4.** A Jeffreys interval covers 0.9438 at this point and would pass the gate only 95 % of the time.
11. **C2.** "Off by 0.46-2.16" are ratios of the two formulas.
