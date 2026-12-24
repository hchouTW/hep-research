# Weights and Normalization

## Basic convention

A common MC event weight is

`w_event = (L × sigma × k × filter_efficiency / sum_full_gen_weights) × w_gen × product(corrections)`.

This convention does not override production metadata. Do not multiply a k-factor, filter efficiency, or branching fraction twice if it is already included in the cross section. Luminosity in inverse femtobarns and cross section in picobarns require a factor of 1000. Document units rather than inferring them from magnitudes. The denominator must cover the corresponding production with the same generator-weight convention, normally from preselection metadata.

### Denominator in a skimmed NanoAOD sample

A skim removes events, so neither `Events` entries nor a `genWeight` sum over skimmed events is the denominator. NanoAOD stores the pre-skim sums in the `Runs` tree (`genEventSumw`, `genEventSumw2`, `genEventCount`; check the branch names with `Runs->Print()`, since some older productions append `_`). Sum the tree over every file of the sample, including skim outputs that kept zero events. If the skim dropped `Runs` or empty files, recompute the sum with a pass over the unskimmed sample. In formulas:

`norm = L x sigma / sumw_full`, with `sumw_full = sum of genEventSumw over the Runs tree of every file of the sample`
(`L` in pb^-1, so `lumi_fb x 1000`), and event weight `w = genWeight x norm` kept signed; the weighted cutflow reports
`sum(w)` and `sqrt(sum(w^2))` at each node. The verified RDataFrame code is in hep-computing:
[analysis data pipelines](../../hep-computing/references/analysis-data-pipelines.md#normalization-denominator-in-rdataframe-skimmed-nanoaod).

The weights stay signed throughout. Do not use `abs(genWeight)`, and do not drop negative-weight events.

Data usually have unit event weights. Prescaled triggers or specialized estimators may require weights, in which case the resulting histogram is not automatically an ordinary Poisson count. Data-driven backgrounds should not automatically receive MC luminosity normalization.

## Negative weights

Never replace signed NLO generator weights by absolute values, discard them, or set them to zero without a justified analysis prescription. Store N, positive/negative counts, sumw, sumw2, and sumabsw by sample, region, and bin. Large entry counts can coexist with poor precision when cancellation is strong.

For independent events under the usual compound-Poisson MC approximation, `Var(sumw)=sumw2`. The effective-count diagnostic `N_eff=sumw^2/sumw2` is not an observed Poisson count. In particular, signed weights do not justify a binomial interval through this substitution.

If the generator-weight denominator is nearly zero, inspect metadata, generator conventions, and cancellation. Do not insert an epsilon or take its absolute value merely to avoid a failure.

## Selection and corrections

Separate generator normalization, pileup, lepton/trigger, b-tagging, prefiring, and other factors. Verify each is applied exactly once. Record correction inputs, units, eta convention, working point, validity range, and out-of-range behavior. Do not silently clamp unsupported values.

B-tag event weights can depend on both tagged and untagged jets. Untagged objects do not necessarily contribute a factor of one. Use era-matched payloads; unsourced example scale factors are not valid experimental inputs.

## Special productions

- **Extensions:** samples covering the same phase space normally require a consistent cross section and combined denominator. Do not normalize each extension to the full cross section and then add them.
- **Stitching:** remove inclusive/exclusive overlap through documented generator-level phase-space rules or approved weights. Preserve the stitching map and closure evidence.
- **LHE/PDF/scale weights:** identify absolute versus relative conventions, nominal indices, and sums of weights. Decide explicitly whether rate changes are retained; do not silently renormalize each variation.
- **Reweighting and interference:** rates may depend nonlinearly on parameters. A positive signal template multiplied by a strength parameter is not universally adequate.

## Cutflows

For each step, report the selection name, N, sumw, and sqrt(sumw2), separated by data/process as appropriate. Unweighted counts for nested cuts should not increase; signed yields can increase. Inspect extreme weights and negative-weight fractions before and after selections. Use a consistent histogram-flow policy. The machine-readable form of such a cutflow is `cutflow/1` (validated by `contracts/cutflow.py`; example `skills/hep-measurement/assets/cutflow.synthetic.json`; `make_yield_table.py --cutflow` renders it).

## Non-collider weights

For simulation thrown with a chosen spectrum and for prescaled data. The normalization of such a simulation comes from
the generated events and the exposure, not from a cross section and a luminosity.

**Generation-spectrum reweighting.** Events generated with the density `g(x)`, normalized over the generated range,
represent a target density `t(x)` with the weight `w = t(x_true)/g(x_true)`.

- Take x at the true value of the generated particle, never at the reconstructed value: a weight at the reconstructed
  value changes the migration between bins.
- Normalize per generated event. For particles crossing a generation surface with a flux `Phi(x)`,
  `w = Phi(x_true) G_gen T / (N_gen g(x_true))`, with the generation factor G_gen, the live time T and all N_gen
  generated events, also those that missed the instrument. The angular law of the generation must be that of the flux.
  The sum of w over the selected events is then the expected count.
- If every generated particle is forced to interact, as is usual for neutrinos, multiply w by its interaction
  probability: the cross section times the number of targets per area along its path, when this is much smaller than 1
  ([neutrinos](rare-event-and-neutrino-measurements.md#neutrino-measurements-flux-cross-section-and-nearfar)).
- A test beam has no flux through a surface: normalize to the number of beam particles,
  `w = N_beam t(x_true) / (N_gen g(x_true))`, with `t` normalized to 1 like `g`. Count N_beam and N_gen at the same
  place, for example both on the beam trigger counter.
- For samples i with the same surface and angular law but different ranges or spectra, use `sum_i N_i g_i(x_true)` in
  place of `N_gen g(x_true)`, with `g_i = 0` outside the range of sample i. This counts an overlap of the ranges once.
- Give the effective count (above, "Negative weights") per analysis bin. The value for the whole sample says little
  about a single bin.
- A range with `g = 0` cannot be recovered by any weight. Generate beyond the analysis range by more than the migration
  reaches, or state the missing part.
- If the target is the spectrum being measured, the weights depend on the result: iterate until the result is stable
  and report the remaining change.

**Generated counts.** N_gen is read from the production record, not from the selected or skimmed events; a job that kept
no event still counts. The declaration of the generation and the acceptance per bin are in
[acceptance from generation records](correction-chain.md#acceptance-from-generation-records), computed by
`acceptance_from_generation.py`.

**Prescales and live time per trigger.** Use one of two ways, never both: weight each event by the prescale of its
trigger in its run, or keep unit weights and divide the exposure of that trigger by the prescale, period by period.
At a collider the luminosity takes the place of the exposure.
Triggers can differ in live time as well as in prescale, so each has its own exposure. When the prescale cancels in an
efficiency: [trigger efficiency from data](analysis-design.md#trigger-efficiency-from-data). The formulas and the
combination of several triggers:
[prescales](../../hep-detector/references/triggers-luminosity-pileup.md#prescales) and
[live time](../../hep-detector/references/triggers-luminosity-pileup.md#dead-time-and-live-time).

**Does the weight depend on the outcome?** In an efficiency, ask what the weight knows about passing.

- It does not depend on the outcome, and the efficiency is the same for all weights: the weighted ratio is unbiased.
- Weight and efficiency depend on the same event property, as in spectrum reweighting: the ratio estimates the average
  over the target spectrum and is biased in small samples
  ([bias of the weighted estimator](histograms-efficiencies.md#efficiencies)).
- The weight is set by the outcome itself. Two cases are right:
  - the inverse of the probability that the event was recorded, for example a failing event kept by a trigger with
    prescale d (weight d) and a passing event always kept (weight 1);
  - a pair of weights, each the data/simulation ratio of the probability of the observed outcome: SF for passing and
    `(1 - SF eps)/(1 - eps)` for failing, with the simulated efficiency eps. The pair keeps the expected total. For
    eps = 0.80 and SF = 0.90 the failing weight is 1.4 and the weighted ratio is 0.72. For tagged and untagged jets:
    [b-tagging](../../hep-detector/references/physics-objects-jets-btagging-met.md#b-tagging).

  A factor applied to passing events only, with failing events left at 1, must not enter the denominator: in the same
  example the ratio with the factor in both sums is 0.72/0.92 = 0.783 instead of 0.72. More events do not remove this
  error.

Worked example (synthetic): 1.0e6 events are generated as 1/x between 1 and 100 and weighted to `x^-2.7` in the same
range. The bin from 50 to 100 holds 1.505e5 generated events with an effective count of 1.352e5 (90%); generated
directly as `x^-2.7`, it would hold 896. The effective count of the whole sample is 2.55e5 (26%), because the weights
vary by a factor 2500 over the full range but only by 3.2 inside the bin.
