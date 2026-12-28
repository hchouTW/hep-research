# Diagnostics for simulation-based inference from files (lane J, WP-J)

## Background
`scripts/sbi_diagnostics.py` is a stub. Reviews of the plan found the usual ways of checking a posterior from draws to be wrong at the sizes in use: quantile intervals, the level k/L, no correction for the number of tests, coverage in bins of the true parameter.

## Objective
One report from files of estimator output of any framework: posterior draws, or density ratios. Its error rate is that of the whole report, and a report that finds nothing says what it could have found.

## Scope

### In Scope
- Files owned and changed: `skills/hep-ml/scripts/sbi_diagnostics.py`; the section "Diagnostics from files" and the list "Diagnostics to hand over" in `skills/hep-ml/references/sbi-training.md`; `tests/skills/hep_ml/test_sbi_diagnostics.py`; this folder; regenerated inventories.
- Used: I1 (`table_reader.py`), `core/status.py`, `core/stats/multiplicity.py` (Holm), `core/stats/tail_estimation.py` (Clopper-Pearson). Provided: the block `sbi_validation` (`coverage`, `sbc`, `tarp`, `handoff`) for `write_ml_artifact.py`.

### Out of Scope
- Training; coverage claims for a final interval (hep-statistics); weighted draws and weighted events (refused or warned about); `bayes_calibration.py sbc`, which checks one conjugate model that it simulates itself with bins that divide L + 1, and has no reader.

## Repository Context
- Section 4.4 of the task file: registrations exist since S1. Texts for files of others go to `texts-for-other-files.md`.

## Technical Approach

**1. Null law of the ranks.** For a correct posterior and independent draws, the true value and the L draws are, given the data x, L + 1 independent values of one law. So the rank r of the true value is uniform on 0..L given x, exactly, when ties are broken at random: r = (draws below) + uniform integer in 0..(draws equal). This covers discrete and bounded parameters. It holds given x, hence in every group of simulations that is formed from x alone, and the ranks of different simulations are independent. In bins of the true value it does not hold.

**2. TARP** (arXiv:2302.03026, Algorithm 2). The rank of the distance of the true vector to a reference point among the distances of the draws has the same law if the reference point does not depend on which of the L + 1 vectors is the true one. Reference points are uniform in a box; box and scales come from the true values and draws pooled, a symmetric function of the L + 1 vectors, so the law stays exact.

**3. One test cell** = one quantity (a parameter, or the distance) in one group of n simulations. The L + 1 ranks are cut into B groups of neighbours, as equal as whole numbers allow, with expected share (ranks in the group)/(L + 1). Two statistics of the counts: Pearson's chi-square, and the sum of squares of the first two orthonormal polynomials (shift, width). The smaller of their two p-values is calibrated by multinomial samples of the same n, B and shares. With M samples p = (1 + number at least as extreme)/(M + 1), valid at every n, without an asymptotic law.

**4. Whole report.** m = all cells: quantities x (1 + data bins of every data quantity). Holm's procedure at the declared rate (default 0.05), valid under any dependence of the cells. M is at least 20 m / rate, so that the smallest possible p lies well below rate / m.

**5. Intervals.** A central interval accepts the ranks a..L-a; nominal level (L + 1 - 2a)/(L + 1). The curve of TARP: fraction with rank < k against k/(L + 1).

**6. Data bins** have equal contents in the order of a column computed from the data; equal values stay together. Refused as data: a column that is the true value or a draw column.
- *From the draws.* Let t be a statistic of the draws of one simulation (mean, median, spread, 16% and 84% quantile), and s the column. If s depends on x only, neighbours in s differ in t by at least the independent noise of t, which the two halves of the draws measure: median |t_A - t_B| / sqrt(2). A median difference of neighbours below half of that names s. No assumption on the posterior.
- *From the truth.* Neighbours in s have true values that differ by no more than the spacing of N sorted values, and by far less than the posterior width. A noisy copy of the true value cannot be told from data that the posterior ignores: reported with both readings.

**7. Correlated draws.** Declared by the user. *Correlated:* the autocorrelation of the within-chain ranks and of their distance from the middle is averaged over the simulations (also in each data bin), corrected for the finite length; the chain is thinned to the first lag where it is at most 0.02 for every parameter. Too short a chain (lag above L/10) is not tested. *Independent, but not true:* noticed are serial correlation, copies of values that occur in no other simulation, and the same random numbers in every simulation. The report is then `inconclusive`. Not noticed: shuffled chains, a bias common to all draws of a simulation.

**8. Power** at the N, L, bins, m and rate of the input. The faulty posterior is defined in normal scores: truth at normal score (z / 0.7) for the width and z + 0.3 for the shift, z standard normal; for normal posteriors this is exactly the declared fault. One draw takes the place of the true value (L - 1 draws remain), so ties, discrete values and constant draws of the input lower the power as they should. Counts of a cell are multinomial with the resulting shares; found = p at most rate / m, Holm's first step. Computed for a fault everywhere and for a fault in the smallest data bin only. Any of them below 0.8 [Proposal] makes a report without a finding `inconclusive`.

**9. Sharpness.** Mean absolute difference of two draws, averaged over simulations, divided by that of two true values (unbiased for every L >= 2). At 0.95 or more the parameter is uninformative.

**10. Ratios.** r = p1/p0, label 1 = drawn from p1. With pi = n1/(n0 + n1), c = pi r/(pi r + 1 - pi) is the probability of label 1 given r: bounded, whatever the tail of r.
- *Reliability:* in bins of r the number of label 1 is a sum of Bernoulli variables with probabilities c. The binomial law with their mean is at least as wide (Hoeffding 1956), so its tails give a valid p-value.
- *Normalization:* mean of c equals pi (Welch test of bounded terms).
- *Identities* E0[r] = 1 and E1[1/r] = 1 with their errors. For an exact ratio E0[r^2] = E1[r] and E0[r^3] = E1[r^2], so the other sample shows a tail that the own one has not reached. The identity is tested only if the skewness of r, the larger of the two estimates, divided by sqrt(n) is at most 0.1 [Proposal]; otherwise the effective sample size is reported and a report without a finding is `inconclusive`.
- *Power:* log r stretched by 1/0.7, and shifted by 0.3, found in the reliability bins.

## Deliverables
- The script, the page section, tests, `studies/`, `changelog.md`, `texts-for-other-files.md`, `state.yaml`.

## Acceptance Criteria
Fixed before the first study. "At most x of n" is the declared rate 0.05 plus 3 binomial standard deviations. Seeds: base 20261228 + 1000 x (row number) + toy.

| Id | Check | Condition | Basis |
| --- | --- | --- | --- |
| N1 | Conjugate normal, 10,000 simulations, 10 data bins, 100 draws and 1,000 draws, 200 runs each | false alarms at most 19 of 200, each; draws never called dependent; data column never refused | WP-J |
| N2 | 400 runs each: (a) 3 correlated parameters, 2 data columns, N 2,000, L 100; (b) binary, Poisson-like counts and a parameter with a point mass at its bound; (c) N 50, L 99; (d) N 1,000 with L 7, and L 98; (e) Student posterior with 2 degrees of freedom; (f) single precision | false alarms at most 33 of 400, each | exchangeability |
| N3 | p-value of a cell against all outcomes for small n | P(p <= a) <= a + 3 Monte Carlo errors | enumeration |
| F1 | Width x 0.7, width x 1.4, shift +0.3 and -0.3, N 2,000, 100 runs each | found with the right shape in at least 95 of 100 | WP-J |
| F2 | Local fault: in the upper 30% of x the posterior is that of the whole region, so correct on average | averaged cells silent in at least 90 of 100; found in bins, in that region, in at least 95 of 100 | WP-J, exact construction |
| F3 | Prior as posterior | without data columns verdict `uninformative` in at least 90 of 100, width ratio 1 within 0.03; with a data column found in bins | WP-J |
| P1 | Reported power against the detected fraction for faulty normal posteriors, N where the power is between 0.3 and 0.9, 400 runs, one parameter | the detected fraction is at least the reported power minus 0.075, and at most plus 0.15 (the report counts the cells of one place only) | direct simulation |
| P2 | N 50; one simulation; one draw; constant draws; true value constant too | never `no-problem-found` | WP-J |
| M1 | Autoregressive chains, coefficient 0.5 and 0.9, 2,000 steps, N 2,000, 200 runs each, declared correlated | false alarms at most 19 of 200, each | WP-J |
| M2 | The same declared independent; draws resampled from few values; same random numbers in all simulations | noticed in 50 of 50, each | |
| D1 | Data column = mean of the draws, median, a monotone function of it; true value, a function of it | named in 50 of 50, each | |
| R1 | Exact ratio of two unit Gaussians a distance s apart, 10,000 each, 400 runs each: s 0.5, 1, 1.5, 2, 3; and a Cauchy pair; and 20 to 1 class sizes | `failed` at most 33 of 400, each; s 2 and 3 `inconclusive` in at least 380 | closed form |
| R2 | Ratio x 1.35, log r / 0.7, the inverse ratio, s 1 | found in at least 95 of 100 | |
| C1 | Coverage of the 68% interval in bins of the true value | closed form within 4 standard errors | normal integral |

- Broken variants, each caught by a test: strict ranks without tie-breaking; nominal level k/L; equal expected counts when B does not divide L + 1; no correction for m; m without the data bins; normal scores for quantiles of the sample; box from the true values alone; bins of the true value; power at a fixed N; power with ties ignored; identity tested in spite of the tail; own-sample skewness only; p0 and p1 exchanged; thinning left out.
- Bad input (missing or non-finite values, wrong shapes, unequal parameters, negative ratios) gives exit 2 without a traceback.
- Gates G1 to G9 and ACC. No fix loosens a row above.
- Largest input: 100,000 simulations, 1,000 draws, one parameter; time and peak memory reported.
- Core-hours: 12 (G1 1, G2 5, G3 1, studies 2, repeats the rest).

### Round 1 of the review: rows added before their study was run
The rows above stay as they were. Changed parts of the approach (point 6 and 7): neighbours in a data column are compared with the draws of the same two simulations. For a correct posterior and a column that knows the data only, |t1 - t2| of the true values is one of L + 1 exchangeable gaps |d1 - d2|, whatever the widths; for halves a, b of the draws, a1 + b1 - a2 - b2 is one of three exchangeable contrasts. Copies are told from rounded values by pairs one unit apart, and by the share of draws equal to the true value. The width over the prior comes from the chance that two draws are closer than two true values.

`studies/input_checks.py`, base seed 20270101. Tuned on pilots with other seeds (900000000 and up): log-uniform, two modes, sum without noise. Looked at once with these pilots but not tuned on: two regions, Cauchy, 3 significant digits, counts.

| Id | Check | Condition | Basis |
| --- | --- | --- | --- |
| D2 | Honest input, 48 log-uniform cases (2, 3, 3.5, 4 decades; resolution 1, 5, 20%; N 300 to 10,000) of 25 runs, 12 others of 50 runs: 1,800 reports | columns refused: at most 1; draws refused: at most 1; false alarms at most 5% plus 3 standard deviations, 118; Cauchy: never `uninformative`, no note at the column | exchangeability |
| D3 | Functions of the truth, mean, median, one draw as column, and draws resampled from 60, at full precision and 5, 4, 3 decimals; four of them at varying width; truth and its square for whole numbers | named in 50 of 50, each | |
| D4 | Honest column, wrong posterior: 10 times too wide; 5 times too narrow with 3 decimals; half too wide at varying width | `miscalibrated` in 50 of 50, each | |

Rows N1 (100 draws), N2, F2, F3, M2 and D1 are repeated, because the changed functions act in them. The others rest on commit 369ce142f. Hours: hard limit 17 in all.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_sbi_diagnostics`; `studies/false_alarms.py`, `studies/broken_variants.py`; gates as Slurm jobs.

## Open Questions
- None that blocks.

## References
- Task file: WP-J, WP-I item 4 (power), Sections 3.6, 4.2, 4.4.
- Lemos et al., arXiv:2302.03026, Section 3.2 and Algorithm 2; Talts et al., arXiv:1804.06788, Theorem 1, Sections 4.1, 4.2 and 5.1: read in full text on 2026-12-28.
