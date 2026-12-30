# Histograms, Efficiencies, and Covariance

## Definitions and storage

Record bin edges, units, observable, selection, weight, and flow policy. Store sumw and sumw2 separately: a weighted-histogram uncertainty is not sqrt(sumw). If underflow/overflow is dropped, stored separately, or folded into edge bins, apply the same policy to variances. Compare edges, not only bin counts.

One value per independent event in mutually exclusive bins often permits a diagonal MC variance approximation. Multiple contributions from the same event require event-level treatment: combine same-bin contributions before estimating that event's variance contribution, and retain relevant cross-bin covariance. Unit-normalized histograms, subtraction, and unfolding generally introduce correlations.

Dividing by bin width divides variance by width squared. Further normalization by a total estimated from the same sample requires propagation of denominator covariance. Rebinning with a linear map A gives `y'=Ay` and `V'=AVA^T`.

## Efficiencies

Use a binomial model for unweighted independent Bernoulli trials where passing events are a subset of the total. Specify the interval method and level: for example Wilson, Clopper–Pearson, or Bayesian with a stated prior. Do not report only a zero Wald error at efficiencies zero or one.

For a weighted ratio `e=A/B`, first-order propagation gives

`Var(e) ≈ Var(A)/B^2 + A^2 Var(B)/B^4 - 2A Cov(A,B)/B^3`.

Passing and total samples share events. With the same event weights, their covariance can be obtained from the passing sumw2 under the corresponding independent-event approximation. Signed-weight ratios may fall outside [0,1]; do not clip them into probabilities. Near-zero denominators invalidate simple delta-method reasoning; consider event-level resampling or an explicit model with documented assumptions.

For a data/MC efficiency scale factor, propagate shared systematic sources and fitted-efficiency covariance. Tag-and-probe requires background modeling, pass/fail correlation, selection-bias checks, signal-shape uncertainty, and closure.

The probe definition, the correlations between tag and probe, and the background treatment are in hep-detector's
[tag-and-probe](../../hep-detector/references/triggers-luminosity-pileup.md#tag-and-probe-efficiency-measurement);
`<plugin root>/skills/hep-detector/scripts/tag_and_probe_efficiency.py` gives the interval for background-free probes.
With sampling weights (positive) it uses Kish's count and ignores a correlation between weight and outcome. Its default
level is 0.95, not 0.683.

**Choosing the interval.** Default to Wilson or Jeffreys, each with the Brown–Cai–DasGupta (2001) boundary modification. Wald coverage is erratic even when n·ε(1−ε) reaches 5 or 10, and its width is 0 at k = 0 or n, so no count threshold makes it acceptable. When pointwise coverage at least the nominal level is required, use unmodified two-sided Clopper–Pearson. At k = 0 or k = n a one-sided bound may be quoted, labelled as a one-sided statement and never in place of the two-sided interval. Judge an interval method by its exact coverage: sum the binomial probabilities over an efficiency grid that reaches close to 0 and 1. Toys are not needed for unweighted events.

**Weighted events.** With weights the binomial likelihood no longer holds, so state the method. The effective-sample-size method (`efficiency.py weighted`) takes the Clopper-Pearson form at (ε·n, n), with n the smaller of Kish's count and n_eff = ε(1−ε)/Var with the variance above. It needs positive weights. If you know the largest weight W that an event can have, declare it with `--max-weight W` (see below). For signed weights use the event-level bootstrap, which is not clipped to [0, 1].

**Bias of the weighted estimator.** Let each event have a property x with weight w(x) and pass probability p(x). The
ratio `sum w_pass / sum w` estimates `E[w p]/E[w]` (Dembinski and Schmelling, arXiv:2110.00294, Eqs. 15 and 24).

- If the weights are independent of passing, the ratio is unbiased at any sample size (Eq. 17), also for a Poisson
  number of events when empty samples are left out.
- If w and p depend on the same x, the ratio is biased in finite samples and unbiased only for large n (Eqs. 25 and 26).
  The paper gives no formula for the bias; it advises to estimate and subtract it when the sample is small and the
  weights are far from uniform. To first order in 1/n it is `-E[w^2 (p - E[w p]/E[w])] / (n E[w]^2)` (derived here, not
  in the paper). For the paper's example, x uniform in [0, 1], w = x^3 and p = x, the target is 0.80 and the bias
  -0.17/n.
- The variance above keeps the correlation between weight and outcome: it is the sample form of Eq. 27. The variance
  `ε(1−ε)/n_eff` with Kish's count `(sum w)^2/sum w^2` (Eqs. 22 and 23) holds only if w or p is constant in x.

Measured coverage at a nominal 0.683 (10,000 synthetic toys per row; standard error 0.005 or less). The spread is the
standard deviation of the weights relative to their mean; "failing x30" means that such events carry 30 times the weight:

| Case | n | `weighted` | `weighted-bootstrap` | Toys with the warning |
| --- | --- | --- | --- | --- |
| gamma weights, spread 0.0, efficiency 0.5 | 300 | 0.72 | 0.69 | 0% |
| gamma weights, spread 2.0, efficiency 0.5 | 300 | 0.73 | 0.66 | 0% |
| gamma weights, spread 0.0, efficiency 0.05 | 300 | 0.76 | 0.70 | 7% |
| gamma weights, spread 2.0, efficiency 0.05 | 300 | 0.86 | 0.61 | 100% |
| gamma weights, spread 0.0, efficiency 0.01 | 1000 | 0.74 | 0.65 | 46% |
| gamma weights, spread 2.0, efficiency 0.01 | 1000 | 0.90 | 0.57 | 100% |
| gamma weights, spread 2.0, efficiency 0.01 | 100 | 0.95 | 0.29 | 100% |
| w = x^3, p = x | 300 | 0.81 | 0.68 | 0% |
| step at x = 0.9: w 1 to 10, p 0.99 to 0.5 | 300 | 0.75 | 0.68 | 6% |
| 10% of failing x30 | 100 | 0.55 | 0.56 | 85% |
| 5% of failing x100 | 100 | 0.63 | 0.56 | 64% |

- `weighted` stayed above 0.653 at all 96 study points without rare, very large weights, and above 0.92 at a nominal
  0.95. The price is a wider interval that often covers more than stated, most with few events of the rarer outcome.
- `weighted-bootstrap` covers too little with few events of the rarer outcome, down to 0.29. Its interval has zero width
  when no event passes or none fails. Use it for signed weights.
- Both warn when Kish's count of the passing or of the failing events is below 10 `[Proposal]`. At the 67 points where at
  most 10% of the toys carried the warning, the bootstrap stayed above 0.653 and 0.92 too.
- **No interval is safe when a rare class carries very large weights.** A sample that misses the class does not show it:
  `weighted` fell to 0.55, and at a nominal 0.95 to 0.63, and in up to 36% of such toys the effective counts gave no warning. Look at the
  largest weights that the generator can give, not only at those in the sample, or measure the coverage with toys.
- **With a known largest weight, use `weighted --max-weight W`.** W is the largest weight any event of the population can
  have, from the generator or the weight formula, not the largest in the sample. The gamma limits of a weighted Poisson
  sum (Fay and Feuer, Stat. Med. 16 (1997) 791, Eq. 11) are taken for the passing and the failing weights and combined
  into one interval (melding, Fay and Hunsberger, arXiv:1904.05416, section 7); one unseen event of weight W is added to
  the sum that pulls each end outwards. Equal weights W give Clopper-Pearson. Coverage has not been proven for unequal
  weights.
- Its registered study (148 synthetic points with 30 to 3000 events, rare classes of up to 250 times the common weight)
  found at least 0.687 at the level 0.6827 and 0.951 at 0.95, where the default fell to 0.06 and 0.08. Declared three times too
  large, W also covered.
- **From the level 0.95 on the tool uses wider limits.** With the limits above one end alone misses too often there (at 0.95 in up to 0.030
  of the cases with 1e4 events and 0.048 with 1e8, nominal 0.025), and at higher levels both ends together too (coverage 0.9954 at 0.9973 for
  3000 events of weight 1 and on average 5 of weight 100). The sum that pulls an end outwards is therefore also taken as a
  constant plus W times a gamma variable, with the same mean and variance and a longer tail, and the wider limit is used. This
  step has no published source or proof. A second registered study (2315 synthetic points, 30 to 1e8 events) found no
  point below the level at 0.95, 0.97, 0.99 and 0.9973. Largest misses, nominal values in brackets:

| Level | two-sided | lower end alone | upper end alone |
| --- | --- | --- | --- |
| 0.95 | 0.0491 (0.0500) | 0.0250 (0.0250) | 0.0250 (0.0250) |
| 0.97 | 0.0292 (0.0300) | 0.0148 (0.0150) | 0.0144 (0.0150) |
| 0.99 | 0.0096 (0.0100) | 0.0049 (0.0050) | 0.0047 (0.0050) |
| 0.9973 | 0.0026 (0.0027) | 0.0013 (0.00135) | 0.0013 (0.00135) |

- Above 0.9973 nothing was studied, and the tool refuses.
- One end alone can be quoted from 0.95 on, at the level (1 + cl)/2 (0.975 for `--cl 0.95`). Below 0.95 it was not judged: do not quote it.
- Up to version 0.96.0 the narrower limits were used at 0.95. With unequal weights results at 0.95 are now wider: at most 6 % in the study with up to 3000 events
  (13 % in other random samples), and with 1e4 to 1e8 events 5 to 8 % in the median and at most 24 %. Repeat such a result, above all where one end was quoted as a limit.
- The price is width. Median and largest ratio to the default width in the first study (without unit weights; at 0.95 with the
  narrower limits), W declared correctly:

| Events | median, 0.6827 | largest, 0.6827 | median, 0.95 | largest, 0.95 |
| --- | --- | --- | --- | --- |
| 30 | 2.41 | 6.3 | 1.75 | 4.2 |
| 150 | 1.36 | 5.6 | 1.24 | 4.2 |
| 700 | 1.09 | 4.7 | 1.04 | 4.1 |
| 3000 | 1.05 | 3.1 | 1.03 | 2.7 |

- A W that is too small brings the failure back. Without a declared W every run of `weighted` and `weighted-bootstrap` warns,
  because the sample cannot show what it misses. For signed weights there is no such interval: measure the coverage with toys.

**ROOT's TEfficiency with weights.** Its weighted mode is an approximation. A ROOT developer states the conditions:
large statistics, a spread of the weights that is not too large, and weights uncorrelated with the binomial process
([ROOT forum, 2014](https://root-forum.cern.ch/t/tefficiency-with-weighted-events/18067)). In this mode only the normal
approximation and the Bayesian intervals exist; another frequentist option is replaced by the normal one with a warning.
The normal interval has zero width at an efficiency of 0 or 1, and the Bayesian one uses Kish's count. How to fill the
object and state its mode:
[TEfficiency objects](../../hep-computing/references/root-usage-patterns.md#tefficiency-objects).

**Turn-on curves.** Fit a turn-on with the binomial likelihood at each point. A χ² fit to efficiency points is acceptable only when every point has many passing and failing events, because points with small n or ε near 0 or 1 have a variance that is badly estimated or zero.

**Efficiency-corrected yields.** For N = Σ 1/ε over events, events in the same efficiency bin share one ε and its error. Their contributions add linearly, n_b²·Var(ε_b)/ε_b⁴, and are never treated as independent per event. Add the count fluctuation (Poisson, or binomial for a fixed true number) and the efficiencies' own uncertainty. State whether the efficiency sample is independent of the counted events.

**Ratios.** When a numerator and denominator come from the same events, they are not independent: use the binomial interval for a subset, or give their correlation to a Fieller interval. For a ratio of two Poisson rates, condition on the total count; this is exact for independent Poisson counts and only approximate for proportions. These constructions are computed by hep-statistics `efficiency.py` ([efficiencies and ratios](../../hep-statistics/references/core-stats-commands.md#efficiencies-and-ratios-efficiencypy)).

## Plotting

Use appropriate count intervals for data. Label MC bands as statistical-only, total prefit, or postfit. Postfit predictions need the full nuisance covariance; summing impacts in quadrature is generally insufficient. A zero denominator in a data/MC ratio is undefined, not zero. Empty data bins can have a nonzero upper uncertainty.

Define pull denominators. Data and a fitted prediction are not necessarily independent, so a simple residual divided by the square root of combined variances is a diagnostic under specific assumptions, not a universally standard-normal pull. Do not hide negative bins on a log scale; provide a signed-value view or explicit diagnostics.

Label observable units, bin-width conventions, luminosity, collision energy, region, channel, and data/simulation status. Do not attach collaboration approval labels without actual approval. Mask blinded bins in the main panel, ratio and pull alike ([blinding rules](analysis-design.md#blinding)).
