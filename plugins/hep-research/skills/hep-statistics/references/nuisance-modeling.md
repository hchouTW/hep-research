# Nuisance Parameters in the Likelihood

How systematic effects enter a likelihood: constraint terms, interpolation between variations, two-point and
one-sided variations, alternative models, MC statistics, smoothing and pruning, the correlation scheme, and the
post-fit diagnostics that check all of it. The physical inventory of sources (what varies, by how much, from which
evidence) belongs to hep-measurement ([systematics](../../hep-measurement/references/systematics.md)) and hep-detector;
theory prescriptions belong to hep-theory. This file starts once those are provided, and never invents a variation,
a correlation or a constraint width.

## Contents

1. [Constraint terms](#constraint-terms)
2. [Interpolation between variations](#interpolation-between-variations)
3. [Two-point and one-sided systematics](#two-point-and-one-sided-systematics)
4. [Envelopes and alternative models](#envelopes-and-alternative-models)
5. [MC statistics](#mc-statistics)
6. [Smoothing, symmetrization and pruning](#smoothing-symmetrization-and-pruning)
7. [Correlation scheme](#correlation-scheme)
8. [Post-fit nuisance diagnostics](#post-fit-nuisance-diagnostics)

## Constraint terms

A nuisance `theta` with an auxiliary measurement `a` enters as `L(mu, theta) = L_main(mu, theta) x p(a | theta)`. In a
frequentist analysis `p(a | theta)` is the likelihood of an auxiliary measurement (a calibration, a control region),
not a prior; a Bayesian analysis states priors separately and does not reuse the same information
([likelihood fitting](likelihood-fitting.md)). Choose the form from the origin of the uncertainty:

- **Gaussian** `a ~ N(theta, 1)` with an additive or linear effect `1 + sigma theta`: natural for a calibration
  measured with Gaussian error. A linear rate factor can go negative for large `sigma theta`; protect or choose
  another form.
- **Log-normal** (rate factor `kappa^theta`, Gaussian constraint on `theta`): positive by construction, natural for a
  multiplicative uncertainty quoted as a ratio. It is skewed: `kappa^-1` is not `2 - kappa`, which matters once
  `kappa - 1` is no longer small.
- **Gamma / Poisson auxiliary**: a yield measured in a control sample of `m` events, `m ~ Pois(tau b)`; the effective
  relative width is `1/sqrt(tau b)`. Use it for a control-region or MC-count origin; it is positive and its asymmetry
  follows the count.
- `core/stats/likelihood_limits.py shape-limit` implements all three for normalization nuisances (`gaussian`,
  `lognormal`, `gamma` with `tau = 1/sigma^2`); for small widths they agree, for wide ones they differ, which is the
  point of choosing ([core/stats guide](core-stats-guide.md)).
- Correlated constraints: a multivariate Gaussian with a correlation matrix supplied with evidence, or decomposed
  into independent components (below). An auxiliary measurement shared by two datasets enters the joint likelihood
  once.

## Interpolation between variations

A variation is usually given at `theta = -1, 0, +1` only. The tool interpolates between them and extrapolates beyond;
the choice changes the likelihood away from the three points.

pyhf 0.7.6 (read from the installed source, `pyhf/interpolators/`, 2026-10-03):

| Modifier | Code | Inside `|theta| < 1` | Outside |
|---|---|---|---|
| `normsys` | `code1` | exponential: `(hi)^theta` for `theta >= 0`, `(lo)^(-theta)` below | same |
| `normsys` | `code4` (Model default) | 6th-order polynomial matching value, first and second derivative at `+-1` | exponential, as `code1` |
| `histosys` | `code0` | piecewise linear: `theta (hi - nom)` above 0, `theta (nom - lo)` below (kink at 0) | linear |
| `histosys` | `code4p` (Model default) | `theta S + theta^2 (3 theta^4 - 10 theta^2 + 15) A` with `S = (d+ + d-)/2`, `A = (d+ - d-)/16`, `d+ = up - nom`, `d- = nom - down` (pyhf 0.7.6 `interpolators/code4p.py`) | linear |

`pyhf.Model` uses `code4`/`code4p` unless `modifier_settings` says otherwise; the modifier classes alone default to
`code1`/`code0`. `core/stats/likelihood_limits.py shape-limit` implements the same codes (`hi`/`lo` normalization
factors with `code4` by default; shapes `code0` by default, `code4p` on request) and matches pyhf 0.7.6 on a grid
(`tests/core/test_stats_interpolation.py`). A cross-check against another implementation must use the same code,
or it compares different likelihoods: an independent HistFactory reference with exponential normsys first disagreed with pyhf for exactly
this reason (repository history of the pyhf shape cross-check).

Frequentist constraint terms are auxiliary measurements, not priors: `shape-limit` takes `"constraint"` (legacy alias
`"prior"`, same meaning). One auxiliary measurement enters the likelihood once: a luminosity or transfer factor shared by
channels is one parameter. A model card (`contracts/schemas/statistical_model.json`, nested in a statistical-result)
records channels, samples, constraints with their `aux_id` and the toy ensemble; the contract refuses a duplicated
auxiliary measurement, and `<plugin root>/adapters/pyhf-combine/assets/model_card.py` builds the pyhf workspace and runs
Asimov closure (an omitted signal contamination of a control region is detected there). Adapter output confirms
structure, never independence. (The cross-artifact check's model-card suite, which compared cards across files, was
removed in 0.28.0.)

Combine (documentation for the recommended tag v11.1.0, read 2026-10-03). Execution scope: Combine 11.1.0 has run one
synthetic counting datacard (`adapters/pyhf-combine/assets/combine_datacard_template.txt`, `AsymptoticLimits`, against
pyhf within 2%; VALIDATION.md, COMBINE-RUN, E1); the statements below about other modes (shapes, `FitDiagnostics`,
impacts) come from the documentation and were not executed here. The release gate in
`.github/workflows/statistics-validation.yml` reruns the datacard check with a pinned Combine build.

- `lnN` with one value `kappa` multiplies the yield by `kappa^theta`. The asymmetric form `kappa_down/kappa_up` gives
  the yield ratios at `-1` and `+1`; the effective `kappa` equals `kappa_up` for `theta >= 0.5`, `1/kappa_down` for
  `theta <= -0.5`, and a smooth polynomial blend in between
  ([model and likelihood](https://cms-analysis.github.io/HiggsAnalysis-CombinedLimit/latest/what_combine_does/model_and_likelihood/)).
- `shape` interpolates bin **fractions** vertically: polynomial inside `|theta| < 1`, linear outside; `shapeN`
  interpolates the logarithm of the fractions. The normalization effect of a shape nuisance is a separate asymmetric
  log-normal ([setting up the analysis](https://cms-analysis.github.io/HiggsAnalysis-CombinedLimit/latest/part2/settinguptheanalysis/)).
  So a pyhf `histosys` (absolute yields) and a Combine `shape` (fractions plus a log-normal norm) are different models
  of the same variation; compare yields at several `theta` before comparing limits.

### Verified walkthrough: code 1 against code 4 (2026-10-03)

`tests/adapters/test_nuisance_interpolation.py` (needs pyhf; skips otherwise) on
`<plugin root>/adapters/pyhf-combine/assets/pyhf-counting.json` (synthetic: s = 5, b = 20, n = 20, normsys
hi/lo = 1.1/0.9):

| Case | `theta = -0.5` | `+0.5` | 95% CLs limit on `mu` |
|---|---|---|---|
| symmetric 1.1/0.9, `code4` | 18.9843 | 20.9863 | 2.1529 |
| symmetric 1.1/0.9, `code1` | 18.9737 | 20.9762 | 2.1541 |
| asymmetric 1.3/0.95, `code4` | 19.2665 | 22.5944 | 2.1145 |
| asymmetric 1.3/0.95, `code1` | 19.4936 | 22.8035 | 2.0525 |

At `theta = +-1` and beyond the two codes agree exactly. For a nearly symmetric variation the limit moves by 0.05%;
for an asymmetric one by 3%. The difference grows with the asymmetry of the variation, not with the pull: it is
confined to `0 < |theta| < 1`, vanishes at `theta = 0` and for `|theta| >= 1`, and peaks near `|theta| ~ 0.3` (for
1.3/0.95 the `code4` yield factor there is about 1.5% below `code1`).

Positivity: an expected yield can reach zero or below through extrapolation at `|theta| > 1` (histosys `code0` and
`code4p`, normsys `code0`), through the additive sum of several histosys shifts even at `|theta| <= 1`, and through the
`code4p` polynomial (nominal 1, up 15, down 0.5 gives -0.11 at `theta = -1/3`). Declare the code per nuisance, run
`syst_templates.py positivity` for the safe box, and declare a bound (`--nuisance-bound`, recorded in the ledger)
rather than letting a fit clip or step around a negative yield; its fits fail at any evaluated non-positive yield
([commands](core-stats-commands.md#systematic-templates-syst_templatespy)).

## Two-point and one-sided systematics

- **Two-point variations** (two generators, two tunes): there is no `-1` side. Options are a one-sided nuisance (the
  alternative at `theta = 1`, nominal at 0, mirrored or not) or treating it as a discrete choice (next section).
  Mirroring (`down = 2 nom - up`) asserts a symmetric effect that nobody measured: state it as an assumption.
- **One-sided variations** (both up and down move the same way, or only one exists): a symmetric Gaussian nuisance
  built from `max(|up|, |down|)` fits a direction the data cannot reach and can double-count when the same physics
  appears elsewhere. Keep the sign information; if both shifts go the same way, the variation is not a `+-1 sigma`
  pair and needs a source-level explanation from hep-measurement.
- **Symmetrization** (`(up - down)/2` around the nominal, or the larger shift both ways) changes the curvature and the
  center of the nuisance. It is a modeling choice: quantify its effect on the POI (fit with and without) and record it.
- `syst_templates.py symmetrize` applies these rules: `average` is refused when both shifts move the same way in most
  of the shift, or when one side carries almost none of it (one-sided); both checks are global, so a variation that is
  one-sided bin by bin still averages and needs `one-sided` or the raw templates; mirroring warns unless the symmetric
  effect is declared; `larger-side` picks one side for the whole template; a two-point variation takes `mirror-up` or
  `one-sided`; each run reports the POI with and without.
- "Max of up and down" applied per bin mixes directions bin by bin and destroys the correlation across bins: never.
- **Quoting a total with asymmetric errors** outside a likelihood (several asymmetric sources on one number, or
  several results with asymmetric errors): adding the up and down shifts in quadrature separately has no justification.
  `<plugin root>/skills/hep-statistics/scripts/combine_asymmetric.py` follows Barlow: `sources` adds cumulants under a
  stated model (quadratic or piecewise) and moves the central value so the mean is kept; `measurements` combines
  results through the linear-variance or linear-sigma approximate likelihood. State the model; a fit with the sources
  as nuisances is better when the likelihood is available.

## Envelopes and alternative models

- An envelope from hep-theory (scale variations, PDF sets) enters only through its prescription. Never turn it into a
  Gaussian nuisance on your own; `contracts/comparison/combination.py` refuses Gaussianized envelopes, and
  `contracts/validate.py` reports `uncertainty.auto_gaussian` for a prediction that does so.
- **Discrete alternatives** (several background functional forms, several generators): profile over the discrete
  choice (discrete profiling, with a penalty per extra parameter stated in advance) or keep the alternatives as
  separate results. A single Gaussian nuisance interpolating between two non-nested functions is not a model of
  either and is not acceptable when the alternatives differ in shape.
- A spurious-signal test (fit a signal on a background-only model of each alternative) measures the bias a choice
  induces; its size and the criterion for accepting a function are fixed before looking at the data. A common
  criterion accepts a function when the fitted spurious signal stays below a stated fraction of the statistical
  uncertainty of the signal (or of the expected signal) over the mass range; the fraction is a convention to state,
  not a derived number.
- **Discrete profiling** (Dauncey, Kenzie, Wardle and Davies, arXiv:1408.6865): the choice among background
  functions is a discrete nuisance; the profile at each value of the parameter of interest is the envelope (minimum)
  over the functions of `-2 ln L` plus a penalty per free parameter fixed in advance (the paper uses one unit of
  `-2 ln L` per parameter, as in the H->gamma gamma search it describes, and says the size must be chosen per application). Its
  coverage must be checked with toys from several functions in the family and from one outside it;
  `skills/hep-statistics/scripts/discrete_profile.py` (EXPERIMENTAL) runs that study.

### Choice of background function

`skills/hep-statistics/scripts/background_functions.py` ([command
reference](core-stats-commands.md#choice-of-background-function-background_functionspy)) carries the steps above out
on a binned spectrum, in this order:

1. **Candidates and order.** List the candidate functions (families and orders of `core/stats/background_families.py`)
   and fix the test size before looking at the signal region. `order-select` tests consecutive orders of one family:
   the F-test on the Poisson deviances, F = ((D_s - D_l) / dk) / (D_l / (n - k_l)), or Wilks q = D_s - D_l against
   chi2_dk, and keeps the first order whose test against the next does not reject. Both hold only for nested pairs
   with regular nesting and enough counts per bin; otherwise the pair is calibrated by toys (`order-toys`;
   non-nested pairs with toys under each function, both tails reported, as in
   [model comparison](inference-recipes.md#model-comparison)). Sums of exponentials are nested irregularly: the extra
   amplitude sits on its boundary and the extra slope is undefined under the smaller function, so neither reference
   holds there.
2. **Spurious signal.** Fit signal plus background to a background-only template (simulation normalized to the data,
   or an Asimov set) with every candidate over the mass range (`spurious-signal`). A candidate whose largest |S_spur|
   exceeds the declared threshold is rejected. The template's own statistics bias that maximum upward: the MC error
   at the maximum is reported, and above half the threshold `[Proposal]` the comparison needs the allowance from
   template fluctuation toys. The allowance rescues a run only when that MC error is just above half the threshold:
   when the template's statistics are comparable to the threshold, the allowance swamps it (the run fails,
   `allowance-below-threshold`) and a larger or smoothed template is the remedy, not more toys. Without a template
   variance the MC error is unknown and must be declared negligible (an analytic, smoothed or Asimov template).
   Under an override of the toy-failure limit the allowance comes only from the toys that succeeded; failed fits
   tend to be the extreme fluctuations, so a large tolerated failed fraction biases the allowance low.
3. **Signal yield.** The measured spurious signal of the chosen function is always carried as a systematic,
   total_error = sqrt(error^2 + S_spur^2), also when it is below the threshold (`signal-fit`). Its significance at a
   fixed mass is local; with the mass scanned, the peak position is undefined without the peak (Davies), so the
   global p-value needs toys or the look-elsewhere correction, never the F-test or Wilks.
4. **Function choice as an uncertainty.** Either keep the chosen function with its spurious signal, or profile the
   choice (`discrete-profile`): the envelope over the accepted candidates with the declared penalty per parameter,
   the largest spurious signal of the candidates added to the interval, and its coverage checked with toys generated
   from each candidate. Bayesian model averaging over the functions is not implemented.

## MC statistics

- `staterror` (pyhf): one Gaussian nuisance per bin shared by all samples that carry it, width from the summed
  `sum w^2`; the Barlow-Beeston-lite approximation ([Conway 2011](https://doi.org/10.5170/CERN-2011-006.115)). `shapesys`: one Poisson-constrained nuisance per bin
  with a supplied absolute uncertainty. The full Barlow-Beeston likelihood ([Barlow & Beeston 1993](https://doi.org/10.1016/0010-4655(93)90005-W)) has one nuisance
  per bin and template.
- The trade-off is tested in `core/stats`: `statistical_toys.py template-bb` (per-bin lite against true templates) and
  `template_fit.py bb-fit`/`bb-toys` (full per-template; a template with no MC in a bin keeps its true content there as
  a nuisance) ([core/stats guide](core-stats-guide.md)). In `likelihood_limits.py` a bin's `mc_stat` adds the lite
  factor to `multibin-limit`, `shape-limit` and `contour`. Use the lite form
  when one template dominates each bin; when several small-statistics templates share a bin, check the full form.
- One statistical source gets one treatment: never `staterror` and `shapesys` (or a Barlow-Beeston term) on the same
  MC sample. Bins with zero nominal yield need an explicit convention: pyhf 0.7.6 sets the relative error to 0 there and fixes
  that bin's `staterror` gamma (`modifiers/staterror.py`); other tools differ, so state the choice.
- Default constraint of the MC-statistics term: pyhf `staterror` is Gaussian (`constrained_by_normal`, pyhf 0.7.6
  `modifiers/staterror.py`), while ROOT HistFactory's StatError defaults to a Poisson constraint, applied to bins whose relative MC
  uncertainty exceeds 5% (`StatErrorConfig` in `RooStats/HistFactory/Measurement.h`); Combine's
  `autoMCStats` is Barlow-Beeston-lite with its own threshold ([Combine docs, Automatic statistical uncertainties](https://cms-analysis.github.io/HiggsAnalysis-CombinedLimit/latest/part2/bin-wise-stats/)).
- **Combine `autoMCStats`** (datacard line `[channel] autoMCStats threshold [include-signal] [hist-mode]`, Combine
  v11 documentation, "Automatic statistical uncertainties"): per bin it forms the effective number of unweighted
  events `n_eff = n_tot^2 / e_tot^2` from the summed background yields and their errors in quadrature; above the
  threshold one Gaussian Barlow-Beeston-lite parameter scales the bin's total yield, at or below it every process gets
  its own Poisson-constrained parameter (Gaussian when its error exceeds its yield); signal is included in the test
  only with `include-signal = 1`, and bins with zero total error are skipped. The threshold is a required argument;
  state it.
  The same workspace can give different likelihoods across tools for this reason alone.
- **When the lite form fails** (hep-statistics MOD-1). The Gaussian factor per bin underestimates the uncertainty in
  bins with few equivalent MC events `(b / mc_stat)^2`: `likelihood_limits.py` `shape-limit`, `shape-significance` and
  `contour` warn there (applicability condition `bb-lite-mc-statistics`, 10 equivalent events, a `[Proposal]` threshold
  that `--applicability` can override, recorded in `assumption_ledger`). Fit such templates with the full
  Barlow-Beeston likelihood (`template_fit.py bb-fit`, `wbb-fit`) or with the effective likelihood.
- **Effective likelihood for weighted MC** (Argüelles, Schneider and Yuan, [JHEP 06 (2019) 030](https://doi.org/10.1007/JHEP06(2019)030)): `template_fit.py
  eff-fit` integrates each bin's Poisson mean over a gamma distribution matched to the scaled MC `sum w` and `sum w^2`
  (`alpha = mu^2 / sigma^2 + 1`, `beta = mu / sigma^2`), so no per-bin nuisance is profiled. For equal weights it equals the
  flat-prior marginal of the Barlow-Beeston model (a negative binomial; full Barlow-Beeston profiles that mean instead); for exact MC it equals the Poisson likelihood.
  It needs `sum w > 0` and positive weights in each bin. Declared rules (`mc_rules`, all in the ledger): a template bin
  with net weight <= 0 is rejected (default) or merged with its neighbour, never truncated to 0; a bin with
  mixed-sign weights and positive net is rejected (default) or moment-matched (a declared method, warned: outside
  the positive-weight derivation); a bin with no MC at all (`alpha`, `beta` undefined; `mu = 0` with
  `sigma^2 = wbar^2` gives `L = 0`) uses `alpha = 1`, `beta = 1 / wbar` (zero events of the effective mean weight)
  or is merged. `eff-toys` checks pulls and coverage with the MC redrawn as scaled Poisson counts or as Poisson-bootstrap
  replicas of event-level templates; `eff-fit --mc-bootstrap` gives the MC-statistical error of the naive yields from
  the same replicas (the weight scheme of `poisson_bootstrap.py`). Measured in the MOD-1 study (VALIDATION
  HEPSTATS-MOD1; 8 bins, two templates, 4000 toys): with a fixed-size MC sample that lies entirely inside the fit
  range and MC/data ratio k = 0.5, both the full Barlow-Beeston likelihood and the effective likelihood overstate the
  signal-yield variance by about 35% (1-sigma coverage 0.75), because they treat the per-bin MC counts as
  independent Poisson counts while the sample's total is fixed (diagnosis after the result, not tested); at k = 20 both
  agree with the toys within 5%. Commands:
  [core/stats commands](core-stats-commands.md#effective-likelihood-for-weighted-mc-template_fitpy-eff-fit). Negative weights themselves
  (generator weights, cancellations, what to report) are covered by hep-measurement's
  [weights and normalization](../../hep-measurement/references/weights-normalization.md#negative-weights).

## Smoothing, symmetrization and pruning

- Keep the raw templates. Smoothing (rebinning the variation, a fit, a kernel) is a modeling step: record the method
  and compare the POI with the raw and the smoothed variation.
- Decide pruning by criteria stated before unblinding, for example: the variation is below a stated fraction of the
  statistical error in every bin **and** removing it changes the expected POI uncertainty by less than a stated
  amount. A small post-fit impact alone does not justify removal ([systematics](../../hep-measurement/references/systematics.md)):
  a nuisance can matter through its correlation with others.
- After pruning, smoothing or symmetrization, rerun the post-fit diagnostics below and report the POI shift of each
  step.
- `syst_templates.py` implements the three steps with these rules. `smooth`: smoothing of the relative variation with
  its MC errors; raw templates kept when the residuals are significant. `prune`: decision by Asimov impact; the full
  set is refitted and kept when the POI moves beyond the declared threshold. Each step reports the POI with and
  without it.
- Morphing in a continuous parameter (mass, width) interpolates between template points: vertical (bin contents),
  horizontal (quantile functions) or moment morphing (mean and width), and the quadratic basis of EFT morphing
  (`eft_scan.py` input). Vertical morphing of a moving peak produces two bumps; use horizontal or moment morphing.
  Every morphing needs closure on a template point left out of the interpolation (`syst_templates.py morph`).

## Correlation scheme

- In pyhf and Combine a nuisance **name** is a correlation: the same name across channels, samples or datasets is
  100% correlated, different names are independent. The naming table is part of the model and must match the
  correlation inventory from hep-measurement.
- A source with partial correlation is decomposed: a shared component plus independent components (`theta_common`,
  `theta_A`, `theta_B`), with the split taken from evidence. A latent-variable form with a stated correlation is
  equivalent when the constraint is multivariate Gaussian.
- Decomposed sources (a calibration split into eigenvector components) stay decomposed; recombining them in quadrature
  loses the shape correlations.
- Across eras, take the scheme from `systematics[].era_correlation` of the measurement spec (correlated, uncorrelated,
  partial with a stated rho). `syst_templates.py decorrelate` builds the joint template set and reports the result
  under all-correlated, all-uncorrelated and a rho scan beside the declared scheme. Channels and experiments have no
  such field yet: that needs a contract change, never a parallel field.
- Correlations across experiments or datasets need evidence; without it, results may be compared but not combined
  (combination plan, hep-statistics `combine_measurements.py`).

## Post-fit nuisance diagnostics

Run after every fit that is used for a result, and after each pruning, smoothing or symmetrization step.

- **Pulls and constraints.** Pull `(theta_hat - theta_0)/sigma_prefit`; constraint `sigma_postfit/sigma_prefit`. A
  pull far from 0 is a tension between the data and the auxiliary measurement; a constraint well below 1 means the
  data measure the nuisance better than its auxiliary measurement did, which needs a physical explanation (and often
  a finer decomposition), not acceptance. The Gaussian pull scale is only an approximation for Poisson- or
  gamma-constrained nuisances.
- **Impacts.** Fix one nuisance at `theta_hat +- sigma` and refit everything else; the POI shift, with its sign, is the
  impact. Pre-fit impacts use `sigma_prefit` (what the nuisance could do), post-fit impacts `sigma_postfit` (what it
  does after the fit). Correlated impacts are not independent errors: never add them in quadrature into a total.
- **Ranking** by post-fit impact shows what drives the result; it is not a pruning criterion on its own.
- **Grouped breakdown.** Freeze a group at its best-fit values and quote `sqrt(sigma_total^2 - sigma_frozen^2)`. The
  result depends on the method (freeze one group, or freeze sequentially) and on the order; report the method, the
  order and the closure of the quadrature sum against the total. Group contributions are not additive in general:
  correlated nuisances share variance, so the quadrature sum of the groups need not equal the total. Impacts are not
  uncertainty components either: Pinto et al. (arXiv:2307.04007) show that impacts are not adequate for a breakdown
  of the total uncertainty and give a method for the actual components; say which quantity a table shows.
- **Correlations.** List nuisance pairs with large `|rho|` (a stated threshold); `|rho|` near 1 means two nuisances
  describe the same direction and only their combination is measured.
- A refit that fails is a `failed` entry, never a silently missing row.

`<plugin root>/adapters/pyhf-combine/assets/pyhf_nuisance_diagnostics.py` does all of this for a pyhf
workspace (needs pyhf; exit 1 when the nominal fit or a refit fails, 2 for rejected input, 3 without pyhf). On the
synthetic shape workspace, its impacts, evaluated at the tool's own `theta_hat` and `sigma`, agree with refits of an
in-repo HistFactory likelihood written without pyhf to 1e-3 relative or 1e-4 absolute
(`tests/adapters/test_pyhf_nuisance_diagnostics.py`, skipped where pyhf is absent).

### Verified walkthrough: the synthetic shape workspace (2026-10-03, pyhf 0.7.6)

```bash
python3 <plugin root>/adapters/pyhf-combine/assets/pyhf_nuisance_diagnostics.py \
    <plugin root>/adapters/pyhf-combine/assets/pyhf-shape-synthetic.json --groups groups.json --json diag.json
# groups.json: {"theory_like": ["bkg_xsec"], "detector": ["jes"], "mc_stat": ["staterror_synthetic_sr", "cr_shape"]}
```

`mu = 0.795 +- 0.865` (Hessian). `bkg_xsec` ranks first (post-fit impact `-0.210/+0.210`, pre-fit `-0.329/+0.318`)
with a constraint of 0.65: the control region measures the background normalization better than its 1-sigma
auxiliary term, which is why its pre- and post-fit impacts differ. The breakdown gives, freezing one group at a time,
0.208 (theory-like), 0.198 (detector) and 0.285 (MC statistics), with 0.753 statistical (all nuisances frozen); in
quadrature 0.854 against the total 0.865 (closure 0.987). Sequentially, the detector group gives 0.259 in the given
order and 0.194 in the reversed one: the same group, two numbers, which is why the order is part of the result.
These are synthetic numbers for checking the tool, not a physics result.

Combine equivalents (documentation for v11.1.0, read 2026-10-03; these modes were not run in this plugin, see the
execution scope above):
`combine -M FitDiagnostics` writes `fit_b`, `fit_s` and `nuisances_prefit` (with `--plots` the covariance matrices,
with `--saveShapes` the pre- and post-fit shapes), and `diffNuisances.py` prints pulls. Impacts come from
`combineTool.py -M Impacts` (`--doInitialFit --robustFit 1`, then `--robustFit 1 --doFits`, then `-o impacts.json`) and
`plotImpacts.py`; Combine defines the impact with the nuisance at its **post-fit** `+-1 sigma` and plots
the post-fit minus pre-fit value over the pre-fit uncertainty, `(theta - theta_0)/Delta theta`, with the post-fit/pre-fit
width ratio ([non-standard usage](https://cms-analysis.github.io/HiggsAnalysis-CombinedLimit/latest/part3/nonstandard/)).

### Any model-spec model: `uncertainty_breakdown.py`

`<plugin root>/skills/hep-statistics/scripts/uncertainty_breakdown.py` (hep-statistics UNC-3, standard library) does
the same on any model-spec model, with no pyhf. `impacts`: pre- and post-fit impacts by refit, up and down separate
with signs, the linear Hessian value `+-sigma C_mu,k / C_k,k` beside each (labeled, never ranked), the ranking and
pull-plot data; pre-fit centres and widths come from a builtin card or `--prefit`. `breakdown --groups`: freeze-one
and sequential components (both orders) with groups frozen at their post-fit `theta_hat`, never at nominal values;
the statistical component as declared (`--stat-definition frozen-at-postfit` or `stat-only-fit`, `--stat-free` for
parameters that stay free); `--sigma-method hessian` or `profile` (up and down separate). A refit cut off by a bound
gives a null impact or width (`refits-interior`). The closure is reported and
never adjusted: no rescaling, and a negative squared difference gives a null component, not a clipped 0 (the pyhf
diagnostic clips it). The applicability conditions (`breakdown-closure` warns above a [Proposal] 0.05) go into
`assumption_ledger`; `result_artifact.py` copies `artifact_uncertainty_breakdown` into the result's
`uncertainty_breakdown`. Checked against the pyhf diagnostic through a stand-in pyhf module; the test with real pyhf
skips where pyhf is absent (`tests/skills/hep_statistics/test_uncertainty_breakdown_pyhf.py`).

<a id="naming-n10"></a>
### Naming: nuisances, POIs, channels and processes (N10)
- **Extractor:** `extract_names.py --surface N10` (hep-statistics; inputs: Combine datacards, pyhf JSON workspaces, statistical-result artifacts; a shape nuisance's `<process>_<nuisance>Up`/`Down` histograms and a process's nominal template are derived N3 targets)
- **Entity kinds and level floors:** generated from `contracts/naming/surfaces.json`, not restated by hand:

<!-- naming-kinds:N10: generated from contracts/naming/surfaces.json by contracts/naming_registry.py sections; do not edit -->

| Kind | Level floor | Format | Rename policy |
|---|---|---|---|
| `nuisance` | C3 | `^[A-Za-z][A-Za-z0-9_]*$` | matrix |
| `channel` | C3 | `^[A-Za-z][A-Za-z0-9_]*$` | matrix |
| `process` | C3 | `^[A-Za-z][A-Za-z0-9_]*$` | matrix |
| `poi` | C3 | `^[A-Za-z][A-Za-z0-9_]*$` | matrix |
| `rate_parameter` | C3 | `^[A-Za-z][A-Za-z0-9_]*$` | matrix |
| `observed_data` | C4 | —; fixed: `data_obs` | matrix |

<!-- /naming-kinds:N10 -->

- **The name must say:** the source of the uncertainty and its correlation scope; a name **is** a correlation (same name: one parameter), so the names follow the correlation inventory (a measurement-spec's systematics ledger: `correlation_key`, `era_correlation`, optional `nuisance_names`), never spelling
- **Rename policy:** matrix; every kind is C3, `data_obs` is fixed by Combine (C4)
- **Rules:** see the registry for surface N10 (`naming.common.*`, `naming.n10.*`, `naming.cross.*`)
- **Good / bad:** `lumi_2018`, `jes_flavor` (one name in every channel that shares it) / `lumi2018` next to `lumi_2018`, `sys1`

Procedure, levels and report: [semantic naming charter](../../hep-computing/references/semantic-naming.md).
