# Astroparticle Statistics: Significance, Trials, and Exposure

Covers the statistical methods specific to astroparticle searches - ON/OFF counting
significance, the look-elsewhere problem in its astroparticle forms (blind sky scans,
source catalogs, time windows), and exposure/effective-area weighting for a
steeply falling flux. General likelihood, interval, and combination machinery
(profile likelihoods, CLs, Asimov data, RooFit/pyhf) is unchanged from
[likelihood-fitting.md](likelihood-fitting.md) through
[statistical-tools.md](statistical-tools.md) and
[inference-recipes.md](inference-recipes.md) (RooFit and RooStats in
[roofit-and-roostats-methods.md](roofit-and-roostats-methods.md)) and applies here without
modification; this file covers what is different about the astroparticle setting,
not a restatement of general HEP statistics.

For the flux and interval of a few-count spectral bin (why `sqrt(N)` is wrong, units,
resolution spillover, background), read
[low-count, high-rigidity bins](../../hep-detector/references/space-based-direct-detection.md#low-count-high-rigidity-bins).

## The ON/OFF counting problem and Li & Ma significance

The canonical astroparticle measurement is a Poisson counting experiment with signal
region counts `N_on` (source direction/energy/time window) and a background estimate
`N_off` drawn from a region with no expected signal, where `alpha` is the ratio of ON to OFF
exposure/normalization (`alpha = t_on/t_off`; the OFF region has `1/alpha` times the ON exposure) - used throughout
[imaging Cherenkov](../../hep-detector/references/imaging-atmospheric-cherenkov.md) and
[neutrino astronomy](../../hep-detector/references/neutrino-astronomy.md) alike. The **Li & Ma (1983)**
significance, derived from the likelihood ratio between the signal-plus-background and
background-only hypotheses under this model, is

    S = sqrt(2) * sqrt(
          N_on * ln[ ((1+alpha)/alpha) * (N_on / (N_on + N_off)) ]
        + N_off * ln[ (1+alpha) * (N_off / (N_on + N_off)) ]
        )

signed positive for an excess (`N_on > alpha * N_off`) and negative for a deficit.
`<plugin root>/skills/hep-statistics/scripts/li_ma_significance.py` computes this statistic, including the boundary
cases `N_on = 0` and `N_off = 0` where one logarithm's argument vanishes. Two points
recur in review of this statistic:

- It is the likelihood-ratio statistic itself, `S = sqrt(-2 ln lambda)` with the sign of
  the excess (Li & Ma 1983, eq. 17): `-2 ln lambda` is twice the log sum, so
  `sqrt(2) * sqrt(log sum) = sqrt(-2 ln lambda)`. Reading `S` as a standard-normal deviate is asymptotic
  (Wilks' theorem), and its accuracy degrades for small `N_on` and `N_off`. It is still
  preferred to the naive Gaussian formula `(N_on - alpha*N_off)/sqrt(N_on + alpha^2*N_off)`,
  which fails much sooner, but it is not exact at low counts. At `N_on = 4`, `N_off = 2`,
  `alpha = 0.25` the one-sided asymptotic p-value is 6.65e-3 (two-sided 1.33e-2), the one-sided
  toy-calibrated value (plug-in background) 9.03e-3 ± 0.21e-3, and the one-sided exact conditional
  (binomial) value 1.70e-2
  (`li_ma_significance.py --on 4 --off 2 --alpha 0.25 --toys 200000 --seed 1
  --exact-conditional`, checked in `tests/skills/hep_statistics/test_li_ma_significance.py`). For a few
  counts, quote a calibrated p-value: `--toys N --seed S` (background fitted under the
  null and plugged in, not a supremum over the background) or `--exact-conditional`
  (`N_on` given `N_on + N_off` is binomial with `alpha/(1+alpha)`; free of the background
  nuisance and conservative for discrete data). Name the method next to the number.
- `alpha` must be measured or modeled correctly for the exposure/acceptance actually
  achieved by each region (see the background-estimation discussion in
  [imaging Cherenkov](../../hep-detector/references/imaging-atmospheric-cherenkov.md) and
  [neutrino astronomy](../../hep-detector/references/neutrino-astronomy.md)); an `alpha` that silently drifts
  with time, zenith angle, or camera radius while being treated as constant biases
  every significance computed from it.

## The look-elsewhere effect in its astroparticle forms

The trials-factor correction (see
[inference-recipes.md](inference-recipes.md) for the general treatment) takes
specific, recurring forms in this domain that are easy to under-count:

- **Blind all-sky or source-catalog scans**: testing a significance map at many
  independent trial positions (an all-sky scan) or against many candidate source
  positions (a catalog search) requires the number of statistically independent
  trials, which for a scan is *not* simply the number of pixels - adjacent pixels are
  correlated by the point-spread function, so the effective trials count is roughly
  `N_eff ~ min(N_positions, scanned area / PSF solid angle)` - never *more* than the
  number of positions actually tested (a grid finer than the PSF gives the area term; a
  coarser grid gives `N_positions`). As an approximation (exact only for N_eff independent trials, and N_eff is itself estimated),
  `p_global = 1 - (1 - p_local)^N_eff`; e.g. a 3.0 sigma local hotspot (one-sided p = 1.35e-3) from a 1000-position scan
  has `p_global` about 0.74 for `N_eff = 1000` and about 0.13 even for `N_eff = 100` -
  not a detection either way. Estimating the correct global
  p-value from pixel-level local p-values is standard practice done via simulated
  background-only sky maps, which handle this correlation that an analytic pixel-count
  correction only approximates. The scrambling or simulation must keep the detector's acceptance structure:
  scrambling in right ascension, as in
  [neutrino astronomy](../../hep-detector/references/neutrino-astronomy.md), assumes an acceptance
  uniform in right ascension and does not carry over in general to imaging Cherenkov or space-based sky
  scans, which need simulated skies with their own exposure maps.
- **Multiple energy bins, time windows, or source catalogs tested and not fully
  reported**: an analysis that quotes the single most significant bin/window/catalog
  entry out of several examined must correct for all of them, not only the one
  presented - the same "if you don't report the trials, state why none were needed"
  discipline as general HEP look-elsewhere practice.
- **Stacking/catalog analyses** (combining many known, weaker candidate sources into
  one joint test statistic, e.g. a joint likelihood over a full source catalog) trade
  per-source trials for a single, pre-defined joint hypothesis test and do *not*
  themselves require a trials correction across the stacked sources - but do require
  that the catalog and weighting scheme were fixed before looking at the data, or the
  choice of which sources to stack becomes its own hidden trial.

## Exposure, effective area, and forward-folding

Because every flux in this domain is measured against a steeply falling spectrum, the
exposure (effective area/volume times live time times solid angle, integrated over
the relevant energy-dependent acceptance) must be evaluated **differentially in
energy**, not as a single flat number, and combined with the instrument's energy
migration matrix by forward-folding an assumed spectral model rather than dividing
counts by a single acceptance and unfolding bin-by-bin - the same steep-spectrum
argument stated in
[cosmic-ray spectrum and composition](../../hep-detector/references/cosmic-ray-spectrum-and-composition.md),
[imaging Cherenkov](../../hep-detector/references/imaging-atmospheric-cherenkov.md), and
[unfolding.md](unfolding.md). A quoted
upper limit or best-fit flux that does not state the assumed spectral shape used in
the exposure weighting is not reproducible, because a harder or softer assumed
spectrum shifts the effective exposure (and hence the limit) systematically.

## Point sources, test statistics, periodicity and variability

These are statistical methods and belong here; the instrument response they use (point-spread
function, energy dispersion, effective area) belongs to hep-detector.

- **Unbinned point-source likelihood** (Braun et al., Astropart. Phys. 29 (2008) 299, arXiv:0801.1604): each event
  enters with a signal density (the point-spread function around the source position, times an energy term for the
  assumed spectrum) and a background density (in Braun et al. `B_i = P(E_i | phi_atm)/Omega_band`, from an assumed
  atmospheric-neutrino flux and detector simulation; later analyses estimate it from the data, for example scrambled
  in right ascension), `L(n_s, gamma) = prod_i [n_s/N S_i + (1 - n_s/N) B_i]`; the number of signal events `n_s >= 0`
  is fitted. The background-only distribution of the test statistic comes from background-only trials (simulated in
  Braun et al., scrambled data in later practice), not from Wilks alone.
- **Test statistic and its reference** (Mattox et al., ApJ 461 (1996) 396): `TS = 2 ln(L_1 / L_0)`. With the flux
  bounded at zero and the position and spectral index (every parameter present only under the alternative) fixed,
  the asymptotic background-only distribution is the half-and-half mixture `1/2 chi2_0 + 1/2 chi2_1` (Chernoff, Ann.
  Math. Stat. 25 (1954) 573), so `sqrt(TS)` is the one-sided significance. With the position or the spectral index
  also free, those parameters are undefined under the null (the Davies problem), so no chi-square mixture with extra
  degrees of freedom applies, and a scan over positions is a look-elsewhere problem (section above). Calibrate with simulated or scrambled skies when it matters.
- **Periodicity in arrival times.** With phases `phi_i` at a trial frequency, the Rayleigh test is
  `Z_1^2 = (2/N) [(sum cos phi_i)^2 + (sum sin phi_i)^2]` and the `Z_m^2` test (Buccheri et al., A&A 128 (1983) 245)
  sums the first `m` harmonics, `chi2` with `2m` degrees of freedom for uniform phases and large `N`. The H-test
  `H = max over m <= 20 of (Z_m^2 - 4m + 4)` does not fix `m` in advance; its tail is `P(> H) ~ exp(-0.4 H)` (de Jager
  and Buesching, A&A 517 (2010) L9, arXiv:1005.4867). A search over frequencies (and frequency derivatives) is a
  trials problem: the number of independent frequencies, or simulations, gives the global p-value.
- **Variability: Bayesian blocks** (Scargle et al., ApJ 764 (2013) 167, arXiv:1207.5578) segment a light curve (event
  times or binned counts) into intervals of constant rate by an exact optimization; the prior on the number of change
  points is set from a chosen false-positive rate per change point, which must be stated (and checked with
  simulations of a constant source). A change point is not by itself a significant flare: report the rate change and
  its significance with the trials of the segmentation.

**Tool: `point_source.py`** ([command reference](core-stats-commands.md#point-sources-and-variability-point_sourcepy);
NumPy). It implements the likelihood above with a von Mises-Fisher point-spread function and an optional energy PDF per
spectral index (`point-source-energy-pdf/1`), with the background from a `sky-exposure-map/1` map or from the data's
declination density. Both the PSF and the exposure are inputs from hep-detector. The rules it enforces:

- **Which reference.** `fit` gives the `1/2 chi2_0 + 1/2 chi2_1` p-value only with the position and the spectral
  index fixed and enough background under the PSF (b_eff = N / (E_B[(S/B)^2] - 1) of at least 100 `[Proposal]`). With
  the index free, or fewer background events, the p-value comes from scrambles, and without them the run is incomplete.
- **Scramble only in a symmetric coordinate.** Scrambling in right ascension keeps each event's declination, energy and
  PSF width. It is refused when the map is not uniform in right ascension ring by ring, or, without a map, when the
  symmetry is not declared. A detector whose acceptance depends on azimuth in local coordinates needs scrambles in time
  instead, which this tool does not do.
  A scramble that fails counts as exceeding the observed TS; above 1% failed the run warns, above 5% it is incomplete
  (both `[Proposal]`), since the test has then lost its power.
- **A scan is always calibrated.** `scan` computes the TS map on a HEALPix or rectangular grid. The global p of the
  hottest spot comes from scrambled skies scanned on the same grid; it reports the trial factor and the effective
  number of trials. `--euler` adds the Euler-characteristic expansion ([look-elsewhere](#the-look-elsewhere-effect-in-its-astroparticle-forms), above)
  beside the scrambles, never instead of them.
- **Stacking needs its weights declared.** `stack` uses one n_s for a catalogue, with equal or column weights times
  the exposure at each source. Fix the catalogue and the weights before looking at the data, and declare that you did.
- **Bayesian blocks need their prior checked.** `bayesian-blocks` uses the prior of Scargle's eq. 21. With `--toys`,
  constant-rate data sets check the false-positive rate and give the p of variability.

These tests are for event times. A **binned** series (a flux per time bin, with time-correlated systematics and a
red-noise background) needs other methods: time-bin covariance, an AR(1) red-noise null, trials across periods and
energy bins, and joint fits of several periods are in [time-series inference](time-series-inference.md).

## Deliverables

- The counting method (Li & Ma or an equivalent likelihood-based statistic, not a
  Gaussian approximation) and the exact `N_on`, `N_off`, and `alpha` used.
- The computed local significance and p-value (run `<plugin root>/skills/hep-statistics/scripts/li_ma_significance.py`;
  do not estimate it by eye), with the p-value method named (asymptotic, toys with seed
  and count, or exact conditional; at low counts not the asymptotic one alone), and, for a scan, the post-trials p-value with a plain
  verdict (e.g. "not a detection").
- The number of independent trials (positions, energy bins, time windows, source
  catalogs) and the method used to estimate it (analytic count, or scrambled/
  simulated background maps for spatially correlated trials), or a stated reason none
  were needed.
- Whether a stacking/catalog analysis's source list and weighting were fixed before
  looking at the data.
- The spectral shape assumed for exposure weighting/forward-folding in any flux, limit,
  or significance result, and confirmation that unfolding (if used at all) was
  checked against the forward-folded alternative for a steep-spectrum bias.
- The energy- and (where relevant) zenith-angle-dependent effective area/volume used,
  from full detector simulation rather than a single flat acceptance number.
