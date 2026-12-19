# Multiple testing

When several hypotheses are tested, some test will reject by chance. A correction states which error it bounds:
the probability of any false rejection (familywise error rate, FWER), the expected fraction of false rejections among
the rejections (false discovery rate, FDR), or, for one search over a continuous parameter, the global p-value of the
largest excess (look-elsewhere effect, LEE). The three answer different questions; none replaces another.
`multiple_testing.py` (under `<plugin root>/skills/hep-statistics/scripts/`) runs the FWER and FDR procedures with
declared applicability conditions; `combine_pvalues.py` combines the p-values of several tests into one test of the
global null ([combining p-values](#combining-p-values)).

## Contents

1. [Which question each correction answers](#which-question-each-correction-answers)
2. [Choosing a procedure](#choosing-a-procedure)
3. [Dependence between the tests](#dependence-between-the-tests)
4. [Running multiple_testing.py](#running-multiple_testingpy)
5. [Related checks elsewhere](#related-checks-elsewhere)
6. [What the corrections do not cover](#what-the-corrections-do-not-cover)
7. [Combining p-values](#combining-p-values)
8. [Sources](#sources)

## Which question each correction answers

| Question | Error bounded | Procedures |
|---|---|---|
| Is any of these m hypotheses false? Which ones, with a guarantee against even one false claim? | FWER: P(at least one false rejection) <= alpha | Bonferroni, Holm, Sidak |
| Which of many candidates are worth following up, accepting that a stated fraction of the list may be false? | FDR: E[false rejections / rejections] <= q (0 when nothing is rejected) | Benjamini-Hochberg (BH), Benjamini-Yekutieli (BY) |
| Is the largest excess of one scan (mass, position, time, frequency) significant, given every point tried? | the global p-value of the maximum over the scan | `look_elsewhere.py`, `global_significance.py` (toys, upcrossings) |

- A discovery claim uses a familywise global p-value. A false discovery rate controls a different error and does not
  replace it; an FDR list is a screening result.
- Many points of a scan over a continuous parameter are strongly correlated: Bonferroni over grid points depends on the
  grid spacing and is conservative; the look-elsewhere tools count the effective trials. Trials over periods and energy
  bins of a time series: [time-series inference](time-series-inference.md#trials-across-periods-and-energy-bins).
- The family is fixed before the results are seen: the number of tests m is every hypothesis that was tested, not
  only those reported.

## Choosing a procedure

- Bonferroni (reject p_i <= alpha/m): FWER under any dependence; simple, conservative when tests are correlated.
- Holm (step-down, Holm 1979): FWER under any dependence and rejects at least what Bonferroni rejects; prefer it to
  Bonferroni whenever individual decisions are wanted.
- Sidak (reject p_i <= 1 - (1 - alpha)^(1/m)): FWER exactly alpha for independent tests, slightly less conservative
  than Bonferroni; valid only under the dependence conditions below.
- BH (step-up, Benjamini and Hochberg 1995): FDR <= q m0/m <= q (m0 true nulls) when the tests are independent or
  positively regression dependent (PRDS). Under independence with continuous p-values the FDR equals q m0/m.
- BY (Benjamini and Yekutieli 2001): BH at q / c(m), c(m) = 1 + 1/2 + ... + 1/m; FDR <= q under any dependence, at a
  loss of power (c(m) is about ln m + 0.58).
- Adjusted p-values: the smallest level at which each test is rejected by the procedure. Report them together with the
  procedure and the level; an adjusted p-value of one procedure is not comparable with another's.

## Dependence between the tests

The tool asks the input to declare the dependence: `independent`, `prds` (with `sidedness`), `gaussian` (with
`sidedness` and the correlation matrix of the test statistics) or nothing (`arbitrary`). The declaration is part of
the analysis, recorded in the `assumption_ledger`; it is checked only for `gaussian`. The correlation matrix is that of
the test statistics oriented so that large values reject: a test that rejects for small values enters with its sign
flipped, which flips the signs of its correlations (mixed tail directions can turn a positive correlation negative).

- BH (`bh-dependence`): accepted for independent tests, declared PRDS of one-sided tests, and one-sided Gaussian test
  statistics with non-negative correlations (a sufficient condition for PRDS, Benjamini and Yekutieli 2001, case 3.1).
  PRDS cannot be assumed directly for two-sided tests (|Z| of correlated Gaussians is not PRDS in general). Anything
  else, an undeclared dependence included, routes to BY (ledger action `method-switched`).
- Sidak (`sidak-dependence`): accepted for independent tests, two-sided Gaussian statistics with any correlation
  (Sidak 1967) and one-sided Gaussian statistics with non-negative correlations (Slepian 1962); otherwise it routes to
  Bonferroni. Declared PRDS alone is not enough here.
- Both conditions may be overridden (`holds: true` with a justification in `--applicability`,
  [applicability](applicability.md)); the item stays `result: fail` and the publication gate holds it.
- Measured, not asserted: BH with two-sided p-values of equicorrelated Gaussian statistics (rho = 0.5, m = 20, 16 true
  nulls, q = 0.1) gave FDR 0.069 in toys, below q; this is an example, not a guarantee (`VALIDATION.md`,
  HEPSTATS-TST-2).

## Running multiple_testing.py

```bash
python3 <plugin root>/skills/hep-statistics/scripts/multiple_testing.py bh --input family.json --level 0.05
```

Subcommands `bonferroni`, `holm`, `sidak`, `bh`, `by`. Input: `{"pvalues": [...] or {"name": p, ...}, "dependence":
..., "sidedness": ..., "correlation": [[...]]}` (the last only for `gaussian`); a repeated name is rejected. Without `--level` it reports adjusted
p-values only. The output names the method actually used (`method` after a route, `method_requested`), the error rate
(`FWER` or `FDR`) and, per test, `p`, `adjusted_p` and `rejected`. Rejections follow the step rule exactly; a p-value
equal to its threshold is rejected. Exit codes: 0 ok, 2 rejected input (a p-value outside [0, 1], a correlation matrix
that is not a positive-semidefinite correlation matrix: never repaired), 3 incomplete. Commands and the shared code:
[command reference](core-stats-commands.md#multiple-testing).

## Related checks elsewhere

- Compliance checks over bins where every bin must pass (an intersection-union test) keep the per-bin level alpha;
  checks where any failing bin rejects compatibility use alpha/m or Sidak; error control across rounds of a check uses
  a frozen ceiling. These rules are hep-computing's
  ([research workflow control](../../hep-computing/references/research-workflow-control.md)); its
  `check_definitions.py` computes them with the same shared code.
- Combining p-values of independent analyses into one test (Fisher, Stouffer) answers a different question (is the
  combined evidence significant?) and is not a multiplicity correction: [combining p-values](#combining-p-values).

## What the corrections do not cover

- The p-values must be valid (uniform or super-uniform under their null). A correction cannot repair p-values from an
  uncalibrated asymptotic formula or from tests chosen after looking at the data.
- Discrete p-values (low counts) make every procedure conservative; the stated level remains an upper bound.
- A scan over a parameter undefined under the null (a peak position) needs the global p-value of the maximum, not a
  correction over a chosen grid (the Davies problem, [applicability](applicability.md)).

## Combining p-values

A combination asks whether the global null (every combined null true) is rejected, given the p-values of L separate
tests. The product of p-values is not a p-value: under the null it is stochastically smaller than uniform, so read
directly it overstates the significance. `combine_pvalues.py` computes the valid combinations:

| Subcommand | Statistic and null distribution | Valid when | Sensitive to |
|---|---|---|---|
| `fisher` | X = -2 sum ln p_i, chi2 with 2L degrees of freedom (Fisher 1932, `[Unverified]` at text level) | independent p-values | a few strong or many moderate effects |
| `brown` | Fisher's X as c chi2_f with its mean and variance under Gaussian dependence (Brown 1975, for one-sided tests, `[Unverified]` at text level; the two-sided covariance is this tool's extension) | independent, or jointly Gaussian statistics with a declared correlation; an approximation | as Fisher |
| `stouffer` | Z = sum w_i z_i / sqrt(w^T R w), z_i = Phi^-1(1 - p_i) (Stouffer et al. 1949, `[Unverified]` at text level; weighted form) | one-sided p-values; independent (R = I) or jointly Gaussian with correlation R (then exact) | many effects in the same direction |
| `tippett` | 1 - (1 - p_min)^L (Tippett 1931, `[Unverified]` at text level; the Sidak correction of the smallest p) | independent; Gaussian two-sided (any correlation) or one-sided with correlations >= 0 (conservative) | one strong effect |
| `bonferroni` | min(1, L p_min) | any dependence | one strong effect |
| `hmp` | harmonic mean p-value with Wilson's (2019) Landau correction: p = P(Y >= (1/L) sum 1/p_i), Y Landau with location ln L + 0.874 and scale pi/2 | independent, L >= 10 `[Proposal]` | one or a few strong effects |
| `toys` | the Fisher, Stouffer, Tippett or harmonic-mean statistic calibrated by toys z ~ N(0, R): (1 + #{T_b >= T_obs}) / (B + 1) | independent, or a declared Gaussian correlation | as the statistic chosen |

- A likelihood-level combination comes first. When the analyses' likelihoods (or their estimates with covariance)
  are available, combine those ([combinations](combinations.md), `combine_likelihoods.py`); a p-value combination
  is the fallback. Every operation warns (`likelihood-combination-unavailable`) unless the user declares, with a
  justification, that only p-values are available.
- Dependence. Fisher and Stouffer must not be used directly on dependent p-values. In toys with 10 one-sided Gaussian
  statistics, equicorrelated 0.5, Fisher's chi-square rejected the global null in 17.9% and Stouffer's unit-variance Z
  in 24.0% of the toys at alpha = 0.05 (20,000 toys, `VALIDATION.md` HEPSTATS-TST-4). With the declared
  correlation, Stouffer's Z is exact (4.95% there) and Brown's approximation gave 4.95% (one-sided) and 5.5%
  (two-sided p-values). The tool asks the input for the dependence (as `multiple_testing.py`): `fisher` routes to
  `brown` unless the p-values are declared independent; `brown`, `stouffer`, `hmp` and `toys` route to
  `bonferroni` without a dependence model; `tippett` follows the Sidak rule of [dependence between the tests](#dependence-between-the-tests). `prds` gives no
  combination rule and is treated as undeclared. A route is recorded in the `assumption_ledger` (`method-switched`)
  and in `route` (the operations visited).
- Sidedness. Stouffer combines signed evidence: it needs one-sided p-values (each statistic oriented so that large
  values reject, as for the correlation matrix); two-sided or undeclared sidedness routes to `fisher`. `brown` and
  `toys` take one- or two-sided p-values as declared; `toys --statistic stouffer` with two-sided p-values is
  calibrated but loses the direction of the effects (the output says so), unlike `stouffer`, which routes them to
  `fisher`.
- The uncorrected harmonic mean is not a p-value: it is anti-conservative. With L = 100 independent uniform p-values,
  P(HMP <= 0.05) = 0.076 in 20,000 toys (a factor 1.5); Wilson's Landau correction gave 0.049. The preregistered size
  study of the correction (L = 10, 100, 1000; alpha = 0.05, 0.01, 0.001; 2,100,000 toys per L) found its size
  within 10% of alpha at every tested L and level (0.97 to 1.01 alpha), and the uncorrected harmonic mean at 0.076 and
  0.091 for L = 100 and 1000 at alpha 0.05 (`VALIDATION.md`, HEPSTATS-TST-4-STUDY). Wilson derives the Landau law
  for independent, identically distributed p-values with equal weights (his Eq. 2 to 4, exact as L grows; he
  reports from simulations that these assumptions can be relaxed, and states that the HMP "is robust to positive
  dependency between the p-values"); Goeman et al. (2019) question the assumption of independence (title; the
  letter's text `[Unverified]`). Routing `hmp` to `bonferroni` unless independence is declared is this tool's choice,
  not Wilson's recommendation; below 10 tests it routes to `tippett` (exact). The tool's location constant 1 - Euler
  gamma + ln(pi/2) = 0.874367 agrees with Wilson's 0.874 to its three decimals; the more precise value is not in his
  main text (his SI was not read). Tests check that `scipy.stats.landau` at this location equals
  `scipy.stats.levy_stable` (S1, alpha 1, beta 1, scale pi/2), the parametrization, and that the tool's tail equals
  the numerical integral of the Landau density printed by Wilson (location ln L + 0.874, scale pi/2) within 1e-3
  relative; the size study checks the calibration.
- Every p-value must lie in (0, 1]. A p-value of 0 from toys (k = 0 of B) is rejected: give (1 + k)/(B + 1).
- Weights (Stouffer, for example sqrt of the sample sizes) are fixed before the results are seen, like the family.

```bash
python3 <plugin root>/skills/hep-statistics/scripts/combine_pvalues.py stouffer --input analyses.json
python3 <plugin root>/skills/hep-statistics/scripts/combine_pvalues.py toys --input analyses.json --statistic fisher --toys 99999 --seed 1
```

Input: the format of `multiple_testing.py` plus `weights` (list or object in the order of `pvalues`). Output:
`combined_p`, `combined_z` (the one-sided Gaussian significance of `combined_p`), the statistic, the method actually
used and the route, method details (degrees of freedom; Brown's scale and degrees of freedom; Stouffer's z-scores;
the harmonic mean and the Landau parameters; the toy count and seed), `assumption_ledger` and `warnings`. `brown`,
`hmp` and `toys` need NumPy and SciPy (without them: exit 3, incomplete); the other operations use the standard
library. Exit codes: 0 ok, 2 rejected input, 3 incomplete. Commands: [command
reference](core-stats-commands.md#combination-of-p-values-combine_pvaluespy).

## Sources

The sources cited in [combining p-values](#combining-p-values) (Brown, Fisher, Goeman et al., Kost and
McDermott, Stouffer et al., Tippett, Wilson) were checked on 2026-12-17 against Crossref, PubMed Central and Open
Library (TST-4 claim ledger); `[Unverified]` marks a statement whose source text could not be read there (paywalled
or lending-only copies were not used). For Brown, Fisher, Goeman et al., Kost and McDermott, Stouffer et al., Tippett
and Wilson's correction the user accepted verification at metadata level on 2026-12-17; their text-level
`[Unverified]` marks stay.

- Benjamini, Y. and Hochberg, Y., J. R. Stat. Soc. B 57 (1995) 289 (the BH step-up procedure; FDR = q m0/m under
  independence).
- Benjamini, Y. and Yekutieli, D., Ann. Stat. 29 (2001) 1165 (BH under PRDS; Gaussian statistics with non-negative
  correlations and one-sided tests; the BY procedure for any dependence).
- Berger, R. L., Technometrics 24 (1982) 295 (intersection-union tests keep the level of each component test).
- Brown, M. B., A method for combining non-independent, one-sided tests of significance, Biometrics 31 (1975)
  987, doi:10.2307/2529826 (a scaled chi-square for Fisher's statistic of dependent one-sided p-values; text
  `[Unverified]`).
- Dunn, O. J., J. Am. Stat. Assoc. 56 (1961) 52 (the Bonferroni inequality for multiple comparisons).
- Fisher, R. A., Statistical Methods for Research Workers, 4th ed., revised and enlarged (Oliver and Boyd,
  Edinburgh, 1932), section 21.1 (combining independent tests; section `[Unverified]`).
- Goeman, J. J., Rosenblatt, J. D. and Nichols, T. E., The harmonic mean p-value: strong versus weak control, and
  the assumption of independence, Proc. Natl. Acad. Sci. USA 116 (2019) 23382, doi:10.1073/pnas.1909339116 (a
  letter on Wilson 2019; text `[Unverified]`).
- Gross, E. and Vitells, O., Eur. Phys. J. C 70 (2010) 525 (look-elsewhere effect for a scan).
- Holm, S., Scand. J. Stat. 6 (1979) 65 (sequentially rejective step-down procedure).
- Kost, J. T. and McDermott, M. P., Combining dependent P-values, Stat. Probab. Lett. 60 (2002) 183,
  doi:10.1016/S0167-7152(02)00310-3 (polynomial approximation of the covariance in Brown's method, used as the
  cross-check of the tool's series; the coefficients 3.263, 0.710, 0.027 `[Unverified]` against the paper, they
  agree with the tool's own series within 3e-4).
- Sidak, Z., J. Am. Stat. Assoc. 62 (1967) 626 (product inequality for two-sided tests of multivariate normal means).
- Slepian, D., Bell Syst. Tech. J. 41 (1962) 463 (orthant inequality for non-negatively correlated Gaussians).
- Stouffer, S. A., Suchman, E. A., DeVinney, L. C., Star, S. A. and Williams, R. M., Jr., The American Soldier,
  vol. 1 (Princeton University Press, 1949) (the Z combination; text `[Unverified]`).
- Tippett, L. H. C., The Methods of Statistics (Williams and Norgate, London, 1931) (the minimum p-value; text
  `[Unverified]`).
- Wilson, D. J., The harmonic mean p-value for combining dependent tests, Proc. Natl. Acad. Sci. USA 116 (2019)
  1195, doi:10.1073/pnas.1814092116 (open access, PMC6347718; Eq. 4: the Landau law with location ln L + 0.874 and
  scale pi/2, exact as L grows). Correction: Proc. Natl. Acad. Sci. USA 116 (2019) 21948,
  doi:10.1073/pnas.1914128116 (registered at Crossref; its text `[Unverified]`).
