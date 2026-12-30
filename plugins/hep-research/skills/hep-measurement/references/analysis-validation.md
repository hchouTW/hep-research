# Validation, Debugging, and Reproducible Delivery

## Validation layers

1. **Schema:** expected files, branches, edges, units, corrections, and POI/nuisance names exist.
2. **Numerics:** weights and rates are finite, variances nonnegative, parameter bounds appropriate, and sumw2 complete.
3. **Physics:** validate cutflows, normalization, region overlap, closure, variation propagation, and selection migration.
4. **Statistics:** assess convergence, identifiability, profiles, bias/injection, and the need for toys or coverage studies.
5. **Reproducibility:** compare chunks/threads, repeated seeds, alternative backends, or small analytic references as relevant.

Match tests to the task. A prose edit does not require full production reprocessing; a weight-convention change requires yield and variance comparisons. Record tolerances and their rationale. Parallel floating-point reductions need not be bitwise identical without a specific reason.

## Independent analyses and consistency checks

A consistency check repeats the measurement in a way that should give the same answer. It looks for a mistake; it does
not measure an uncertainty. Moving a cut by the calibration uncertainty of its variable, to propagate that uncertainty,
is an evaluation and belongs to the budget (for the efficiency of the cut, a data/simulation ratio on a control sample
is preferred: [systematics budget](systematics.md#systematics-budget)). Moving the cut by an arbitrary amount is a
check, and its shift does not enter the budget when the check passes
([Barlow, hep-ex/0207026](https://arxiv.org/abs/hep-ex/0207026), Sec. 4.2).

The two results share data, so their difference is judged in units of its own error,
`sigma_Delta^2 = s1^2 + s2^2 - 2 rho s1 s2`, never of the statistical error of one result. Which tool gives sigma_Delta
depends on what the two results share:

| Check | sigma_Delta | `sigma_delta_method` |
|---|---|---|
| Varied cut, subset of the events | `cutflow_stats.py variation`: `sigma_sub^2 - sigma_full^2`, with its preconditions ([cut variations](../../hep-statistics/references/cutflow-statistics.md#cut-variations)) | `barlow-subset` |
| Two analyses that share part of their events | `core/stats/poisson_bootstrap.py`: every data-dependent step of both analyses rerun per replica on the same event weights ([overlapping samples](../../hep-statistics/references/resampling.md#overlapping-samples-the-poisson-bootstrap)) | `poisson-bootstrap` |
| Two methods on the same events | The bootstrap above when both can be rerun; otherwise only bounds: `compare_analyses.py bounds` | `alternative-method-bounds` |
| Two event lists | `cutflow_compare.py` finds the events in one list only; assign each class of them to a known difference of the selections | (no sigma_Delta) |

**Bounds for two methods.** With the correlation unknown, the smallest error an unbiased estimator can reach on these
data (the Cramer-Rao bound sigma_0, for example from hep-statistics' `fisher_forecast.py`) still limits sigma_Delta
(Barlow, Sec. 4.1):

`|sqrt(s1^2 - s0^2) - sqrt(s2^2 - s0^2)| <= sigma_Delta <= sqrt(s1^2 - s0^2) + sqrt(s2^2 - s0^2)`

All three are statistical errors: a systematic uncertainty common to both methods cancels in the difference and would
only widen the bounds and hide a discrepancy. They belong to one likelihood at the same parameter values. An expected
sigma_0 at an assumed value next to observed errors is not that: evaluate it at the fitted values. When s1 or s2 is
close to s0, a few percent in sigma_0 change the bounds strongly, so vary sigma_0 within its own accuracy.

If one method is efficient (s1 = s0), the bounds coincide. The difference is then known to be at least `z_min` and at
most `z_max` standard deviations. When the decision depends on where in that range it lies, the bootstrap is needed.

**The test.** `compare_analyses.py convert` turns the output of the first two tools into the input of hep-statistics'
`split_consistency.py`, which tests all bins together with the shared covariance. Fix the list of checks before looking
at their results and give the p-values of all of them, passed ones included, to `multiple_testing.py`
([which correction](../../hep-statistics/references/multiple-testing.md#choosing-a-procedure)): among 20 checks one
deviation of 2 sigma is expected. A check known only by its bounds enters with the p-value of `z_min`, an upper limit on
the true one; the p-value of `z_max` can overstate the significance.

**The decision** (Barlow, Sec. 4.2). Read the p-value of the test as a two-sided Gaussian significance. A difference
below 1 sigma surely passes and one above 4 sigma surely fails. Between them the size, the number of checks and the reason for the check decide; an open case is recorded as
inconclusive.

- *Passed:* record it and do nothing else. Adding the difference to the systematic uncertainty allows for an effect the
  check did not find, and makes a more careful analysis quote a larger error.
- *Failed:* examine, in this order, (1) the check itself, (2) the analysis, (3) whether the effect is real, in which
  case the check becomes an evaluation and the result is corrected, (4) whether it is one sign of a larger problem.
  Only when all four leave it unexplained is the difference folded into the systematic uncertainty, and the note says so.

Record every check in the spec's `cross_checks[]`, with `n_checks_in_family` and, in `result_ref`, the output of the
tool. `review_measurement_spec.py` warns when `outcome` and `disposition` do not fit:

| `outcome` | `disposition` |
|---|---|
| `passed` | `passed-no-action` |
| `inconclusive` | `inconclusive-recorded`, `investigated-resolved` |
| `failed` | `investigated-resolved`, `real-effect-corrected`, `folded-into-systematic` |

## Null tests

Split the data where no difference is expected and compare the results. Each split is a consistency check in the sense
above, with the same decision and one entry in the family. In `cross_checks[]` it has `kind` `subset`; leave
`sigma_delta_method` out for disjoint parts, whose statistical errors are independent.

| Split by | What a difference points to |
|---|---|
| Time: run period, Bartels rotation, before and after a calibration | Calibration or efficiency drift; the comparison uses a range where the quantity itself is constant ([period agreement](correction-chain.md#time-dependent-measurements)) |
| Era | Era-dependent corrections, before the eras are combined ([eras](analysis-design.md#detector-configuration-changes-eras)) |
| Detector region: top and bottom, left and right, sectors | Alignment, dead channels, a wrong material or acceptance model |
| Azimuth or zenith angle | Acceptance, field map, backgrounds that depend on direction |
| Trigger path | Trigger efficiency, prescales |
| Charge sign, where symmetry is expected | Alignment (a curvature offset), charge confusion, interactions that differ by charge |

Test the corrected results of the parts with `split_consistency.py`. Disjoint parts share no events but do share
corrections: declare that covariance. Parts that an event can enter twice (two trigger paths) also share events: take
their covariance from the Poisson bootstrap. `--mode unbinned` compares event lists directly, so it is a null test only
between parts with the same exposure, acceptance and efficiency. A flaw common to all parts does not show in any split: a
null test limits effects that differ between the parts, not a common offset.

## Injection and method closure

A good fit does not show that the method returns the right value. Inject a known truth and see whether it comes back.
Decide what to inject, into which sample, and what counts as a pass before unblinding, and write it into the spec's
`method_validation_plan[]` (test, sample, injected values, metric, threshold, action). The toys, the bias and the
coverage are computed by hep-statistics. After the test, add `result_ref` (its output, which keeps the numbers) and
`outcome`; the plan itself stays as it was fixed.

- **Signal injection** (`signal-injection`). Add a known signal to a background sample, at least at zero, at the
  expected strength and at several times it. Metric: the bias of the extracted value in units of its statistical error,
  and the width of the pull. The zero point shows a false signal, the others a response that is not linear.
- **Spurious signal** (`spurious-signal`). Fit signal plus background to a background-only sample with much smaller
  statistical fluctuations than the data, over the whole range of signal positions, and take the largest absolute
  yield: the bias from the choice of background function. The test and its systematic are hep-statistics'
  `background_functions.py spurious-signal`
  ([choice of background function](../../hep-statistics/references/nuisance-modeling.md#choice-of-background-function)).
- **Correction-chain closure** (`chain-closure`). Run the whole [correction chain](correction-chain.md) on simulation
  that did not build the corrections, and compare with the generated truth; then with a second truth spectrum
  ([below](#closure-of-the-correction-chain)). For a flux or a cross section this is the most basic test of all.
- **Blinding compatibility** (`blinding-compatibility`). Inject into simulation or a sideband and check that the
  procedure runs and gives the injected value without the signal region. An injection into signal-region data happens
  only through the collaboration's documented [salting](rare-event-and-neutrino-measurements.md#blinding-and-salting);
  the agent never unblinds and never reads signal-region data.

### Closure of the correction chain

Run selection, efficiencies, acceptance and unfolding on simulation with a known generated spectrum, in the order and with
the factors that the spec's `corrections[]` lists, and compare the recovered spectrum with the generated one. The test
sample must be independent of the sample that built the corrections. Closure tests the bookkeeping of the chain and the
unfolding. It says nothing about the data/simulation corrections.

Let r be recovered minus generated, and V the full covariance: the test sample, the samples that built the corrections,
and the correlations from the unfolding. If the truth is the number of events generated in the test sample itself, r has
no Poisson variance from it: subtract Phi_i from the diagonal of the test sample's part of V. This holds for unweighted
events and a result in counts. With weighted events subtract the sum of w^2 over the events generated in bin i,
provided that within a bin the weight is independent of what the detector does with the event. For a result that is c_i
times the counts (a flux), multiply what is subtracted by c_i^2. Two kinds of test decide:

1. **All bins together:** chi-square of r with V against the number of bins, at the level alpha_chi2.
2. **One directed test per possible mistake,** with the shift vector d that it would cause: z = (d^T V^-1 r) /
   sqrt(d^T V^-1 d), at the level alpha_d each. With m such tests keep alpha_chi2 + m alpha_d at or below alpha.

| Mistake | Shift vector, for a factor f_i that divides the counts, and the truth Phi_i |
|---|---|
| Factor applied twice | d_i = (1/f_i - 1) Phi_i |
| Factor left out | d_i = (f_i - 1) Phi_i |
| Background subtracted twice, not at all | minus, plus the background carried through the unfolding and the later factors |

The first two rows hold for a factor that is applied per bin after the unfolding (or without one). A factor applied to the
reconstructed counts before it moves neighbouring bins too: carry the change through the unfolding, as for the background.
In any order, running the chain with the mistake on expected counts gives d. For a factor c_i that multiplies the counts,
f_i = 1/c_i. For a factor that is the same in all bins the directed test is
a fit of one common scale.

**Which mistakes can the test see?** Compute sqrt(d^T V_corr^-1 d) with the covariance of the correction samples alone,
the limit of a very large test sample. It must exceed z(1 - alpha_d/2) + z(1 - beta/K) for K mistakes that are all to be
found with probability 1 - beta. That is 3.6 for alpha_d = beta = 0.05 and K = 1, and 4.45 for alpha = 0.05,
alpha_chi2 = 0.025, m = 5, beta = 0.05 and K = 1. Then choose the test sample so large that the full V reaches the same
value. Inject every such mistake once: each must fail the test. List the mistakes that are too small to be seen.

**A second spectrum.** Repeat with another generated spectrum and the corrections unchanged. Bin averages, migration and
the unfolding prior depend on the shape, so this test need not close within statistics. The deviation must stay within the
systematic uncertainty declared for the spectral shape, combined with V. Take a spectrum inside the range which that
systematic claims to cover, but not the one it was computed from.

Fix alpha, alpha_chi2, beta, the list of mistakes and both spectra in `method_validation_plan[]` before the test.

### Thresholds

**The threshold is a convention of the analysis.** State yours with its reason; there is no default.
`review_measurement_spec.py` reports a plan entry without a threshold, and a blinded spec whose plan has no signal
injection, chain closure or blinding-compatibility test.

<!-- example: spurious-signal thresholds and cosmic-ray injection tests -->
- Three ATLAS diphoton analyses chose three thresholds for the spurious signal: below 20% of the statistical uncertainty
  of the fitted signal ([arXiv:1606.03833](https://arxiv.org/abs/1606.03833)); below 30% over most of the mass range,
  relaxed to 50% below 400 GeV where the simulated sample was small
  ([arXiv:1707.04147](https://arxiv.org/abs/1707.04147)); below 20% of the background uncertainty or 10% of the expected
  signal yield ([arXiv:2202.00487](https://arxiv.org/abs/2202.00487)).
- Antiproton-to-proton ratio: add a known number of antiprotons to the charge-confusion template fit and check the bias
  in every rigidity bin; the smallest injected number is zero, where charge-confused protons can imitate a signal.
- Antideuteron search: add a few simulated antideuterons to the antiproton background and check how many come back
  through selection and counting, with the interval for few counts.
<!-- /example -->

## Histogram bundle schema

See `<plugin root>/skills/hep-computing/assets/histograms.example.json` for a complete minimal example.

- `schema_version`: integer 1.
- `kind`: `mc` or `poisson_expectation`. Negative MC bins produce warnings; negative Poisson expectations produce errors.
- `histograms`: a nonempty mapping. Each histogram has `edges` of length N+1 and `sumw`/`sumw2` of length N. Values must be finite numbers, edges strictly increasing, and sumw2 nonnegative.
- Optional `expected_variations`: a list of required names. Optional `variations`: a mapping whose entries contain full edges/sumw/sumw2 arrays with matching nominal edges. Names such as JESUp are labels; the tool does not infer physical direction.

This format represents one-dimensional bins without flow bins. Export upstream using a documented flow policy. It does not encode cross-bin covariance; passing the audit does not justify ignoring covariance. The tool does not modify or clip input.

Exit codes: 0 means no hard errors, possibly with warnings; 1 means invalid content/structure; 2 means CLI usage error. Warnings include negative signed MC bins, nonzero sumw with zero sumw2, cancellation bins, and variations identical to nominal. They are investigation cues rather than automatic proof of a defect.

## Symptoms and first checks

| Symptom | Inspect first |
|---|---|
| Yield differs by a factor of 1000 | Luminosity/cross-section units |
| Refactor changes yields | Mask axes, sorting, flow, duplicate weights, missing files |
| Large multithreading differences | Shared state, seeding, duplicate merges, ordering |
| NaN or infinity | Zero denominators, empty collections, correction range |
| Boundary fits or singular covariance | Degeneracy, bounds, invalid expectations |
| Limit equals maximum scan value | Threshold bracketing and failed fits |
| Identical Up/Down templates | Payload selection, sensitivity, generation chain |
| Excessive postfit constraint | Reused data, wrong correlation, overly restrictive constraints |

## Regression outputs

Compare N, sumw, sumw2, edges, and maximum absolute/relative bin differences by sample and region. Use absolute tolerances near zero. Compare selection membership using stable event keys for important event-level changes.

A regression comparison is only as wide as its reference sample. Run it on one sample of each kind the code treats differently: simulation and data, and data periods or triggers that take their own branches (downscaling, conditions, calibration). In one producer, a simulation-only reference job reproduced every output for seventeen refactoring steps while the data-only random downscaling had changed in the first: the per-second record it reads was filled at the first instead of the last event of each second, and about one in five common data events changed weight.

Preserve fit status, EDM or equivalent optimizer messages, covariance quality, parameters/bounds, NLL, expected rates, and profile curves. Do not log a failed fit and still emit a formal limit as valid.

## Preservation

Use `<plugin root>/skills/hep-measurement/assets/report-template.md`. Include commit/diff, environment lock or container digest, input/configuration/payload checksums, seeds, commands, blinding state, model, and validation. Label synthetic, Asimov, and observed outputs separately. For unexecuted checks, give the reason and a concrete follow-up command or procedure.
