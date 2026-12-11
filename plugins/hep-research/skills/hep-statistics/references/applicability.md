# Applicability declarations and the assumption ledger

A statistical method is valid only under conditions: enough expected counts for an asymptotic formula, a
non-singular covariance, a background known or constrained, toys generated as the stated ensemble, an interval whose
one- or two-sided choice was fixed in advance. Since contracts 3.32.0 (hep-statistics R6b) a migrated operation states
these conditions in its tool contract, checks them when it runs, and writes what it found into an
`assumption_ledger`. The publication gate reads the ledger; nothing is fixed silently.

## Contents

1. [Which operations](#which-operations)
2. [What happens when a condition fails](#what-happens-when-a-condition-fails)
3. [Ledger items](#ledger-items)
4. [Shared conditions](#shared-conditions)
5. [Overrides, declarations and evidence](#overrides-declarations-and-evidence)
6. [At the publication gate](#at-the-publication-gate)
7. [Labels optimization-biased and component-unclosed](#labels-optimization-biased-and-component-unclosed)
8. [Limits of the check](#limits-of-the-check)
9. [Numerical-guard items](#numerical-guard-items)

## Which operations

The first ten Step 0 default tools: `poisson_diagnostics.py cls-limit` and `fc-interval`; `likelihood_limits.py
profile-cls`, `profile-significance` and `shape-limit`; `statistical_toys.py unfold-scan` and `ratio-cov` (all under
`<plugin root>/core/stats/`); and `covariance_fit.py fit`, `combine_measurements.py` and `sensitivity_and_gof.py gof`
(under `<plugin root>/skills/hep-statistics/scripts/`). The list, with each operation's conditions, is the
"Applicability declarations" table at the end of `docs/capability-matrix.md`. The declarations live in
`contracts/tool_contracts/<script>.json` (tool contract 1.2.0, block `applicability` of an operation); the run-time
checker `core/stats/applicability.py` reads them from the generated `core/stats/applicability_table.json`
(`tools/build_applicability_table.py`; never edit the table by hand).

Later packages add their operations to the same table: since SEL-1, every subcommand of `efficiency.py` (efficiencies
and ratios; [command reference](core-stats-commands.md#efficiencies-and-ratios-efficiencypy)).
Beyond the first ten, the six operations of `core/stats/resample.py` (`bootstrap`, `block-bootstrap`, `m-out-of-n`,
`parametric-bootstrap`, `jackknife`, `permutation`; hep-statistics INF-2) are declared the same way; `bootstrap`
routes in-process to three of them ([resampling](resampling.md)).
The seven operations of `core/stats/intervals.py` (`wald`, `profile`, `neyman`, `cls`, `pcl`, `lrt`, `lrt-toys`;
hep-statistics INF-1) are declared too: `wald` and `profile` route to `neyman` at a boundary minimum, `lrt` routes
to `lrt-toys` (Davies, Chernoff, few counts), each in-process ([command reference](core-stats-commands.md#intervalspy-general-intervals-and-tests)).
Added since: `covariance_fit.py fit-sellentin-heavens`, and the conditions of `covariance_fit.py fit
--covariance-from-samples` (hep-statistics UNC-1; [covariances estimated from
samples](core-stats-commands.md#covariances-estimated-from-samples)). Its `data-independent-of-samples` is the first
declared check: the run warns until the file's `declarations` name it with a justification, and the gate then
holds the declaration until a review approves it.
Every subcommand of `expected_bands.py` (expected bands and sensitivity, hep-statistics UNC-4) is declared too;
`asymptotic-limit-bands` routes in-process to `toy-limit-bands` below its `asymptotic-band-counts` threshold
([expected sensitivity](inference-recipes.md#expected-sensitivity)).
The four subcommands of `cutflow_optimize.py` (cut optimization, hep-statistics SEL-4) are declared;
`scan-s-over-sqrt-b` routes in-process to `scan` (Asimov significance) outside the validity of s/sqrt(b), and a
same-sample choice carries the label `optimization-biased` until a matching `holdout` output is attached
([command reference](core-stats-commands.md#cut-optimization-cutflow_optimizepy)).
Both subcommands of `uncertainty_breakdown.py` (impacts and grouped breakdowns, hep-statistics UNC-3) are declared;
`breakdown-closure` warns when the breakdown is not additive and never adjusts it ([post-fit nuisance
diagnostics](nuisance-modeling.md#post-fit-nuisance-diagnostics)).
Both subcommands of `combine_likelihoods.py` (likelihood-level combination and the rho scan, hep-statistics CMB-1)
are declared too; an undeclared correlation coefficient is a calibrate condition (`rho-declared`) met by an
attached rho scan ([combinations](combinations.md#likelihood-level-combination)).
Since hep-statistics T2 every Step 0 default tool is declared, among them `likelihood_limits.py contour` and
`shape-significance`, `bayes_diagnostics.py diagnose`, `li_ma_significance.py`, `look_elsewhere.py` (`brute`,
`gross-vitells`), `split_consistency.py` (Gaussian mode), `project_uncertainty.py`, `tail_extrapolation.py`,
`pdf_reweighting.py`, `unfolding_diagnostics.py closure`, `modulation_series_fit.py c90-fit`, `simcal_chain.py`
(`check`, `p4`) and `result_artifact.py`. Their conditions record the checks and warnings these tools already made,
so their exit codes are unchanged; the list is the "Robust Step 0 default tools" table of `docs/capability-matrix.md`.
Every subcommand of `unfolding_coverage_gate.py` (hep-statistics CMB-2) is declared too; a coverage test below
nominal - delta is a fail condition (`coverage-per-bin`, `coverage-joint`), too few toys a calibrate condition
(`toy-count-sufficient`) ([unfolding](unfolding.md#coverage-gate-over-a-family-of-truths)).
`fisher_forecast.py forecast` (Fisher forecasts, hep-statistics UNC-5) declares `asimov-quadratic` with on_fail
`calibrate`: a nonlinear model stays `incomplete` until `--toys` compares the forecast with toys ([Fisher
forecasts](core-stats-commands.md#fisher-forecasts-fisher_forecastpy)).
The four operations of `cutflow_factorization.py` (`n-minus-one`, `factorization`, `bootstrap`, `overlap`; cut
correlations, hep-statistics SEL-3) are declared; weighted runs with signed weights or few effective events route
in-process to `bootstrap` ([command reference](core-stats-commands.md#cut-correlations-and-factorization-cutflow_factorizationpy)).
The three operations of `core/stats/poisson_bootstrap.py` (`weights`, `correlate`, `covariance`; hep-statistics
UNC-2) are declared too. `replicas-converged` is a calibrate condition: too few replicas leave the run incomplete, and
the output gives the replica count needed ([overlapping samples](resampling.md#overlapping-samples-the-poisson-bootstrap)).
The three subcommands of `cutflow_stats.py` (cutflow efficiencies and their covariance, hep-statistics SEL-2) are
declared; `efficiency` routes in-process to `efficiency-toys` when a step may be undefined and to
`efficiency-bootstrap` when the effective sample size is small ([cutflow statistics](cutflow-statistics.md)).
The six subcommands of `cutflow_compare.py` (cutflow comparison and synchronization, hep-statistics SEL-6) are
declared; `cumulative` always routes to `stepwise`, `stepwise` routes to `paired` when the samples share events, and
`sync` routes to `sync-counts` without event tables ([command
reference](core-stats-commands.md#cutflow-comparison-and-synchronization-cutflow_comparepy)).

## What happens when a condition fails

Each condition names one `on_fail`:

| on_fail | Run status | Exit | Ledger item |
|---|---|---|---|
| reject | rejected | 2 | none (the error names the condition) |
| refuse | refused | 1 | result fail, action none |
| fail | failed | 1 | result fail, action none |
| calibrate, not calibrated | incomplete (`incomplete_reasons: ["calibration-not-done"]`) | 3 | result fail, action none |
| calibrate, calibrated | the run's own | the run's own | action calibrated (the approximation holds) or method-switched (the calibrated value is the result) |
| calibrate, approximation fails, no calibrated value | incomplete (`calibration-not-applied`) | 3 | result fail, action none |
| calibrate, calibration undecided | incomplete (`calibration-undecided`) | 3 | result inconclusive, action none |
| warn | ok | 0 | result fail, action warned; the text is in the output's `warnings` |
| route | that of the operation switched to | | action method-switched, `method_switched_to` |

A missing declaration for a migrated operation is a programming error: status incomplete, exit 3, never ok. When
several conditions fire, the run status is the worst of them, whatever their order: refused, then failed, then
incomplete, then ok. A computed value that is not finite (NaN, inf) fails its check. An outcome override
`"holds": true` lifts a failing outcome (the on_fail does not fire; the item stays result fail, action none, and the
gate holds it until a review approves it); `"holds": false` makes the condition fail even when the check passes.

## Ledger items

Every item has `name`, `source` (`applicability:<method>`, `shared:<condition>`, `model-spec` or
`user-declaration`), `result` (pass, fail, inconclusive, not-checked) and `action` (none, warned, method-switched,
calibrated, declared), with the `evidence` (for a threshold: `{"value", "threshold", "op"}`), and when they apply
`note`, `calibration`, `method_switched_to`, `override`, `justification`, `evidence_ref`, `review`, `optional` and
`summary`. `result_artifact.py` copies the CLI's `assumption_ledger` unchanged into `extension.assumption_ledger` of the
statistical result; `contracts/validate.py` checks the items (rules `stats.ledger_*`).

## Shared conditions

Every migrated operation addresses three conditions; its contract says why one does not apply.

- `davies`: a parameter undefined under the null (a mass or a break position scanned). A global p-value or an extremum
  over it with an asymptotic reference distribution switches to the operation's toy, scrambling or look-elsewhere
  method. None of the first ten operations has one (`covariance_fit.py break-scan` is the separate, toy-calibrated
  operation).
- `ensemble-consistency`: the toys were generated as the stated ensemble (conditional with fluctuated or fixed
  auxiliary measurements, unconditional prior, plug-in). The checker compares the auxiliary observables and the
  generation points the toys used with the signature of the declared kind; a mismatch fails the run. It detects a
  wrong generation scheme, not a wrong distribution within the right scheme.
- `flip-flopping`: an interval whose one- or two-sided choice could follow the data. With a decision record of the
  choice (`decision_records`, below) the item passes and the gate checks the record's hash; without one it is not
  checked and the gate holds the result. A unified construction (`fc-interval`) avoids the choice.

## Overrides, declarations and evidence

`--applicability FILE`, a JSON object with any of:

```json
{"overrides": [{"condition": "asymptotic-counts", "value": 5, "justification": "toy study of this model, note X"}],
 "declarations": [{"name": "nested-hypotheses", "justification": "the alternative contains the null"}],
 "decision_records": [{"ref": "decisions/sidedness.json", "sha256": "<64 hex>"}],
 "evidence": [{"for": "component-closure", "ref": "closure/result.json", "sha256": "<64 hex>"}]}
```

- `value` replaces a threshold that the contract marks overridable; `holds` overrides a check's outcome when the
  contract allows it. Anything else is rejected (exit 2): thresholds that protect numerical accuracy (the Poisson mean
  cap 1e5, the Feldman-Cousins scan limit 500) are never overridable.
- `sensitivity_and_gof.py gof --min-expected E` with E other than the declared default is recorded as a threshold
  override of `chi2-expected-counts`.
- Likewise `sensitivity_and_gof.py fit --min-expected E` (`chi2-expected-counts`) and `chi2-fit --min-expected E`
  (`chi2-fit-counts`); `fit`, `chi2-fit` and `compare-weighted` are declared too (hep-statistics TST-3).
- Validated-range caps stay on `--allow-outside-validated-range` (see the [command reference](core-stats-commands.md#caps)).

## At the publication gate

`contracts/validate.py RESULT.json --gate publication`:

- no `extension.assumption_ledger` at all: unresolved (`gate.ledger_missing`), whatever the artifact's version (a
  result of contracts 3.31 or older that passed before is now unresolved for this reason alone). Regenerate the
  result with a migrated tool, or write the ledger by hand with the items above. An empty list `[]` is an honest
  value only for a tool that declares no applicability conditions; for any other tool it hides the checks.
- unresolved: a failed item that was neither calibrated, switched nor warned; an item not checked and not declared;
  an inconclusive item (also when warned); an override without a justification; an overridden outcome or a declared
  assumption without an approving hep-review answer; a reference that cannot be resolved here.
- failed: a review record, plan, evidence file or decision record whose SHA-256 differs.
- An approving hep-review answer: the item's `review` names the plan and the record (ref, sha256) and the answer id;
  the record is a submission, verification or adjudication of a plan of tier R1 or higher, for the same context and
  plan revision, and the answer is `supported` on an obligation whose `assumptions` contain
  `ledger:<source>#<name>`.
- The gate output's `ledger_summary` lists every item that is not a plain pass (warned items do not block, but are
  listed for the report).

## Labels optimization-biased and component-unclosed

Two sticky artifact labels (contracts 3.32.0). `optimization-biased`: the result was evaluated on the data that chose
or tuned it. `component-unclosed`: a component of the result failed or did not run its closure test. The gate holds a
result that carries either (`gate.optimization_biased`, `gate.component_unclosed`). A downstream artifact must carry
the label too, unless its ledger has a passing `optimization-bias` or `component-closure` item with an `evidence_ref`
(`evidence` in the applicability file) that the gate resolves to a validating artifact; a self-declared item without
evidence never clears it.

## Limits of the check

- Only the operations listed above are migrated; other tools write no ledger, and their results are unresolved at the
  gate until they are.
- `shape-limit` below the asymptotic-counts threshold (10 [Proposal] in the smallest bin background): `--toys`
  calibrates the asymptotic limit (calibrated when the toys agree), `--cls-toys` gives the toy CLs limit that replaces
  it (method-switched); with neither the run is incomplete, exit 3.
- The ensemble check reads the first 50 toys that the operation's own toy loop generated at one point (their
  generation point and auxiliary observables), against the conditional fit point refitted on the data; when that
  refit fails, plug-in and conditional toys cannot be told apart. `profile-limit` and the other operations not listed
  above record nothing.
- The gate checks that a flip-flopping decision record is a valid decision record with the stated hash; the full
  binding to the exposure log is `contracts/lineage.py`'s.

## Numerical-guard items

Items with `source: numerical-guard` come from the numerical-guard layer, not from a declared condition (hep-statistics
R7b): they set no status, because the fit verdict already decided the run. `boundary-minimum` (result pass,
`summary: true`, evidence the bounded parameters and the count of minima by regime, strict or weakly-active) says the
reported fit stopped on a bound where the first- and second-order KKT conditions hold: a correct result whose
Hessian errors do not apply, so intervals there come from a toy-calibrated profile likelihood ratio or
Feldman-Cousins. `shape-limit` (at `mu = 0`) and `covariance_fit.py fit` (at active bounds) write it; the gate lists it
in `ledger_summary`.
