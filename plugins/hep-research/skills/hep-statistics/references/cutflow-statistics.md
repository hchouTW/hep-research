# Cutflow statistics

Purpose: the statistics of a cutflow held as `cutflow/1` (format and validator: the
[command reference](core-stats-commands.md#cutflow-format-cutflow1-contractscutflowpy)): step efficiencies, their
intervals and their full covariance. Tool: `skills/hep-statistics/scripts/cutflow_stats.py` (skill script; needs NumPy
and SciPy). The step names, definitions and order are hep-measurement's
([naming of selections, cutflows and regions](../../hep-measurement/references/analysis-design.md#naming-selections-cutflows-and-regions-n8)); producing the numbers is
hep-computing's. Other cutflow statistics (factorization, optimization, comparison with published cutflows) are
separate scripts with their own pages.

## Contents

1. [Two efficiencies per step](#two-efficiencies-per-step)
2. [Covariance](#covariance)
3. [A common error: cumulative errors added as if independent](#a-common-error-cumulative-errors-added-as-if-independent)
4. [Weighted samples](#weighted-samples)
5. [Small counts and undefined steps](#small-counts-and-undefined-steps)
6. [Yields, bins and missing entries](#yields-bins-and-missing-entries)
7. [Applicability conditions](#applicability-conditions)
8. [Validation](#validation)

## Two efficiencies per step

For a step k with parent p(k) and the top step 0 (the root, or for a sample whose root is not applicable, its single
highest applicable step):

- conditional efficiency eps_k = W_k / W_p(k), the fraction of the parent's events (or weight) that pass step k;
- cumulative efficiency E_k = W_k / W_0, the product of the conditional efficiencies along the path from the top.

W is the count `n` for unit weights and `sumw` otherwise (a constant weight cancels). Intervals for unit weights are
the SEL-1 intervals of `efficiency.py` (Wilson with the boundary modification by default, Jeffreys, Clopper-Pearson;
Wald only on request), exactly: the tool calls the same function. At eps = 0 or 1 the one-sided bound is printed
beside the interval, labelled, never in its place. `--cl` defaults to 0.6827.

## Covariance

`efficiency` prints the covariance of all cumulative efficiencies, of all conditional efficiencies and, when the top
count model is declared, of the yields. With C_ab the covariance of the weight sums W_a and W_b, the delta method gives

    Cov(E_j, E_k) = [C_jk - E_k C_0j - E_j C_0k + E_j E_k C_00] / W_0^2

and the same with the parents for the conditional efficiencies. For unit weights C_ab = n_b when b lies below a
(nested steps), so Cov(E_j, E_k) = E_k (1 - E_j) / n_0 for k below j: the exact multinomial covariance at fixed n_0;
with a Poisson n_0 the ratios are unchanged. Conditional efficiencies along one chain are uncorrelated at first order
(Cov(eps_j, eps_k) = 0 for j != k), and the relative variances telescope:
Var(E_k)/E_k^2 = sum over the path of Var(eps)/eps^2 = 1/n_k - 1/n_0. `consistency` prints this check per step.

C_ab comes, in this order, from the event table (exact), from `sumw2` of the lower step when the steps are nested and
no weight change lies between them, from the declared `weight_products`, or is 0 for steps below children declared
`partition` or `disjoint`. Steps below `may-overlap` children without an event table, and nested steps with a weight
change and no C_ab, have no covariance: the entry is null with its reason and the run is `incomplete` (exit 3),
never filled by assumption. `covariance_inputs` names the source.

## A common error: cumulative errors added as if independent

The error of E_k = n_k / n_0 is not sqrt(1/n_k + 1/n_0) E_k: n_k is a subset of n_0, so the two counts are positively
correlated. The correct relative error is sqrt(1/n_k - 1/n_0) for unit weights. Counterexample: n_0 = 1000,
n_k = 600 gives sigma(E) = 0.0155 (binomial); the quadrature of the two relative errors gives 0.0310, twice as large
(the ratio is sqrt((1 + E)/(1 - E))). Likewise the conditional errors of a chain are combined in quadrature only
because they are uncorrelated at first order; cumulative errors of different steps are correlated (E_k (1 - E_j)/n_0)
and must not be combined as if independent, for example when two signal-region efficiencies enter one fit.

## Weighted samples

- Non-negative weights: intervals from the effective counts (n_eff = eps (1 - eps)/Var(eps), the Wilson, Jeffreys or
  Clopper-Pearson interval at n_eff), with the SEL-1 weighted-ratio variance. Below n_eff = 10 `[Proposal]` the run
  routes to `efficiency-bootstrap`. The exact-coverage validation covers Wilson and Jeffreys at integer counts;
  Clopper-Pearson at a non-integer n_eff is not validated (SEL-1's `efficiency.py weighted` offers only the first two).
- An efficiency with a declared weight change between numerator and denominator (a scale factor applied at a step) is
  not a binomial fraction, and `effective-count-interval` warns. Inside [0, 1] the interval stays the effective-count
  one (`weight_change_between` on the row); above 1 (a scale factor above 1 with a loose cut or none) it is the normal
  approximation est +- z sigma, not clipped (`interval_not_binomial`). Both undercover when few events fail the cut,
  or when the population's effective number of failures n_eff (1 - eps) is small (an upward scale factor makes it
  small even when many events fail); an estimate near 1 switches between the two interval types from sample to sample.
  The row's own n_eff (1 - eps) is not a diagnostic: in toys it is anti-correlated with coverage (rows where it
  exceeded 100 never covered), so check with `efficiency-bootstrap` on the event table. In toys (3000 each, step-8
  review r2; 2000 each, r3): the normal interval covered 0.31 / 0.39 (68% / 95%) for scale factor 1.2, cut efficiency
  0.99 and about 50 events, and 0.62 / 0.86 at about 1000 events and cut efficiency 0.998; the effective-count
  interval covered about 0.76 / 0.998 for scale factor 0.9 at about 1000 events and cut efficiency 0.998
  (over-covering; the normal interval gave 0.64 / 0.87), but only 0.92 at 95% with a log-normal base weight there
  (about 2 failing events, population n_eff (1 - eps) about 4500), 0.30 / 0.38 for scale factors spread over [0.97, 1]
  at about 100 events and cut efficiency 0.995, 0.79 / 0.917 for scale factor 1.1, cut efficiency 0.9 and about 5000
  events (about 500 failing events, population n_eff (1 - eps) about 4.5), and 0.54 / 0.78 for scale factor 1.05, cut
  efficiency 0.95 and about 300 events (truth 0.9975, estimates on both sides of 1). The last two covered 0.945 and
  0.941 with the normal interval of the r1 fix (7d3704ab1): keeping the effective-count interval inside [0, 1] trades
  them for the larger gains of downward scale factors and efficiencies near 0. Away from the boundary both covered
  within 0.02. When either trigger may apply, use `efficiency-bootstrap` on the event table.
- Signed weights: a ratio of signed sums is not a binomial fraction; the interval is the normal approximation, not
  clipped to [0, 1], with a warning (`efficiency.py weighted` routes signed weights to its bootstrap instead; here
  the bootstrap needs the event table, so it is the check, not the default). The Poisson bootstrap from the event
  table (`efficiency-bootstrap`) is the check; a replicate with a non-positive denominator is dropped and counted,
  and an interval reaching outside [0, 1] warns.
- A declared weight change between two steps (a scale factor applied at a step) breaks C_ab = sumw2: give
  `weight_products` or the event table, or the covariance is incomplete.

## Small counts and undefined steps

A conditional efficiency is undefined when its parent count is zero: the tool prints null with
`undefined: n_parent=0`, never NaN (signed weights: also when the parent sum is 0, `undefined: sumw_parent=0`).
At small counts this matters before it happens: requiring every step defined
conditions the multinomial, and the conditional efficiencies become correlated (three steps, n_0 = 5, pass
probability 0.4 each: corr(eps_1, eps_2) about -0.6, eps_3 uncorrelated). When the plug-in probability that some step
is undefined exceeds 0.001 `[Proposal]` (`steps-defined-probable`), `efficiency` routes to `efficiency-toys`:
multinomial toys over the cells of the tree at the observed fractions, kept when every parent is positive, giving
the covariance conditional on all steps defined (`--n-toys`, default 20000; the accepted count is printed). The cells
need children declared `partition` or `disjoint` at their lowest common ancestor, or the event table; otherwise the
run is `incomplete` (`toy-cells-unavailable`, exit 3).

At eps = 0 or 1 the plug-in variance is 0 (for weighted sums, to rounding: sigma below 1e-7 max(1, |eps|), as when
a constant scale factor follows a cut that everything passes): the covariance entry is not an uncertainty, and the
effective-count intervals use Kish's n_eff of the denominator instead of the variance-matched one. The output lists such steps in `zero_variance` and warns; use the binomial
interval or the one-sided bound there, and in toys a step with an empty cell has a zero-variance row and no
correlation. A row with a normal-approximation interval (signed weights, `--method wald`, an efficiency above 1) has
no one-sided bound and a zero-width interval there: it is listed in `no_interval_steps`, and only
`efficiency-bootstrap` on the event table gives an interval.

## Yields, bins and missing entries

- `yield_covariance`: `initial_count: poisson` gives Cov(W_a, W_b) = C_ab (independent Poisson cells); `fixed` gives
  the multinomial C_ab - W_a W_b / n_0. Without a declared model the matrix is null with the reason.
- Binned cutflows: one table per bin (`bins`); bins hold disjoint events, so efficiencies of different bins are
  independent (stated in `bin_correlation`). Limits: no numeric between-bin yield covariance is printed (for a fixed
  total it is -W_a^(b) W_b^(c) / n_0), an entry holding only `bins` without its own totals counts as missing, and
  `efficiency-bootstrap` ignores the bins.
- `masked` entries (blinded) and `missing` entries give null efficiencies with the reason; a missing entry makes the
  run `incomplete`. A `published` sample (a table from a paper) is refused: its covariance cannot be derived.

## Applicability conditions

Tool contract `contracts/tool_contracts/cutflow_stats.json` ([applicability](applicability.md)):

| Operation | Method | Conditions |
|---|---|---|
| `efficiency` | `cutflow-efficiency` | `wald-requested` (warn), `boundary-modification` (warn), `steps-defined-probable` (route to `efficiency-toys`), `effective-sample-size` (route to `efficiency-bootstrap`), `signed-weight-intervals` (warn), `effective-count-interval` (warn), `covariance-inputs-complete` (warn) |
| `efficiency-toys` | `cutflow-conditional-toys` | `wald-requested`, `boundary-modification`, `toy-count` (>= 10000), `accepted-toys` (>= 1000), `covariance-inputs-complete`, all warn |
| `efficiency-bootstrap` | `cutflow-poisson-bootstrap` | `bootstrap-replicates` (>= 1000), `bootstrap-denominator-positive`, `interval-inside-unit`, all warn |

`covariance-inputs-complete` names the null covariance entries and missing steps of an incomplete run in the ledger,
so a missing covariance is visible downstream (the result artifact gets fit_status converged-with-warnings, and the
publication gate holds it unresolved).

Exit codes: 0 ok; 1 failed (a non-finite number in the output, an internal error); 2 rejected input (including a
document `contracts/cutflow.py` rejects); 3 incomplete.

## Validation

`tests/skills/hep_statistics/test_cutflow_stats.py`: the multinomial covariance, the weighted delta method against
the formula above, the -0.6 correlation by toys, the telescoping identity, exact single-step and chain coverage by
the SEL-1 criterion (mean coverage >= cl - 0.02 `[Proposal]`, Clopper-Pearson pointwise), the counterexample above,
and each condition firing. The toy study of the covariance (unit, small-count and weighted cutflows, with a negative
control treating n_k and n_0 as independent) is pre-registered in the development records (source repository only).
