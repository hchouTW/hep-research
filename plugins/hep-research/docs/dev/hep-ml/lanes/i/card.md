# Validation report for generated samples (lane I, WP-I)

## Background
`scripts/generative_report.py` is a stub. A generated sample is usually compared with full simulation by distances and an AUC without an error rate, without a finite-sample floor and without a statement of what the comparison could have found.

## Objective
One report on two tables of high-level features with condition columns. Its false-alarm rate is that of the whole report, and a report that finds nothing says which declared distortions it would have found, or is `inconclusive`.

## Scope

### In Scope
- Files owned and changed: `skills/hep-ml/scripts/generative_report.py`; the section "Validation report" and the sentences on the classifier test in `skills/hep-ml/references/fast-simulation-validation.md`; `tests/skills/hep_ml/test_generative_report.py`; this folder; regenerated inventories.
- Used: I1 (`table_reader.py`), I5 (`split_test`, `pair_drivers`, `effective_groups`, `MIN_GROUPS` of `domain_shift_report.py`), `core/status.py`, `core/stats/multiplicity.py` (Holm), `core/stats/tail_estimation.py` (Clopper-Pearson). Provided: the block `generative_validation` for `write_ml_artifact.py`.

### Out of Scope
- Low-level inputs (cells), training, timing, downstream closure; the statement on detector use (hep-detector).
- Event weights. Full simulation and generator are compared at given conditions, where the weight of an event plays no part. A column whose name contains "weight" is named in a note.

## Repository Context
- Registrations exist since S1. Texts for files of others go to `texts-for-other-files.md`.
- Lane J has the same definition of power; read, nothing imported.

## Technical Approach

**1. Cells.** The product of the declared condition bins (edges or values), and all rows inside them together ("all bins"). Rows outside every bin are counted and not tested. n_r, n_g: rows of full simulation and of the generated sample in a cell; N = n_r + n_g.

**2. Null hypothesis.** In a cell both samples are drawn from one distribution of the features; units (rows, or whole groups) are independent. Without groups the labels are then exchangeable given the pooled rows.

**3. One feature in one cell.** All cuts are functions of the pooled rows, so they do not depend on the labels.
- *Histogram.* At most `bins` (20) bins at quantiles of the pooled sample; equal values stay together; every bin has at least 10 expected rows in the smaller sample, or it joins its neighbour. Statistic X2 = sum over bins of (h_r - h_g)^2 / (p (1/n_r + 1/n_g)), h fractions of a sample, p of the pooled one: Pearson's homogeneity chi-square with B - 1 degrees of freedom. With two bins, and for the most common value against the rest when only one bin is left, Fisher's exact test.
- *Tails.* Rows strictly above the pooled quantile 1 - f, and strictly below the quantile f (f = 0.01): given the pooled rows the count of one sample is hypergeometric, so Fisher's test is exact for few rows and for ties. A side where ties leave no row has no tail test.
- *Energies.* With a declared threshold t: rows below t, and rows below 0, Fisher's test.
- *Groups.* The rows of a group move together. With u_k the change of the histogram of a sample when group k is left out, V = (G - 1)/G sum (u_k - mean)(u_k - mean)^T for each sample, V = V_r + V_g, and D the diagonal of p (1/n_r + 1/n_g): under the null X2 is a sum of chi-squares of one degree of freedom with the eigenvalues of D^-1 V as weights. First two moments: X2 / tr(D^-1 V) is compared with F(m, m f), m = tr(D^-1 V)^2 / tr((D^-1 V)^2), f the Welch-Satterthwaite degrees of freedom from tr(D^-1 V_r) and tr(D^-1 V_g) with (sum s^2)^2 / sum s^4 - 1 for the shares s of the groups. For two bins and equal groups this is Welch's t test. Groups can only add to the spread of independent rows, so the p-value is the larger one of this and of the row-level test; a rare value that is missing in a small sample has a vanishing V there and would otherwise decide. Fewer than 8 effective groups in a sample: not tested.

**4. Split test** (I5) in every cell with the features as columns, unchanged from lane N1: training on half of the groups, test on the other half, variance by group.

**5. Whole report.** Error rate a (0.05): a/2 for all tests of single features in all cells (Holm), a/2 for the split tests of all cells (Holm). Holm holds under any dependence, so also for the bins and their sum. The numbers of tests count what the declared cells and features could need, also tests that then do not run.
chi-square, correlation, FPD and KPD values without an adjusted p-value are descriptive and decide nothing.

**6. Conditions first.** If the two samples have different condition spectra, features differ without a fault of the generator. In every cell the condition columns that vary there go through the test of item 3, and for all bins together also the number of rows per cell. Rate 0.01 [Proposal] for all of them together (Bonferroni). A cell that fails is not comparable: nothing is concluded from it, for "all bins" with a note, for a single bin as a reason for `inconclusive`. Per test this level is far above that of the features, so a difference of the spectrum that a feature follows is seen in the condition first.

**7. Copies.** Among the feature rows that occur exactly twice in both files together, a value with the rates l and m has one copy in each sample with probability 2 l m / (l + m)^2 <= 1/2, whatever the two distributions are. More of them than binomial(1/2) allows at 1e-6: the files share events, and a report without a finding is `inconclusive`. Rows that occur more than once inside the generated file are counted in a note.

**8. Power.** Declared distortions act on rows of full simulation: `shift` (x + s sd), `width` (mean + (1 + s)(x - mean)), `factor` (x (1 + s)), `tail-loss` (a fraction s of the rows above the 99% quantile replaced by other rows), `decorrelate` (a fraction s of the values exchanged among the rows), `dropout` (a fraction s set to 0). In each cell, `power_repeats` (200) times: a new reference of n_r and a new generated sample of n_g rows (or as many groups as each sample has) are drawn from the full simulation of the cell, the second is distorted, and the tests of this cell run at the levels of the first step of Holm, (a/2)/(number of tests). Power = the fraction with a rejection. Drawing with replacement makes both samples independent draws of one discrete law, so nothing changes under the null; trees could learn its single points, so with `bdt` both are drawn without replacement and shrunk to fit, which gives a lower limit. Cells above `power_rows` (20,000) rows per sample use that number, also a lower limit. The smallest strength of the scan with power >= 0.8 is reported. If a declared distortion in any single bin has power below 0.8 [Proposal], a report without a finding is `inconclusive`. Generated groups beside full simulation without groups: the power cannot be computed, `inconclusive`.

**9. Fréchet distance** between Gaussians with the means and covariances of the samples, d2 = |m_r - m_g|^2 + tr(C_r + C_g - 2 (C_r C_g)^(1/2)), as in arXiv:2211.10295, which finds the estimate biased and extrapolates in 1/n from at least 20,000 rows. A condition bin has fewer, so here the bias of order 1/n is removed and the error taken by the jackknife over at most 40 blocks of whole groups in each sample: d2_J = d2 - sum over samples of (K - 1)(mean of d2 without block k - d2).
**Kernel distance:** unbiased MMD^2 with the kernel (x.y / d + 1)^4 of that paper, pairs from different blocks only, on at most 4,000 rows per sample, error by the same jackknife.
Features are divided by the standard deviation in full simulation (option: by the largest absolute value, as the code of the authors does, or not at all).

**10. Floor.** Full simulation is cut 200 times into two random halves of its blocks. Under the null both distances are quadratic in deviations of order n^(-1/2), so their law scales with 1/n_r + 1/n_g. The halves have half the size; the floor is therefore multiplied by (1/n_r + 1/n_g) / (1/h_1 + 1/h_2), and given as the mean and the 95% quantile next to the plain distance. The AUC of the split test on two halves is given as it is with its larger error; its expected value under the null is 0.5 at every size. For the separation power 1/2 sum (h_r - h_g)^2 / (h_r + h_g) the expected value under the null is (B - 1)(1/n_r + 1/n_g) / 4, times the mean design effect with groups.

**11. Verdict.** `difference-found` (exit 1) if a test in a comparable cell rejects. Otherwise `inconclusive` (exit 3) for any of: a cell without rows in one sample, a test that did not run, a cell that is not comparable, no varying feature, shared events, too little power. Otherwise `no-difference-found` (exit 0), with the distortions that would have been found and the list of what the tests cannot see. The word "indistinguishable" is never used.

**12. Changes after the pilots, before the first counted run.** Pilots used toy numbers from 9000 on, which no study counts. No row below was changed.
- *Conditions (item 6).* A check that lets a cell pass or not cannot work: 87 of 150 reports with spectra E^-1 against flat were alarms, because the split test sees a difference of the spectrum that the check misses. Now the samples are matched: every cell is cut into strata of its conditions with about 40 rows (groups) of the smaller sample each, "all bins" also by bin, and in each stratum the sample with too many rows for the overall ratio loses some at random. The choice uses the conditions alone, so under the null (equal laws of the features at given conditions) the labels stay exchangeable inside a stratum, and equal shares per stratum can only lower the variance. What is left of a difference of the spectrum is 1/strata of it. The check of item 6 stays for what cannot be matched (conditions that vary inside a group, few rows). Conditions that only one sample has give `inconclusive`.
- *Groups (item 3).* With groups in the generated sample only, 56 of 150 reports were alarms: a tail or a rare value can lie in one group, and then neither sample shows the spread. A histogram bin and a marked part now need 10 expected groups of the smaller sample; what is below is not tested and named. So the features need 20 groups per cell and sample; with 12 groups only the split test runs and the report is `inconclusive` or finds a difference.
- *Power (item 8).* Rows of full simulation drawn with replacement overstate the power: 0.58 stated, 0.23 found for a shift of 0.18 sd. A shifted copy of the same rows differs from them also by the roughness of a finite sample, which adds about one unit per histogram bin to chi-square. Now the rows of both files are dealt out at random to two samples of the present sizes, and one of them is distorted: full size, no row twice, one common law. It holds for trees as well. If only one sample has groups, rows cannot be exchanged and the power is not computed: `inconclusive`.
- *Distortions.* A shift of zeros or of counts makes values that full simulation never has and would be found at any strength. A feature with few distinct values keeps to them (moved to a neighbouring value at random, with the same mean); a value held by more than 5% of the rows stays under shift and width.

**13. Change while the first counted run was in the queue or running, before any of its results was opened.** The injections stop after 50, 100 or 150 when the 99.8% interval of the power lies on one side of the required power (time); warnings of the same kind are joined to one. The first run (job 769, commit 8ecfbdd8c) does not test this code, so the whole study runs a second time on the later commit with the same seeds and the same rows. Both results are recorded. The second one counts for the script as delivered; a row that fails in either is reported as not met.

**14. Corrections and an addition, after the results of jobs 769 and 771 (both runs: 47 of 49 rows met; "closed form, kernel" and "hundred-events" not met).**
- The text above the acceptance table says that toy B is first used in the counted study. That is wrong: the pilots (toys from 9000 on) used A and B, and the changes of item 12 were made with both. So the study does not show that the rules hold on a toy they were not made with.
- L1: the pilot shifted `second_depth` by 0.3 sd and gave 95 of 100 in the bin and 16 of 100 alarms of all bins. The study shifts `visible` instead, chosen from its stated power (0.998), but the reason to change was that pilot's detections. L1 shows that such a fault can be hidden in the sum, not how often.
- Both failed rows stay not met. No change of the script follows from them.
- Addition, fixed before its first run: toy C (`studies/unseen_toy.py`), never used before. U1: null, 400 toys, at most 33 with `difference-found`. U2: stated power (mean of 10 reports) against the fraction found in 400 toys for a changed factor, shift and lost correlation, difference at most 0.10. U3: the strengths of L2 have a stated power of 0.95 or more (10 reports each), which L2 requires and which was not recorded.

**15. After job 784 (toy C).** U1 and U2 met, U3 not met for the tail: stated power 0.944 instead of 0.95, so row L2 tested the tail at a slightly weaker setting than it says (found 92 of 100). U2 is no test of the stated power: with the strengths chosen, every power was above 0.99 on both sides. Addition, fixed before its run: U4, as U2 with factor 0.025, shift 0.14 and lost correlation 0.3, chosen from the stated power of 4 reports each at seven neighbouring strengths (0.02 to 0.77), without looking at detections; difference at most 0.10.

**16. Broken variants.** Jobs 770 and 781 did not test them: the tests loaded the unchanged script through a linked folder, or did not load. Job 782 caught 28 of 30; "power from rows drawn twice" and "power at the level of one test" escaped. Two tests were added for them, and all variants run once more on the final tests.

**17. Review round 1: what makes the comparison valid when the conditions differ** (replaces the matching of item 12; written before the code and before any run of it).
- *What went wrong.* Null: the law of the features at given conditions c is the same. The labels are exchangeable inside a stratum only if the odds o(c) = f_g(c)/f_r(c) are constant there. Strata cut along k axes have S^(1/k) slices per axis, so with 3 axes and 1,000 rows there are 3: o changes inside a stratum. With conditions that vary inside a group nothing was matched at all.
- *How much a remaining difference can do.* The features are made from the conditions and from noise that is the same in both samples. No test of the features can therefore separate the samples better than the best test of the conditions (data processing). For a small difference d(c) of ln o inside the strata, the best test has the noncentrality L = sum over strata of n_r n_g/(n_r + n_g) Var(d), and a test of level a rejects at most at the rate Phi(Phi^-1(a) + sqrt(L)) (Neyman-Pearson). L <= 0.03 in a cell gives at most 0.070 for a = 0.05, and only for a feature that follows the worst combination of the conditions without noise.
- *One axis is enough.* At equal o(c) the conditions have the same law in both samples (balancing score, Rosenbaum and Rubin; the statement is one line: f_g = o f_r, so given o the two densities are proportional). So with 2 or more ranged conditions the strata are cut along the fitted ln o, not along the axes; with one condition along the condition itself, which needs no form of o. In a stratum the sample with too many units loses some at random, chosen by the conditions only.
- *Fit.* Logistic regression in every cell on Legendre polynomials of the pooled ranks of each condition (degree 4) and the products of two conditions up to total degree 3: k = 1, 2, 3 give 4, 11, 21 terms. The error of the fit is no bias: the kept rows are balanced along the fitted direction, which removes also the chance part of the difference and makes the tests conservative. Needed: 10 units of the smaller sample per term.
- *Number of strata.* The smallest one from units/40 upward with L <= 0.01, L taken from the fitted ln o minus what the error of the fit adds to it on average (trace of the covariance of the coefficients with the spread of the terms inside the strata), since that error is no difference of the spectra; at least 4 units of the smaller sample per stratum. L > 0.03 at that limit: the cell is not compared.
- *What the fit cannot describe.* A form of o outside these terms (a gap, a step, a narrow peak in one spectrum). After the matching the kept conditions are tested: every condition in 20 bins, and the terms up to degree 6 per axis and (3,3) per pair that were not fitted, by the chi-square of the difference of their means after regression on the fitted terms. Rate 0.05 for all cells together (it was 0.01). A cell that fails is not compared. A sharp form that passes this test remains possible: the test is no proof. That is why row V4 has such a spectrum, and the page says it.
- *Conditions that vary inside a group.* Units are groups, their condition is a whole list. Rows cannot be dropped singly: what a group has in common may depend on its list. The comparison is exact if both samples hold the same lists (same number of groups for each list), and is made only then. Otherwise the cell is not compared. For "all bins" the bin number counts as a condition.
- *Not compared* means: no test of the cell counts, for a difference or for its absence. A single bin gives the reason for `inconclusive`, "all bins" a note. The error rate is divided by all declared cells as before.
- Without declared conditions, or with a condition that is not declared, a different spectrum still looks like a fault: a note with the first, a sentence on the page for both.

**18. The other findings.**
- M1: every test that did not run (tails, threshold, negative values, with groups) is a reason. With groups the tails of 1% need 1,000 groups per bin; `tail_fraction` up to 0.1 needs 100.
- M2: bins where a feature is constant in full simulation are named in a note and in `generative_validation.bins_without_power`, and the page says that the power holds for the other bins. If generated rows differ from the constant there and no test finds it, that is a reason.
- M3: the 95% quantile of both distances now comes from the rows of both files dealt out at random at the sizes of the comparison: exact under the null by exchangeability of the blocks, for every law and every ratio of the sizes. For the kernel the pairs inside one block are left out as before. The mean of the floor stays that of halves of full simulation. If the samples do differ, the dealt-out quantile is too high, never too low in the null. Groups in one sample only: no quantile.
- M4: groups in one sample only: nothing is compared, `inconclusive`, until N1 is repaired.
- m1: a value above 1e50 is refused like one that is not finite, and the Fréchet distance has the guard of the kernel. m2: the share per sample.

**19. Rows fixed before the first run of the new code.** Pilots: toy A and the scripts of the reviewer. Toys D (2 or 3 ranged conditions, a feature that follows a product of conditions with 3% noise, one with a kink) and E (one condition over two decades) are new and used for counting only. Seeds [20270202, row, toy]. Limits 19 of 200, 11 of 100.

| Id | Check | Condition |
| --- | --- | --- |
| V1 | Toy D, 2 conditions, both spectra tilted by 0.3 in the exponent, 2 energy bins, 1,000, 2,000, 4,000 (200 toys) and 16,000 rows (100 toys) per sample | `difference-found` within the limit, each |
| V2 | The same with 3 conditions | the same |
| V3 | Equal spectra, 2 and 3 conditions, 2,000 rows, 200 toys | the same; and in at most 30 of 200 a single bin is not compared (the tool must stay usable) |
| V4 | Toy D, 2 conditions, 4,000 rows, a spectrum with a step of a factor 1.5 in the middle of a bin, 200 toys | the same limit |
| V5 | Toy E, one bin over two decades, E^-1 against E^-1.5, 60, 1,000 and 16,000 rows (200, 200, 100 toys) | the same limit |
| V6 | Conditions vary inside groups: E^-1 against E^-1.1 and E^-1.4, 100 toys each | never a verdict, always a reason |
| V7 | The same groups of conditions in both samples, 200 toys | the limit |
| V8 | Groups in one sample only, a flag that 5% of the groups hold, 100 toys | never a verdict, always a reason |
| V9 | A shift of 0.5 sd in one feature, toy D, 3 conditions tilted by 0.3, 4,000 rows, 100 toys | found in at least 90 |
| V10 | The 95% quantile of both distances: Gaussian, log-normal, gamma; 800/800, 300/1,500, 1,500/300; 300 pairs each | exceeded in 2% to 9%, each |
| V11 | The old rows of the acceptance study with the new code; "groups-in-one" is replaced by V8, `few-groups` and the others keep their limits | as in the table below |

**20. Item 17 changed after pilots, before any counted row: no strata.** Pilots (toy A, scripts of the reviewer, a unit test with 60 rows) showed that the strata of item 17 do not meet its own bound: with 3 conditions and 4,000 rows L was 0.5 to 1.0 where 0.03 was demanded, and the subtraction of the fit error hid it (with 60 rows and disjoint spectra the result was "nothing left"). The false alarms of the pilots were at the declared rate all the same, which shows how little pilots prove. Now:
- *Thinning by the fitted ratio.* A unit of full simulation is kept with probability min(1, o(c)), a generated one with min(1, 1/o(c)), o = f_g/f_r from the fit of item 17. Kept units of both samples then have the same density min(f_r, f_g)/integral, exactly if o is right, for any number of conditions, with no slices and no remaining slope. Units stay independent, since o uses the conditions only and the decision is an own random number. For "all bins" o contains the ratio of the numbers in each bin.
- *Error of the fit.* To first order the fitted ln o - ln(true o) = sum b_j t_j is the chance difference of the terms t_j between the samples. Thinning by it takes this chance difference out: the kept samples differ in these terms only by the random numbers of the thinning. The variance of a difference that follows the conditions gets smaller, not larger, so the tests stay valid and become conservative. This holds to first order in terms/units, hence 10 units per term before the thinning, and 5 per term must be kept, or the cell is not compared.
- The fraction lost is about half of the integral of |f_r - f_g|, and with equal spectra about sqrt(terms/units).
- *Lacking* conditions: units with o below 1/50 or above 50, if they are more than 20. The bounds L of item 17 and its constants are dropped. The test of what the fit does not describe stays, and so does everything else in item 17.

**21. Results on the login node, and the confirmation fixed before its run.** V1 to V10 met (`studies/matching-result.json`), V1 to V9 at the commit after item 20, V10 at the next one; the first attempt at V10 was cut off by a time limit without a result. V11: 29 rows met, with 300 instead of 400 toys for the trees; the p-values, closed forms and floors were not run there. After V1 to V10 only texts and the evaluation of the kernel (products instead of a power, equal to 1e-13) changed.
Confirmation on the cluster, seed 20270303, which no run used before, script unchanged:
- W1 to W5, W7: rows V1 to V5 and V7 with 1,000 toys (500 with 16,000 rows): at most 70 of 1,000 and 39 of 500 with `difference-found` (0.05 plus 3 deviations); W3 also at most 150 of 1,000 with a bin that is not compared.
- W6: two conditions that are constant in a group, both tilted by 0.3, toy D with an offset per group, 500 groups of 6 rows per sample, 1,000 toys: at most 70 (a pilot with 300 groups had fewer than the 110 groups needed in the upper bin in half of the toys, and no alarm in 40).
- All rows of the old study (V11) once more in full, without "groups-in-one"; toy C (U1, U2, U4). "closed form, kernel" stays not met whatever comes out. "hundred-events" had no alarm in the new run by chance: the row stays not met as a condition that an error rate of 5% cannot promise.

## Deliverables
- The script, the page section, tests, `studies/`, `changelog.md`, `texts-for-other-files.md`, `follow-ups.md`, `state.yaml`.

## Acceptance Criteria
Fixed before the first run of any study. "At most x of n" is 0.05 plus 3 binomial standard deviations. Seeds: base 20261229 + 10,000 x (row number) + toy. Toy A (used while building): four correlated features (Gaussian, log-normal, Gaussian) that follow the energy. Toy B (first used in the counted study): a calorimeter-like toy with gamma-distributed layer energies, zeros below a threshold and hit counts.

| Id | Check | Condition | Basis |
| --- | --- | --- | --- |
| Z1 | Two samples of one distribution, 5 energy bins, 1,000 rows per bin and sample, 200 toys each of A and B | `difference-found` in at most 19 of 200, each | WP-I "Null" |
| Z2 | The same, 400 toys each: (a) B with 60 rows per bin; (b) A with 10 times more full simulation; (c) Cauchy features; (d) a value held by 0.3% of the rows and counts with 3 values; (e) 40 groups of 25 per bin in both, offsets 0.5 sd; (f) groups in the generated sample only; (g) 12 groups per bin in both; (h) the same energies in both samples; (i) 12 features, 200 rows per bin | at most 33 of 400, each | exchangeability; I5 |
| Z3 | Energy spectra E^-1 against flat, features that follow the energy, wide bins, 200 toys | `difference-found` in at most 19 of 200 | item 6 |
| Z4 | Trees (`bdt`), toy A, 100 toys | at most 11 of 100 | I5 |
| T1 | p-values of item 3 without groups, against draws of the null with the same margins, at levels 1e-2 and 1e-3, bins with 10 expected rows | rate at most 1.5 times the level plus 3 Monte Carlo errors | hypergeometric draws |
| F1 | Fréchet distance of two known Gaussians, 2 and 5 features, 2,000 rows, 300 toys | closed form inside +-1 error in 60% to 76%, mean difference below 0.2 errors | closed form, WP-I |
| F2 | Kernel distance of two known Gaussians in one dimension | the same limits | moments of the normal law |
| F3 | Floor: plain distance of 300 null pairs against the reported 95% quantile and mean, equal sizes and 5 to 1 | above the quantile in 2% to 9%; mean within 15% | item 10 |
| L1 | Fault in one of five energy bins (toy A, shift chosen from the reported power, not from detections), 100 toys | found in that bin in at least 95; "all bins" silent in at least 90 | WP-I |
| L2 | Only a wrong correlation; only a wrong upper tail; only a wrong width; only a wrong share of zeros; at the strength reported as found with power 0.95 or more, 100 toys each | found in at least 90 each | item 8 |
| P1 | Reported power against the fraction found in 400 new toys, where the power is between 0.3 and 0.9: shift, width, decorrelate, dropout, tail-loss; toys A and B; with groups; mean of 10 reports | difference at most 0.10 | direct simulation |
| P2 | 100 events per sample, declared shift 0.2 sd, seed 20261229, and 50 further seeds | `inconclusive`, always | WP-I "Low power" |
| P3 | Trees: the reported power is not above the detected fraction by more than 0.10 | as stated | item 8 |
| C1 | 5% of the generated rows copied from full simulation, 50 toys; independent samples of discrete features, 200 toys | noticed in 50; never | item 7 |
| N1 | Empty bin, one constant feature set, 5 rows per bin, no common bin, power below 0.8 | never `no-difference-found` | caller |

- Broken variants, each caught by a test: no correction for the number of tests; cells left out of that number; row-level p-values with groups; group p-value without the row-level one; no conditions check; floor without the size factor; plain distance in place of the jackknife; kernel sum with the diagonal; power at full rows for a small cell; undistorted power sample; not-run test ignored; empty bin ignored; low power ignored; copies ignored; cuts from full simulation alone; halves that cut groups.
- Bad input (missing or non-finite values, unknown keys, text, repeated names, missing columns) gives exit 2 without a traceback.
- Gates G1 to G9 and ACC. No fix loosens a row above. A row that fails stays as not met.
- Largest input: 200,000 rows per sample, 10 features, 10 bins; time and peak memory reported.
- Core-hours: 12 as a hard limit; 4 of them for the gates, at most 6 for the studies.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_generative_report`; `studies/acceptance_study.py`, `studies/broken_variants.py`; gates as Slurm jobs.

## Open Questions
- None that blocks.

## References
- Task file: WP-I, fix N1, Sections 3.6, 4.2 to 4.4. `interfaces.md`: I1, I5.
- Kansal et al., arXiv:2211.10295 (Sections II.B, III.A, III.C, Appendix B); Krause et al., arXiv:2410.21611 (Section 8.1, equation 39); Lopez-Paz and Oquab, arXiv:1610.06545 (Section 3.2): these sections read on 2026-12-28.
