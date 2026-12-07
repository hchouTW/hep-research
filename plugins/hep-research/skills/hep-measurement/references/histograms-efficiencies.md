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

**Choosing the interval.** Default to Wilson or Jeffreys, each with the Brown–Cai–DasGupta (2001) boundary modification. Wald coverage is erratic even when n·ε(1−ε) reaches 5 or 10, and its width is 0 at k = 0 or n, so no count threshold makes it acceptable. When pointwise coverage at least the nominal level is required, use unmodified two-sided Clopper–Pearson. At k = 0 or k = n a one-sided bound may be quoted, labelled as a one-sided statement and never in place of the two-sided interval. Judge an interval method by its exact coverage: sum the binomial probabilities over an efficiency grid that reaches close to 0 and 1. Toys are not needed for unweighted events.

**Weighted events.** With weights the binomial likelihood no longer holds, so state the method. The effective-sample-size method uses n_eff = ε(1−ε)/Var with the variance above and an interval at (ε·n_eff, n_eff). It needs positive weights and a large enough n_eff. Otherwise use an event-level bootstrap, which is not clipped to [0, 1] when weights are signed.

**Turn-on curves.** Fit a turn-on with the binomial likelihood at each point. A χ² fit to efficiency points is acceptable only when every point has many passing and failing events, because points with small n or ε near 0 or 1 have a variance that is badly estimated or zero.

**Efficiency-corrected yields.** For N = Σ 1/ε over events, events in the same efficiency bin share one ε and its error. Their contributions add linearly, n_b²·Var(ε_b)/ε_b⁴, and are never treated as independent per event. Add the count fluctuation (Poisson, or binomial for a fixed true number) and the efficiencies' own uncertainty. State whether the efficiency sample is independent of the counted events.

**Ratios.** When a numerator and denominator come from the same events, they are not independent: use the binomial interval for a subset, or give their correlation to a Fieller interval. For a ratio of two Poisson rates, condition on the total count; this is exact for independent Poisson counts and only approximate for proportions. These constructions are computed by hep-statistics `efficiency.py` ([efficiencies and ratios](../../hep-statistics/references/core-stats-commands.md#efficiencies-and-ratios-efficiencypy)).

## Plotting

Use appropriate count intervals for data. Label MC bands as statistical-only, total prefit, or postfit. Postfit predictions need the full nuisance covariance; summing impacts in quadrature is generally insufficient. A zero denominator in a data/MC ratio is undefined, not zero. Empty data bins can have a nonzero upper uncertainty.

Define pull denominators. Data and a fitted prediction are not necessarily independent, so a simple residual divided by the square root of combined variances is a diagnostic under specific assumptions, not a universally standard-normal pull. Do not hide negative bins on a log scale; provide a signed-value view or explicit diagnostics.

Label observable units, bin-width conventions, luminosity, collision energy, region, channel, and data/simulation status. Do not attach collaboration approval labels without actual approval. Mask blinded bins in the main panel, ratio and pull alike ([blinding rules](analysis-design.md#blinding)).
