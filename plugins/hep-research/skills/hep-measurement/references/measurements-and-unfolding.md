# Cross Sections, Unfolding, and Combinations

This file keeps the measurement-design view. The response object and forward folding are hep-detector's
([response and forward folding](../../hep-detector/references/response-and-forward-folding.md)); unfolding
algorithms, regularization, coverage and combination methods are hep-statistics'
([unfolding](../../hep-statistics/references/unfolding.md)). Ownership: `docs/routing-contract.md`.

## Estimand and fiducial definition

Write the estimand in one sentence before the selection: quantity, species or process, variable and range, level,
frame, and what is held fixed. It goes in the spec's `estimand` field, and the validator refuses a spec without one.

**Truth-level objects (collider).** Define the objects on stable final-state particles (a lifetime cut such as
c tau > 10 mm is the usual convention; state the one used). Leptons are *dressed* (photons within a stated Delta R
added back), *bare* (after final-state radiation) or *Born* (before it); dressed leptons are the least model-dependent
and match what the detector sees. *Prompt* means not from a hadron or tau decay; say how taus are treated. Jets are
clustered from stable particles with neutrinos either included or excluded, stated.

**Fiducial cuts, Rivet-style.** The fiducial region applies to the truth objects the cuts that mirror the reconstructed
selection (thresholds, |eta| ranges, isolation on stable particles), never cuts on partons, the boson's mass before
radiation, or invisible particles that the measurement cannot see. Then the extrapolation from the fiducial region to
the full phase space, if wanted, is a separate, model-dependent step with its own uncertainty. Publish the definition as
code (a Rivet routine or equivalent) so a prediction can be computed in the same region.

**Result levels (cosmic rays).** Top of instrument: corrected for the detector, still including interactions in the
material above it if any. Top of atmosphere: corrected for the overburden of a balloon or ground instrument. Local
interstellar: additionally corrected for solar modulation, which needs a model (for example the force field,
`solar_modulation_force_field.py`) and its epoch; a modulated or demodulated flux is model-dependent and is labelled
so. The core levels include `top-of-instrument` and `top-of-atmosphere` (contracts/vocab/core.json); a profile may
define further levels of its own in its vocabulary.

One-sentence estimands (synthetic examples):

- Collider: "The differential cross section d sigma / d pT of the leading dressed muon in pp -> Z/gamma* -> mu mu, for
  pT from 20 to 200 GeV, at particle level in the fiducial region of two prompt muons with pT > 20 GeV and |eta| < 2.4,
  per bin of 10 GeV."
- Cosmic ray: "The helium flux per rigidity bin from 2 to 100 GV at top of instrument, averaged over each Bartels
  rotation of the period, for particles above the geomagnetic cutoff selection."
- Neutrino: "The flux-averaged charged-current muon-neutrino cross section per nucleon on the target nucleus, in bins
  of muon momentum and angle, at particle level, for the stated neutrino flux."

## Cross sections

A simple fiducial estimate is `sigma_fid=(N_obs-N_bkg)/(L*C)`. Define whether C includes reconstruction, selection efficiency, and migration, consistently with the truth-level fiducial region. Extrapolation to a total cross section introduces acceptance and theory dependence. State whether branching fractions are included.

Differential measurements divide by bin widths: `d_sigma/dx_i=sigma_i/delta_x_i`. Normalized distributions carry a sum constraint and generally have nondiagonal, potentially singular covariance. Compare to theory in the constrained subspace or with an appropriate generalized inverse rather than an ordinary inverse of a singular matrix.

## Design checklist for a corrected measurement

- Level of the result: detector level with a published response, or a truth-level (unfolded) spectrum. Decide it
  before unblinding, with the consumers of the result in mind.
- Fiducial region at truth level, and which corrections (efficiency, acceptance, migration, fakes) the response
  carries versus which are applied outside it; each correction is counted once.
- Binning chosen with the resolution in view (bin widths not much below the resolution at that point).
- Where the response comes from (simulation, data-driven corrections), and which sample tests the closure; closure on
  the events that built the response is optimistic.
- Which systematics move the response, and that each is propagated through response, background and efficiency
  with one nuisance.
- The method, regularization criterion and coverage test are fixed in the plan and executed by hep-statistics.

## Steeply falling spectra and spillover

With finite resolution, a steeply falling spectrum feeds more events from lower true values into a bin than it loses to
higher ones (spillover), so the measured spectrum sits above the true one, more so where the resolution degrades, as
near the maximum detectable rigidity of a spectrometer. For a power law of index gamma and a Gaussian resolution of
relative width s in log E, the measured-to-true ratio is about `exp((gamma - 1)^2 s^2 / 2)`.

- **Forward-fold or unfold.** When the result will be compared with models, forward-folding a parametrized spectrum
  through the response keeps the statistics simple and avoids regularization; unfold when a model-independent
  truth-level spectrum is the deliverable, with the regularization and coverage fixed in advance. Either way the
  computation belongs to hep-statistics ([astroparticle statistics](../../hep-statistics/references/astroparticle-statistics.md),
  [unfolding](../../hep-statistics/references/unfolding.md)) and the response to hep-detector.
- **Binning.** Bin widths of about one to two resolution sigma; check the purity (fraction of reconstructed events in a
  bin that come from the same true bin) and the stability (fraction of true events reconstructed in their own bin),
  both well above one half, and merge bins where they are not.
- **Resolution tails.** Non-Gaussian tails (charge or momentum mismeasurement, interactions) dominate the spillover at
  the highest bins: measure the tail on data where possible, vary it as a systematic, and report the highest bin with
  the tail treatment stated.

Worked example (synthetic): gamma = 2.7 with s = 0.10 gives a 1.5% excess; with s = 0.30 (a bin near the maximum
detectable rigidity) about 14%, far above a few-percent statistical error.

## Parameter measurements

A mass, a width, a lifetime, an oscillation frequency or an asymmetry (`observable.quantity` is `parameter` or
`asymmetry`) is read from the position or the shape of a distribution, or from the difference between two classes of
events. An efficiency that is the same for all events of the fit changes their number and not the fitted value. So the
[correction chain](correction-chain.md) of efficiencies does not correct such a result; a calibration chain does. An
efficiency still matters where it changes the shape of the fitted distribution or differs between the two classes. A
parameter that is read from a rate keeps the correction chain: a branching fraction, or a half-life from the number of
decays in a known number of nuclei.

### Calibration chain

Write down each link, what it was calibrated with, and an independent test. The methods are hep-detector's ([standards
and pitfalls](../../hep-detector/references/calibration-and-alignment.md#calibration-standards-and-their-pitfalls)).

| Link | What an error does | Calibrated with | Tested with |
|---|---|---|---|
| Energy or momentum scale | Moves a mass or a line energy | A line of known energy or mass | Other known lines that did not enter the calibration |
| Energy loss in the material | Moves a mass, most for slow or heavy decay products; it is no common relative error of the momenta, so the formula for dm below does not cover it | Known lines at low momentum, conversions, a material map | Mass against momentum and against the material crossed |
| Length or time scale, wrong by the factor 1 + s | Multiplies a lifetime by 1 + s, divides a frequency by it | Survey, tracks, reference clock | A known lifetime or frequency; a second alignment |
| Time zero, shifted by delta | Shifts the phase of an oscillation by omega delta; changes a mass from time of flight | Prompt events or a pulser | Other regions and periods |
| Resolution | Adds to a width; damps an oscillation by `exp(-(omega sigma)^2 / 2)` if Gaussian | Prompt events or a narrow line | A second line at another energy |
| Label of the class (charge, flavour), wrong with probability w | Multiplies an asymmetry by the dilution `D = 1 - 2 w` if w is the same for both classes; if not, it also adds an offset ([below](#asymmetries-offset-and-scale)) | Events whose class is known, for each class separately | A second control channel |

- **Test where the signal is.** Compare the momenta, angles and periods of the calibration sample with those of the
  signal. The spread of the known lines after the calibration measures what is left; it is a systematic uncertainty of
  the scale, and the reference values of the lines add theirs.
- **Convert the scale error for each decay.** A common relative error alpha of all momenta moves an invariant mass m
  by `dm = alpha [m - (1/m) sum_i m_i^2 E/E_i]` (first order; m_i and E_i are the masses and energies of the decay
  products, E is their sum). That is alpha m for light products and less for heavy ones, so the calibration line and
  the signal can react differently.
- **Use differences.** In the difference of two similar masses, or the ratio of two lifetimes, the common scale error
  largely cancels. State what does not: other momenta, other decay products, another background.
- **Decay time** `t = L m / p`: with the reconstructed mass and light decay products a common momentum scale error
  cancels between m and p. With the nominal mass in its place it does not.
- **Hide the value, not the calibration.** Fit with an unknown offset on the parameter until the calibration, the
  model and the systematic uncertainties are fixed ([blinding](analysis-design.md#blinding)). The spec names what is
  hidden ("In the spec" below).

### Distorted distributions and fit-model bias

- **Acceptance.** With an efficiency eps(x) the events follow `eps(x) f(x) / integral of eps f`. A constant eps drops
  out; a slope does not. For an exponential decay with `eps = 1 + b t`, an unbinned fit without eps over all times
  from t = 0 returns a lifetime wrong by the relative amount `b tau / (1 + b tau)`. Selections on displacement, impact
  parameter or vertex quality, and the track finding far from the beam, all depend on the decay time. Measure eps(x)
  on a control sample or on a trigger without the requirement, put it into the fit or the weights, and repeat the fit
  on simulation with a known parameter. For weighted fits see
  [hep-statistics](../../hep-statistics/references/likelihood-fitting.md#weighted-unbinned-fits-and-sweights).
- **Fit model.** The line shape (radiative tail, non-Gaussian resolution), the background function and a peaking
  background can move the fitted value. A good fit does not show that they do not. Generate samples with an
  alternative model at several values of the parameter, fit them with the nominal one, and take the mean shift as the
  bias ([injection](analysis-validation.md#injection-and-method-closure), `test` `signal-injection`, with values of
  the parameter as `injected_values`). Do the same with the nominal model: it shows a bias of the method itself.
- **In the spec.** Calibration links go into `systematics[]`, one entry per link, with `applied_via` naming the refit
  with the shifted calibration. `corrections[]` keeps only the efficiencies that depend on x or on the class. For a
  hidden offset write the mode and the name of the parameter, never the value of the offset:
  `"blinding": {"blinded": true, "mode": "hidden-offset", "hidden_parameter": "fitted mass"}`. Without the name the spec
  is `blocked`. The offset hides the result, not the data: whoever can run the fit on the data can compute the value, so
  the protection of the data stays as it is. What to write for
  `level`, `normalization` and `bin_semantics` is in the
  [field guide](../assets/measurement_spec.template.md#normalization-kinds-by-domain).

### Asymmetries: offset and scale

For two classes with yields N+ and N-, `A_raw = (N+ - N-) / (N+ + N-)`. Give the definition: some fields divide by the
mean of the two instead of the sum, which is twice as large. For small asymmetries, with an asymmetry A_det of the
detection of the recorded classes and a fraction f of background with the recorded asymmetry A_bkg,

`A = (A_raw - A_det - (1 - f) A_tag - f A_bkg) / ((1 - f) D)`.

D and A_tag describe wrong labels in the signal. If a true + is labelled - with probability w+, and a true - is
labelled + with probability w-, then `D = 1 - w+ - w-` and `A_tag = w- - w+`. Only for w+ = w- = w is this `D = 1 - 2
w` and A_tag = 0. Calibrate w+ and w- separately. A production asymmetry A_prod acts on the true class, so the formula
returns A + A_prod: subtract A_prod from its result and not from A_raw.

- **An offset** (A_det, A_tag, A_bkg) shifts the result by an amount that does not depend on A. It can fake an
  asymmetry.
- **A scale** (D) multiplies the result once the offsets are subtracted: its error is A times the relative error, so
  it vanishes for A = 0. It cannot fake an asymmetry, and it leaves a test of A = 0 unchanged. An error of w+ or w-
  alone changes both D and A_tag.
- **The background fraction** is a scale only for A_bkg = A_tag = 0. In general `dA/df = (A D + A_tag - A_bkg) / ((1 -
  f) D)`, which is not zero for A = 0: an error of f then also acts as an offset, fully correlated with its effect on
  the scale. Vary f in the whole formula.
- Quote the two separately. Between bins an error of A_det is a common shift of A_raw; it is a common shift of A only
  if (1 - f) D is the same in all bins. A scale error is proportional to A. Both are fully correlated if one
  calibration serves all bins, but the scale error changes sign where A does: the model `full` is then wrong
  ([correlation models](systematics.md#a-correlation-model-for-each-source), "Asymmetry").
- **Asymmetries that should be zero** look for offsets: a control channel without the effect, randomly assigned
  labels, a reversed field, side-band events. Each sees only the offsets that it shares with the signal: same
  particles, momenta and trigger. Randomly assigned labels test the code, not the detector. As a check, such a test
  follows the rules of the [null tests](analysis-validation.md#null-tests). If the control channel is used to measure
  A_det, it is a correction: its value is subtracted and its error enters, whether or not it is compatible with zero.
- **Average over the reversal.** The mean of the two field polarities, each with the same weight, cancels an offset
  that changes sign with the field. One that does not change sign stays.

Worked examples (synthetic):

- A scale error of 0.02% moves a mass of 5 GeV by 1.0 MeV if the decay products are light. If the parent is at rest
  and each of two products carries 45% of its mass, it moves by 0.19 MeV.
- An efficiency that falls by 1% of its value at t = 0 per lifetime (b tau = -0.01) makes a fitted lifetime 1.0% too
  short.
- A_raw = 0.0300, A_det = 0.0100 +- 0.0010, D = 0.50 +- 0.01, equal wrong labels and no background give A = 0.0400,
  with 0.0020 from the offset and 0.0008 from the scale. For A = 0 the offset error would still be 0.0020, the scale
  error 0.
- No asymmetry at all (A = 0), D = 0.50, f = 0.20 and A_bkg = 0.05: the analysis that assumes f = 0.25 finds A =
  -0.0067.
- No asymmetry at all (A = 0), w+ = 0.24 and w- = 0.26: the analysis that uses D = 0.50 and leaves A_tag out finds A =
  0.040.
- A = 0.04, a production asymmetry A_prod = 0.01, w+ = w- = 0.25: A_raw = 0.025. Subtracting A_prod from A_raw gives A
  = 0.030, subtracting it from the result of the formula gives 0.040.

<!-- example: published parameter measurements -->
- LHCb b-hadron masses ([arXiv:1112.4896](https://arxiv.org/abs/1112.4896)): the momentum scale is calibrated with
  J/psi -> mu mu and tested with five other two-body decays, all within 0.02% (Sec. 1, Fig. 2). This scale is the
  largest systematic uncertainty, 0.30 of 0.33 MeV for the B+ (Table 2). In mass differences it is at most 0.08 MeV;
  the energy-loss correction, 0.10 MeV for the B+, is the largest one in the B0 (to J/psi K*0) - B+ difference (Tables
  2 and 3). Neglecting photon radiation in the fit lowers the B+ mass by 0.14 MeV (Sec. 3).
- LHCb b-hadron lifetimes ([arXiv:1402.2554](https://arxiv.org/abs/1402.2554)): the track finding in the vertex
  detector makes the largest dependence of the efficiency on the decay time (Sec. 4.1). It is measured on a control
  sample of data; the corrected fits are tested on simulation (Sec. 6). The length scale adds 0.02%.
- LHCb Bs oscillation frequency ([arXiv:1304.4741](https://arxiv.org/abs/1304.4741)): 0.004 of 0.006 per ps come from
  the length scale and as much from the momentum scale (Table 2). The fitted value was shifted by an unknown amount
  until the analysis was final (Sec. 3). The resolution of 44 fs would damp an oscillation of 17.768 per ps to 0.74 of
  its amplitude (computed here).
- LHCb semileptonic asymmetry of the Bs ([arXiv:1605.09768](https://arxiv.org/abs/1605.09768)): Eq. 3 has the form
  above with a factor 2 for the mixing. Table 1 lists the offsets and the factor 2 / (1 - f) = 2.45 +- 0.18
  separately. The two field polarities are averaged with equal weight.
- LHCb sin(2 beta) ([arXiv:1503.07089](https://arxiv.org/abs/1503.07089)): the largest systematic uncertainty, 0.018,
  is a possible tag asymmetry of the background; the tagging calibration adds 0.006 (p. 6).
<!-- /example -->

## Combinations

Prefer joint likelihoods when available, with nonoverlapping events and compatible nuisance definitions. When only estimates and covariance are available, BLUE under linear Gaussian assumptions uses `w=V_inverse*1/(1^T*V_inverse*1)`. Check conditioning, positive semidefiniteness, and correlation sources. Negative BLUE weights alone are not evidence of an error. Relative (multiplicative) errors scaled with the measured values bias BLUE low (Peelle's Pertinent Puzzle): iterate with the errors rescaled to the combined value; hep-statistics has the diagnostics (`covariance_fit.py`, [core statistics guide](../../hep-statistics/references/core-stats-guide.md)).

Deliver edges, central values, statistical/systematic/total covariance, fiducial definitions, units, response conventions, regularization settings, and machine-readable tables. Explain whether covariance components can be added directly.
