# Multiple testing

When several hypotheses are tested, some test will reject by chance. A correction states which error it bounds:
the probability of any false rejection (familywise error rate, FWER), the expected fraction of false rejections among
the rejections (false discovery rate, FDR), or, for one search over a continuous parameter, the global p-value of the
largest excess (look-elsewhere effect, LEE). The three answer different questions; none replaces another.
`multiple_testing.py` (under `<plugin root>/skills/hep-statistics/scripts/`) runs the FWER and FDR procedures with
declared applicability conditions.

## Contents

1. [Which question each correction answers](#which-question-each-correction-answers)
2. [Choosing a procedure](#choosing-a-procedure)
3. [Dependence between the tests](#dependence-between-the-tests)
4. [Running multiple_testing.py](#running-multiple_testingpy)
5. [Related checks elsewhere](#related-checks-elsewhere)
6. [What the corrections do not cover](#what-the-corrections-do-not-cover)
7. [Sources](#sources)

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
  combined evidence significant?) and is not a multiplicity correction.

## What the corrections do not cover

- The p-values must be valid (uniform or super-uniform under their null). A correction cannot repair p-values from an
  uncalibrated asymptotic formula or from tests chosen after looking at the data.
- Discrete p-values (low counts) make every procedure conservative; the stated level remains an upper bound.
- A scan over a parameter undefined under the null (a peak position) needs the global p-value of the maximum, not a
  correction over a chosen grid (the Davies problem, [applicability](applicability.md)).

## Sources

- Benjamini, Y. and Hochberg, Y., J. R. Stat. Soc. B 57 (1995) 289 (the BH step-up procedure; FDR = q m0/m under
  independence).
- Benjamini, Y. and Yekutieli, D., Ann. Stat. 29 (2001) 1165 (BH under PRDS; Gaussian statistics with non-negative
  correlations and one-sided tests; the BY procedure for any dependence).
- Berger, R. L., Technometrics 24 (1982) 295 (intersection-union tests keep the level of each component test).
- Dunn, O. J., J. Am. Stat. Assoc. 56 (1961) 52 (the Bonferroni inequality for multiple comparisons).
- Gross, E. and Vitells, O., Eur. Phys. J. C 70 (2010) 525 (look-elsewhere effect for a scan).
- Holm, S., Scand. J. Stat. 6 (1979) 65 (sequentially rejective step-down procedure).
- Sidak, Z., J. Am. Stat. Assoc. 62 (1967) 626 (product inequality for two-sided tests of multivariate normal means).
- Slepian, D., Bell Syst. Tech. J. 41 (1962) 463 (orthant inequality for non-negatively correlated Gaussians).
