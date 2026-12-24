# Systematic Uncertainties and Correlation Evidence

This file covers the physical sources, their payloads and the correlation evidence. hep-measurement supplies the physical correlation evidence and a proposed scheme with its justification; hep-statistics encodes it in the likelihood and checks positive semidefiniteness. How each source then enters the likelihood (constraint form, interpolation code, one-sided and two-point variations, MC-statistics modifiers, pruning criteria) and the post-fit pulls, impacts and breakdowns are owned by hep-statistics: [nuisance modeling](../../hep-statistics/references/nuisance-modeling.md).

## Source inventory

Use `<plugin root>/skills/hep-measurement/assets/systematics.csv` (the columns of the measurement-spec `systematics` ledger: name, source, effect, applied_via, affected_processes, correlation_key, payload, validation; effect is normalization, shape, migration or mixed) to record each source. Nuisance names have statistical meaning: sharing a name often shares a parameter. Do not reuse names solely for convenience. For a paper or note, `<plugin root>/skills/hep-measurement/scripts/systematics_table_tex.py` renders the registry as a booktabs LaTeX table and refuses one without a status label (synthetic, observed, ...).

Correlations follow shared physical sources, measurement procedures, and documented prescriptions. Neither "all uncertainties in one year are correlated" nor "different years are independent" is a valid blanket rule. Decompose luminosity, JES, or object scale factors into justified components when prescribed. Propose partial correlations with their justification and check that the pairwise values you propose are mutually compatible; hep-statistics encodes them (a covariance matrix or latent standard-normal variables) and checks positive semidefiniteness.

## Types and propagation

- **Rate-only:** change normalization with a parameterization valid over the relevant parameter domain. Log-normal factors are common for positive multiplicative effects, not mandatory for every source.
- **Shape:** preserve nominal/up/down templates, including bin and region migration. Renormalize only for a defined shape-only source and specified domain. Avoid adding the same rate effect again if templates already contain it.
- **Detector:** propagate affected four-momenta, sorting, selection, missing transverse momentum, categories, and related weights. Pairing variations on the same events helps control comparison noise.
- **Theory:** document scale combinations/envelopes, exclusions, PDF replica/Hessian confidence conventions, alpha-s, shower/hadronization, and generator alternatives according to the production prescription.
- **MC statistics:** model finite simulation precision independently of observed-data counting fluctuations. Check the applicability of Barlow–Beeston-type approximations to weighted or signed samples.

## Variation registry and implementation pattern

Keep a central registry (the spec's `systematics` ledger, `<plugin root>/skills/hep-measurement/assets/systematics.csv`, or equivalent) recording, per
source: variation name and downstream suffix; type (weight, shape,
normalization-only, one-sided, envelope, theory set); samples affected; the data
exclusion rule; the correlation model across eras/channels/bins/processes; the
nominal branch or weight the variation replaces; and the validation tolerance with
known exceptions.

When implementing variations in code: build nominal histograms first; iterate over a
configured variation list rather than hand-writing each one; for weight systematics
replace only the weight expression; for shape systematics replace only the affected
kinematic columns and recompute any dependent selections (recomputing selections for a
weight-only variation, or failing to recompute them for a shape variation that moves
objects across thresholds, are both common bugs); write output objects using the exact
naming the downstream datacard or plotting tool expects; and record skipped variations
with a reason instead of silently dropping them.

## A correlation model for each source

A fit of a spectral index or a break, and a ratio of bins, need the covariance between bins. hep-statistics'
`build_covariance.py` builds it with one block per source from a declared model. Record your proposal in the source's
`proposed_scheme` as a list with one entry per block: `model`, its parameter, `basis` (the evidence), and
`variance_fraction` when a source is split into blocks (the fractions add up to 1; a block's error is the square root of
its fraction times the source's error). `review_measurement_spec.py` checks the model names, the parameter keys
and the fractions (`covscheme.model_invalid`); the tool itself checks the values.

| `model` | Parameter | Correlation between bins |
|---|---|---|
| `none`, `full` | none | none; complete |
| `length` | `length` (in ln x) | falls exponentially with the distance in ln x |
| `log10-gauss` | `length` (decades) | falls as a Gaussian of the distance in log10 x |
| `antisymmetric` | `pivot` | complete, with the sign changing at the pivot |
| `ar1` | `rho` | rho to the power of the distance in bins |
| `exp-time` | `tau` | falls exponentially in time |
| `matrix` | `correlation` | given |

Starting points, each to be justified with evidence (the granularity of the detector, how the source was evaluated):

- **Acceptance, cross sections, material:** mostly long-range. Two blocks: `full` for the normalization, and
  `log10-gauss` or `length` for a slow trend.
- **Rigidity or energy scale:** propagate the shift to every bin, delta_i, and use sigma_i = |delta_i|. `full` when all
  shifts have one sign; `antisymmetric` with the pivot where the sign changes once; `matrix` with R_ij = s_i s_j
  (s_i the sign of delta_i, +1 for zero) when it changes more often. Each gives the covariance delta_i delta_j.
- **Asymmetry:** two sources. An offset common to all bins (relative luminosity, detection asymmetry) is `full`. A
  scale error (polarization, dilution) shifts bin i by the same fraction of A_i, so delta_i changes sign where A does.
  As for the energy scale: `full` only if A has one sign in all bins, `antisymmetric` if it changes sign once, else
  `matrix`. sigma_i carries no sign, so `full` gives two bins of opposite sign a covariance of the wrong sign. Synthetic
  example: A = (-0.02, 0.05, 0.10) with a scale error of 6.6% has a covariance of -4.36e-6 between the first two bins;
  `full` gives +4.36e-6.
- **Unfolding:** the statistical covariance of the unfolding itself (often negative between neighbours) as `matrix`; the
  uncertainty of the response model as a smooth shape.
- **Fitted correction factors:** the covariance of the fit, as `matrix`
  ([extrapolation](correction-chain.md#extrapolating-a-correction-factor)).
- **Selection efficiency:** follows the bins of the control sample. Measurement bins inside one control bin are fully
  correlated in its statistical error, others not at all.

**From replicas.** A few +-1 sigma variations are not replicas: each is one fully correlated source, not an estimate of a
correlation. Real replicas have two routes, both in hep-statistics
([resampling](../../hep-statistics/references/resampling.md#overlapping-samples-the-poisson-bootstrap)):

- A Poisson bootstrap of the observed events: its correlation is a `matrix` source, with the replica standard deviations
  as `sigma`. Use so many replicas R that their noise is negligible, and state R. For p bins the Hartlap factor
  (R - p - 2)/(R - 1) removes the average bias of the inverse from finite R, but it does not replace replicas: the
  scatter of chi2 and of the fitted parameters stays, and so does the error of the bootstrap covariance itself. It is
  undefined for R <= p + 2.
- Toys or simulated samples that are independent of the fitted data: `covariance_fit.py --covariance-from-samples`, which
  applies the Hartlap or the Sellentin-Heavens correction.

One source may have a covariance of rank 1; the sum of all sources must be positive definite to be inverted.

## Is a variation's shift significant?

A varied selection shares most events with the nominal one, so the statistical spread of the shift is the
uncorrelated part only. For the data, Barlow's subset form `sigma_diff^2 = sigma_sub^2 - sigma_full^2` (sub: the
tighter, subset selection) holds for efficient estimators of the same quantity, large samples and a complement
independent of the subset; when sigma_sub is not larger than sigma_full for estimates of the same quantity, the
estimator is not efficient or the errors fluctuate, and the paired (Poisson) bootstrap is used instead, never an
absolute value (raw nested yields are not estimates of one quantity: see the end of this paragraph). The simulation is
overlapping too: rebuild nominal and varied corrections on the
same bootstrap replicas of the simulated sample (paired bootstrap) and take the spread of their difference. Leaving the
simulation part out can make a stable variation look significant: in a synthetic test where simulation and data
statistics were comparable, a data-only test flagged 8 of 22 bins of one variation, and the paired test 3 of 99 bins
over all variations, the rate expected by chance at 2 sigma. A shift beyond these statistics is an effect to explain
before it is quoted; one within them is not evidence that the source is absent. Barlow's operational rule for such
checks: a shift consistent with its uncorrelated statistics is not added as a systematic (a passed check is not an
evaluated effect; adding it penalizes diligence), and for raw nested yields, where the varied selection is a subset of
the nominal one, Var(difference) = N_removed ([Barlow, hep-ex/0207026](https://arxiv.org/abs/hep-ex/0207026),
Sec. 4).

The statistical test is hep-statistics' `cutflow_stats.py variation`
([cut variations](../../hep-statistics/references/cutflow-statistics.md#cut-variations)): Barlow's subset form
sigma_sub^2 - sigma_full^2 with its preconditions (efficient estimator, independent complement, sigma_sub above
sigma_full, else a Poisson bootstrap), the same treatment of the simulation part, and one trend test over a scan.

## Systematics budget

Build the budget source by source, each with how it was evaluated, its size per bin and its correlation evidence.

- **Cut variation or efficiency ratio.** Varying a selection cut and quoting the shift mixes the systematic with the
  statistical fluctuation of the events that move; prefer measuring the efficiency of the cut in data and simulation on
  a control sample and propagating the data/simulation ratio and its uncertainty
  ([correction chain](correction-chain.md#factorized-efficiency)). Use a cut variation as a check, judged with the
  rule in [Is a variation's shift significant?](#is-a-variations-shift-significant), not as the evaluation.
- **Variation ranges** come from evidence: the resolution or calibration uncertainty of the quantity cut on, or the
  measured data/simulation difference, not from a round number. Say which.
- **No double counting.** A source already inside the statistical uncertainty (for example the statistics of the
  control sample that sets a transfer factor, when the fit also constrains it) is not added again; two sources that
  vary the same underlying parameter (an energy scale entering both a jet and a missing-energy variation) are one
  source with one nuisance.
- **Envelope or RMS.** For a set of alternatives that are not a sampled distribution (generator or model choices), the
  envelope (largest deviation) is the convention, stated as such; for replicas of a distribution (PDF replicas, toy
  calibrations), the RMS. Do not take the envelope of replicas or the RMS of two alternatives.
- **Correlations across bins and periods** are evidence for hep-statistics: record whether each source is common to
  all bins, all periods, or independent, and why; hep-statistics encodes it.

Worked example (synthetic): four alternative models shift a bin by +1.2%, -0.4%, +2.0% and +0.8%; the envelope is 2.0%,
while their RMS about zero would be 1.25% and has no meaning for four choices. A budget with independent sources of
2.0%, 1.5% and 0.5% gives a total of `sqrt(2.0^2 + 1.5^2 + 0.5^2)` = 2.55% for that bin; if the 1.5% source were the
control-sample statistics already in the fit's statistical uncertainty, the systematic total is 2.06%.

### Scaling class

Say how each source's size falls as its control sample grows, so a projection to more data (or a later era) does not
treat every systematic as fixed or every one as statistical. The spec's `systematics` entries carry it in the optional
field `scaling`:

- `statistical-like`: sigma is proportional to 1/sqrt(N_ctrl), where N_ctrl is the size of the control sample or
  calibration data set that sets it (a tag-and-probe efficiency from data, a transfer factor from a sideband);
- `floor`: sigma does not fall with N_ctrl (a model choice, a theory envelope, an external normalization);
- `mixed`: sigma^2 = a^2 + b^2/N_ctrl, a floor `a` plus a statistical part `b/sqrt(N_ctrl)`; record `a`, `b` and the
  N_ctrl they were fitted at, from the size of the source at two or more control-sample sizes, not from a guess.

Worked example (synthetic): a source of 1.41% at N_ctrl = 10^4 with a = 1.0% and b/sqrt(N_ctrl) = 1.0% falls to
`sqrt(1.0^2 + 0.5^2)` = 1.12% when N_ctrl grows fourfold; as `statistical-like` it would fall to 0.71%, as `floor` it
would stay at 1.41%. The class is evidence for the projection; hep-statistics owns how the projected budget enters
the likelihood.

## Template validation

Check edges, flow handling, finite values, variance bookkeeping, required sources, and units. Identical variations are an investigation flag, not proof of a bug. Migration may lower a bin for an Up variation; integral ordering cannot establish whether labels are reversed. Inspect payloads and generation code to establish direction.

A zero nominal with a nonzero variation needs explicit treatment; do not define ratios with arbitrary epsilons. Negative sample templates require a backend-compatible model. Investigate additional MC, justified rebinning, or a model supporting signed contributions. If smoothing or regularization is used, preserve raw templates and quantify closure, bias, and result changes.

## Model validation

Evaluate nuisance values at -1, 0, +1 and relevant extrapolation points. Check finite, valid expected rates and continuity within the designed parameter domain. Unbounded scanning of every nuisance is not required.

Quantify sensitivity, shape, correlation, and POI consequences before pruning sources. A small postfit impact alone does not justify removal. Freezing groups is a diagnostic; uncertainty decompositions can depend on method and order. Correlated impacts are not independent errors to add in quadrature.

<a id="naming-n9"></a>
### Naming: systematic variations (N9)
- **Extractor:** `extract_names.py --surface N9` (hep-measurement; inputs: measurement-spec systematics and the name column of systematics ledgers in the `assets/systematics.csv` form)
- **Entity kinds and level floors:** generated from `contracts/naming/surfaces.json`, not restated by hand:

<!-- naming-kinds:N9: generated from contracts/naming/surfaces.json by contracts/naming_registry.py sections; do not edit -->

| Kind | Level floor | Format | Rename policy |
|---|---|---|---|
| `variation` | C3 | — | matrix |

<!-- /naming-kinds:N9 -->

- **The name must say:** the physical source and, when it is decorrelated, the scope it is decorrelated over (`jes_flavor`, `lumi_2018`); the name becomes the nuisance name, so it carries the correlation
- **Rename policy:** matrix; C3: the name sets the correlation (rename only with the nuisances, through one change set)
- **Rules:** see the registry for surface N9 (`naming.common.*`, `naming.n9.*`, `naming.cross.*`)
- **Good / bad:** `jes_flavor_qcd`, `lumi_2018` / `syst1`, `new_unc`

Procedure, levels and report: [semantic naming charter](../../hep-computing/references/semantic-naming.md).
