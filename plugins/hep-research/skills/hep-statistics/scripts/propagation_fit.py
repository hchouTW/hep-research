#!/usr/bin/env python3
"""Multi-dataset propagation fit through a cr-provider/1 provider (cr-propagation C2). Needs NumPy and SciPy.

One fit of cosmic-ray transport parameters to several datasets at once. Predictions come only from a provider listed
in the registry the caller passes in (core/provider; --provider-registry), evaluated as a subprocess and cached; the fit
never computes a propagation itself. Every dataset is a dataset-record artifact: its values, bins and uncertainty
components are read from it, its covariance is assembled from the components (covariance_fit.data_covariance; a
dataset without one stops the fit with status incomplete, exit 3, never a diagonal matrix, R7), and the provider's
prediction at the start point is gated against it (contracts/comparison/gate.py) before anything is fitted (R5);
the parameters sent to the provider are passed to the gate as conditions, and every other parameter_point key (for
example a cross-section set) must be stated in gate_plan.measurement_conditions.

Bin semantics are checked first, explicitly, on both sides: a ratio is the P2 quantity (ratio of the bin-integrated
numerator and denominator) when declared bin-integrated, or bin-averaged with a convention stating the ratio of
bin-integrated fluxes (as the USINE provider does), and has no binning convention of its own; otherwise its
bin_semantics and every binning convention (a convention key containing "bin") must be the same on both sides. A
provider that returns bin averages of the ratio (for example averaged in ln(E/n) under a profile convention) is never
fitted to P2 data, nor a P2 provider to such data: refused (exit 1), because a ratio-only provider has no primary
spectra to convert with. Parameter_point keys that only record how the provider ran a point (run_record_keys, for
example a run name and the code's substitutions) are kept in the gate record and not compared.

Model (one shared LIS for all datasets; the provider's components carry the cross-section structure):
  mu_d(theta, nu) = sum_c m_c(nu) comp_{d,c}(theta),
theta the transport parameters (canonical names of the provider domain, fitted in ln p on a log axis or p), comp the
provider's components of dataset d (one per production channel for a decomposable provider), m_c a multiplier acting
on channel c: a production-cross-section norm (P15, kind production-norm, prior about 10%) or a parent source
abundance (P14, kind parent-abundance, free or with a prior). At most one multiplier per channel (two would be exactly
degenerate). Norm-type changes are applied after propagation, as P5 allows; an inelastic norm or energy scale and a
production slope need a provider parameter or energy-basis components and are refused for a provider without them.
-2 ln L = sum_d r_d^T C_d^-1 r_d + sum_n ((nu_n - aux_n) / sigma_n)^2, r_d = y_d - mu_d. The multipliers enter
linearly, so they are profiled exactly (linear least squares, bounded to NU_BOUNDS) at every theta. A provider that
is not decomposable (for example one USINE run per point) gives one pseudo-component, its prediction; multipliers are
then refused (reason not-decomposable). A transport block (contracts ext_theory_spec transport) given under
"transport" is sent with every request, so every family shares it.
A provider with numerical noise (for example tables printed with 6 significant digits) needs difference steps well
above it: parameters.<name>.step is the step in the fit coordinate used for the Jacobian, the Fisher matrix and the
convergence verdict (default: the optimizer's own steps and 1e-4 x max(1, |t|)).
Noise-aware convergence (optimizer.noise, opt-in; K1, rule fixed in VALIDATION.md CRPROP-K1): the noise floor
sigma_noise of -2 ln L at the best fit is measured (residual scatter of a quadratic fitted to -ln L at 5 points spaced
0.02 conditional sigma along each interior coordinate, 4 evaluations per coordinate within max_evaluations) or
declared, and recorded under the fit's "noise"; the verdict's, the Fisher matrix's and later restarts' difference steps
become h_i = a / sqrt(F_ii), a = clip(2 sqrt(sigma_f V), 0.1, 1) (sigma_f = sigma_noise / 2, V the sum of the variance
inflation factors of the least-squares Fisher matrix F), and the fit converges when EDM <= max(1e-5, 0.5 sigma_noise)
with the other fit_diagnostics conditions unchanged. Without optimizer.noise the verdict is exactly the 1e-5 one.
With polish_steps, a polished point with a higher -ln L than the optimizer's is discarded and the optimizer's point is
judged. An unconverged fit has reason not-converged (restart-cap when restarts were allowed and all were used); a run
with no converged fit writes no statistical-result.
Solar modulation: a dataset with a "period" asks for phi_<period>_gv, applied per isotope with its Z and A before
the isotopes are summed and ratios formed (P4, P17), on exactly one of two paths, never both. Provider-side: the
provider's declaration carries a modulation block listing phi_<period>_gv (contracts 3.15.0: the declared, checked
exception to "providers never modulate", for a provider that modulates each isotope in its own run and passed the
conformance gate of tools/provider_registry.py --conformance, as the USINE provider does with USINE's SolMod0DFF; F1,
K2); phi_<period>_gv is then a provider parameter and each request carries only the phi of its datasets' periods.
Fit-side (cr-flux-fits G1): the provider serves the want item isotopic-lis; each request carries no modulation
parameter and wants lis and isotopic-lis, and the fit modulates every isotope of the provider's unmodulated isotopic
LIS through the modulation model tool contract (contracts/tool_contracts/solar_modulation_models.json since M1; G1
called the force-field contract, and the library's force-field model is that script's force field, so force-field
results are unchanged; called as a subprocess per isotope table and potential with all its E_k/n nodes since N2,
escalation 65, per node before, with equal values, --lis-table),
integrates each isotope over the bins (on the axis rigidity over
the bin's E_k/n interval for its own Z and A), sums the numerator and the denominator isotopes and forms the ratio
(for a flux, the sum, over the bin width when bin-averaged); a ratio is never modulated. The provider's own
unmodulated values must equal the fit's unmodulated sums of its tables within its numerical_tolerance (reason
isotopic-lis-inconsistent otherwise). phi_<period>_gv is then a parameter of the fit, with the provider's declared range
if it has one, else modulation.bounds; fit-side modulation serves the axes ekn and rigidity, gives one modulated
prediction per dataset (no channel components, so no multipliers) and never falls back to provider-side modulation
(a result without isotopic_lis: exit 1, reason modulation-needs-isotopic-lis). The path: modulation.by "fit" or
"provider"; by default provider-side when the provider's declared modulation covers every period (as before G1),
else fit-side when the provider serves isotopic-lis, else refused (exit 1, reason modulation-needs-isotopic-lis).
Fit-side models (M1, modulation.model; default force-field): force-field (phi_<period>_gv); energy-dependent-ff (Corti
et al. 2016 Eq. 7: corti_phi_low_<period>_gv, corti_phi_high_<period>_gv); cholis2016 (Cholis et al. 2016 Eq. 12: the
global phi0_gv, phi1_gv, R0_mod_gv, with each period's |B| in nT, tilt in degrees and polarity A in
modulation.heliosphere.<period> {"b_tot_nt", "tilt_deg", "polarity"}, for example from the tool's inputs operation);
cholis2016-per-period (phi_<period>_gv, the drift amplitude cholis_drift_<period>_<s>_gv of the sign s with qA < 0 in
that period, and R0_mod_gv; modulation.heliosphere.<period> {"polarity"}). The Cholis models need
modulation.rigidity_side, toa or lis (where R and beta are read: the paper does not say, a P25 model alternative,
recorded with every result). A period's drift amplitude exists only when one of its terms has the drifting sign;
without any term with qA < 0, phi1_gv (cholis2016) and R0_mod_gv must be fixed (exit 1, reason
modulation-parameter-unconstrained). The result's modulation.validity counts the nodes read below R0 at each fit's
best point (reported, not refused) and lists the isotopes outside the model's validated species (energy-dependent-ff:
the proton only). Every fit-side parameter other than a provider-declared phi needs modulation.bounds (R0_mod_gv with
min > 0). A charge-dependent model (cholis2016,
cholis2016-per-period, declared charge_dependent by the tool) needs the charge_sign of every term of every dataset with
a period (exit 1, reason charge-sign-missing) and serves a flux or a ratio (a fraction: charge-sign-unsupported); a
model other than the force field needs modulation.by "fit".
Either way the modulation parameters must be fitted or fixed, and the result records the path, the model and the
implementation
("modulation"; fit-side also the tool calls and the largest unmodulated deviation per dataset). The fit never
modulates a modulated prediction again: a top-of-atmosphere prediction for a dataset the fit did not ask the provider
to modulate, or any top-of-atmosphere prediction on the fit-side path, is refused (exit 1, reason double-modulation).
Periods and charge sign (cr-flux-fits G3): a dataset's period is a time label only, checked by the period grammar of
core/provider/periods.py before either modulation path (provider-side or fit-side) is chosen: a Bartels rotation
br<NNNN>, a year, a year range YYYY_YYYY, a date range YYYY_MM[_DD]_to_YYYY_MM[_DD], or p<N> for a dataset with
status synthetic; anything else (2013_pos, 2013pos, 2013_plus) is refused (exit 1, reason invalid-period). The charge
sign of each charged term goes in the dataset entry's optional charge_sign (one of pos, neg for a flux, one per term
for a ratio or a fraction), recorded in the result; a model that depends on it requires it (M1). When the provider's
declaration uses the G3 fields (quantity, axis, level or the want item isotopic-lis), bin_semantics must be given on
both sides, the dataset's and the prediction's (exit 1, reason bin-semantics-missing), and then compared as above.
Parameter priors (F1): parameters.<name>.prior {"mean", "sigma"} adds ((p - mean) / sigma)^2 in the parameter's own
units to -2 ln L of the provider fits and profile intervals (for example a modulation potential or a provider
cross-section parameter with an external constraint); the Fisher matrix and the dof count them. Response-model
studies (toys, family calibration, posterior) do not carry them and are refused (parameter-priors-not-supported).

Model families are declarative: {"name", "free": [...], "fixed": {...}}. A family whose parameters are outside the
provider's domain (for example BIG or SLIM with V_A_kms or R_break_gv for a closed form without them) is listed as not
expressible, with the names, never dropped. Each expressible family is fitted (scipy least_squares in the fit
coordinates, bounded by the provider domain); convergence is judged by core/stats/fit_diagnostics.py (newton_fit
verdict on the profiled -ln L; a coordinate on a domain bound is checked with boundary_kkt instead); an unconverged fit
is restarted from a perturbed start at most 5 times (reason restart-cap). Exactly flat directions (Fisher screen of
degeneracy.py) are held at their best fit for the verdict: a position along them is not a measurement. Degeneracies:
Fisher screen and, on request, profile scans by degeneracy.py (object form; only profile-scan entries carry a
valid_range and go to the fit-derived theory-spec).

Toys, family calibration and posteriors would need far more provider evaluations than the campaign budget allows, so
they use a response model: a tensor Chebyshev interpolation of the provider components (in ln of the component when
it is positive) on a box of +-k sigma around the expansion point, built from provider evaluations at the nodes (1 to
3 coordinates), or with kind "polynomial" a total-degree Chebyshev polynomial fitted to provider evaluations at
scrambled Sobol design points (1 to 6 coordinates, at least twice as many points as terms), and refused unless its largest error at random provider points in the box is below tolerance_sigma of the data sigma in
every bin. Its per-bin error enters the toy and posterior covariance as an uncorrelated component (P10); a fit that
leaves the box is a failed toy, a chain step outside it is rejected and counted. The reported fits never use it.
Kind "provider" uses no response model: toys and families evaluate the provider itself (meant for a provider that is
already a validated emulator, whose error the caller adds to the data covariance, P10); a point it refuses as out of
its domain fails that toy.
Emulator error (hep-statistics DOM-4, P10): an emulator served as a provider is never treated as exact when
emulator_error is declared. "provider" adds the numerical uncertainty components of the provider's prediction at the
start point (the emulator provider's principal components, fully correlated, and its dropped part, uncorrelated) to
each dataset covariance, then reads them again at the best fit of the first converged family: when the added sigma
moved by more than 10% in any bin (EMULATOR_RECHECK_TOLERANCE) the covariance is rebuilt there and every family is
fitted once more (never a loop); emulator_error.best_fit_check records both readings, the change and the change after
the refit, with a warning if it is still above the tolerance. "accuracy-bound" adds fraction x the data sigma per bin,
uncorrelated (an approximation: a maximum bound used as an uncorrelated 1-sigma error; emulator-pbar's 0.1 bounds
only its background part, its dark-matter part is bounded by 5% relative and the pbar flux, with sigma_data null, is
not judged). "datasets" records that the caller's dataset covariance already holds it. The covariance then serves
every fit, interval, toy and posterior, and is added again to every covariance alternative; the result and
statistical-result.json (extension.emulator_error) record emulator_error with the added sigma per bin and its
warnings. entered is a boolean (the fit added the error) and state says why: added, not-declared, stated-by-caller,
pending (record mode). Without the key, a provider listed in core/simulator_inference/engine.py EMULATOR_PROVIDERS
(emulator, emulator-pbar) is fitted as before, with a warning and entered false (its supported_sources are advisory). "provider"
with a prediction that carries no numerical component is refused (exit 1, reason emulator-error-missing); a component
or fraction the engine cannot use is refused with emulator-error-invalid. The helpers are the engine's
prediction_error_covariance and accuracy_bound_covariance (core/simulator_inference/engine.py, R3).
Engine closure (hep-statistics R3b, Part B section 4 R3; opt-in engine_closure): the closure test G8 of one family
through the simulator-inference engine's closure_study (core.simcal.closure: Holm over the bias at the interior point
and the undercoverage at both points, alpha 0.05; level standard 68% only, full also 95%). sigma_design is the Fisher
sigma at the truth; the interior point is the truth moved >= 2 sigma_design inside every domain bound, the boundary
point lies 0.5 sigma_design inside the lower domain bound of parameter "boundary" (default the first). Per point a
response model (response_model, the error in the covariance, P10) around it, N_c = core.simcal.closure.n_c pseudo-data
sets (this script's toy generator at the point, seeds toy_seed(seed, i) and toy_seed(seed, 10^6 + i)), each fitted
from the point; per parameter the profile delta chi2 at the true value against the chi2_1 quantiles at 0.68 and 0.95
covers. A pseudo-data set whose fit fails is replaced (the ratio test of section 7.3 counts it; its reason, fit:<why>
or profile:<parameter>:<why>, is counted in ensembles.<point>.not_converged_reasons). The record engine_closure holds
the G8 decision; G8 failed or incomplete makes the run failed (reason closure-failed); statistical-result.json carries
its seed (seeds.engine_closure) and outcome (extension.engine_closure). Nuisance multipliers are profiled at their aux
values; parameter priors are refused. Scope: the response model is centred on each injection point and every fit
starts there, so this tests the engine's closure path (the estimator and its intervals on the response model), not
the start values, restarts or best-fit-centred box of a production fit; a fine response model (error ~1e-5 sigma)
leaves the emulator-error component negligible.
For the family calibration, layout "union" (default) builds one model on the box spanning every family's best fit
+- k sigma; layout "joint" the same box with k times the largest sigma of any family around every best fit (so a
family's fit to another's null, which sits near that family's best fit, has its margin without a rebuild); layout
"per-center" builds one model per best fit (+- k times the largest sigma), each validated on its own, and fits each
family to a null family's toys with the model whose box holds that family's fit to the null (the error component
recorded is the largest of the models'). Per-center boxes suit families whose fits to each other's toys stay near
their best fits; a parameter that is not identifiable under another family's null (V_A near 0 under SLIM toys) spreads
those fits beyond the box, which then fail as toys.
A parameter declared parameters.<name>.enters_squared (the prediction depends on it only through its square, as B/C on
V_A; linear axis, provider domain from 0) makes the toy and family fits that fail in p (unconstrained fits; not
converged, or a point refused as out of the provider domain) use their remaining restarts in w = p^2 on [0, max^2],
the first from the failed point, with difference step h x max (L1, VALIDATION.md CRPROP-L1): near p = 0 the Jacobian
column in p vanishes, in w it does not, and boundary_kkt at w = 0 tests a non-zero derivative. A fit that converges in
p is unchanged; the main fits, profile intervals and posterior never use w. Toy rows record square_retry.
- toys: declared with core/stats/toy_ensemble.py (EnsembleSpec, toy_seed, coverage); plug-in at a true point, the
  auxiliary values of the priors redrawn per toy; covered when the profile delta chi2 at the true value is <= 1
  (Wilks); for a parameter on a bound the critical value is calibrated with the toys (its 68.27% quantile), as in
  covariance_fit.py break-scan. Tested quantities: parameters and "flattest", the Fisher eigen-direction with the
  smallest eigenvalue in the fit coordinates. An unconverged toy is failed; the study stops once more than 2% of the
  toys failed (status failed). Coverage tolerance: z_m sqrt(p(1-p)/n), z_m = Phi^-1(1 - 0.0027/(2m)) for m tested
  quantities (Bonferroni at the familywise 3-sigma level); the uncorrected 3-sigma verdict is reported too.
- families: delta chi2 of each family against the best one, calibrated with toys generated from that family's best
  fit (no Wilks: families need not be nested, and a parameter undefined under the null is the Davies case); a family
  survives when the toy p-value is >= alpha.
- posterior: random-walk Metropolis in the fit coordinates (flat priors in the box, Gaussian priors of the
  multipliers), at most 2e5 steps per chain; bayes_diagnostics.py diagnose; no interval unless R-hat <= 1.01 and bulk
  and tail ESS >= 400 (status unvalidated).
- covariance alternatives (P9): the covariance of one dataset rebuilt by build_covariance.py's build with one source's
  correlation length set to each value of "lengths"; each is a separate fit, reported side by side, never combined.

Input (fit --input CONFIG.json; relative paths are read from the config's folder):
 {"provider": {"id", "version"},
  "datasets": [{"name", "measurement": "record.json" | {dataset-record}, "observable": "B/C", "period": optional,
                "charge_sign": optional ("pos" | "neg" for a flux, a list with one per term for a ratio or fraction)}],
  "gate_plan": {"measurement_conditions", "mappings", "transformations"} (optional, contracts/comparison/gate.py),
  "parameters": {name: {"start": x, "scale": "log" | "linear", "step": optional,
                        "prior": {"mean": m, "sigma": s} optional, "enters_squared": false}}, "fixed": {name: value},
  "nuisances": [{"name", "kind": "production-norm" | "parent-abundance", "channel": "C->B" | "parent": "O",
                 "prior_sigma": 0.1 | null, "aux": 1.0}
                | {"name": "rigidity_scale", "kind": "rigidity-scale", "widths_tv": {dataset name: w in TV^-1},
                   "tabulated": {dataset name: the measurement's own dataset record with its rigidity_scale column}}
                  (cr-flux-fits N2 step 4, escalation 58: one standardised shift nu, prior N(0, 1), shared by every
                  dataset it names; dataset d is read at 1/R_true = 1/R_meas + nu w_d, to first order a bin moves by
                  -(g + k) nu w_d R~ (g the local d ln mu / d ln R of the prediction, k 2 for a flux, 0 for a
                  ratio, R~ the bin's geometric centre); rigidity-axis datasets only. Escalation 60: the part of
                  the tabulated rigidity_scale column the shift does not carry, sqrt(max(tab^2 - shift^2, 0)) at the
                  data, is restored to that dataset's covariance as one fully correlated block; the dataset's own
                  covariance must leave rigidity_scale out (an H2 @no-rigidity-scale member), which is checked)],
  "families": [{"name", "free": [...], "fixed": {...}}]   (default: one family, every parameter free),
  "optimizer": {"max_iterations": 100, "max_restarts": 5, "seed": 0, "polish_steps": 0 (F1: Newton steps of the
                verdict before judging the provider fit),
                "noise": {"mode": "measure", "max_evaluations": 40} | {"mode": "declared", "sigma_m2lnl": s}
                (optional, K1: noise-aware convergence for a provider with numerical noise)},
  "degeneracy_scan": {"family", <degeneracy.py scan keys>}, "theory_spec": "base-theory-spec.json",
  "intervals": [names]   (profile delta chi2 = 1 intervals with the provider; an end on a domain bound is kind "bound"),
  "covariance_alternatives": {"family", "dataset", "model": {build_covariance sources}, "source", "lengths": [...]},
  "response_model": {"kind": "tensor" | "polynomial" | "provider", "nodes": 7, "degree": 4, "design_points": 128,
                     "half_width_sigma": 5, "validation_points": 12, "tolerance_sigma": 0.02,
                     "layout": "union" | "joint" | "per-center"},
  "provider_requests": "per-dataset" (default) | "per-point" (one request and one provider run per point for every
                       dataset; distinct observable ids, a provider that is not decomposable),
  "modulation": {"by": "fit" | "provider", "bounds": {"phi_<period>_gv": [min, max]}, "model": "force-field",
                 "heliosphere": {period: {"b_tot_nt", "tilt_deg", "polarity"}}, "rigidity_side": "toa" | "lis",
                 "force_field_nodes": "lis" (default) | "moving" (N2, escalation 68: fit-side force field C1 in phi)}
                (optional, cr-flux-fits G1: the
                modulation path; bounds in GV for a fit-side parameter the provider declares no range for; M1: the
                fit-side model and the heliospheric inputs per period of a model that takes them),
  "transport": {transport block} | "transport.json", "run_record_keys": [parameter_point keys],
  "computational_runs": "folder holding the provider's computational-run artifacts" (optional),
  "toys": {"family", "n", "seed", "truth": {name: value}, "test": [names | "flattest"]},
  "family_toys": {"n", "seed", "alpha": 0.05}, "posterior": {"family", "chains": 4, "steps", "seed"},
  "emulator_error": {"from": "provider" | "accuracy-bound" | "datasets", "fraction": f (accuracy-bound)} (optional,
                    DOM-4: how an emulator provider's error enters the likelihood, below),
  "engine_closure": {"family", "truth": {name: value}, "boundary": name, "level": "standard" | "full", "seed",
                     "max_iterations"} (optional, R3b: the closure test G8 through the engine, below)}
Output: one JSON object on stdout (status, fits, families, degeneracies, toys and family toys with their per-toy rows,
posterior, provider_evaluations with the provider's evaluation record of every result used and, with
computational_runs, each computational-run reference resolved with the tool versions it names, ...);
with --out DIR also result.json, statistical-result.json and, when a base theory-spec is given, theory-spec.json (both
validated with contracts/validate.py; the toy seeds are in extension.seeds and coverage.seed). Labels of the data and of the provider (synthetic, unvalidated, user-supplied,
outside-validated-range) carry to the result.

Spline LIS (cr-flux-fits N1, P16; subcommand spline-lis, no provider): the LIS of each species is a natural cubic
spline of ln J (flux per GV) in ln R through knots lis_<s>_knot_<k> (the knot count is a model alternative), never
extrapolated (reason lis-range); every dataset with a period is modulated fit-side by the force field re-implemented in
process, checked against solar_modulation_force_field.py to 1e-10 (E' = E + Z phi on the nucleus' total kinetic
energy, Z and A of the species' nuclide; M1's modulation switch does not reach this path), and a dataset marked
unmodulated (a Voyager 1 record from outside the heliosphere, the anchor) is compared
with the LIS itself; bins are integrated over R with Gauss-Legendre nodes in ln R fixed at load time (no file access
per evaluation). The covariance of each dataset is the sum of its components, each given a correlation
(uncorrelated or fully-correlated) in the configuration; none is assumed (exit 3). With "closure" (status synthetic)
it runs a toy study: the data become the truth prediction, the components keep their relative size, toys are drawn
from that covariance (toy_seed per index; first and n select a chunk), each is fitted from the truth and its
estimates and errors are reported. A dataset whose record species is an element (hydrogen, helium, ...), not one
nuclide, is fitted with the species' single-nuclide LIS: the result then carries the label
single-nuclide-approximation and lists each such dataset under "approximations" (no isotopic split here).
Configuration: {"lis": {"form": "spline", "species": {s: {"z", "a",
"knots_gv": [...]}}}, "datasets": [{"name", "measurement", "payload_path": optional, "species", "period" |
"unmodulated": true, "covariance": {component: correlation}, "range": [lo, hi] optional}], "modulation":
{"bounds": {"phi_<period>_gv": [min, max]}}, "fixed": {name: value}, "optimizer": {"start": {...},
"max_evaluations"}, "closure": {"truth", "n", "seed", "first"}, "status"}.

Break-presence toys (cr-flux-fits N2-2; subcommand break-toys; rule in VALIDATION.md CRFLUX-N2): at a stated null point
of a fit that fixes a break slope at 0 (the null fit's configuration, named by "fit"), fixed break templates (the
slope set to each of break.slopes at each of break.positions_gv; one provider point each) are projected off the null
fit's linear design (the whitened Jacobian of its free coordinates by central differences with jacobian_steps, the
null fit's Fisher points, and the multiplier design with its prior rows); each template has its own amplitude >= 0;
T = max over the templates of max(0, z)^2 (Davies: the break position is not identified under the null). Toys: e ~
N(0, I) in the whitened space, n >= 1000 (default 10000) with numpy default_rng(seed); p = (1 + #{T_i >= T_obs}) / (n
+ 1); T_obs from the profiled residual at the point. A stated observed_fit_delta (a refitted Delta -2 ln L) gets its
toy p-value as a cross-check. Record mode stops at break-templates, then break-jacobian. A template in the span of
the null design (for example the slope -> 0 limit of a smooth break) is refused (break-template-degenerate).
Configuration: {"fit", "family", "point_coordinates": {name: fit coordinate}, "jacobian_steps": {name: step},
"break": {"slope", "position", "slopes", "positions_gv"}, "toys": {"n", "seed"}, "observed_fit_delta": {"value",
"jitter"}}.

Usage:
  python3 propagation_fit.py fit --input CONFIG.json --provider-registry REGISTRY.json [--cache-dir DIR]
      [--out DIR] [--max-evaluations 2000] [--allow-outside-validated-range] [--modulation-cache DIR]
  python3 propagation_fit.py spline-lis --input CONFIG.json [--out RESULT.json]
  python3 propagation_fit.py break-toys --input TOYS.json --provider-registry REGISTRY.json [--cache-dir DIR]
      [--out RESULT.json] [--modulation-cache DIR] [--record-missing FILE]
The registry comes from tools/provider_registry.py --write; the cache (core/provider) keeps provider results between
runs; --modulation-cache keeps the fit-side force-field tables between runs (escalation 69; same values);
--max-evaluations caps the provider point evaluations of the run (status failed, reason evaluation-budget).
Exit codes: 0 done; 1 refused or failed (gate, bin semantics, out-of-domain start, restart cap, toy-failure threshold,
response model above tolerance, evaluation budget, modulation without isotopic LIS, double modulation, fit-side
modulation failures: isotopic-lis-range, isotopic-lis-inconsistent, fit-side-axis, modulation-tool-failed,
charge-sign-missing, charge-sign-unsupported, modulation-parameter-unconstrained, emulator-error-missing,
emulator-error-invalid, closure-failed, closure-input, flat-direction-in-closure); 2 bad input or NumPy/SciPy
missing; 3 incomplete (a dataset covariance is missing). Output JSON labelled [General method].
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import copy
import json
import math
import os
import re
import sys
import warnings
from datetime import date
from pathlib import Path

try:  # --help works without them; main() refuses to run without them
    import numpy as np
    from scipy import optimize
    from scipy.stats import chi2 as chi2_dist
    from scipy.stats import norm as norm_dist
except ImportError:  # pragma: no cover
    np = optimize = chi2_dist = norm_dist = None  # type: ignore[assignment]

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core.simulator_inference import engine as _engine  # noqa: E402  (response models; NumPy imported there in a try)

LABEL = "[General method]"
MAX_RESTARTS = 5            # restarts per optimization (r3 C2 loop limit)
TOY_FAILURE_LIMIT = 0.02    # stop a toy study once more than this fraction of its toys failed
MAX_CHAIN_STEPS = 200_000   # steps per chain
RHAT_MAX, ESS_MIN = 1.01, 400
MAX_OUTSIDE_FRACTION = 1e-3  # proposals outside the response box above which a posterior is not reported
MARGIN_TOL = 0.02           # joint and per-center layouts: a margin short by this fraction of a half-width still holds
FAMILYWISE_ALPHA = 0.0027   # two-sided 3-sigma
NOMINAL = 0.6827
EDM_TOL_BASE = 1e-5         # core/stats/fit_diagnostics.py EDM_TOL (checked equal in the tests); never loosened
EXACT_FLAT = 1e-8           # eigenvalue ratio of an exactly flat direction (held for the convergence verdict)
NU_BOUNDS = (1e-3, 10.0)    # multipliers of components
# noise-aware convergence (optimizer.noise, K1; VALIDATION.md CRPROP-K1): EDM <= max(EDM_TOL, k x sigma of -2 ln L)
NOISE_EDM_FACTOR = 0.5      # k: the EDM may not exceed the noise of one -ln L evaluation
NOISE_STENCIL = 0.02        # stencil spacing of the noise measurement, in conditional sigma (1 / sqrt(F_ii))
NOISE_STEP_RANGE = (0.1, 1.0)   # the step factor a of the verdict's differences, in conditional sigma
NOISE_BUDGET = 40           # default per-fit evaluation budget of the noise measurement (4 per coordinate)
# staged Levenberg-Marquardt start search (optimizer.search 'staged-lm'; N2, escalation 66, VALIDATION.md CRFLUX-N2)
SEARCH_DAMPING_START = 1e-3           # Marquardt damping lambda of the first trial: (A + lambda diag(A)) step = -g
SEARCH_DAMPING_DOWN, SEARCH_DAMPING_UP = 0.1, 10.0   # lambda after an accepted / a rejected trial
SEARCH_DAMPING_RANGE = (1e-7, 1e7)
SEARCH_STOP_DECREASE = 0.1         # stop: the Gauss-Newton predicted decrease of -2 ln L, g^T A^-1 g, at or below this
SEARCH_MAX_REJECTIONS = 6       # stop (failed): this many trials rejected in a row
SEARCH_MAX_STAGES = 20          # cap on search stages (escalation 66: at most 20, about 200 provider points)
AXES = {"kinetic_energy_per_nucleon": ("ekn", "GeV/n"), "rigidity": ("rigidity", "GV"), "energy": ("energy", "GeV")}
SUPPORTED_NUISANCES = ("production-norm", "parent-abundance", "rigidity-scale")
RIGIDITY_SCALE = "rigidity-scale"   # N2 step 4: an additive shift of the measured rigidity, not a component multiplier
RIGIDITY_SHIFT_BOUNDS = (-10.0, 10.0)   # the standardised rigidity shift nu (prior N(0, 1)), in prior sigmas
# k of -(g + k) nu w R~: a flux carries the factor dR_true/dR_meas; a ratio or fraction of fluxes on one rigidity loses it
RIGIDITY_SHIFT_JACOBIAN = {"flux": 2.0, "differential-flux": 2.0, "ratio": 0.0, "fraction": 0.0}
REFUSED_NUISANCES = {"inelastic-norm": "an inelastic cross-section change needs a new propagation (P5)",
                     "inelastic-scale": "an inelastic cross-section change needs a new propagation (P5)",
                     "production-slope": "an energy-dependent production change needs energy-basis components or a "
                                         "new propagation (P5)"}
CONFIG_KEYS = {"provider", "datasets", "gate_plan", "parameters", "fixed", "nuisances", "families", "optimizer",
               "degeneracy_scan", "theory_spec", "covariance_alternatives", "response_model", "toys", "family_toys",
               "posterior", "intervals", "transport", "computational_runs", "run_record_keys", "provider_requests",
               "modulation", "emulator_error", "engine_closure"}
TOTAL_COMPONENT = "total"   # the one pseudo-component of a provider that is not decomposable
# fit-side isotopic modulation (cr-flux-fits G1): a modulation tool contract, called per isotope as a subprocess; since
# M1 the model library's contract (its force-field model calls the force-field script, so force-field results are
# unchanged; G1 called contracts/tool_contracts/solar_modulation_force_field.json directly)
MODULATION_TOOL_REL = "skills/hep-measurement/scripts/solar_modulation_models.py"
MODULATION_CONTRACT = "contracts/tool_contracts/solar_modulation_models.json"
FORCE_FIELD_MODEL = "force-field"
# fit-side force-field node scheme (modulation.force_field_nodes; N2, escalation 68, VALIDATION.md CRFLUX-N2):
# "lis" (default, G1's: TOA nodes at the LIS nodes, the LIS read between nodes at E_k/n + |Z| phi / A, C0 in phi) or
# "moving" (TOA nodes at E_LIS - |Z| phi / A, the LIS read at its own nodes, C1 in phi)
FORCE_FIELD_NODES = ("lis", "moving")
# on-disk cache of fit-side force-field tables across runs (fit --modulation-cache; N2, escalation 69): one file per
# tool call, keyed by everything its values depend on; an entry that does not verify is recomputed
MODULATION_CACHE_FORMAT = "fit-side-force-field-cache/1"
MODULATION_TOOL_SOURCES = ("skills/hep-measurement/scripts/solar_modulation_models.py",
                           "skills/hep-measurement/scripts/solar_modulation_force_field.py",
                           "core/kinematics/relativistic.py", "core/interpreter_guard.py", "core/constants")


def modulation_tool_digest() -> str:
    """sha256 of the modulation tool's code (the tool, its force field, the kinematics and constants it imports, the
    interpreter guard) and of the Python version: a changed tool misses every cached table."""
    import hashlib
    h = hashlib.sha256(sys.version.encode())
    for rel in MODULATION_TOOL_SOURCES:
        root = PLUGIN / rel
        for f in (sorted(root.rglob("*.py")) if root.is_dir() else [root]):
            h.update(str(f.relative_to(PLUGIN)).encode())
            h.update(f.read_bytes())
    return h.hexdigest()
# the heliospheric inputs per period (modulation.heliosphere) that each model of the library takes (M1)
HELIOSPHERE_INPUTS = {"cholis2016": ("b_tot_nt", "tilt_deg", "polarity"), "cholis2016-per-period": ("polarity",)}
HELIOSPHERE_FLAGS = {"b_tot_nt": "--field-strength", "tilt_deg": "--tilt-deg", "polarity": "--polarity",
                     "rigidity_side": "--rigidity-side"}   # tool options
RIGIDITY_SIDES = ("toa", "lis")   # where the Cholis models read R and beta (the tool's rigidity_side; P25 alternatives)
FIT_SIDE_AXES = ("ekn", "rigidity")
MODULATION_PATHS = ("fit", "provider")
ISOTOPIC_LIS_WANT = "isotopic-lis"   # core.provider.protocol.ISOTOPIC_LIS
# a ratio declared bin-averaged whose conventions state the ratio of bin-integrated fluxes is the P2 quantity
P2_STATEMENT = re.compile(r"ratio of (the )?bin-integrated", re.IGNORECASE)


class FitInputError(ValueError):
    """Unusable input (exit 2)."""


class FitRefused(RuntimeError):
    """A negative verdict (exit 1): the input or a result is refused, with a reason code."""

    def __init__(self, reason: str, detail: str):
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


class FitIncomplete(RuntimeError):
    """A needed input is missing (exit 3)."""

    def __init__(self, detail: str, missing):
        super().__init__(detail)
        self.missing = missing


class CacheIncomplete(RuntimeError):
    """Record mode (--record-missing, F1C): a stage needs provider results that are not in the cache; the requests
    are returned so that a batch campaign can evaluate them, and nothing was sent to the provider (exit 3)."""

    def __init__(self, stage: str, requests: list):
        super().__init__(f"stage {stage}: {len(requests)} provider point(s) not in the cache")
        self.stage, self.requests = stage, requests


# --------------------------------------------------------------------------- small helpers
def _num(x, what) -> float:
    if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x):
        raise FitInputError(f"{what} must be a finite number")
    return float(x)


def _int(x, what, lo, hi) -> int:
    if not isinstance(x, int) or isinstance(x, bool) or not lo <= x <= hi:
        raise FitInputError(f"{what} must be an integer in [{lo}, {hi}]")
    return x


def _keys(doc, allowed, what) -> dict:
    if not isinstance(doc, dict):
        raise FitInputError(f"{what} must be a JSON object")
    extra = sorted(set(doc) - set(allowed))
    if extra:
        raise FitInputError(f"{what}: unknown keys {extra}; allowed {sorted(allowed)}")
    return doc


def _load(ref, base: Path, what: str):
    if isinstance(ref, dict):
        return ref
    if not isinstance(ref, str):
        raise FitInputError(f"{what} must be a JSON object or a path")
    path = Path(ref) if Path(ref).is_absolute() else base / ref
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FitInputError(f"cannot read {what} {path}: {exc}") from None


def _to_fit(value: float, scale: str) -> float:
    return math.log(value) if scale == "log" else float(value)


def _natural(t: float, scale: str) -> float:
    return float(math.exp(t)) if scale == "log" else float(t)


def _r(x):
    return None if x is None else float(f"{float(x):.10g}")


# --------------------------------------------------------------------------- datasets
class Dataset:
    def __init__(self, name, record, observable, base: Path, period=None, charge_sign=None):
        from covariance_fit import CovFitIncomplete, CovFitInputError, data_covariance
        from core.provider.periods import check_charge_sign, period_label_problem
        self.name, self.record, self.observable, self.period = name, record, observable, period
        self.charge_sign = charge_sign
        if not isinstance(record, dict) or record.get("artifact_type") != "dataset-record":
            raise FitInputError(f"dataset {name}: the measurement must be a dataset-record artifact")
        ext = record.get("extension") or {}
        values = (ext.get("data") or {}).get("values")
        edges = (ext.get("data") or {}).get("edges")
        obs = ext.get("observable") or {}
        variables = obs.get("variables") or []
        if not isinstance(values, list) or not isinstance(edges, list) or len(edges) != len(values) + 1 or not values:
            raise FitInputError(f"dataset {name}: data.values and data.edges (one more edge than values) are required")
        if len(variables) != 1 or variables[0].get("name") not in AXES:
            raise FitInputError(f"dataset {name}: one binned variable, one of {sorted(AXES)}")
        self.axis, self.unit = AXES[variables[0]["name"]]
        if variables[0].get("unit") != self.unit:
            raise FitInputError(f"dataset {name}: variable unit {variables[0].get('unit')!r}, expected {self.unit}")
        self.y = np.asarray(values, dtype=float)
        self.edges = [float(e) for e in edges]
        if not np.all(np.isfinite(self.y)) or any(b <= a for a, b in zip(self.edges, self.edges[1:])):
            raise FitInputError(f"dataset {name}: finite values and increasing edges")
        self.bin_semantics = obs.get("bin_semantics")
        self.quantity = obs.get("quantity")
        self.conventions = obs.get("conventions") or {}
        self.labels = [s for s in (record.get("status") or []) if isinstance(s, str)]
        if period is not None:   # the period grammar (G3), before either modulation path is chosen
            why = period_label_problem(period, synthetic="synthetic" in self.labels)
            if why:
                raise FitRefused("invalid-period", f"dataset {name}: {why}")
        if charge_sign is not None:
            species = obs.get("species") if isinstance(obs.get("species"), list) else []
            why = check_charge_sign(charge_sign, obs.get("quantity"), len(species) or None)
            if why:
                raise FitInputError(f"dataset {name}: {why}")
        try:
            cov, self.cov_info = data_covariance(ext, base, len(self.y))
        except CovFitIncomplete as exc:
            raise FitIncomplete(f"dataset {name}: {exc}", [dict(m, dataset=name) for m in exc.missing]) from None
        except CovFitInputError as exc:
            raise FitInputError(f"dataset {name}: {exc}") from None
        self.set_covariance(cov)

    def set_covariance(self, cov) -> None:
        cov = np.asarray(cov, dtype=float)
        try:
            self.chol = np.linalg.cholesky(cov)
        except np.linalg.LinAlgError:
            raise FitRefused("covariance-not-positive-definite", f"dataset {self.name}: the covariance is not positive "
                             "definite; nothing is regularized") from None
        self.cov = cov
        self.sigma = np.sqrt(np.diag(cov))

    def observable_request(self) -> dict:
        return {"id": self.observable, "axis": self.axis, "unit": self.unit,
                "bins": [[a, b] for a, b in zip(self.edges, self.edges[1:])]}


# --------------------------------------------------------------------------- provider evaluations
class Evaluator:
    """Components per dataset at one transport point, through core/provider (memo plus the runner's disk cache)."""

    def __init__(self, runner, provider_id, version, datasets, fixed, max_evaluations, decomposable=True,
                 transport=None, per_point=False, fit_side=None, record=False):
        self.runner, self.provider_id, self.version = runner, provider_id, version
        # record mode (F1C): a point not in the runner's cache is never sent; its request is kept and NaN returned
        self.record = bool(record)
        self.missing: dict = {}
        if self.record and decomposable:
            raise FitInputError("--record-missing supports a provider that is not decomposable (one component per "
                                "dataset); the components of an unevaluated point are unknown otherwise")
        self.datasets, self.fixed, self.max_evaluations = datasets, dict(fixed), int(max_evaluations)
        self.decomposable, self.transport = bool(decomposable), transport
        # fit-side isotopic modulation (G1): the provider is asked for its unmodulated isotopic LIS without any
        # modulation parameter, and the fit modulates (FitSideModulation); its results are kept per provider point
        self.fit_side = fit_side
        self.raw: dict = {}
        if fit_side is not None:
            self.decomposable = False
        # provider_requests "per-point": one request names every dataset's observable (distinct ids), one run per point
        self.groups = [list(datasets)] if per_point else [[ds] for ds in datasets]
        self.memo: dict = {}
        self.labels: set = set()
        self.channels: list[str] | None = None
        self.first_predictions: dict = {}
        self.records: list = []   # one per provider result (point x dataset): its evaluation record

    @property
    def points_sent(self) -> int:
        return int(self.runner.stats["points_sent"])

    def point(self, values: dict) -> dict:
        out = dict(self.fixed)
        out.update({k: float(v) for k, v in values.items()})
        return out

    def group_point(self, pt: dict, group) -> dict:
        """The point sent for a group of datasets: without the modulation potentials of periods none of them has (a
        provider that modulates reads one period per request; F1)."""
        if self.fit_side is not None:   # fit-side modulation: the provider gets no modulation parameter at all
            return {k: v for k, v in pt.items() if k not in self.fit_side.names()}
        mine = {getattr(ds, "period", None) for ds in group} - {None}
        others = {f"phi_{getattr(d, 'period', None)}_gv" for d in self.datasets
                  if getattr(d, "period", None) and getattr(d, "period", None) not in mine}
        return {k: v for k, v in pt.items() if k not in others}

    def components(self, values: dict) -> dict:
        """{dataset name: array (channels x bins)} at the point fixed + values; FitRefused on any provider failure."""
        pt = self.point(values)
        key = tuple(sorted((k, repr(float(v))) for k, v in pt.items()))
        if key in self.memo:
            return self.memo[key]
        out = {}
        for gi, group in enumerate(self.groups):
            g_pt = self.group_point(pt, group)
            raw_key = (gi, tuple(sorted((k, repr(float(v))) for k, v in g_pt.items())))
            if raw_key in self.raw:   # fit-side: the same provider point at another modulation potential
                res_all, preds = self.raw[raw_key]
            else:
                if self.record:   # record mode (F1C): an uncached point is kept as a request, never sent
                    req = self._request(g_pt, group)
                    entry = self.runner.entries[self.provider_id]
                    path = self.runner._cache_path(req, g_pt, entry)
                    if path is None:
                        raise FitInputError("--record-missing needs --cache-dir and a deterministic provider")
                    if not path.is_file():
                        self.missing.setdefault(str(path), req)
                        if self.channels is None:
                            self.channels = [TOTAL_COMPONENT]
                        for ds in group:
                            out[ds.name] = np.full((1, len(ds.y)), np.nan)
                        continue
                res_all, preds = self._evaluate(group, g_pt, pt)
                if self.fit_side is not None:
                    self.raw[raw_key] = (res_all, preds)
            for k, (ds, pred) in enumerate(zip(group, preds)):
                out[ds.name] = (self._components_of(ds, res_all, pred) if self.fit_side is None else
                                self._fit_side_components(ds, res_all, pred, k, pt))
        self.memo[key] = out
        return out

    def _evaluate(self, group, g_pt, pt):
        """One provider request for a group of datasets at g_pt: (its result, its predictions)."""
        if self.points_sent >= self.max_evaluations:
            raise FitRefused("evaluation-budget", f"the run reached --max-evaluations {self.max_evaluations} "
                             "provider point evaluations (decision D7 budget); nothing more is evaluated")
        resp = self.runner.evaluate(self._request(g_pt, group))
        res_all = (resp.get("results") or [None])[0]
        if resp.get("status") != "ok" or not isinstance(res_all, dict) or res_all.get("status") != "ok":
            reason = (res_all or {}).get("reason") or resp.get("reason") or "provider-failed"
            detail = (res_all or {}).get("detail") or resp.get("detail") or ""
            raise FitRefused(reason, f"provider {self.provider_id} at {g_pt}: {reason} {detail}".strip())
        preds = res_all.get("predictions") or []
        if len(preds) != len(group) or any(
                not np.allclose(p["values"].get("edges", ds.edges), ds.edges, rtol=1e-9, atol=0)
                for p, ds in zip(preds, group)):
            raise FitRefused("invalid-response", f"provider {self.provider_id} at {pt}: the predictions do not "
                             f"match the requested observables {[ds.observable for ds in group]} in order")
        if self.fit_side is not None:
            self._check_fit_side_result(group, res_all, preds)
        self.labels.update(res_all.get("labels") or [])
        evaluation = res_all.get("evaluation") or {}
        self.records.append({**({"dataset": group[0].name} if len(group) == 1 else
                                {"datasets": [ds.name for ds in group]}),
                             "point": dict(g_pt), "input_hash": evaluation.get("input_hash"),
                             "computational_run_ref": evaluation.get("computational_run_ref"),
                             "labels": sorted(res_all.get("labels") or [])})
        return res_all, preds

    def _request(self, g_pt: dict, group) -> dict:
        want = (["lis", ISOTOPIC_LIS_WANT] if self.fit_side is not None else
                ["lis", "components"] if self.decomposable else ["lis"])
        req = {"protocol": "cr-provider/1", "provider": self.provider_id, "provider_version": self.version,
               "points": [g_pt], "observables": [ds.observable_request() for ds in group], "want": want, "seed": None}
        if self.transport is not None:
            req["transport"] = self.transport
        return req

    def barrier(self, stage: str) -> None:
        """Record mode: stop after a stage whose points are not all cached (CacheIncomplete with their requests).
        The stages are those whose points do not depend on the values of the stage itself."""
        if self.missing:
            raise CacheIncomplete(stage, list(self.missing.values()))

    def _check_fit_side_result(self, group, res_all, preds) -> None:
        """Fit-side modulation needs the unmodulated isotopic LIS: a top-of-atmosphere prediction is refused
        (double-modulation, P17), and a result without isotopic_lis stops the fit (never a fall-back to provider-side
        modulation, card G1 stop rule). The provider's own unmodulated values must equal the fit's unmodulated sums of
        the same tables within the provider's numerical tolerance (they are the tables behind the prediction)."""
        from core.provider.protocol import level_class
        for ds, pred in zip(group, preds):
            if level_class((pred.get("observable") or {}).get("level")) == "top-of-atmosphere":
                raise FitRefused("double-modulation", f"provider {self.provider_id} returned a top-of-atmosphere "
                                 f"prediction for dataset {ds.name} while the fit modulates fit-side: it was asked for "
                                 "its unmodulated LIS, and the fit never applies a force field to modulated values")
        block = res_all.get("isotopic_lis")
        if not isinstance(block, dict) or not isinstance(block.get("isotopes"), dict):
            raise FitRefused("modulation-needs-isotopic-lis", f"provider {self.provider_id} returned no isotopic_lis "
                             "for a fit-side modulated fit; the fit stops and never falls back to provider-side "
                             "modulation")
        tol = max(1e-9, float((res_all.get("evaluation") or {}).get("numerical_tolerance") or 0.0))
        for k, (ds, pred) in enumerate(zip(group, preds)):
            lis = self.fit_side.values(ds, block, k, pred, 0.0)
            given = np.asarray(pred["values"]["values"], dtype=float)
            dev = float(np.max(np.abs(lis / given - 1.0))) if np.all(given != 0) else math.inf
            if not dev <= tol:
                raise FitRefused("isotopic-lis-inconsistent", f"dataset {ds.name}: the unmodulated sums of the "
                                 f"isotopic_lis tables differ from provider {self.provider_id}'s own values by "
                                 f"{dev:.3g} relative (tolerance {tol:.3g}, its numerical_tolerance): the tables are "
                                 "not the ones behind its prediction")
            self.fit_side.lis_check[ds.name] = max(dev, self.fit_side.lis_check.get(ds.name, 0.0))

    def _fit_side_components(self, ds, res_all, pred, index, pt):
        """(1 x bins) of a dataset modulated fit-side at its period's phi (unmodulated without a period)."""
        if self.channels is None:
            self.channels = [TOTAL_COMPONENT]
        setting = self.fit_side.setting(ds.name, pt)
        if setting is None:
            values = np.asarray(pred["values"]["values"], dtype=float)
            kept = pred
        else:
            values = self.fit_side.values(ds, res_all["isotopic_lis"], index, pred, setting)
            kept = self.fit_side.prediction(pred, values, ds.name, pt)
        if ds.name not in self.first_predictions:
            self.first_predictions[ds.name] = (kept, sorted(res_all.get("labels") or []))
        return values[None, :]

    def _components_of(self, ds, res, pred):
        """(channels x bins) of one dataset's prediction; FitRefused when they cannot carry the multipliers."""
        if not self.decomposable:   # one pseudo-component, the prediction itself; it carries no multiplier
            res = dict(res, components=[{"id": TOTAL_COMPONENT, "values": pred["values"]["values"]}])
        comps = sorted(res.get("components") or [], key=lambda c: c["id"])
        names = [c["id"] for c in comps]
        if not names:
            raise FitRefused("not-decomposable", f"provider {self.provider_id} returned no components")
        if self.channels is None:
            self.channels = names
        elif names != self.channels:
            raise FitRefused("invalid-response", f"components changed between points: {names} vs {self.channels}")
        arr = np.array([c["values"] for c in comps], dtype=float)
        total = np.asarray(pred["values"]["values"], dtype=float)
        tol = 10 * float(res["evaluation"].get("numerical_tolerance") or 1e-9) + 1e-12
        if not np.allclose(arr.sum(axis=0), total, rtol=tol, atol=0):
            raise FitRefused("components-do-not-add-up", f"dataset {ds.name}: the components do not add up to the "
                             "prediction; they cannot carry the cross-section multipliers")
        if ds.name not in self.first_predictions:
            self.first_predictions[ds.name] = (pred, sorted(res.get("labels") or []))
        return arr


def binning_meaning(observable: dict):
    """What a binned value means, for the bin-semantics guard. A ratio is the P2 quantity (ratio of the bin-integrated
    numerator and denominator, equal to the ratio of their bin averages) when it is declared bin-integrated, or
    bin-averaged with a convention that states the ratio of bin-integrated fluxes, and carries no binning convention
    of its own (a convention key containing 'bin', such as a ratio averaged in ln(E/n)). Anything else is its
    bin_semantics together with its binning conventions, matched exactly."""
    sem = observable.get("bin_semantics")
    conv = observable.get("conventions") or {}
    own = {k: v for k, v in conv.items() if "bin" in k}
    stated = any(isinstance(v, str) and P2_STATEMENT.search(v) for v in conv.values())
    if observable.get("quantity") == "ratio" and not own and (
            sem == "bin-integrated" or (sem == "bin-averaged" and stated)):
        return "ratio of bin integrals (P2)", {}
    if observable.get("quantity") == "fraction" and not own and sem == "bin-integrated":
        return "fraction of bin integrals (P2, G3)", {}   # a bin-averaged label is ambiguous for a fraction
    return sem, own


def _loglog_integral(xs, ys, a: float, b: float) -> float:
    """Integral over [a, b] (inside the nodes) of a table interpolated as a power law between nodes (linear where a
    node value is 0), integrated exactly: the interpolation the USINE reader uses for its bin integrals (r3 P2)."""
    if not (xs[0] * (1 - 1e-9) <= a < b <= xs[-1] * (1 + 1e-9)):
        raise FitRefused("isotopic-lis-range", f"the interval [{a:.6g}, {b:.6g}] GeV/n leaves the table's range "
                         f"[{xs[0]:.6g}, {xs[-1]:.6g}]; nothing is extrapolated")
    a, b = max(a, xs[0]), min(b, xs[-1])
    total = 0.0
    for i in range(len(xs) - 1):
        lo, hi = max(a, xs[i]), min(b, xs[i + 1])
        if hi <= lo:
            continue
        x0, x1, y0, y1 = xs[i], xs[i + 1], ys[i], ys[i + 1]
        if y0 <= 0 or y1 <= 0:
            ya = y0 + (y1 - y0) * (lo - x0) / (x1 - x0)
            yb = y0 + (y1 - y0) * (hi - x0) / (x1 - x0)
            total += 0.5 * (ya + yb) * (hi - lo)
            continue
        s = math.log(y1 / y0) / math.log(x1 / x0)
        if abs(s + 1.0) < 1e-12:
            total += y0 * x0 * math.log(hi / lo)
        else:
            total += y0 * x0 / (s + 1.0) * ((hi / x0) ** (s + 1.0) - (lo / x0) ** (s + 1.0))
    return total


class FitSideModulation:
    """Fit-side isotopic modulation (cr-flux-fits G1, P17, r3 P4): the provider's unmodulated per-isotope LIS (want
    isotopic-lis) is modulated isotope by isotope, each with its own Z and A, through the force-field tool contract
    (contracts/tool_contracts/solar_modulation_force_field.json, its command line as a subprocess, --lis-table); then
    each isotope is integrated over the bin (on the axis rigidity over the E_k/n interval of the bin for that isotope's
    Z and A), the isotopes of the numerator and of the denominator are summed, and a ratio is formed from the two sums.
    A ratio is never modulated. An isotope's top-of-atmosphere table is the tool's flux at the LIS table's own E_k/n
    nodes whose LIS energy E_k/n + |Z| phi / A stays inside the table (nothing is extrapolated), integrated with the
    same power-law interpolation between nodes as the provider's LIS.
    Since M1 the tool is the modulation model library (contracts/tool_contracts/solar_modulation_models.json): model
    force-field (the default, one call per node as in G1, its force field the force-field script's, so its results are
    unchanged), energy-dependent-ff, cholis2016 or cholis2016-per-period (one call per isotope, table and parameter
    setting, all nodes at once). bindings map each dataset's tool parameters to fit parameters; a charge-dependent model
    also takes each dataset's charge_sign per term and the period's heliospheric inputs.
    nodes (force field only; N2, escalation 68): "lis" (the default above, G1's scheme) reads the LIS between its nodes,
    so a TOA value is continuous but not differentiable in phi wherever E_k/n + |Z| phi / A crosses an LIS node;
    "moving" takes the TOA nodes at E_LIS,j - |Z| phi / A, where the tool reads the LIS at its own node j (no
    interpolation in phi), and the bin integrals run over these moving nodes, which makes them C1 in phi."""

    def __init__(self, parameters: dict, python: str | None = None, workers: int | None = None,
                 model: str = FORCE_FIELD_MODEL, bindings: dict | None = None, inputs: dict | None = None,
                 signs: dict | None = None, charge_dependent: bool = False, nodes: str = "lis"):
        import tempfile
        if nodes not in FORCE_FIELD_NODES or (nodes != "lis" and model != FORCE_FIELD_MODEL):
            raise FitInputError(f"force-field nodes must be one of {list(FORCE_FIELD_NODES)}, and 'moving' is for "
                                f"model {FORCE_FIELD_MODEL!r} only")
        self.nodes = nodes
        self.parameters = dict(parameters)   # dataset name -> phi_<period>_gv (force field) or its bindings (M1)
        self.model, self.charge_dependent = model, bool(charge_dependent)
        self.bindings = dict(bindings or {})   # dataset name -> {tool parameter: fit parameter} (models other than FF)
        self.inputs = dict(inputs or {})       # dataset name -> heliospheric inputs of its period
        self.signs = dict(signs or {})         # dataset name -> charge_sign as given (one per term)
        self.python = python or sys.executable
        try:
            cpus = len(os.sched_getaffinity(0))
        except (AttributeError, OSError):   # pragma: no cover
            cpus = os.cpu_count() or 1
        self.workers = max(1, min(8, cpus)) if workers is None else max(1, int(workers))
        self._lis_table_dir = tempfile.TemporaryDirectory(prefix="propagation-fit-modulation-")
        self.memo: dict = {}
        self.tables: dict = {}
        self.tool_calls = 0
        self.lis_check: dict = {}   # dataset -> largest relative deviation of the unmodulated sums from the provider
        self.unconstrained: list = []   # Cholis parameters no term constrains (review F2), refused when free
        self.below_r0: dict = {}        # memo key -> (nodes read below R0, nodes) of the Cholis models (review F4)
        self.outside_species: set = set()   # isotopes the tool flags outside its model's validated species (F3)
        self.cache_dir: Path | None = None   # fit --modulation-cache (escalation 69): force-field tables on disk
        self.cache_stats = {"hits": 0, "misses": 0, "recomputed": 0}
        self._table_digest: dict = {}   # LIS table file -> its digest (the cache key names the table by digest)
        self._tool_digest: str | None = None

    def close(self) -> None:
        self._lis_table_dir.cleanup()

    def validity(self, best_points=None) -> dict:
        """The validity notes of the library's models (physics review F3, F4): the isotopes outside the model's
        validated species; for the Cholis models, the nodes read below R0 at each fit's best point (the paper applies
        Eq. (12) for R >~ R0; such nodes are reported, not refused) and the largest count over all evaluations."""
        out = {}
        if self.outside_species:
            out["outside_validated_species"] = {
                "isotopes": sorted(self.outside_species),
                "note": "Corti et al. 2016 fit protons only; phi(T) is read at the nucleus's total TOA kinetic energy "
                        "(their Eq. (1)), an extrapolation"}
        if self.model in HELIOSPHERE_INPUTS:
            rows = []
            for family, pt in best_points or []:
                below = total = 0
                found = True
                for ds_name in self.bindings:
                    setting = self.setting(ds_name, pt)
                    hits = [v for k, v in self.below_r0.items() if k[3] == setting]
                    found &= bool(hits)
                    below += sum(h[0] for h in hits)
                    total += sum(h[1] for h in hits)
                rows.append({"family": family, "nodes_below_R0": below, "nodes": total,
                             **({} if found else {"note": "the best point was not evaluated exactly"})})
            out["below_R0"] = {
                "applicability": "Cholis et al. 2016 expect the rigidity-dependent term to apply for R >~ R0 (after "
                                 "their Eq. (7)); nodes read below R0 are counted here, not refused",
                "rigidity_side": sorted({(v or {}).get("rigidity_side") for v in self.inputs.values()} - {None}),
                "at_best_fit": rows,
                "max_over_evaluations": max((v[0] for v in self.below_r0.values()), default=0)}
        return out

    def record(self, best_points=None) -> dict:
        return {"tool": MODULATION_TOOL_REL, "contract": MODULATION_CONTRACT, "tool_calls": self.tool_calls,
                **({"validity": self.validity(best_points)} if self.model != FORCE_FIELD_MODEL else {}),
                **({"force_field_nodes": self.nodes} if self.nodes != "lis" else {}),
                "isotopic_lis_check": {k: _r(v) for k, v in sorted(self.lis_check.items())}}

    def _lis_file(self, nuclide: str, ekn, flux) -> tuple:
        import hashlib
        digest = hashlib.sha256(json.dumps([nuclide, list(ekn), list(flux)]).encode()).hexdigest()
        path = self.tables.get(digest)
        if path is None:
            path = Path(self._lis_table_dir.name) / f"lis-{digest[:24]}.json"
            path.write_text(json.dumps({"variable": "Ek_per_nucleon",
                                        "points": [[float(x), float(y)] for x, y in zip(ekn, flux)]}), encoding="utf-8")
            self.tables[digest] = path
        self._table_digest[str(path)] = digest
        return digest, path

    def _tool(self, ekn: float, table: Path, z: int, a: int, phi: float) -> float:
        """flux_toa of the modulation tool's force-field model (its tool-contract command line) at one
        top-of-atmosphere E_k/n."""
        import subprocess
        from core.constants.physical import nuclear_mass_gev
        argv = [self.python, "-I", str(PLUGIN / MODULATION_TOOL_REL), "modulate", "--model", FORCE_FIELD_MODEL,
                "--param", f"phi_gv={float(phi)!r}", "--energy", repr(float(ekn)),
                "--energy-kind", "Ek_per_nucleon", "--mass", repr(nuclear_mass_gev(z, a)), "--charge", str(abs(z)),
                "--mass-number", str(a), "--lis-table", str(table)]
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=120,
                              env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        try:
            value = float(json.loads(proc.stdout)["flux_toa"])
        except (ValueError, KeyError, TypeError):
            raise FitRefused("modulation-tool-failed", f"the modulation tool (exit {proc.returncode}) gave no flux_toa "
                             f"at E_k/n = {ekn:.6g} GeV/n, Z = {z}, A = {a}, phi = {phi:.6g} GV: "
                             f"{(proc.stdout or proc.stderr)[-300:]}") from None
        if proc.returncode != 0 or not math.isfinite(value) or value < 0:
            raise FitRefused("modulation-tool-failed", f"the modulation tool exited {proc.returncode} with flux_toa "
                             f"{value!r} at E_k/n = {ekn:.6g} GeV/n, Z = {z}, A = {a}, phi = {phi:.6g} GV")
        return value

    def toa_table(self, nuclide: str, iso: dict, phi, need_lo: float, need_hi: float, charge_sign=None):
        """(E_k/n nodes, top-of-atmosphere flux) of one isotope covering [need_lo, need_hi] GeV/n at potential phi (a
        number: the force field) or at a model setting (a tuple, from setting(); M1)."""
        ekn, flux = [float(x) for x in iso["ekn"]], [float(y) for y in iso["flux"]]
        # |Z|: an antinucleus (charge < 0, P2's 1H-bar) has its nucleus' mass and the same force-field shift; the
        # charge sign reaches a charge-dependent model only through charge_sign (cr-flux-fits P2, rule P2-R6 stage A)
        z, a = abs(int(iso["charge"])), int(iso["mass_number"])
        if isinstance(phi, tuple):
            return self._model_table(nuclide, iso, ekn, flux, z, a, phi, need_lo, need_hi, charge_sign)
        if phi == 0.0:
            return ekn, flux
        shift = abs(z) * phi / a
        if self.nodes == "moving":
            return self._moving_table(nuclide, ekn, flux, z, a, phi, shift, need_lo, need_hi)
        usable = [i for i, e in enumerate(ekn) if e + shift <= ekn[-1] * (1 + 1e-12)]
        first = max([i for i in usable if ekn[i] <= need_lo * (1 + 1e-9)], default=None)
        last = min([i for i in usable if ekn[i] >= need_hi * (1 - 1e-9)], default=None)
        if first is None or last is None:
            raise FitRefused("isotopic-lis-range", f"isotope {nuclide} (Z = {z}, A = {a}) at phi = {phi:.6g} GV: the "
                             f"top-of-atmosphere range [{need_lo:.6g}, {need_hi:.6g}] GeV/n needs LIS values from "
                             f"{need_lo:.6g} to {need_hi + shift:.6g} GeV/n, the provider's table covers "
                             f"[{ekn[0]:.6g}, {ekn[-1]:.6g}] GeV/n (nothing is extrapolated)")
        digest, table = self._lis_file(nuclide, ekn, flux)
        nodes = ekn[first:last + 1]
        keys = [(digest, z, a, repr(float(phi)), repr(e)) for e in nodes]
        todo = [(k, e) for k, e in zip(keys, nodes) if k not in self.memo]
        if todo:
            values = self._force_field_nodes([e for _, e in todo], table, z, a, phi)
            self.tool_calls += len(todo)   # force-field node evaluations, as in G1 (not processes)
            self.memo.update({k: v for (k, _), v in zip(todo, values)})
        return nodes, [self.memo[k] for k in keys]

    def _moving_table(self, nuclide, ekn, flux, z, a, phi, shift, need_lo, need_hi):
        """force_field_nodes "moving": the TOA nodes E_LIS,j - shift of the LIS nodes j, so the tool reads the LIS at
        its own node (E_TOA + shift = E_LIS,j up to rounding) and nothing is interpolated in phi. The first and last LIS
        nodes are left out, so that rounding never asks the tool for an energy outside the table. The nodes kept run
        from the last at or below need_lo to the first at or above need_hi (nothing is extrapolated)."""
        toa = [e - shift for e in ekn]
        inner = [j for j in range(1, len(ekn) - 1) if toa[j] > 0]
        first = max([j for j in inner if toa[j] <= need_lo * (1 + 1e-9)], default=None)
        last = min([j for j in inner if toa[j] >= need_hi * (1 - 1e-9)], default=None)
        if first is None or last is None:
            raise FitRefused("isotopic-lis-range", f"isotope {nuclide} (Z = {z}, A = {a}) at phi = {phi:.6g} GV: the "
                             f"top-of-atmosphere range [{need_lo:.6g}, {need_hi:.6g}] GeV/n needs moving nodes "
                             f"E_LIS - {shift:.6g} GeV/n around it from inner LIS nodes; the provider's table covers "
                             f"[{ekn[0]:.6g}, {ekn[-1]:.6g}] GeV/n (nothing is extrapolated)")
        digest, table = self._lis_file(nuclide, ekn, flux)
        nodes = toa[first:last + 1]
        keys = [(digest, z, a, repr(float(phi)), repr(e), "moving") for e in nodes]
        todo = [(k, e) for k, e in zip(keys, nodes) if k not in self.memo]
        if todo:
            values = self._force_field_nodes([e for _, e in todo], table, z, a, phi)
            self.tool_calls += len(todo)
            self.memo.update({k: v for (k, _), v in zip(todo, values)})
        return nodes, [self.memo[k] for k in keys]

    def _force_field_nodes(self, nodes, table: Path, z: int, a: int, phi: float) -> list:
        """flux_toa of the force field at every node of one isotope table and phi in one tool call (escalation 65,
        N2): the tool's multi-energy command line, the path the other models use (_tool_grid). The tool evaluates
        each energy with the same modulate_point as one call per node (_tool, G1), so the values are equal bit for
        bit (tests/skills/hep_statistics/test_propagation_fit_n2.py); one process per table instead of per node."""
        if self.cache_dir is not None:
            return self._cached_force_field(list(nodes), table, z, a, phi)
        values, _ = self._tool_grid(list(nodes), table, z, a, (FORCE_FIELD_MODEL, (("phi_gv", float(phi)),), ()),
                                    None)
        return values

    def _cached_force_field(self, nodes, table: Path, z: int, a: int, phi: float) -> list:
        """The force-field values of one table and phi through the on-disk cache (escalation 69). The key holds the
        cache format, the tool digest (modulation_tool_digest), the node scheme, the LIS table digest, Z, A, the mass
        given to the tool, phi and every node; the entry stores the key, the values and the sha256 of both. An entry is
        used only when its key equals this key, its checksum verifies and it holds one finite value per node;
        otherwise (absent, partial, corrupt or another key) the tool is called and the entry rewritten atomically.
        Values are stored as JSON floats, which read back bit for bit."""
        import hashlib
        from core.constants.physical import nuclear_mass_gev
        if self._tool_digest is None:
            self._tool_digest = modulation_tool_digest()
        key = {"format": MODULATION_CACHE_FORMAT, "tool": self._tool_digest, "nodes_scheme": self.nodes,
               "lis": self._table_digest.get(str(table)), "charge": z, "mass_number": a,
               "mass_gev": repr(nuclear_mass_gev(z, a)), "phi_gv": repr(float(phi)), "energies": [repr(e) for e in nodes]}
        if key["lis"] is None:   # a table not written by _lis_file: no digest, no cache
            values, _ = self._tool_grid(nodes, table, z, a, (FORCE_FIELD_MODEL, (("phi_gv", float(phi)),), ()), None)
            return values
        name = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()
        path = Path(self.cache_dir) / name[:2] / f"{name}.json"

        def checksum(k, v):
            return hashlib.sha256(json.dumps([k, v], sort_keys=True).encode()).hexdigest()
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            values = doc["values"]
            if (doc.get("key") == key and doc.get("sha256") == checksum(key, values) and len(values) == len(nodes)
                    and all(isinstance(v, float) and math.isfinite(v) for v in values)):
                self.cache_stats["hits"] += 1
                return values
            self.cache_stats["recomputed"] += 1
        except FileNotFoundError:
            self.cache_stats["misses"] += 1
        except (OSError, ValueError, KeyError, TypeError):
            self.cache_stats["recomputed"] += 1
        values, _ = self._tool_grid(nodes, table, z, a, (FORCE_FIELD_MODEL, (("phi_gv", float(phi)),), ()), None)
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        partial.write_text(json.dumps({"key": key, "values": values, "sha256": checksum(key, values)}), encoding="utf-8")
        os.replace(partial, path)
        return values

    def names(self) -> set:
        """Every fit parameter of the fit-side modulation (never sent to the provider)."""
        out = set(v for v in self.parameters.values() if isinstance(v, str))
        for b in self.bindings.values():
            out.update(v for v in b.values() if isinstance(v, str))
        return out

    def setting(self, dataset: str, pt: dict):
        """The modulation setting of a dataset at point pt: None (no period: unmodulated), its phi (force field) or a
        hashable (model, parameters, inputs) tuple (M1)."""
        if self.model == FORCE_FIELD_MODEL:
            name = self.parameters.get(dataset)
            return None if name is None else float(pt[name])
        binding = self.bindings.get(dataset)
        if binding is None:
            return None
        return (self.model, tuple(sorted((k, float(pt[v]) if isinstance(v, str) else float(v))
                                         for k, v in binding.items())),
                tuple(sorted((self.inputs.get(dataset) or {}).items())))

    def prediction(self, pred: dict, values, dataset: str, pt: dict) -> dict:
        """The provider's unmodulated prediction carrying the fit-side modulated values (modulated_prediction)."""
        if self.model == FORCE_FIELD_MODEL:
            name = self.parameters[dataset]
            return modulated_prediction(pred, values, name, float(pt[name]))
        point = {v: float(pt[v]) for v in self.bindings[dataset].values() if isinstance(v, str)}
        return modulated_prediction(pred, values, None, None, model=self.model, point=point,
                                    inputs=self.inputs.get(dataset))

    def _model_table(self, nuclide, iso, ekn, flux, z, a, setting, need_lo, need_hi, charge_sign):
        """A model other than the force field: the tool at every LIS node from the last at or below need_lo to the
        first at or above need_hi, in one call; a node whose LIS energy leaves the table is refused by the tool and
        then here (isotopic-lis-range): nothing is extrapolated."""
        first = max([i for i, e in enumerate(ekn) if e <= need_lo * (1 + 1e-9)], default=None)
        last = min([i for i, e in enumerate(ekn) if e >= need_hi * (1 - 1e-9)], default=None)
        if first is None or last is None:
            raise FitRefused("isotopic-lis-range", f"isotope {nuclide} (Z = {z}, A = {a}): the top-of-atmosphere range "
                             f"[{need_lo:.6g}, {need_hi:.6g}] GeV/n leaves the provider's table "
                             f"[{ekn[0]:.6g}, {ekn[-1]:.6g}] GeV/n (nothing is extrapolated)")
        digest, table = self._lis_file(nuclide, ekn, flux)
        nodes = ekn[first:last + 1]
        key = (digest, z, a, setting, charge_sign, first, last)
        if key not in self.memo:
            self.memo[key], notes = self._tool_grid(nodes, table, z, a, setting, charge_sign)
            self.tool_calls += 1
            if self.model in HELIOSPHERE_INPUTS:
                self.below_r0[key] = (sum("below-R0" in n for n in notes), len(nodes))
            if any("outside-validated-species" in n for n in notes):
                self.outside_species.add(nuclide)
        return nodes, self.memo[key]

    def _tool_grid(self, nodes, table: Path, z: int, a: int, setting: tuple, charge_sign) -> tuple:
        """(flux_toa, note) of the modulation tool (its tool-contract command line) at every node, one model
        setting."""
        import subprocess
        from core.constants.physical import nuclear_mass_gev
        model, params, inputs = setting
        argv = [self.python, "-I", str(PLUGIN / MODULATION_TOOL_REL), "modulate", "--model", model,
                "--energy", *[repr(float(e)) for e in nodes], "--energy-kind", "Ek_per_nucleon",
                "--mass", repr(nuclear_mass_gev(z, a)), "--charge", str(abs(z)), "--mass-number", str(a),
                "--lis-table", str(table)]
        for k, v in params:
            argv += ["--param", f"{k}={v!r}"]
        for k, v in inputs:
            argv += [HELIOSPHERE_FLAGS[k], str(v) if isinstance(v, str) else repr(float(v))]
        if charge_sign is not None:
            argv += ["--charge-sign", charge_sign]
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=300,
                              env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        try:
            doc = json.loads(proc.stdout)
        except ValueError:
            doc = {}
        where = f"Z = {z}, A = {a}, model {model} {dict(params)}"
        if proc.returncode == 2 and "outside the table" in str(doc.get("error", "")):
            raise FitRefused("isotopic-lis-range", f"{where}: {doc['error']} (nothing is extrapolated)")
        points = doc.get("points") if len(nodes) > 1 else [doc]
        try:
            values = [float(pnt["flux_toa"]) for pnt in points]
        except (KeyError, TypeError, ValueError):
            raise FitRefused("modulation-tool-failed", f"the modulation tool (exit {proc.returncode}) gave no flux_toa "
                             f"at {where}: {(proc.stdout or proc.stderr)[-300:]}") from None
        if proc.returncode != 0 or len(values) != len(nodes) or not all(math.isfinite(v) and v >= 0 for v in values):
            raise FitRefused("modulation-tool-failed", f"the modulation tool exited {proc.returncode} with "
                             f"{len(values)} values for {len(nodes)} nodes at {where}")
        return values, [str(pnt.get("note", "")) for pnt in points]

    def term_signs(self, ds, quantity) -> dict:
        """charge_sign per side of a dataset for a charge-dependent model: a flux's one sign; a ratio's numerator and
        denominator signs. A fraction's denominator sums both signs, which one tool call per side cannot carry."""
        if not self.charge_dependent:
            return {"numerator": None, "denominator": None}
        sign = self.signs.get(ds.name)
        if quantity == "flux":
            return {"numerator": sign, "denominator": None}
        if quantity == "ratio" and isinstance(sign, list) and len(sign) == 2:
            return {"numerator": sign[0], "denominator": sign[1]}
        raise FitRefused("charge-sign-unsupported", f"dataset {ds.name}: a {quantity} with charge_sign {sign!r}; "
                         f"fit-side modulation with the charge-dependent model {self.model} serves a flux or a ratio "
                         "(one sign per side)")

    @staticmethod
    def ekn_edges(axis: str, edges, z: int, a: int) -> list:
        """The bin edges as E_k/n (GeV/n) of an isotope (Z, A): R = sqrt(T (T + 2M)) / Z, T = A E_k/n, M the
        bare-nucleus mass of core.constants.physical (as the USINE reader maps rigidity bins)."""
        if axis == "ekn":
            return [float(e) for e in edges]
        from core.constants.physical import nuclear_mass_gev
        mass = nuclear_mass_gev(z, a)
        return [(math.sqrt((float(r) * z) ** 2 + mass ** 2) - mass) / a for r in edges]

    def values(self, ds, block: dict, index: int, pred: dict, phi: float):
        """The values of dataset ds at potential phi (0: the unmodulated sums) from the isotopic_lis block, entry
        number index, formed as the provider forms pred, its unmodulated prediction of the same observable: the ratio
        of the summed bin integrals, or for a flux their sum (bin-integrated) or sum over the bin width
        (bin-averaged)."""
        terms = block.get("observables") or []
        term = terms[index] if index < len(terms) else None
        if not isinstance(term, dict) or term.get("id") != ds.observable:
            raise FitRefused("invalid-response", f"isotopic_lis.observables[{index}] is not {ds.observable!r}")
        if ds.axis not in FIT_SIDE_AXES:
            raise FitRefused("fit-side-axis", f"dataset {ds.name} is binned in {ds.axis}: the isotopic LIS is per "
                             "E_k/n, so fit-side modulation serves the axes ekn and rigidity only")
        obs = pred.get("observable") or {}
        meaning, _ = binning_meaning(obs)
        ratio = bool(term["denominator"])
        if ratio and meaning not in ("ratio of bin integrals (P2)", "fraction of bin integrals (P2, G3)"):
            raise FitRefused("bin-semantics-mismatch", f"dataset {ds.name}: the provider's prediction is {meaning!r}, "
                             "not a ratio of bin integrals; fit-side modulation forms only the ratio of the "
                             "bin-integrated modulated isotopes (P2, P17)")
        if not ratio and obs.get("bin_semantics") not in ("bin-integrated", "bin-averaged"):
            raise FitRefused("bin-semantics-mismatch", f"dataset {ds.name}: a flux formed fit-side is a bin integral "
                             f"or a bin average; the provider declares {obs.get('bin_semantics')!r}")
        isotopes = block.get("isotopes") or {}
        pairs = list(zip(ds.edges, ds.edges[1:]))
        sums = {"numerator": np.zeros(len(pairs)), "denominator": np.zeros(len(pairs))}
        signs = self.term_signs(ds, obs.get("quantity") or ("ratio" if ratio else "flux")) \
            if isinstance(phi, tuple) else {}
        for side in ("numerator", "denominator"):
            for nuc in term[side]:
                iso = isotopes.get(nuc)
                if not isinstance(iso, dict):
                    raise FitRefused("invalid-response", f"isotopic_lis has no table for {nuc} ({ds.observable})")
                e_edges = self.ekn_edges(ds.axis, ds.edges, abs(int(iso["charge"])), int(iso["mass_number"]))
                xs, ys = (self.toa_table(nuc, iso, phi, e_edges[0], e_edges[-1], signs[side]) if signs else
                          self.toa_table(nuc, iso, phi, e_edges[0], e_edges[-1]))
                sums[side] += np.array([_loglog_integral(xs, ys, lo, hi) for lo, hi in zip(e_edges, e_edges[1:])])
        if ratio:
            if np.any(sums["denominator"] <= 0):
                raise FitRefused("invalid-response", f"dataset {ds.name}: a denominator bin integral is 0")
            return sums["numerator"] / sums["denominator"]
        if obs.get("bin_semantics") == "bin-averaged":
            return sums["numerator"] / np.array([hi - lo for lo, hi in pairs])
        return sums["numerator"]


def modulated_prediction(pred: dict, values, phi_name: str | None, phi: float | None, model: str = FORCE_FIELD_MODEL,
                         point: dict | None = None, inputs: dict | None = None) -> dict:
    """The provider's unmodulated prediction with the fit-side modulated values: level top-of-atmosphere, the
    potential (or, for another model of the library, M1, its parameters) in its parameter_point, and the modulation
    stated (for the gate and the result)."""
    out = copy.deepcopy(pred)
    obs = out.setdefault("observable", {})
    obs["level"] = "top-of-atmosphere"
    if model == FORCE_FIELD_MODEL:
        obs["process"] = (f"fit-side force-field modulated ({phi_name} = {phi:.10g} GV, per isotope with its Z and A "
                          "before the sum, propagation_fit.py through the force-field tool contract) "
                          + str(obs.get("process", "")))
        stated, point = "force-field", {phi_name: float(phi)}
    else:
        given = ", ".join(f"{k} = {v:.10g} GV" for k, v in sorted(point.items()))
        helio = f"; inputs {dict(sorted(inputs.items()))}" if inputs else ""
        obs["process"] = (f"fit-side {model} modulated ({given}{helio}, per isotope with its Z and A before the sum, "
                          "propagation_fit.py through the modulation model tool contract) "
                          + str(obs.get("process", "")))
        stated = model
    if isinstance(obs.get("phase_space"), dict):
        obs["phase_space"]["definition"] = (f"flux near Earth after fit-side {stated} solar modulation of the "
                                            "provider's local interstellar isotopes: "
                                            + str(obs["phase_space"].get("definition", "")))
    out["parameter_point"] = dict(out.get("parameter_point") or {}, **point)
    out.setdefault("values", {})["values"] = [float(v) for v in values]
    out["allowed_transformations"] = [
        "level-identification",
        "level-identification: top-of-atmosphere to top-of-instrument for an instrument in space (no atmosphere to "
        "cross)"] + [t for t in (out.get("allowed_transformations") or []) if isinstance(t, str) and t.startswith("rebin")]
    return out


def _refuse_double_modulation(datasets, first_predictions: dict, provider_modulates: bool, provider_id: str) -> None:
    """The fit never modulates twice (contracts 3.15.0, K2, P17): a top-of-atmosphere prediction is accepted only for
    a dataset with a period whose phi_<period>_gv the provider's declared modulation applies (the provider-side path);
    any other modulated prediction is refused. On the fit-side path every provider result is checked as it arrives
    (Evaluator), and the predictions kept for the gate are the fit's own modulated ones."""
    for ds in datasets:
        pred = (first_predictions.get(ds.name) or ({},))[0]
        level = (pred.get("observable") or {}).get("level") if isinstance(pred, dict) else None
        if level == "top-of-atmosphere" and not (provider_modulates and ds.period):
            raise FitRefused("double-modulation", f"provider {provider_id} returned a top-of-atmosphere prediction for "
                             f"dataset {ds.name}, which the fit did not ask it to modulate; the fit never applies a "
                             "second force field to modulated values")


def _emulator_error_cfg(cfg) -> dict | None:
    """emulator_error (DOM-4): {"from": "provider" | "accuracy-bound" | "datasets", "fraction": f (accuracy-bound
    only, 0 < f <= 1)}; None when absent. FitInputError on anything else."""
    raw = cfg.get("emulator_error")
    if raw is None:
        return None
    ee = _keys(raw, {"from", "fraction"}, "emulator_error")
    source = ee.get("from")
    if source not in _engine.EMULATOR_ERROR_SOURCES:
        raise FitInputError(f"emulator_error.from must be one of {sorted(_engine.EMULATOR_ERROR_SOURCES)}")
    if source != "accuracy-bound":
        if "fraction" in ee:
            raise FitInputError("emulator_error.fraction is given only with from accuracy-bound")
        return {"from": source}
    fraction = _num(ee.get("fraction"), "emulator_error.fraction")
    if not 0.0 < fraction <= 1.0:
        raise FitInputError("emulator_error.fraction must be in (0, 1]")
    return {"from": source, "fraction": fraction}


EMULATOR_RECHECK_TOLERANCE = 0.10   # largest relative change of the added sigma per bin, start to best fit (DOM-4)


def _emulator_cov_of(ds: Dataset, ee: dict, pred: dict | None, provider_id: str, at: str) -> tuple:
    """(covariance, record entry) of the emulator error for one dataset; FitRefused emulator-error-invalid when it
    cannot be read, emulator-error-missing when "provider" finds no numerical component."""
    try:
        if ee["from"] == "provider":
            cov, names = _engine.prediction_error_covariance((pred or {}).get("uncertainties"), len(ds.y))
            if not names:
                raise FitRefused("emulator-error-missing", f"provider {provider_id} returned no numerical uncertainty "
                                 f"component for dataset {ds.name}, so emulator_error.from provider has no error to "
                                 "add; use accuracy-bound with the emulator's declared accuracy, or datasets")
            entry = {"components": names, "at": at}
        else:
            cov = _engine.accuracy_bound_covariance(ds.sigma, ee["fraction"])
            entry = {"components": [f"accuracy bound {ee['fraction']:g} x sigma_data"], "correlation": "uncorrelated",
                     "approximation": "a maximum bound used as an uncorrelated 1-sigma error"}
    except _engine.EngineError as exc:
        raise FitRefused("emulator-error-invalid", f"dataset {ds.name}: {exc}") from None
    entry["added_sigma"] = [float(x) for x in np.sqrt(np.diag(cov))]
    return cov, entry


def _set_emulator_cov(ds: Dataset, cov) -> None:
    """The dataset covariance without the emulator error plus cov; the parts are kept (emulator_cov) so that a later
    covariance (a covariance alternative, the best-fit recheck) adds the same error again."""
    base = getattr(ds, "cov_without_emulator", None)
    if base is None:
        base = ds.cov
    ds.set_covariance(base + cov)
    ds.cov_without_emulator, ds.emulator_cov = base, cov


def apply_emulator_error(datasets, first_predictions: dict, ee: dict | None, provider_id: str,
                         start_missing: bool = False) -> tuple:
    """The emulator error enters the likelihood (Part B DOM-4, P10): with emulator_error.from "provider" the numerical
    uncertainty components of the provider's prediction at the start point, with "accuracy-bound" fraction x the data
    sigma per bin (uncorrelated; a maximum bound used as a 1-sigma error), are added to each dataset covariance before
    any fit; the same error is added again to every covariance alternative, and "provider" is rechecked at the best fit
    (recheck_emulator_error). "datasets" records the caller's statement that the dataset covariance already holds it.
    Without emulator_error a provider of core.simulator_inference.engine.EMULATOR_PROVIDERS is fitted as if exact, with a warning.
    The record's entered is a boolean (the fit added the error); state says why: added, not-declared, stated-by-caller
    or pending. Returns (record or None, warnings); FitRefused emulator-error-missing when the provider returned no
    numerical component for a dataset, emulator-error-invalid when a component or the fraction cannot be used."""
    known = _engine.EMULATOR_PROVIDERS.get(provider_id)
    if ee is None:
        if known is None:
            return None, []
        rec = {"from": "not-declared", "provider": provider_id, "entered": False, "state": "not-declared",
               "supported_sources": list(known["sources"]),
               "supported_sources_note": "advisory, from core/simulator_inference/engine.py EMULATOR_PROVIDERS; "
                                         "another source is not refused"}
        return rec, [f"provider {provider_id} is an emulator and emulator_error is not declared: its error is not "
                     f"added to the likelihood (supported: emulator_error.from {' or '.join(known['sources'])}); "
                     "unless the dataset covariance already holds it, the emulator is treated as exact"]
    rec = {"from": ee["from"], "provider": provider_id, "entered": True, "state": "added", "datasets": {},
           "rule": _engine.EMULATOR_ERROR_SOURCES[ee["from"]]}
    if "fraction" in ee:
        rec["fraction"] = ee["fraction"]
    if ee["from"] == "datasets":
        rec.update(entered=False, state="stated-by-caller",
                   note="the caller states that the dataset covariance holds the emulator error; not checked")
        return rec, []
    if ee["from"] == "provider" and start_missing:   # record mode: added on the pass that has the start point
        rec.update(entered=False, state="pending", note="the start point is not evaluated yet (record mode)")
        return rec, []
    for ds in datasets:
        pred = (first_predictions.get(ds.name) or ({},))[0] if ee["from"] == "provider" else None
        cov, entry = _emulator_cov_of(ds, ee, pred, provider_id, "start point")
        _set_emulator_cov(ds, cov)
        ds.cov_info = dict(ds.cov_info, emulator_error=entry)
        rec["datasets"][ds.name] = entry
    return rec, []


def _max_relative_change(a, b) -> float:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    scale = np.where(a > 0, a, 1.0)
    return float(np.max(np.abs(b - a) / scale)) if a.size else 0.0


def recheck_emulator_error(model, ev, rec, fits, fit_again, tolerance: float | None = None) -> tuple:
    """emulator_error.from "provider" is read at the start point; this reads it again at the best fit of the first
    converged family. When the added sigma moved by more than tolerance (relative, largest bin) the covariance is
    rebuilt at the best fit and every family is fitted once more (fit_again(); never a loop). Both readings, the change
    and the change after the refit are recorded. Returns (fits, warnings)."""
    if not rec or rec.get("from") != "provider" or rec.get("state") != "added":
        return fits, []
    tolerance = EMULATOR_RECHECK_TOLERANCE if tolerance is None else float(tolerance)
    best = next((f for f in fits if f.get("status") == "converged"), None)
    check = {"tolerance": tolerance, "statistic": "max over bins of |sigma_best - sigma_start| / sigma_start"}
    rec["best_fit_check"] = check
    if best is None:
        check["status"] = "not-checked: no family converged"
        return fits, []
    if ev.fit_side is not None or ev.record:
        check["status"] = "not-checked: fit-side modulation or record mode"
        return fits, [f"emulator_error.from provider: the error was read at the start point only ({check['status']})"]

    def read_at(fit):
        fi = fit["_internal"]
        pt = ev.point(model.values(fi["names"], fi["scales"], fi["t_hat"], fi["fixed"]))
        out = {}
        for group in ev.groups:
            _, preds = ev._evaluate(group, ev.group_point(pt, group), pt)
            for ds, pred in zip(group, preds):
                out[ds.name] = _emulator_cov_of(ds, rec, pred, rec["provider"], f"best fit of family {fit['family']}")
        return out
    try:
        at_best = read_at(best)
    except FitRefused as exc:
        if exc.reason != "evaluation-budget":
            raise
        check["status"] = "not-checked: the evaluation budget is used up"
        return fits, [f"emulator_error.from provider: the error was read at the start point only ({check['status']})"]
    change = max(_max_relative_change(rec["datasets"][n]["added_sigma"], e["added_sigma"]) for n, (_, e) in at_best.items())
    check.update(family=best["family"], max_relative_change=change,
                 added_sigma_best_fit={n: e["added_sigma"] for n, (_, e) in at_best.items()})
    if change <= tolerance:
        check["status"] = "within tolerance: the start-point error is kept"
        return fits, []
    for ds in model.datasets:
        cov, entry = at_best[ds.name]
        _set_emulator_cov(ds, cov)
        start_entry = rec["datasets"][ds.name]
        entry["start_point"] = {"added_sigma": start_entry["added_sigma"]}
        ds.cov_info = dict(ds.cov_info, emulator_error=entry)
        rec["datasets"][ds.name] = entry
    fits = fit_again()
    check["status"] = "refitted once at the best-fit error"
    refit = next((f for f in fits if f.get("family") == best["family"] and f.get("status") == "converged"), None)
    warnings = []
    if refit is not None:
        after = read_at(refit)
        check["max_relative_change_after_refit"] = max(
            _max_relative_change(rec["datasets"][n]["added_sigma"], e["added_sigma"]) for n, (_, e) in after.items())
        if check["max_relative_change_after_refit"] > tolerance:
            warnings.append(f"emulator_error.from provider: after the one refit the error still moves by "
                            f"{check['max_relative_change_after_refit']:.3g} (> {tolerance:g}) between the error's "
                            "point and the new best fit; the result depends on where the error is read")
    else:
        check["max_relative_change_after_refit"] = None
    return fits, warnings


def _gate(ds: Dataset, pred: dict, labels, plan: dict, registry_entry, point_keys, run_record_keys=(),
          require_bin_semantics: bool = False) -> dict:
    """Explicit bin-semantics check (P2), then contracts/comparison/gate.py, on the provider's prediction. With
    require_bin_semantics (a provider declaration that uses the G3 fields) both sides must state bin_semantics."""
    from contracts import CONTRACTS_VERSION
    from contracts.comparison.gate import check as gate_check
    obs = pred.get("observable") or {}
    if require_bin_semantics and not (ds.bin_semantics and obs.get("bin_semantics")):
        raise FitRefused("bin-semantics-missing",
                         f"dataset {ds.name} ({ds.bin_semantics!r}) and provider {registry_entry.provider_id} "
                         f"({obs.get('bin_semantics')!r}): a provider declaration that uses quantity, axis, level or "
                         "isotopic-lis needs bin_semantics on both sides (G3-4)")
    p_sem, p_own = binning_meaning(obs)
    d_sem, d_own = binning_meaning(ds.record["extension"].get("observable") or {})
    if p_sem != d_sem:
        raise FitRefused("bin-semantics-mismatch",
                         f"dataset {ds.name} is declared {ds.bin_semantics!r} ({d_sem}), provider "
                         f"{registry_entry.provider_id} returns {obs.get('bin_semantics')!r} values ({p_sem}); a ratio "
                         "of bin integrals (P2) and a bin-averaged ratio are different quantities, and a ratio-only "
                         "provider has no spectra to convert one into the other")
    missing = sorted(k for k in set(p_own) | set(d_own) if p_own.get(k) != d_own.get(k))
    if missing:
        raise FitRefused("bin-semantics-mismatch", f"dataset {ds.name} and provider {registry_entry.provider_id} do "
                         f"not declare the binning convention(s) {missing} with the same meaning")
    aligned = None
    if p_sem == "ratio of bin integrals (P2)" and obs.get("bin_semantics") != ds.bin_semantics:
        # the same P2 quantity under two labels (bin-averaged fluxes or bin-integrated fluxes, the ratio is the same):
        # the gate compares labels, so it sees the data's label; recorded in the gate record
        aligned = {"from": obs.get("bin_semantics"), "to": ds.bin_semantics, "meaning": p_sem}
        pred = dict(pred, observable=dict(obs, bin_semantics=ds.bin_semantics))
    comp = registry_entry.component
    bindings = {"experiments": [], "theory": []}
    if comp.startswith("theory:"):
        bindings["theory"] = [{"profile": comp, "version": registry_entry.version}]
    doc = {"contract_version": CONTRACTS_VERSION, "artifact_id": f"provider-{registry_entry.provider_id}-{ds.name}",
           "artifact_type": "prediction", "objective": f"prediction of provider {registry_entry.provider_id} for "
           f"dataset {ds.name} at the start point of a propagation fit", "bindings": bindings,
           "versions": {"plugin": "", "contracts": CONTRACTS_VERSION, "profiles": {}},
           "provenance": {"producer_skill": "hep-statistics", "created": date.today().isoformat(), "evidence_ids": []},
           "inputs": [], "outputs": [], "status": list(labels), "unresolved_inputs": [], "extension": pred}
    pp = pred.get("parameter_point") or {}
    cond = dict((plan or {}).get("measurement_conditions") or {})
    # the parameters sent to the provider (and its echo of them in its own units) are what is fitted or fixed, so they
    # are passed as conditions equal to the point's values; every other parameter_point key (for example a
    # cross-section set) must be stated in gate_plan.measurement_conditions and match
    for key in set(point_keys) | {"model_parameters"}:
        if key in pp:
            cond[key] = pp[key]
    # run_record_keys: parameter_point keys that record how the provider ran this point (a run name made from the
    # point hash, the substitutions the code made for this point), not conditions of the measurement; their values
    # are kept in the gate record, not compared
    for key in run_record_keys:
        if key in pp:
            cond[key] = pp[key]
    res = gate_check(doc, ds.record, dict(plan or {}, measurement_conditions=cond))
    if not res.get("comparable"):
        raise FitRefused("not-comparable", f"dataset {ds.name}: the comparison gate refused the prediction: " + json.dumps(
            [{k: m.get(k) for k in ("field", "reason")} for m in res.get("mismatches", [])][:5] + res.get("findings", [])[:3]))
    return {"dataset": ds.name, "comparable": True, "status": res.get("status"),
            "carried_statuses": res.get("carried_statuses") or [],
            "run_record_not_compared": {k: pp[k] for k in run_record_keys if k in pp},
            **({"bin_semantics_aligned": aligned} if aligned else {})}


# --------------------------------------------------------------------------- the model
def rigidity_shift_at_data(y, edges, width_tv, quantity) -> np.ndarray:
    """|g + k| w R~ y per bin (escalation 60): the first-order rigidity shift at nu = 1 evaluated at the data, with g
    from a local quadratic in ln y against ln R~ over the five nearest bins (fewer at the ends, at least three)."""
    y = np.asarray(y, dtype=float)
    e = np.asarray(edges, dtype=float)
    r = np.sqrt(e[:-1] * e[1:])
    if len(y) < 3 or np.any(y <= 0):
        raise FitInputError("the shift at the data needs at least three bins of positive values")
    x, ly, g = np.log(r), np.log(y), np.zeros(len(y))
    for i in range(len(y)):
        lo = max(0, min(i - 2, len(y) - 5))
        sl = slice(lo, min(len(y), lo + 5))
        c = np.polyfit(x[sl], ly[sl], 2 if len(x[sl]) >= 4 else 1)
        g[i] = np.polyval(np.polyder(c), x[i])
    return np.abs(g + RIGIDITY_SHIFT_JACOBIAN[quantity]) * (width_tv / 1000.0) * r * y


def rigidity_scale_in_covariance(ds, base: Path) -> str | None:
    """Why the dataset's covariance holds (or may hold) rigidity_scale, else None: a component of that name, or a
    covariance file whose component list keeps it in the matrix or has no component list to check."""
    for c in (ds.cov_info or {}).get("components") or []:
        if c.get("component") == "rigidity_scale":
            return "its uncertainty components include rigidity_scale"
        ref = c.get("ref")
        if ref:
            try:
                doc = json.loads((Path(base) / ref).read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                return f"covariance file {ref} cannot be read to check it ({exc})"
            comps = doc.get("components") if isinstance(doc, dict) else None
            if not isinstance(comps, list):
                return f"covariance file {ref} lists no components, so leaving out rigidity_scale cannot be checked"
            if any(isinstance(x, dict) and x.get("name") == "rigidity_scale" and x.get("in_matrix") is not False
                   for x in comps):
                return f"covariance file {ref} keeps rigidity_scale in its matrix"
    return None


def _nu_bounds(model):
    """(lower, upper) arrays of model's nuisances (n_nu of them): NU_BOUNDS for a component multiplier,
    RIGIDITY_SHIFT_BOUNDS for the rigidity shift (N2 step 4)."""
    nus = list(getattr(model, "nuisances", None) or [])
    b = [RIGIDITY_SHIFT_BOUNDS if n.get("kind") == RIGIDITY_SCALE else NU_BOUNDS for n in nus]
    n_nu = getattr(model, "n_nu", len(b))   # set by bind_channels; a stand-in model may carry no nuisance records
    if len(b) != n_nu:
        b = [NU_BOUNDS] * n_nu
    return np.array([x[0] for x in b], dtype=float), np.array([x[1] for x in b], dtype=float)


class Model:
    """Datasets, parameters, multipliers: chi2 with the multipliers profiled at every transport point."""

    def __init__(self, cfg, datasets, evaluator, domain):
        self.datasets, self.ev, self.domain = datasets, evaluator, domain
        params = _keys(cfg.get("parameters") or {}, list(cfg.get("parameters") or {}), "parameters")
        if not params:
            raise FitInputError("parameters must name at least one transport parameter with its start value")
        self.params = {}
        for name, spec in params.items():
            spec = _keys(spec, {"start", "scale", "step", "prior", "enters_squared"}, f"parameters.{name}")
            scale = spec.get("scale", "linear")
            if scale not in ("log", "linear"):
                raise FitInputError(f"parameters.{name}.scale must be 'log' or 'linear'")
            start = _num(spec.get("start"), f"parameters.{name}.start")
            if scale == "log" and start <= 0:
                raise FitInputError(f"parameters.{name}.start must be > 0 on a log axis")
            step = spec.get("step")
            if step is not None and _num(step, f"parameters.{name}.step") <= 0:
                raise FitInputError(f"parameters.{name}.step must be > 0 (a difference step in the fit coordinate)")
            prior = None
            if spec.get("prior") is not None:
                pr = _keys(spec["prior"], {"mean", "sigma"}, f"parameters.{name}.prior")
                prior = (_num(pr.get("mean"), f"parameters.{name}.prior.mean"),
                         _num(pr.get("sigma"), f"parameters.{name}.prior.sigma"))
                if prior[1] <= 0:
                    raise FitInputError(f"parameters.{name}.prior.sigma must be > 0")
            squared = spec.get("enters_squared", False)
            if not isinstance(squared, bool):
                raise FitInputError(f"parameters.{name}.enters_squared must be true or false")
            if squared and (scale != "linear" or (domain.get(name) or {}).get("min") != 0):
                raise FitInputError(f"parameters.{name}.enters_squared needs a linear axis whose provider domain "
                                    f"starts at 0 (the retries fit in {name}^2 on [0, max^2])")
            self.params[name] = {"start": start, "scale": scale, "step": None if step is None else float(step),
                                 "prior": prior, "enters_squared": squared}
        self.nuisances = []
        for k, n in enumerate(cfg.get("nuisances") or []):
            n = _keys(n, {"name", "kind", "channel", "parent", "prior_sigma", "aux", "widths_tv", "tabulated"},
                      f"nuisances[{k}]")
            if not isinstance(n.get("name"), str) or not n["name"]:
                raise FitInputError(f"nuisances[{k}].name is required")
            if n.get("kind") in REFUSED_NUISANCES:
                raise FitRefused("nuisance-not-supported", f"nuisance {n['name']} ({n['kind']}): "
                                 f"{REFUSED_NUISANCES[n['kind']]}; provider {evaluator.provider_id} offers neither")
            if n.get("kind") not in SUPPORTED_NUISANCES:
                raise FitInputError(f"nuisances[{k}].kind must be one of {list(SUPPORTED_NUISANCES) + list(REFUSED_NUISANCES)}")
            if n.get("kind") == RIGIDITY_SCALE:
                self.nuisances.append(self._rigidity_scale(n, k))
                continue
            if "widths_tv" in n or "tabulated" in n:
                raise FitInputError(f"nuisances[{k}].widths_tv and .tabulated belong to kind {RIGIDITY_SCALE} only")
            sig = n.get("prior_sigma")
            if sig is not None and _num(sig, f"nuisances[{k}].prior_sigma") <= 0:
                raise FitInputError(f"nuisances[{k}].prior_sigma must be > 0 or null (free)")
            self.nuisances.append({"name": n["name"], "kind": n["kind"], "channel": n.get("channel"),
                                   "parent": n.get("parent"), "prior_sigma": None if sig is None else float(sig),
                                   "aux": _num(n.get("aux", 1.0), f"nuisances[{k}].aux")})
        if sum(1 for n in self.nuisances if n.get("kind") == RIGIDITY_SCALE) > 1:
            raise FitInputError(f"at most one {RIGIDITY_SCALE} nuisance: the shift is one parameter shared by every "
                                "dataset (N2-3); give each dataset its width in widths_tv")
        self.mult_of_channel: dict = {}
        self.channels: list = []

    def _rigidity_scale(self, n, k) -> dict:
        """The one standardised rigidity shift (N2 step 4, escalation 58): prior N(0, 1), aux 0, and the transcribed
        width of every dataset it acts on; a dataset outside widths_tv is not shifted."""
        for key, want in (("prior_sigma", 1.0), ("aux", 0.0)):
            if key in n and (n[key] is None or _num(n[key], f"nuisances[{k}].{key}") != want):
                raise FitInputError(f"nuisances[{k}] ({RIGIDITY_SCALE}): {key} is {want:g} (the shift is standardised; "
                                    "each dataset's width goes into widths_tv)")
        if n.get("channel") is not None or n.get("parent") is not None:
            raise FitInputError(f"nuisances[{k}] ({RIGIDITY_SCALE}): no channel or parent, it shifts the rigidity")
        widths = n.get("widths_tv")
        if not isinstance(widths, dict) or not widths:
            raise FitInputError(f"nuisances[{k}].widths_tv: one width in TV^-1 per dataset the shift acts on")
        by_name = {ds.name: ds for ds in self.datasets}
        out = {}
        for name, w in widths.items():
            ds = by_name.get(name)
            if ds is None:
                raise FitInputError(f"nuisances[{k}].widths_tv: {name!r} is not a dataset of this fit")
            w = _num(w, f"nuisances[{k}].widths_tv.{name}")
            if w <= 0:
                raise FitInputError(f"nuisances[{k}].widths_tv.{name} must be > 0 (TV^-1)")
            if ds.axis != "rigidity":
                raise FitInputError(f"nuisances[{k}].widths_tv.{name}: the dataset is on axis {ds.axis}; the rigidity "
                                    "shift acts on rigidity-axis datasets only")
            if ds.quantity not in RIGIDITY_SHIFT_JACOBIAN:
                raise FitInputError(f"nuisances[{k}].widths_tv.{name}: quantity {ds.quantity!r}; the shift is "
                                    f"defined for {sorted(RIGIDITY_SHIFT_JACOBIAN)}")
            if len(ds.y) < 2:
                raise FitInputError(f"nuisances[{k}].widths_tv.{name}: the local slope needs at least two bins")
            out[name] = w
        tab = n.get("tabulated")
        if not isinstance(tab, dict) or set(tab) != set(out):
            raise FitInputError(f"nuisances[{k}].tabulated: the record with the tabulated rigidity_scale column of "
                                f"every dataset in widths_tv ({sorted(out)}), so that the part the shift does not "
                                "carry is restored to its covariance (escalation 60)")
        return {"name": n["name"], "kind": RIGIDITY_SCALE, "channel": None, "parent": None, "prior_sigma": 1.0,
                "aux": 0.0, "widths_tv": out, "tabulated": dict(tab)}

    def restore_rigidity_remainder(self, base: Path) -> dict:
        """Escalation 60: for every dataset the rigidity shift acts on, add to its covariance the fully correlated block
        r r^T, r = sqrt(max(tab^2 - shift^2, 0)) per bin, with tab the record's tabulated rigidity_scale column and
        shift = |g + k| w R~ y evaluated once at the data (g from a local quadratic in ln y against ln R~ over five
        bins). Refused when the dataset's covariance already holds rigidity_scale, or when that cannot be checked.
        Returns {dataset: summary}, also kept in the dataset's cov_info."""
        done = {}
        for n in self.nuisances:
            if n.get("kind") != RIGIDITY_SCALE:
                continue
            by_name = {ds.name: ds for ds in self.datasets}
            for name, ref in n["tabulated"].items():
                ds = by_name[name]
                why = rigidity_scale_in_covariance(ds, base)
                if why:
                    raise FitInputError(f"dataset {name}: {why}; with a rigidity-scale nuisance the covariance must "
                                        "leave rigidity_scale out (an H2 @no-rigidity-scale member, escalation 18)")
                rec = _load(ref, base, f"nuisances.{n['name']}.tabulated.{name}")
                tabulated_record = ((rec or {}).get("extension") or {}).get("data") or {}
                tabulated_values = np.asarray(tabulated_record.get("values") or [], dtype=float)
                tabulated_edges = np.asarray(tabulated_record.get("edges") or [], dtype=float)
                if (tabulated_values.shape != ds.y.shape or tabulated_edges.shape != (len(ds.y) + 1,)
                        or not np.allclose(tabulated_values, ds.y, rtol=1e-12, atol=0)
                        or not np.allclose(tabulated_edges, ds.edges, rtol=1e-12, atol=0)):
                    raise FitInputError(f"nuisances.{n['name']}.tabulated.{name}: the record's values and edges "
                                        "are not the dataset's")
                cols = [c for c in tabulated_record.get("uncertainties") or [] if isinstance(c, dict)
                        and c.get("name") == "rigidity_scale"]
                if len(cols) != 1 or len(cols[0].get("values") or []) != len(ds.y):
                    raise FitInputError(f"nuisances.{n['name']}.tabulated.{name}: one rigidity_scale column with "
                                        f"{len(ds.y)} values is required")
                tab = np.abs(np.asarray(cols[0]["values"], dtype=float))
                shift = rigidity_shift_at_data(ds.y, ds.edges, n["widths_tv"][name], ds.quantity)
                rem = np.sqrt(np.maximum(tab ** 2 - shift ** 2, 0.0))
                ds.set_covariance(ds.cov + np.outer(rem, rem))
                summary = {"tabulated": tab.tolist(), "shift_at_data": shift.tolist(), "remainder": rem.tolist(),
                           "correlation": "fully-correlated within the dataset", "rule": "escalation 60",
                           "source": ref if isinstance(ref, str) else "inline record"}
                ds.cov_info = dict(ds.cov_info, rigidity_scale_remainder=summary)
                done[name] = summary
        return done

    def nu_bounds(self):
        """(lower, upper) arrays of the nuisances: NU_BOUNDS for a multiplier, RIGIDITY_SHIFT_BOUNDS for the shift."""
        return _nu_bounds(self)

    def channel_nuisances(self) -> list:
        """The nuisances that multiply provider components (every kind but the rigidity shift)."""
        return [n for n in self.nuisances if n.get("kind") != RIGIDITY_SCALE]

    def rigidity_shift(self, ds, arr) -> np.ndarray:
        """d mu / d nu of dataset ds at nu = 0, from its components arr (channels x bins) summed with unit multipliers:
        -(g + k) w R~ mu (N2 step 4). Zero when no rigidity-scale nuisance names ds. The multipliers' own change of
        mu enters only at second order ((m - 1) nu)."""
        for n in self.nuisances:
            if n.get("kind") == RIGIDITY_SCALE and ds.name in n["widths_tv"]:
                mu = np.asarray(arr, dtype=float).sum(axis=0)
                edges = np.asarray(ds.edges, dtype=float)
                r = np.sqrt(edges[:-1] * edges[1:])
                if not np.all(np.isfinite(mu)):   # record mode (--record-missing): a point not yet in the cache
                    return np.full(len(ds.y), np.nan)
                if np.any(mu <= 0):
                    raise FitRefused("rigidity-scale-undefined", f"dataset {ds.name}: the rigidity shift needs a "
                                     "positive finite prediction in every bin for its local slope")
                g = np.gradient(np.log(mu), np.log(r))
                w_gv = n["widths_tv"][ds.name] / 1000.0
                return -(g + RIGIDITY_SHIFT_JACOBIAN[ds.quantity]) * w_gv * r * mu
        return np.zeros(len(ds.y))

    def bind_channels(self, channels) -> None:
        """Map each multiplier to its channel(s) once the provider's components are known."""
        self.channels = list(channels)
        owner: dict = {}
        for j, n in enumerate(self.nuisances):
            if n.get("kind") == RIGIDITY_SCALE:
                continue
            if n["kind"] == "production-norm":
                hit = [c for c in channels if c == n["channel"]]
            else:
                hit = [c for c in channels if c.split("->")[0] == n["parent"]]
            if not hit:
                raise FitInputError(f"nuisance {n['name']}: no provider component matches "
                                    f"{n['channel'] or n['parent']!r}; components: {channels}")
            for c in hit:
                if c in owner:
                    raise FitInputError(f"nuisances {owner[c]} and {n['name']} both multiply component {c}: they are "
                                        "exactly degenerate; declare one")
                owner[c] = n["name"]
                self.mult_of_channel[c] = j
        self.n_nu = len(self.nuisances)
        # design: A[c, j] = 1 when multiplier j acts on channel c
        self.assign = np.zeros((len(channels), self.n_nu))
        for i, c in enumerate(channels):
            if c in self.mult_of_channel:
                self.assign[i, self.mult_of_channel[c]] = 1.0

    # ---- fit coordinates
    def coords(self, free):
        names = [n for n in self.params if n in free]
        scales = [self.params[n]["scale"] for n in names]
        bounds = []
        for n, s in zip(names, scales):
            d = self.domain[n]
            lo, hi = d["min"], d["max"]
            if s == "log" and lo <= 0:
                raise FitInputError(f"parameter {n}: a log axis needs a positive domain, the provider gives min {lo}")
            bounds.append((_to_fit(lo, s), _to_fit(hi, s)))
        return names, scales, bounds

    def steps(self, names):
        """Difference steps in the fit coordinates of names, or None when no parameter states one (then the
        optimizer's own steps and 1e-4 x max(1, |t|) are used, as for a provider without numerical noise)."""
        given = [self.params[n]["step"] for n in names]
        if all(g is None for g in given):
            return None
        return [g for g in given]

    def values(self, names, scales, t, fixed) -> dict:
        """Natural values at fit coordinates t; a value that leaves the domain only by the rounding of exp(ln p) is set
        to the domain edge (a point really outside is left for the provider to refuse)."""
        out = dict(fixed)
        for n, s, x in zip(names, scales, t):
            v = _natural(x, s)
            d = self.domain.get(n)
            if d is not None:
                for edge in (d["min"], d["max"]):
                    if abs(v - edge) <= 1e-12 * max(abs(edge), 1e-300):
                        v = float(edge)
            out[n] = v
        return out

    # ---- chi2 with the multipliers profiled
    def pieces(self, comps_by_ds, ys=None, aux=None, extra_cov=None):
        """Whitened design for the linear multipliers: returns (b, A, chol per dataset, prior rows)."""
        bs, As = [], []
        for ds in self.datasets:
            arr = comps_by_ds[ds.name]                       # channels x bins
            y = ds.y if ys is None else ys[ds.name]
            chol = ds.chol if extra_cov is None else extra_cov[ds.name]
            unassigned = arr[self.assign.sum(axis=1) == 0].sum(axis=0) if self.n_nu else arr.sum(axis=0)
            bs.append(np.linalg.solve(chol, y - unassigned))
            if self.n_nu:
                design = arr.T @ self.assign
                for j, n in enumerate(self.nuisances):
                    if n.get("kind") == RIGIDITY_SCALE:
                        design[:, j] = self.rigidity_shift(ds, arr)
                As.append(np.linalg.solve(chol, design))
        b = np.concatenate(bs)
        A = np.vstack(As) if self.n_nu else np.zeros((len(b), 0))
        aux = [n["aux"] for n in self.nuisances] if aux is None else aux
        rows_b, rows_a = [], []
        for j, n in enumerate(self.nuisances):
            if n["prior_sigma"] is not None:
                e = np.zeros(self.n_nu)
                e[j] = 1.0 / n["prior_sigma"]
                rows_a.append(e)
                rows_b.append(aux[j] / n["prior_sigma"])
        if rows_a:
            A = np.vstack([A, np.array(rows_a)])
            b = np.concatenate([b, np.array(rows_b)])
        return b, A

    def profiled(self, comps_by_ds, ys=None, aux=None, extra_cov=None):
        """(residual vector, nu_hat): the multipliers at their exact conditional minimum (linear least squares)."""
        b, A = self.pieces(comps_by_ds, ys, aux, extra_cov)
        if self.n_nu == 0:
            return b, np.zeros(0)
        if not (np.all(np.isfinite(A)) and np.all(np.isfinite(b))):   # record mode: a point not yet in the cache
            return np.full(len(b), np.nan), np.full(self.n_nu, np.nan)
        nu, *_ = np.linalg.lstsq(A, b, rcond=None)
        lo, hi = self.nu_bounds()
        if np.any(nu < lo) or np.any(nu > hi):
            # outside the multiplier bounds (a negative norm or abundance is unphysical): the bounded solution
            nu = optimize.lsq_linear(A, b, bounds=(lo, hi), method="bvls").x
        return b - A @ nu, nu

    def residual_at(self, comps_by_ds, nu, ys=None, aux=None, extra_cov=None):
        b, A = self.pieces(comps_by_ds, ys, aux, extra_cov)
        return b - A @ np.asarray(nu, dtype=float)

    def n_points(self) -> int:
        return int(sum(len(ds.y) for ds in self.datasets))

    # ---- parameter priors (F1)
    def has_priors(self) -> bool:
        return any(spec["prior"] is not None for spec in self.params.values())

    def prior_residuals(self, names, scales, t):
        """((p - mean) / sigma) of every free parameter with a prior, in its own units, at fit coordinates t."""
        return np.array([(_natural(x, sc) - self.params[n]["prior"][0]) / self.params[n]["prior"][1]
                         for n, sc, x in zip(names, scales, t) if self.params[n]["prior"] is not None])

    def prior_fisher(self, names, scales, t):
        """Diagonal Fisher term of the priors in the fit coordinates: (dp/dt / sigma)^2."""
        diag = [((_natural(x, sc) if sc == "log" else 1.0) / self.params[n]["prior"][1]) ** 2
                if self.params[n]["prior"] is not None else 0.0 for n, sc, x in zip(names, scales, t)]
        return np.diag(diag) if diag else np.zeros((0, 0))


# --------------------------------------------------------------------------- one fit
def _offset(v, grid):
    """An offset from the best fit; on the grid (noise-aware fits) rounded to 10 significant digits, so that the
    verdict, the noise stencil and the Fisher matrix ask the provider for bit-identical points (one cached run)."""
    return float(f"{v:.10g}") if grid else v


def _verdict(nll_abs, x_abs, bounds_abs, held, steps=None, polish=0, edm_tol=None, grid=False):
    """fit_diagnostics verdict on the interior, non-held coordinates; boundary_kkt on the coordinates at a bound.
    Judged in offsets from the best fit, so the verdict's difference steps are 1e-4 in every fit coordinate whatever
    its value (newton_fit steps 1e-4 x max(1, |x|), which for ln D0 ~ 66 would be a sizeable fraction of sigma).
    With steps (a provider with numerical noise, parameters.<name>.step) the offsets are measured in units of
    step / 1e-4, so the Hessian's difference step is the stated step and boundary_kkt's is 1e-2 of it.
    With polish > 0, newton_fit first takes up to that many damped Newton steps in the interior coordinates (kept
    inside the bounds) and the verdict is on the point it reaches, returned as "x".
    edm_tol (noise-aware fits, optimizer.noise) replaces fit_diagnostics' EDM_TOL and is recorded as edm_threshold;
    grid puts the offsets on the grid of _offset."""
    from core.stats.fit_diagnostics import EDM_TOL, boundary_kkt, newton_fit
    x0 = [float(v) for v in x_abs]
    unit = [1.0 if steps is None or steps[i] is None else steps[i] / 1e-4 for i in range(len(x0))]
    kkt_scale = 1.0 if steps is None else 1e-2

    tol = EDM_TOL if edm_tol is None else float(edm_tol)

    def nll(d):
        return nll_abs([a + _offset(b * u, grid) for a, b, u in zip(x0, d, unit)])
    x = [0.0] * len(x0)
    bounds = [((lo - c) / u, (hi - c) / u) for (lo, hi), c, u in zip(bounds_abs, x0, unit)]
    at_bound, kkt = [], []
    for i, (lo, hi) in enumerate(bounds):
        if i in held:
            continue
        span = hi - lo
        if x[i] <= lo + 1e-9 * span:
            ok, d = boundary_kkt(nll, x, i, lo, scale=kkt_scale)
            at_bound.append(i)
            kkt.append({"index": i, "bound": "lower", "ok": bool(ok), "derivative": _r(d)})
        elif x[i] >= hi - 1e-9 * span:
            def flipped(z, i=i):
                w = list(z)
                w[i] = -w[i]
                return nll(w)
            z = list(x)
            z[i] = -z[i]
            ok, d = boundary_kkt(flipped, z, i, -hi, scale=kkt_scale)
            at_bound.append(i)
            kkt.append({"index": i, "bound": "upper", "ok": bool(ok), "derivative": _r(d)})
    judged = [i for i in range(len(x)) if i not in held and i not in at_bound]

    def reduced(z):
        w = list(x)
        for i, v in zip(judged, z):
            w[i] = v
        return nll(w)
    if polish:
        def clipped(z):
            return reduced([min(max(v, bounds[i][0]), bounds[i][1]) for i, v in zip(judged, z)])
        start = [x[i] for i in judged]
        res = newton_fit(clipped, start, max_iter=polish, edm_tol=tol)
        moved = [min(max(v, bounds[i][0]), bounds[i][1]) for i, v in zip(judged, res.x)]
        if all(math.isfinite(v) for v in moved) and moved != list(res.x):
            res = newton_fit(reduced, moved, max_iter=0, edm_tol=tol)    # judged where it was clipped back
        elif not all(math.isfinite(v) for v in moved):
            moved = start
            res = newton_fit(reduced, moved, max_iter=0, edm_tol=tol)
        for i, v in zip(judged, moved):
            x[i] = v
    else:
        res = newton_fit(reduced, [x[i] for i in judged], max_iter=0, edm_tol=tol)
    ok = res.ok and all(k["ok"] for k in kkt)
    reasons = list(res.reasons) + [f"kkt_{k['bound']}_{k['index']}" for k in kkt if not k["ok"]]
    out = {"status": "converged" if ok else "failed", "reasons": reasons, "edm": _r(res.edm),
           "judged": judged, "held": sorted(held), "at_bound": at_bound, "kkt": kkt}
    if edm_tol is not None:
        out["edm_threshold"] = tol
    if polish:
        out["x"] = [a + _offset(b * u, grid) for a, b, u in zip(x0, x, unit)]
    return out


def _fisher_full(model, names, scales, t, fixed, nu, step=1e-4, bounds=None, steps=None):
    """Fisher matrix in (transport fit coordinates, multipliers) at (t, nu) with the multiplier priors, by central
    differences of the provider components (2 evaluations per transport coordinate; one-sided at a domain bound, so
    the provider is never asked outside its domain). The difference step is parameters.<name>.step when stated, or
    steps (a noise-aware fit: the steps sized from the noise floor, the same points as its verdict)."""
    k = len(names)
    J = _whitened_jacobian(model, names, scales, t, fixed, nu, step, bounds, steps)
    F = J.T @ J
    for j, n in enumerate(model.nuisances):
        if n["prior_sigma"] is not None:
            F[k + j, k + j] += 1.0 / n["prior_sigma"] ** 2
    return F


def _whitened_jacobian(model, names, scales, t, fixed, nu, step=1e-4, bounds=None, steps=None):
    """The whitened data-row Jacobian behind _fisher_full: columns (transport fit coordinates, multipliers), rows the
    datasets' bins whitened by their covariance; the same provider points as _fisher_full (break-toys, N2-2)."""
    k = len(names)
    bounds = bounds or model.coords(names)[2]
    stated = list(steps) if steps is not None else (model.steps(names) or [None] * k)
    comps0 = model.ev.components(model.values(names, scales, t, fixed))
    mult = _multipliers(model, nu)
    cols = []
    for i in range(k):
        h = stated[i] if stated[i] is not None else step * max(1.0, abs(t[i]))
        tp, tm = list(t), list(t)
        tp[i] = min(t[i] + h, bounds[i][1])
        tm[i] = max(t[i] - h, bounds[i][0])
        cp = model.ev.components(model.values(names, scales, tp, fixed))
        cm = model.ev.components(model.values(names, scales, tm, fixed))
        col = []
        for ds in model.datasets:
            d = ((cp[ds.name] - cm[ds.name]) / (tp[i] - tm[i])).T @ mult
            col.append(np.linalg.solve(ds.chol, d))
        cols.append(np.concatenate(col))
    for j in range(model.n_nu):
        col = []
        for ds in model.datasets:
            d = (model.rigidity_shift(ds, comps0[ds.name]) if model.nuisances[j].get("kind") == RIGIDITY_SCALE
                 else comps0[ds.name].T @ model.assign[:, j])
            col.append(np.linalg.solve(ds.chol, d))
        cols.append(np.concatenate(col))
    return np.array(cols).T if cols else np.zeros((model.n_points(), 0))


def _difference_jacobian(fun, steps, lo, hi):
    """Forward-difference Jacobian of fun with the stated steps (backward at an upper bound, so no point leaves the
    box), for least_squares; "2-point" (scipy's own relative steps) when no step is stated. The point itself is
    evaluated again, which the evaluator's memo answers without a provider call."""
    if steps is None:
        return "2-point"
    lo, hi = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)

    def jac(t):
        t = np.asarray(t, dtype=float)
        f0 = fun(t)
        cols = []
        for i, h in enumerate(steps):
            h = h if h is not None else 1e-4 * max(1.0, abs(t[i]))
            if t[i] + h > hi[i]:
                h = -h
            tp = t.copy()
            tp[i] += h
            cols.append((fun(tp) - f0) / h)
        return np.array(cols).T
    return jac


def _central_jacobian(fun, steps, lo, hi):
    """Central-difference Jacobian with the stated steps (one-sided where a step would leave the box), for the fits on
    a response model or an emulator, whose evaluations are cheap: no O(step) bias in the minimum, so the verdict
    (central differences, EDM <= 1e-5) judges the point the optimizer found."""
    lo, hi = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)

    def jac(t):
        t = np.asarray(t, dtype=float)
        f0 = None
        cols = []
        for i, h in enumerate(steps):
            h = h if h is not None else 1e-4 * max(1.0, abs(t[i]))
            up, down = t.copy(), t.copy()
            up[i] += h
            down[i] -= h
            if up[i] <= hi[i] and down[i] >= lo[i]:
                cols.append((fun(up) - fun(down)) / (2 * h))
                continue
            f0 = fun(t) if f0 is None else f0
            cols.append((fun(up) - f0) / h if up[i] <= hi[i] else (f0 - fun(down)) / h)
        return np.array(cols).T
    return jac


def _active_bounds(t, g, lo, hi) -> list:
    """The KKT-active bound coordinates of the staged search (escalation 67): i is active exactly when t_i is on its
    upper bound (t_i >= hi_i) with g_i < 0, or on its lower bound (t_i <= lo_i) with g_i > 0, g = J^T r the gradient
    of -ln L; that is, on a bound with the descent direction -g_i pointing out of the domain. Every other coordinate
    is free; a coordinate on a bound whose gradient is zero or points inward is released (free)."""
    return [i for i in range(len(t)) if (t[i] >= hi[i] and g[i] < 0) or (t[i] <= lo[i] and g[i] > 0)]


def _staged_lm(resid, t0, steps, lo, hi, stages, barrier) -> tuple:
    """Staged Levenberg-Marquardt start search (optimizer.search 'staged-lm'; N2, escalations 66 and 67). Every point
    a stage needs is known before the stage's values, so record mode (barrier) can run each stage as one campaign.

    Stage 0: residuals and forward-difference Jacobian J (stated steps, _difference_jacobian) at the start t0.
    At the current point t (residuals r, J): g = J^T r, A = J^T J (Gauss-Newton; -ln L = r.r / 2). The KKT-active
    bound coordinates (_active_bounds) are held: the free set F is every other coordinate (projected search,
    escalation 67). If the predicted decrease of -2 ln L over F, g_F^T A_FF^+ g_F, is at or below SEARCH_STOP_DECREASE
    the search stops: converged. Else stage k evaluates the trial t_z = clip(t + s), s_F from
    (A_FF + lambda diag(A_FF)) s_F = -g_F and s = 0 on the held coordinates, together with its own Jacobian (one
    campaign: the trial and its forward differences). The trial is accepted when -2 ln L falls (lambda x 0.1), else
    rejected (lambda x 10) and the next trial is taken from t again. The search fails after SEARCH_MAX_REJECTIONS
    rejected trials in a row and stops at the stage cap. Returns (t, J at t, record); a search that did not converge
    has record['status'] 'failed' and its reason, and the caller judges nothing at its point. With no coordinate on a
    bound the search is the unprojected one of escalation 66, point for point."""
    t = np.asarray(t0, dtype=float).copy()
    lo, hi = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)
    jacf = _difference_jacobian(resid, steps, lo, hi)
    r, J = resid(t), jacf(t)
    barrier("search-0")
    lam, rejected, hist = SEARCH_DAMPING_START, 0, []
    f = float(r @ r)
    rec = {"method": "staged Levenberg-Marquardt (Marquardt scaling), forward-difference Jacobian with the stated "
                     "steps; one stage = the trial point and its Jacobian; KKT-active bound coordinates held "
                     "(projected)", "lambda0": SEARCH_DAMPING_START, "stop_m2lnl": SEARCH_STOP_DECREASE,
           "max_rejections": SEARCH_MAX_REJECTIONS, "max_stages": stages, "m2lnl_start": f, "stages": hist}

    def projected(J, r):
        g, A = J.T @ r, J.T @ J
        held = _active_bounds(t, g, lo, hi)
        free = [i for i in range(len(t)) if i not in held]
        g_free, a_free = g[free], A[np.ix_(free, free)]
        return g, A, held, free, (float(g_free @ np.linalg.pinv(a_free) @ g_free) if free else 0.0)
    for k in range(1, stages + 1):
        g, A, held, free, pred = projected(J, r)
        if pred <= SEARCH_STOP_DECREASE:
            return t, J, dict(rec, status="converged", stages_used=k - 1, m2lnl=f, predicted_decrease=pred,
                              held_at_bound=held)
        AF = A[np.ix_(free, free)]
        damp = np.diag(lam * np.maximum(np.diag(AF), 1e-12))
        s = np.zeros(len(t))
        s[free] = np.linalg.lstsq(AF + damp, -g[free], rcond=None)[0]
        t_z = np.clip(t + s, lo, hi)
        r_z, J_z = resid(t_z), jacf(t_z)
        barrier(f"search-{k}")
        f_z = float(r_z @ r_z)
        ok = bool(np.isfinite(f_z) and f_z < f)
        hist.append({"stage": k, "lambda": lam, "predicted_decrease": pred, "held_at_bound": held,
                     "m2lnl_trial": f_z, "accepted": ok, "point": t_z.tolist()})
        if ok:
            t, r, J, f = t_z, r_z, J_z, f_z
            lam, rejected = max(lam * SEARCH_DAMPING_DOWN, SEARCH_DAMPING_RANGE[0]), 0
        else:
            lam, rejected = min(lam * SEARCH_DAMPING_UP, SEARCH_DAMPING_RANGE[1]), rejected + 1
            if rejected >= SEARCH_MAX_REJECTIONS:
                return t, J, dict(rec, status="failed", reason="search-stalled", stages_used=k, m2lnl=f)
    g, A, held, free, pred = projected(J, r)
    if pred <= SEARCH_STOP_DECREASE:
        return t, J, dict(rec, status="converged", stages_used=stages, m2lnl=f, predicted_decrease=pred,
                          held_at_bound=held)
    return t, J, dict(rec, status="failed", reason="search-stage-cap", stages_used=stages, m2lnl=f,
                      predicted_decrease=pred, held_at_bound=held)


def _snap_to_bounds(nll, t, steps, lo, hi):
    """A bounded optimizer stops strictly inside the box; a coordinate within one stated difference step of a bound
    would make the verdict's differences straddle the bound. Such a coordinate is set on the bound when that does not
    raise -ln L by more than the noise allowance 1e-6, so the bound is judged by boundary_kkt instead."""
    t = np.asarray(t, dtype=float).copy()
    base = nll(t)
    for i, h in enumerate(steps):
        if h is None:
            continue
        for edge in (lo[i], hi[i]):
            if 0 < abs(t[i] - edge) < h:
                trial = t.copy()
                trial[i] = edge
                value = nll(trial)
                if value <= base + 1e-6:
                    t, base = trial, value
    return t


def _interior(t, bounds, held) -> list:
    """Coordinates the verdict judges by the interior criterion: not held, not on a domain bound (as in _verdict)."""
    out = []
    for i, (lo, hi) in enumerate(bounds):
        span = hi - lo
        if i not in held and lo + 1e-9 * span < t[i] < hi - 1e-9 * span:
            out.append(i)
    return out


def _noise_floor(nll, t, F, held, bounds, cfg) -> dict:
    """Noise floor of -2 ln L at the best fit t (optimizer.noise; VALIDATION.md CRPROP-K1). Declared: taken as given.
    Measured: for each interior coordinate i (at most max_evaluations / 4 of them, in order), -ln L at
    t + j s_i e_i, j = -2..2, s_i = NOISE_STENCIL / sqrt(F_ii) (F the least-squares Fisher matrix), a quadratic in j
    fitted by least squares, and sigma_f^2 = sum RSS_i / (2 m) (2 residual degrees of freedom per coordinate): over
    +-0.04 conditional sigma the smooth part of -ln L is a quadratic far below the noise, so the residual is the
    non-smooth part (a deterministic provider gives nothing by repeating a point). sigma_m2lnl = 2 sigma_f, or None
    with a reason when no coordinate can be measured (then the fit keeps fit_diagnostics' threshold)."""
    if cfg["mode"] == "declared":
        return {"mode": "declared", "sigma_m2lnl": cfg["sigma_m2lnl"], "evaluations": 0}
    t = [float(v) for v in t]
    budget = cfg["max_evaluations"]
    cand = []
    for i in _interior(t, bounds, held):
        if not F[i, i] > 0:
            continue
        s = float(f"{NOISE_STENCIL / math.sqrt(F[i, i]):.3g}")
        if bounds[i][0] <= t[i] - 2 * s and t[i] + 2 * s <= bounds[i][1]:
            cand.append((i, s))
    cand = cand[:budget // 4]
    rec = {"mode": "measure", "method": "residual scatter of a quadratic fitted to -ln L at 5 points (j = -2..2) "
                                        "spaced NOISE_STENCIL conditional sigma along each coordinate",
           "stencil_conditional_sigma": NOISE_STENCIL, "max_evaluations": budget}
    if not cand:
        return dict(rec, sigma_m2lnl=None, evaluations=0, reason="no interior coordinate has room for the stencil "
                    "within the budget; fit_diagnostics' threshold and the stated steps are kept")
    f0 = nll(t)
    design = np.array([[1.0, j, j * j] for j in (-2, -1, 0, 1, 2)])
    rss, per = 0.0, []
    for i, s in cand:
        vals = []
        for j in (-2, -1, 0, 1, 2):
            w = list(t)
            w[i] = t[i] + _offset(j * s, True)
            vals.append(0.0 if j == 0 else nll(w) - f0)
        coef = np.linalg.lstsq(design, np.asarray(vals), rcond=None)[0]
        r = float(np.sum((np.asarray(vals) - design @ coef) ** 2))
        rss += r
        per.append({"index": i, "spacing": s, "rms_m2lnl": 2 * math.sqrt(r / 2)})
    dof = 2 * len(cand)
    return dict(rec, sigma_m2lnl=2 * math.sqrt(rss / dof), dof=dof, evaluations=4 * len(cand), coordinates=per)


def _noise_steps(sigma_m2lnl, F, t, bounds, held, stated) -> dict:
    """Difference steps sized from the noise floor, h_i = a / sqrt(F_ii), a = clip(2 sqrt(sigma_f V), NOISE_STEP_RANGE)
    with sigma_f = sigma_m2lnl / 2 and V = sum_i F_ii (F^-1)_ii over the interior coordinates: the expected noise part
    of the verdict's EDM, sigma_f^2 V / (4 a^2), is then at most sigma_f / 16 unless a is capped at one conditional
    sigma (truncation). Rounded to 3 significant digits, at most half the distance to a domain bound; a coordinate
    with no curvature keeps its stated step."""
    sigma_f = 0.5 * float(sigma_m2lnl)
    judged = [i for i in _interior(t, bounds, held) if F[i, i] > 0]
    V = math.inf
    if judged:
        try:
            Fj = F[np.ix_(judged, judged)]
            V = float(np.sum(np.diag(Fj) * np.diag(np.linalg.inv(Fj))))
        except np.linalg.LinAlgError:
            V = math.inf
    lo_a, hi_a = NOISE_STEP_RANGE
    a = hi_a if not (math.isfinite(V) and V > 0) else min(max(2.0 * math.sqrt(sigma_f * V), lo_a), hi_a)
    steps = []
    for i, (lo, hi) in enumerate(bounds):
        if not F[i, i] > 0:
            steps.append(stated[i] if stated is not None else None)
            continue
        h = a / math.sqrt(F[i, i])
        room = min(t[i] - lo, hi - t[i])
        if room > 0:
            h = min(h, 0.5 * room)
        steps.append(float(f"{h:.3g}"))
    return {"step_factor": a, "variance_inflation_sum": V if math.isfinite(V) else None, "steps": steps}


def _stencil_offsets(n, h):
    """The points of the verdict's central differences in offset space, in a fixed order: centre, +-h_a e_a, and the
    four corners (+-h_a, +-h_b) of every pair a < b (2 n^2 + 1 points; core/stats/fit_diagnostics._derivatives)."""
    pts = [np.zeros(n)]
    for a in range(n):
        for s in (1.0, -1.0):
            d = np.zeros(n)
            d[a] = s * h[a]
            pts.append(d)
    for a in range(n):
        for b in range(a + 1, n):
            for sa, sb in ((1.0, 1.0), (1.0, -1.0), (-1.0, 1.0), (-1.0, -1.0)):
                d = np.zeros(n)
                d[a], d[b] = sa * h[a], sb * h[b]
                pts.append(d)
    return pts


def _stencil_derivatives(vals, h):
    """(gradient, Hessian) from the values at _stencil_offsets, with fit_diagnostics' formulas."""
    n = len(h)
    f0 = vals[0]
    plus = [vals[1 + 2 * a] for a in range(n)]
    minus = [vals[2 + 2 * a] for a in range(n)]
    g = np.array([(plus[a] - minus[a]) / (2 * h[a]) for a in range(n)])
    H = np.zeros((n, n))
    k = 1 + 2 * n
    for a in range(n):
        H[a, a] = (plus[a] - 2 * f0 + minus[a]) / h[a] ** 2
    for a in range(n):
        for b in range(a + 1, n):
            pp, pm, mp, mm = vals[k:k + 4]
            k += 4
            H[a, b] = H[b, a] = (pp - pm - mp + mm) / (4 * h[a] * h[b])
    return g, H


def _edm(g, H):
    """(EDM = g^T H^-1 g / 2 or None, positive definite, Hessian eigenvalues)."""
    if not (np.all(np.isfinite(g)) and np.all(np.isfinite(H))):
        return None, False, None
    eig = np.linalg.eigvalsh(H)
    try:
        np.linalg.cholesky(H)
    except np.linalg.LinAlgError:
        return None, False, eig
    return float(0.5 * g @ np.linalg.solve(H, g)), True, eig


def _campaign_verdict(nll, t_start, F, bounds, held, sigma_m2lnl, axis_steps, opt, barrier):
    """Iterated convergence verdict for a provider fit run as batch campaigns (F1C, VALIDATION.md CRFLUX-F1C).

    The verdict works in offsets d of the interior, non-held coordinates J: t_J = t_start_J + B d. coordinates
    "whitened": B = (L^T)^-1 with F_JJ = L L^T (F = J^T J of the least-squares residuals with priors at the start
    point), so u = L^T (t - t_start) has unit Fisher matrix and every coordinate has variance inflation 1; the steps are
    h = a in every coordinate, a = clip(2 sqrt(sigma_f n_J), 0.1, 1) (K1's step rule with V = n_J). coordinates
    "axis": B = 1 and the K1 noise-sized steps (h_i = a / sqrt(F_ii)), i.e. K1's verdict. Each iteration evaluates the
    2 n_J^2 + 1 stencil points at the current point (a barrier: in record mode the campaign evaluates them), forms
    the central-difference gradient and Hessian, and accepts when the Hessian is positive definite and
    EDM = g^T H^-1 g / 2 <= max(1e-5, 0.5 sigma_m2lnl) (K1's threshold; EDM does not depend on the coordinates).
    Otherwise one damped Newton step (fit_diagnostics.newton_fit's damping, lambda from 1e-3 up by 10, at most 12
    trials) is tried, kept inside the box; a trial is accepted when -ln L falls, and the next iteration's stencil is
    centred on it. In record mode a trial point is recorded together with its own stencil, so one campaign evaluates
    both. At most optimizer.verdict_iterations (default 3) iterations; with optimizer.axis_check (whitened only) the
    axis verdict (K1's, one stencil, no polish) is also evaluated at the accepted point and recorded beside.
    optimizer.hold (a list of free parameter names) holds those coordinates for the verdict as well, beside the
    exactly flat directions: they keep their start values and are not judged (F1C-R10, BIG-Vc0 with V_A held as in
    K1)."""
    t_start = np.asarray(t_start, dtype=float)
    lo = np.array([b[0] for b in bounds])
    hi = np.array([b[1] for b in bounds])
    judged = _interior(list(t_start), bounds, held)
    at_bound = [i for i in range(len(t_start)) if i not in held and i not in judged]
    thr = max(EDM_TOL_BASE, NOISE_EDM_FACTOR * float(sigma_m2lnl))
    coords = opt["coordinates"]
    n = len(judged)
    out = {"coordinates": coords, "judged": judged, "held": sorted(held), "at_bound": at_bound, "edm_threshold": thr,
           "iterations": [], "trials": [], "kkt": []}
    Fj = F[np.ix_(judged, judged)]
    if coords == "whitened":
        try:
            L = np.linalg.cholesky(Fj)
        except np.linalg.LinAlgError:
            return dict(out, status="failed", reasons=["fisher_not_positive_definite"], edm=None, x=list(t_start))
        B = np.linalg.inv(L.T)
        lo_a, hi_a = NOISE_STEP_RANGE
        a = float(f"{min(max(2.0 * math.sqrt(0.5 * float(sigma_m2lnl) * n), lo_a), hi_a):.3g}")
        h = np.full(n, a)
        out.update(step_factor=a, variance_inflation_sum=float(n), basis="(L^T)^-1, F_JJ = L L^T at the start point")
    else:
        B = np.eye(n)
        h = np.array([axis_steps[i] for i in judged], dtype=float)
        out.update(basis="identity (fit coordinates)")
    out["steps"] = h.tolist()

    def t_of(d, base=t_start, basis=B):
        t = base.copy()
        t[judged] = base[judged] + basis @ np.asarray(d, dtype=float)
        return t

    def stencil(center, hh, base=t_start, basis=B):
        return [t_of(center + d, base, basis) for d in _stencil_offsets(n, hh)]

    def d_of(t):
        return np.linalg.solve(B, np.asarray(t, dtype=float)[judged] - t_start[judged])

    iterations = opt.get("verdict_iterations", 3)
    # F1C-R6a: every Newton trial is evaluated with its own stencil (one campaign), so a rejected trial spends a
    # stencil too; at most `iterations` stencils (gradient and Hessian evaluations) per family, accepted or not
    stencils_used = 1
    d_c = np.zeros(n)
    status, reasons, edm = "failed", ["not_judged"], None
    for it in range(iterations):
        pts = stencil(d_c, h)
        vals = [nll(p) for p in pts]
        barrier(f"verdict-iteration-{it + 1}")
        g, H = _stencil_derivatives(vals, h)
        edm, pd, eig = _edm(g, H)
        ok = pd and edm is not None and edm <= thr
        rec = {"iteration": it + 1, "point": t_of(d_c).tolist(), "m2lnl": 2 * vals[0], "edm": edm,
               "hessian_positive_definite": pd, "hessian_eigenvalues": None if eig is None else eig.tolist(),
               "gradient": g.tolist(), "evaluations": len(pts)}
        out["iterations"].append(rec)
        if ok:
            status, reasons = "converged", []
            break
        reasons = (["hessian_not_positive_definite"] if not pd else ["gradient_not_small"])
        if it == iterations - 1 or not (np.all(np.isfinite(g)) and np.all(np.isfinite(H))):
            reasons.append("verdict_iteration_cap" if it == iterations - 1 else "invalid_values")
            break
        lam, moved = 1e-3, False
        for trial in range(12):
            if stencils_used >= iterations:
                break
            try:
                step = np.linalg.solve(H + np.diag(lam * (1.0 + np.abs(np.diag(H)))), -g)
            except np.linalg.LinAlgError:
                lam *= 10.0
                continue
            t_z = np.clip(t_of(d_c + step), lo, hi)
            d_z = d_of(t_z)
            f_z = nll(t_z)
            stencils_used += 1
            if not np.isfinite(f_z):   # record mode: the trial and its own stencil go to one campaign
                for p in stencil(d_z, h):
                    nll(p)
            barrier(f"newton-trial-{it + 1}.{trial + 1}")
            out["trials"].append({"iteration": it + 1, "trial": trial + 1, "lambda": lam, "point": t_z.tolist(),
                                  "m2lnl": 2 * f_z, "predicted_change_m2lnl": float(2 * (g @ step + 0.5 * step @ H @ step)),
                                  "accepted": bool(f_z < vals[0])})
            if f_z < vals[0]:
                d_c, moved = d_z, True
                break
            lam *= 10.0
        if not moved:
            reasons.append("verdict_stencil_cap" if stencils_used >= iterations else "line_search_stalled")
            break
    x = t_of(d_c)
    out["stencils_used"] = stencils_used
    if status != "converged" and opt.get("response_surface") and coords == "whitened":   # F1C step 4
        method = (_response_surface_truncated if opt["response_surface"].get("truncate") else _response_surface)
        rs = method(nll, x, B, judged, lo, hi, float(sigma_m2lnl), thr, opt["response_surface"], barrier)
        out["response_surface"] = rs
        if rs["status"] == "converged":
            status, reasons, x = "converged", [], np.asarray(rs["x"], dtype=float)
            out["converged_by"] = "response-surface"
        else:
            reasons = reasons + [f"response_surface_{rs['reason']}"]
    for i in at_bound:   # boundary_kkt at the accepted point, as _verdict does
        from core.stats.fit_diagnostics import boundary_kkt
        lower = x[i] <= lo[i] + 1e-9 * (hi[i] - lo[i])
        if lower:
            okk, dd = boundary_kkt(lambda z: nll(np.asarray(z, dtype=float)), list(x), i, lo[i])
        else:
            def flipped(z, i=i):
                w = np.asarray(z, dtype=float).copy()
                w[i] = -w[i]
                return nll(w)
            z = x.copy()
            z[i] = -z[i]
            okk, dd = boundary_kkt(flipped, list(z), i, -hi[i])
        out["kkt"].append({"index": i, "bound": "lower" if lower else "upper", "ok": bool(okk), "derivative": _r(dd)})
    barrier("boundary-kkt")
    if any(not k["ok"] for k in out["kkt"]):
        status = "failed"
        reasons = reasons + [f"kkt_{k['bound']}_{k['index']}" for k in out["kkt"] if not k["ok"]]
    if status == "converged" and coords == "whitened" and opt.get("axis_check") and "converged_by" not in out:
        ha = np.array([axis_steps[i] for i in judged], dtype=float)
        vals = [nll(p) for p in stencil(np.zeros(n), ha, base=x, basis=np.eye(n))]
        barrier("axis-check")
        g, H = _stencil_derivatives(vals, ha)
        e2, pd2, eig2 = _edm(g, H)
        out["axis_check"] = {"edm": e2, "hessian_positive_definite": pd2, "steps": ha.tolist(),
                             "status": "converged" if (pd2 and e2 is not None and e2 <= thr) else "failed",
                             "rule": "K1's axis-aligned verdict (noise-sized steps, same threshold) at the accepted "
                                     "point, one stencil, no polish"}
    out.update(status=status, reasons=reasons, edm=edm, x=x.tolist(),
               evaluations=sum(r["evaluations"] for r in out["iterations"]) + len(out["trials"]))
    return out


RESPONSE_SURFACE_MAHALANOBIS_MAX = 0.055   # F1C-R7: the regression minimum within 0.055 Mahalanobis sigma of the judged point
RESPONSE_SURFACE_CHECK_QUANTILE = 0.99     # F1C-R7: chi^2 of the direct checks below its 99% quantile
RESPONSE_SURFACE_CHECK_OFFSET = 0.5        # F1C-R7: direct checks at the regression minimum and +-0.5 whitened sigma per axis


# the full quadratic regression of F1C-R7 lives in the simulator-inference engine (hep-statistics R3a)
_quad_features = _engine.quadratic_features
_quad_parts = _engine.quadratic_parts
_rs_edm = _engine.quadratic_edm


def _response_surface(nll, x0, B, judged, lo, hi, sigma_m2lnl, thr, cfg, barrier):
    """F1C step 4 (VALIDATION.md CRFLUX-F1C, rule F1C-R7): quadratic regression of -2 ln L on 2 (n+1)(n+2)/2
    scrambled Sobol points in the cube of +-1 whitened sigma around the judged point (u = 0, the same basis as the
    whitened verdict), the centre included. Accepted when the regression is positive definite, its minimum lies within
    0.055 Mahalanobis sigma (metric: the regression's -ln L Hessian) of the judged point, its EDM on -ln L is at most
    the threshold with a standard error (white noise sigma_m2lnl per point) below half of it, and the 2n + 1 direct
    evaluations at the minimum and +-0.5 whitened sigma along each axis agree: sum r^2 / (sigma_m2lnl^2 + prediction
    variance) below the chi^2 99% quantile. Otherwise the next round is centred on the regression minimum; at most
    cfg["rounds"] rounds. A design point outside the provider domain stops the method (reason design-outside-domain):
    the fit's -ln L would be evaluated at the clipped point, not at the design point, so the regression would not
    describe -2 ln L. In record mode the checks of a round and the design of the next go to one campaign."""
    from scipy.stats import chi2 as chi2d
    from scipy.stats import qmc
    n = len(judged)
    rounds, seed = int(cfg.get("rounds", 3)), int(cfg.get("seed", 0))
    n_design = (n + 1) * (n + 2)
    out = {"rounds": [], "design_points": n_design, "checks": 2 * n + 1, "threshold": thr,
           "mahalanobis_max": RESPONSE_SURFACE_MAHALANOBIS_MAX, "check_quantile": RESPONSE_SURFACE_CHECK_QUANTILE}
    centre = np.asarray(x0, dtype=float)

    def t_at(c, u):
        t = c.copy()
        t[judged] = c[judged] + B @ np.asarray(u, dtype=float)
        return t

    def design(r):
        with warnings.catch_warnings():   # the card fixes the design size, not a power of 2
            warnings.simplefilter("ignore", UserWarning)
            return qmc.Sobol(n, scramble=True, seed=seed + r).random(n_design) * 2.0 - 1.0

    def inside(t):
        return bool(np.all(t >= lo) and np.all(t <= hi))

    for r in range(1, rounds + 1):
        U = design(r)
        pts = [t_at(centre, u) for u in U]
        outside = sum(not inside(p) for p in pts)
        if outside:
            return dict(out, status="failed", reason="design-outside-domain", x=centre.tolist(),
                        outside_points=outside, round=r,
                        detail=f"{outside} of {n_design} design points of round {r} leave the provider domain")
        y = np.array([2 * nll(centre)] + [2 * nll(p) for p in pts])
        barrier(f"response-surface-{r}-design")
        X = _quad_features(np.vstack([np.zeros(n), U]))
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        cov = sigma_m2lnl ** 2 * np.linalg.pinv(X.T @ X)
        b, A = _quad_parts(beta, n)
        rec = {"round": r, "centre": centre.tolist(), "residual_rms_m2lnl": float(np.sqrt(np.mean((y - X @ beta) ** 2)))}
        try:
            np.linalg.cholesky(A)
        except np.linalg.LinAlgError:
            out["rounds"].append(dict(rec, status="failed", reason="regression-not-positive-definite"))
            return dict(out, status="failed", reason="regression-not-positive-definite", x=centre.tolist())
        u_min = -np.linalg.solve(A, b)
        edm = _rs_edm(beta, n)
        grad = np.zeros(len(beta))
        for k in range(len(beta)):   # delta method for the standard error of the EDM
            e = np.zeros(len(beta))
            e[k] = 1e-6 * max(1.0, abs(beta[k]))
            grad[k] = (_rs_edm(beta + e, n) - _rs_edm(beta - e, n)) / (2 * e[k])
        se = float(math.sqrt(max(grad @ cov @ grad, 0.0)))
        maha = float(math.sqrt(max(u_min @ (A / 2.0) @ u_min, 0.0)))
        checks_u = [u_min] + [u_min + sg * RESPONSE_SURFACE_CHECK_OFFSET * np.eye(n)[i] for i in range(n) for sg in (1.0, -1.0)]
        checks = [t_at(centre, u) for u in checks_u]
        if not all(inside(p) for p in checks):
            out["rounds"].append(dict(rec, status="failed", reason="design-outside-domain"))
            return dict(out, status="failed", reason="design-outside-domain", x=centre.tolist(),
                        detail=f"a direct check of round {r} leaves the provider domain")
        yc = np.array([2 * nll(p) for p in checks])
        if r < rounds and not np.all(np.isfinite(yc)):   # record mode: the next design goes with these checks
            nxt = t_at(centre, u_min)
            for u in design(r + 1):
                p = t_at(nxt, u)
                if inside(p):
                    nll(p)
        barrier(f"response-surface-{r}-checks")
        Xc = _quad_features(np.vstack(checks_u))
        var = np.einsum("ij,jk,ik->i", Xc, cov, Xc)
        chi2v = float(np.sum((yc - Xc @ beta) ** 2 / (sigma_m2lnl ** 2 + var)))
        q99 = float(chi2d.ppf(RESPONSE_SURFACE_CHECK_QUANTILE, len(checks)))
        ok = maha <= RESPONSE_SURFACE_MAHALANOBIS_MAX and edm <= thr and se < 0.5 * thr and chi2v < q99
        out["rounds"].append(dict(rec, status="converged" if ok else "failed", edm=edm, edm_se=se, mahalanobis=maha,
                                  checks_chi2=chi2v, checks_q99=q99, minimum=t_at(centre, u_min).tolist()))
        if ok:
            return dict(out, status="converged", x=centre.tolist())
        centre = t_at(centre, u_min)
    return dict(out, status="failed", reason="round-cap", x=centre.tolist())


RESPONSE_SURFACE_CANDIDATES = 4096   # F1C-R11: Sobol candidates drawn per round to fill the truncated design


def _response_surface_truncated(nll, x0, B, judged, lo, hi, sigma_m2lnl, thr, cfg, barrier):
    """F1C step 4 restricted to the provider domain (VALIDATION.md CRFLUX-F1C, rule F1C-R11; option (b) of
    escalation 21). As _response_surface (F1C-R7), except: the design is truncated, not reflected: the scrambled Sobol
    sequence (seed + round) in the cube of +-1 whitened sigma is taken in order and a point is kept only when it lies
    in the provider domain, until (n+1)(n+2) points are kept (at most RESPONSE_SURFACE_CANDIDATES drawn, else the
    method stops, design-cannot-fill); direct checks outside the domain are dropped and the chi^2 quantile counts the
    checks kept. The surface minimum is taken over the domain: the unconstrained minimum when it lies inside
    (interior, F1C-R7's criteria), else the minimum on the one domain face it crosses (boundary; a lower bound only,
    else minimum-outside-domain). On the face the criteria are the same with the constrained minimum u* in place of
    u_min (EDM = (q(0) - q(u*)) / 2 on -ln L, the expected decrease from the centre), and the face's coordinate is
    judged by F1C-R10's sign test from direct probes at the face value + h and + 2h (h = cfg["boundary_step"]) with
    every other value at u*: D1 >= 0 and g >= 0, no noise allowance. The next round is centred on the minimum (on the
    face for a boundary minimum). In record mode the checks and probes of a round and the design of the next go to
    one campaign."""
    from scipy.stats import chi2 as chi2d
    from scipy.stats import qmc
    n = len(judged)
    rounds, seed, h = int(cfg.get("rounds", 3)), int(cfg.get("seed", 0)), float(cfg["boundary_step"])
    n_design = (n + 1) * (n + 2)
    out = {"rounds": [], "design_points": n_design, "checks": 2 * n + 1, "threshold": thr, "truncated": True,
           "boundary_step": h, "mahalanobis_max": RESPONSE_SURFACE_MAHALANOBIS_MAX,
           "check_quantile": RESPONSE_SURFACE_CHECK_QUANTILE, "rule": "VALIDATION.md CRFLUX-F1C F1C-R11"}
    centre = np.asarray(x0, dtype=float)

    def t_at(c, u):
        t = c.copy()
        t[judged] = c[judged] + B @ np.asarray(u, dtype=float)
        return t

    def inside(t):
        return bool(np.all(t >= lo) and np.all(t <= hi))

    def design(c, r):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            cand = qmc.Sobol(n, scramble=True, seed=seed + r).random(RESPONSE_SURFACE_CANDIDATES) * 2.0 - 1.0
        kept = [u for u in cand if inside(t_at(c, u))][:n_design]
        return np.array(kept), len(cand)

    def face_minimum(beta, c):
        """(u, face) of the regression minimum over the domain: face None inside, else (coordinate, bound)."""
        b, A = _quad_parts(beta, n)
        u = -np.linalg.solve(A, b)
        t = t_at(c, u)
        if inside(t):
            return u, None
        crossed = [(i, "lower") for i in range(len(t)) if t[i] < lo[i]] + \
                  [(i, "upper") for i in range(len(t)) if t[i] > hi[i]]
        if len(crossed) != 1 or crossed[0][1] != "lower" or crossed[0][0] not in judged:
            return u, ("outside", crossed)
        i = crossed[0][0]
        a = B[judged.index(i), :]
        a_solved = np.linalg.solve(A, a)
        u_star = u + a_solved * ((lo[i] - c[i]) - a @ u) / (a @ a_solved)
        return u_star, (i, "lower")

    def edm_of(beta, c):
        b, A = _quad_parts(beta, n)
        u, _ = face_minimum(beta, c)
        return float(-(b @ u + 0.5 * u @ A @ u) / 2.0)

    def on_face(t, face):
        if face is not None and face[0] != "outside":
            t = t.copy()
            t[face[0]] = lo[face[0]]   # exactly on the bound
        return t

    U, drawn = design(centre, 1)
    for r in range(1, rounds + 1):
        if len(U) < n_design:
            return dict(out, status="failed", reason="design-cannot-fill", x=centre.tolist(), round=r,
                        detail=f"{len(U)} of {drawn} Sobol candidates of round {r} lie in the provider domain")
        pts = [t_at(centre, u) for u in U]
        y = np.array([2 * nll(centre)] + [2 * nll(p) for p in pts])
        barrier(f"response-surface-{r}-design")
        X = _quad_features(np.vstack([np.zeros(n), U]))
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        cov = sigma_m2lnl ** 2 * np.linalg.pinv(X.T @ X)
        b, A = _quad_parts(beta, n)
        rec = {"round": r, "centre": centre.tolist(), "design_kept": len(U), "candidates_drawn": drawn,
               "residual_rms_m2lnl": float(np.sqrt(np.mean((y - X @ beta) ** 2)))}
        try:
            np.linalg.cholesky(A)
        except np.linalg.LinAlgError:
            out["rounds"].append(dict(rec, status="failed", reason="regression-not-positive-definite"))
            return dict(out, status="failed", reason="regression-not-positive-definite", x=centre.tolist())
        u_min, face = face_minimum(beta, centre)
        if face is not None and face[0] == "outside":
            out["rounds"].append(dict(rec, status="failed", reason="minimum-outside-domain", crossed=face[1]))
            return dict(out, status="failed", reason="minimum-outside-domain", x=centre.tolist())
        edm = edm_of(beta, centre)
        grad = np.zeros(len(beta))
        for k in range(len(beta)):   # delta method for the standard error of the EDM
            e = np.zeros(len(beta))
            e[k] = 1e-6 * max(1.0, abs(beta[k]))
            grad[k] = (edm_of(beta + e, centre) - edm_of(beta - e, centre)) / (2 * e[k])
        se = float(math.sqrt(max(grad @ cov @ grad, 0.0)))
        maha = float(math.sqrt(max(u_min @ (A / 2.0) @ u_min, 0.0)))
        t_min = on_face(t_at(centre, u_min), face)
        checks_u = [u_min] + [u_min + sg * RESPONSE_SURFACE_CHECK_OFFSET * np.eye(n)[i] for i in range(n)
                              for sg in (1.0, -1.0)]
        kept_u = [u for k, u in enumerate(checks_u) if k == 0 or inside(t_at(centre, u))]
        checks = [t_min] + [t_at(centre, u) for u in kept_u[1:]]
        yc = np.array([2 * nll(p) for p in checks])
        probes = []
        if face is not None:   # F1C-R10's sign test on the face: the face value + h, + 2h, all else at u*
            for k in (1, 2):
                p = t_min.copy()
                p[face[0]] = lo[face[0]] + k * h
                probes.append(2 * nll(p))
        nxt = t_min
        if r < rounds:   # record mode: the next design goes with these checks
            U_next, drawn_next = design(nxt, r + 1)
            if not (np.all(np.isfinite(yc)) and np.all(np.isfinite(probes))):
                for u in U_next:
                    nll(t_at(nxt, u))
        barrier(f"response-surface-{r}-checks")
        Xc = _quad_features(np.vstack(kept_u))
        var = np.einsum("ij,jk,ik->i", Xc, cov, Xc)
        chi2v = float(np.sum((yc - Xc @ beta) ** 2 / (sigma_m2lnl ** 2 + var)))
        q99 = float(chi2d.ppf(RESPONSE_SURFACE_CHECK_QUANTILE, len(checks)))
        ok = maha <= RESPONSE_SURFACE_MAHALANOBIS_MAX and edm <= thr and se < 0.5 * thr and chi2v < q99
        rr = dict(rec, edm=edm, edm_se=se, mahalanobis=maha, checks_kept=len(checks), checks_chi2=chi2v,
                  checks_q99=q99, minimum=t_min.tolist(),
                  minimum_on=("interior" if face is None else {"index": face[0], "bound": face[1]}))
        if face is not None:
            m0, m1, m2 = yc[0], probes[0], probes[1]
            d1, g = float(m1 - m0), float((-3.0 * m0 + 4.0 * m1 - m2) / (2.0 * h))
            sign = {"m2lnl": [float(m0), float(m1), float(m2)], "h": h, "D1": d1, "gradient_m2lnl": g,
                    "passed": bool(d1 >= 0.0 and g >= 0.0), "se_D1": sigma_m2lnl * math.sqrt(2.0),
                    "se_gradient": sigma_m2lnl * math.sqrt(26.0) / (2.0 * h)}
            rr["sign_test"] = sign
            ok = ok and sign["passed"]
        out["rounds"].append(dict(rr, status="converged" if ok else "failed"))
        if ok:
            return dict(out, status="converged", x=centre.tolist(),
                        **({"bound_index": face[0]} if face is not None else {}))
        centre = nxt
        if r < rounds:
            U, drawn = U_next, drawn_next
    return dict(out, status="failed", reason="round-cap", x=centre.tolist())


DIAGNOSIS_SCALES = (0.25, 0.5, 1.0)   # F1C step 1: the line points beyond the white-noise stencil (conditional sigma)
DIAGNOSIS_RATIO = 3.0                 # cause A: smooth RMS > 3 x white RMS; cause B: |g_cd - g_reg| > 3 x SE(g_cd)


def _line_fit(cs, ys):
    """Cubic least-squares fit of y(c) (y(0) = 0 included); (coefficients b0..b3, residuals)."""
    X = np.vander(np.asarray(cs, dtype=float), 4, increasing=True)
    coef = np.linalg.lstsq(X, np.asarray(ys, dtype=float), rcond=None)[0]
    return coef, np.asarray(ys, dtype=float) - X @ coef


def _diagnosis_record(model, family, names, scales, fixed, nll, t0, F, held, bounds, noise_cfg, dcfg):
    """F1C step 1 (VALIDATION.md CRFLUX-F1C): -2 ln L along every judged coordinate and the two flattest
    eigenvectors of F (judged block) at c = +-{0.04, 0.25, 0.5, 1} conditional sigma, a cubic in c fitted to each
    line, the residual scatter split into the white part (+-0.04) and the smooth part (larger scales), and the
    central-difference gradient at +-1 sigma compared with the cubic's slope at 0; K1's noise stencil measured at the
    same point (optimizer.noise). The +-0.04 points of a coordinate line are K1's stencil points j = +-2 of that
    coordinate. With diagnosis.plan_from (the result.json of an earlier diagnosis of the same family) its F, held
    set and points are used, so the same runs can be judged with another reading of the provider's output."""
    t0 = np.asarray(t0, dtype=float)
    if dcfg.get("plan_from"):
        doc = json.loads(Path(dcfg["plan_from"]).read_text(encoding="utf-8"))
        plan = next(f["diagnosis"]["plan"] for f in doc["fits"] if f["family"] == family["name"])
        if plan["names"] != names or not np.allclose(plan["t0"], t0, rtol=0, atol=0):
            raise FitInputError("diagnosis.plan_from: another family, parameter list or start point")
        F = np.asarray(plan["F"], dtype=float)
        held = set(plan["held"])
    judged_names = list(dcfg["judged"])
    bad = [n for n in judged_names if n not in names]
    if bad:
        raise FitInputError(f"diagnosis.judged: {bad} are not free parameters of family {family['name']}")
    idx = [names.index(n) for n in judged_names]
    noise = _noise_floor(nll, t0, F, held, bounds, noise_cfg) if noise_cfg is not None else None
    f0 = nll(t0)
    lines = []
    for i in (idx if dcfg.get("coordinate_lines", True) else []):   # F1C card: coordinate lines for BIG only
        sig = 1.0 / math.sqrt(F[i, i])
        s = float(f"{NOISE_STENCIL * sig:.3g}")
        offs = [_offset(2 * s * sg, True) for sg in (-1, 1)] + [_offset(c * sig * sg, True)
                                                               for c in DIAGNOSIS_SCALES for sg in (-1, 1)]
        pts = []
        for o in offs:
            w = t0.copy()
            w[i] = t0[i] + o
            pts.append(w)
        lines.append({"kind": "coordinate", "name": names[i], "conditional_sigma": sig,
                      "c": [o / sig for o in offs], "points": pts})
    Fj = F[np.ix_(idx, idx)]
    w_eig, v_eig = np.linalg.eigh(Fj)
    for k in range(min(2, len(idx))):
        v, lam = v_eig[:, k], float(w_eig[k])
        sig = 1.0 / math.sqrt(lam)
        cs = [0.04 * sg for sg in (-1, 1)] + [c * sg for c in DIAGNOSIS_SCALES for sg in (-1, 1)]
        pts = []
        for c in cs:
            w = t0.copy()
            for j, i in enumerate(idx):
                w[i] = t0[i] + _offset(c * sig * v[j], True)
            pts.append(w)
        lines.append({"kind": "eigenvector", "rank": k + 1, "eigenvalue": lam, "vector": v.tolist(),
                      "conditional_sigma": sig, "c": cs, "points": pts})
    for ln in lines:
        ln["m2lnl"] = [2 * nll(p) for p in ln["points"]]
    model.ev.barrier("diagnosis")
    sigma_noise = None if noise is None else noise.get("sigma_m2lnl")
    white, smooth = [], []
    for ln in lines:
        cs = [0.0] + ln["c"]
        ys = [0.0] + [m - 2 * f0 for m in ln["m2lnl"]]
        coef, res = _line_fit(cs, ys)
        ln["delta_m2lnl"] = ys[1:]
        ln["cubic"] = coef.tolist()
        ln["residuals"] = res[1:].tolist()
        ln["residual_white"] = [r for c, r in zip(cs[1:], res[1:]) if abs(c) < 0.1]
        ln["residual_smooth"] = [r for c, r in zip(cs[1:], res[1:]) if abs(c) >= 0.1]
        white += ln["residual_white"]
        smooth += ln["residual_smooth"]
        y_p = ys[1 + ln["c"].index(max(ln["c"]))]
        y_m = ys[1 + ln["c"].index(min(ln["c"]))]
        c_max = max(ln["c"])
        ln["gradient_central_1sigma"] = (y_p - y_m) / (2 * c_max)
        ln["gradient_regression"] = float(coef[1])
        if sigma_noise:
            # the difference g_cd - g_reg is a linear functional w of the 9 values; white noise sigma_noise per
            # value gives it the standard error sigma_noise ||w|| (y(0) = 0 shifts every value equally, which the
            # cubic's intercept absorbs and g_cd cancels)
            X = np.vander(np.asarray(cs, dtype=float), 4, increasing=True)
            w = -np.linalg.pinv(X)[1]
            w[1 + ln["c"].index(max(ln["c"]))] += 1.0 / (2 * c_max)
            w[1 + ln["c"].index(min(ln["c"]))] -= 1.0 / (2 * c_max)
            se = sigma_noise * float(np.linalg.norm(w))
            ln["gradient_se_noise"] = se
            ln["gradient_se_central_only"] = sigma_noise / (math.sqrt(2) * c_max)
            ln["gradient_z"] = abs(ln["gradient_central_1sigma"] - ln["gradient_regression"]) / se
        ln["points"] = [p.tolist() for p in ln["points"]]
    rms_w = math.sqrt(sum(r * r for r in white) / len(white)) if white else None
    rms_s = math.sqrt(sum(r * r for r in smooth) / len(smooth)) if smooth else None
    cause_a = bool(rms_w is not None and rms_s is not None and rms_s > DIAGNOSIS_RATIO * rms_w)
    eig_z = [ln.get("gradient_z") for ln in lines if ln["kind"] == "eigenvector"]
    cause_b = bool(eig_z and all(z is not None for z in eig_z) and max(eig_z) > DIAGNOSIS_RATIO)
    cause = "C" if (cause_a and cause_b) else "A" if cause_a else "B" if cause_b else "neither"
    plan = {"names": names, "t0": t0.tolist(), "F": F.tolist(), "held": sorted(held), "judged": judged_names}
    diag = {"rule": "A: RMS of the cubic residuals at +-{0.25, 0.5, 1} sigma > 3 x RMS at +-0.04 sigma; B: along a "
                    "flat eigenvector |g_cd(1 sigma) - g_regression| > 3 x its noise standard error sigma_noise ||w||; "
                    "C: both",
            "m2lnl_center": 2 * f0, "sigma_noise_m2lnl": sigma_noise, "rms_white_m2lnl": rms_w,
            "rms_smooth_m2lnl": rms_s, "smooth_over_white": (rms_s / rms_w) if rms_w else None,
            "eigenvector_gradient_z": eig_z, "cause_A": cause_a, "cause_B": cause_b, "cause": cause,
            "lines": lines, "plan": plan, "evaluations": 1 + sum(len(ln["c"]) for ln in lines)}
    return {"family": family["name"], "free": names, "fixed": fixed, "status": "not-judged", "reason": "diagnosis",
            "restarts": 0, "attempts": [], "convergence": {"status": "not-judged", "reasons": ["diagnosis"]},
            "chi2": 2 * f0, "best_fit_coordinates": t0.tolist(), "noise": noise, "diagnosis": diag,
            "parameters": [], "nuisances": [], "degenerate_directions": [], "dof": None, "p_value": None}


def _multipliers(model, nu):
    m = np.ones(len(model.channels))
    for c, j in model.mult_of_channel.items():
        m[model.channels.index(c)] = nu[j]
    return m


def fit_family(model, family, opt, fixed_global, start=None, ys=None, aux=None):
    """Fit one family with the provider; returns the fit record (FitRefused on a provider failure)."""
    from degeneracy import fisher_screen, screen_objects
    names, scales, bounds = model.coords(family["free"])
    fixed = dict(fixed_global)
    fixed.update(family.get("fixed") or {})
    lo = np.array([b[0] for b in bounds])
    hi = np.array([b[1] for b in bounds])
    steps = model.steps(names)
    t0 = np.array([_to_fit(model.params[n]["start"] if start is None else start[n], s) for n, s in zip(names, scales)])
    for n, s, v, a, b in zip(names, scales, t0, lo, hi):
        if not a <= v <= b:
            raise FitRefused("out-of-domain", f"start {n} = {_natural(v, s):.6g} is outside the provider domain "
                             f"[{_natural(a, s):.6g}, {_natural(b, s):.6g}]; the fit starts only inside it")

    def resid(t):
        data_part = model.profiled(model.ev.components(model.values(names, scales, t, fixed)), ys, aux)[0]
        return np.concatenate([data_part, model.prior_residuals(names, scales, t)])

    def nll(t):
        t = np.clip(np.asarray(t, dtype=float), lo, hi)
        return 0.5 * float(resid(t) @ resid(t))
    rng = np.random.default_rng(int(opt["seed"]))
    attempts, best = [], None
    t_start = t0.copy()
    noise_cfg = opt.get("noise")
    noise, jac_steps = None, steps   # noise-aware fit: a later attempt's Jacobian uses the noise-sized steps
    search_rec = None   # optimizer.search 'staged-lm' (N2): the start search's record
    for attempt in range(opt["max_restarts"] + 1):
        if not names:
            t_hat = t0
            jac = np.zeros((len(resid(t0)), 0))
            stop = "no free parameter"
        elif opt.get("search") == "none":   # F1C: judge the start point; F from its forward-difference Jacobian
            if steps is None or any(h is None for h in steps):
                raise FitInputError("optimizer.search 'none' needs parameters.<name>.step for every free parameter "
                                    "(the forward-difference Jacobian at the start point)")
            t_hat = t0.copy()
            jac = _difference_jacobian(resid, steps, lo, hi)(t0)
            stop = "no search (optimizer.search none): the start point is judged"
            model.ev.barrier("jacobian")
        elif opt.get("search") == "staged-lm":   # N2, escalation 66: staged LM search, then the same verdict
            if steps is None or any(h is None for h in steps):
                raise FitInputError("optimizer.search 'staged-lm' needs parameters.<name>.step for every free "
                                    "parameter (the forward-difference Jacobian of every stage)")
            t_hat, jac, search_rec = _staged_lm(resid, t0, steps, lo, hi, opt["search_stages"], model.ev.barrier)
            if search_rec["status"] != "converged":
                raise FitRefused(search_rec["reason"], f"family {family['name']!r}: the staged LM start search did not "
                                 f"reach its stop rule (-2 ln L {search_rec['m2lnl']:.6g} after "
                                 f"{search_rec['stages_used']} stage(s)); no verdict is judged at its point: "
                                 + json.dumps(search_rec["stages"][-3:]))
            stop = (f"staged LM search converged after {search_rec['stages_used']} stage(s): predicted decrease of "
                    f"-2 ln L {search_rec['predicted_decrease']:.3g} <= {SEARCH_STOP_DECREASE}; the verdict judges its "
                    "point")
        else:
            res = optimize.least_squares(resid, t_start, jac=_difference_jacobian(resid, jac_steps, lo, hi),
                                         bounds=(lo, hi), method="trf", x_scale="jac",
                                         max_nfev=opt["max_iterations"], xtol=1e-12, ftol=1e-12,
                                         gtol=1e-10)
            t_hat, jac, stop = res.x, res.jac, str(res.message)
            if steps is not None:
                t_hat = _snap_to_bounds(nll, t_hat, steps, lo, hi)
        F = jac.T @ jac
        span = hi - lo
        held: set = set()
        degenerate = []
        if names:
            cond, eig, degenerate, keep = fisher_screen(F, names, span)
            held = _exactly_flat(F)
            for n in opt.get("hold") or ():   # F1C-R10: coordinates held for the verdict by declaration
                if n not in names:
                    raise FitInputError(f"optimizer.hold: {n!r} is not a free parameter of family {family['name']!r}")
                held.add(names.index(n))
        if opt.get("diagnosis") is not None and names:   # F1C step 1: line scans, no verdict
            return _diagnosis_record(model, family, names, scales, fixed, nll, t_hat, F, held, bounds, noise_cfg,
                                     opt["diagnosis"])
        polish = opt.get("polish_steps", 0)
        v_steps, v_kw, sized = steps, {}, None
        if noise_cfg is not None and names:   # optimizer.noise (K1): noise floor, sized steps, threshold
            if noise is None or noise.get("sigma_m2lnl") is None:
                noise = _noise_floor(nll, t_hat, F, held, bounds, noise_cfg)
                model.ev.barrier("noise-floor")
            if noise.get("sigma_m2lnl") is not None:
                sized = _noise_steps(noise["sigma_m2lnl"], F, t_hat, bounds, held, steps)
                v_steps = jac_steps = sized["steps"]
                v_kw = {"edm_tol": max(EDM_TOL_BASE, NOISE_EDM_FACTOR * noise["sigma_m2lnl"]), "grid": True}
        if opt.get("coordinates") and names:   # F1C: iterated verdict in whitened (or axis) coordinates
            if sized is None:
                raise FitInputError("optimizer.coordinates needs optimizer.noise with a measured or declared noise "
                                    "floor (the steps and the threshold come from it)")
            verdict = _campaign_verdict(nll, t_hat, F, bounds, held, noise["sigma_m2lnl"], sized["steps"], opt,
                                        model.ev.barrier)
            t_hat = np.asarray(verdict.pop("x"), dtype=float)
            polish = 0
        else:
            verdict = _verdict(nll, t_hat, bounds, held, v_steps, polish, **v_kw) if names else {
                "status": "converged", "reasons": [], "judged": [], "held": [], "at_bound": [], "kkt": []}
        if polish and "x" in verdict:   # optimizer.polish_steps (F1): the verdict judged the polished point
            moved = np.clip(np.asarray(verdict.pop("x"), dtype=float), lo, hi)
            if nll(moved) <= nll(t_hat):
                t_hat = moved
            else:   # the polished point is worse: keep t_hat and judge it (its differences are the polish's first)
                verdict = _verdict(nll, t_hat, bounds, held, v_steps, 0, **v_kw)
                verdict["polish"] = "rejected: the polished point has a higher -ln L; the verdict is on t_hat"
        attempts.append({"attempt": attempt, "status": verdict["status"], "reasons": verdict["reasons"],
                         "optimizer": stop, **({"polish_steps": polish} if polish else {})})
        if best is None or nll(t_hat) < best[1]:
            best = (t_hat, nll(t_hat), verdict, F, degenerate, sized)
        if verdict["status"] == "converged":
            best = (t_hat, nll(t_hat), verdict, F, degenerate, sized)
            break
        if attempt < opt["max_restarts"]:
            t_start = np.clip(t0 + rng.uniform(-0.1, 0.1, len(t0)) * span, lo, hi)
    t_hat, half_chi2, verdict, F, degenerate, sized = best
    converged = verdict["status"] == "converged"
    comps = model.ev.components(model.values(names, scales, t_hat, fixed))
    r, nu = model.profiled(comps, ys, aux)
    r_prior = model.prior_residuals(names, scales, t_hat)
    chi2 = float(r @ r) + float(r_prior @ r_prior)
    out = {"family": family["name"], "free": names, "fixed": fixed, "status": "converged" if converged else "failed",
           "restarts": len(attempts) - 1, "attempts": attempts, "convergence": verdict,
           "chi2": chi2, "best_fit_coordinates": [float(x) for x in t_hat]}
    if len(r_prior):
        out["chi2_parameter_priors"] = float(r_prior @ r_prior)
    if search_rec is not None:
        out["start_search"] = search_rec
    if noise is not None:
        out["noise"] = dict(noise, k=NOISE_EDM_FACTOR, edm_threshold=verdict.get("edm_threshold", EDM_TOL_BASE),
                            **(sized or {}))
    if not converged:   # restart-cap only when restarts were allowed and all were used
        out["reason"] = ("restart-cap" if opt["max_restarts"] > 0 and len(attempts) - 1 >= opt["max_restarts"]
                         else "not-converged")
    k = len(names)
    Ffull = (_fisher_full(model, names, scales, list(t_hat), fixed, nu, steps=(sized or {}).get("steps"))
             if (k or model.n_nu) else np.zeros((0, 0)))
    model.ev.barrier("fisher")
    if k and model.has_priors():
        Ffull[:k, :k] += model.prior_fisher(names, scales, t_hat)
    cov_full, flat_mask = _pinv_kept(Ffull)
    n_free_nu = model.n_nu
    n_constrained = k + n_free_nu - int(flat_mask.sum())
    dof = (model.n_points() + sum(1 for n in model.nuisances if n["prior_sigma"] is not None) + len(r_prior)
           - n_constrained)
    out["dof"] = int(dof)
    out["p_value"] = float(chi2_dist.sf(chi2, dof)) if dof > 0 else None
    params = []
    for i, (n, s) in enumerate(zip(names, scales)):
        constrained = i not in verdict["held"] and not _along_flat(i, degenerate)
        sig = float(math.sqrt(max(cov_full[i, i], 0.0))) if constrained else None
        params.append({"name": n, "scale": s, "fit_coordinate": f"ln({n})" if s == "log" else n,
                       "best_fit": _natural(t_hat[i], s), "best_fit_coordinate": float(t_hat[i]),
                       "sigma_coordinate": sig, "constrained": constrained,
                       "at_bound": i in verdict["at_bound"]})
        if model.params[n]["prior"] is not None:
            mean, width = model.params[n]["prior"]
            params[-1]["prior"] = {"mean": mean, "sigma": width, "pull": (_natural(t_hat[i], s) - mean) / width}
    out["parameters"] = params
    out["nuisances"] = [{"name": n["name"], "kind": n["kind"], "value": float(nu[j]),
                         "sigma": float(math.sqrt(max(cov_full[k + j, k + j], 0.0))),
                         "prior_sigma": n["prior_sigma"], "aux": (n["aux"] if aux is None else float(aux[j])),
                         "pull": None if n["prior_sigma"] is None else
                         float((nu[j] - (n["aux"] if aux is None else aux[j])) / n["prior_sigma"]),
                         **({"widths_tv": dict(n["widths_tv"])} if n.get("kind") == RIGIDITY_SCALE else {})}
                        for j, n in enumerate(model.nuisances)]
    if k:
        cond, eig, degenerate, keep = fisher_screen(F, names, hi - lo)
        out["fisher"] = {"coordinates": [p["fit_coordinate"] for p in params], "matrix": F.tolist(),
                         "condition_number": cond, "eigen": eig,
                         "method": "J^T C^-1 J of the residuals with the multipliers profiled (least_squares Jacobian)"}
        out["degenerate_directions"] = screen_objects(degenerate, names, scales)
    else:
        out["degenerate_directions"] = []
    out["fisher_full"] = {"coordinates": [p["fit_coordinate"] for p in params] + [n["name"] for n in model.nuisances],
                          "matrix": Ffull.tolist()}
    out["_internal"] = {"names": names, "scales": scales, "bounds": bounds, "t_hat": t_hat, "nu": nu, "fixed": fixed,
                        "degenerate": degenerate, "cov_full": cov_full, "nll": nll, "Ffull": Ffull}
    return out


# --------------------------------------------------------------------------- break-presence toys (N2-2)
BREAK_TOYS_DEFAULT_N = 10000         # VALIDATION.md CRFLUX-N2, N2-2 toy rule (N2-2 needs n >= 1000)
BREAK_TOYS_MIN_N = 1000
BREAK_RANK_RTOL = 1e-10              # singular values below this x the largest span no direction of the null design
BREAK_DEGENERATE_RTOL = 1e-8         # a template whose projected norm is below this x its norm lies in the span


def break_projection(X, templates):
    """Templates projected off the column space of the null design X (rows: whitened residuals and prior rows).
    Returns (unit projected templates as columns, projected norms, raw norms). A template inside the span (projected
    norm <= BREAK_DEGENERATE_RTOL x its norm, or not finite) cannot be tested: FitRefused
    break-template-degenerate."""
    X = np.atleast_2d(np.asarray(X, dtype=float))
    C = np.column_stack([np.asarray(c, dtype=float) for c in templates])
    if X.shape[1]:
        U, s, _ = np.linalg.svd(X, full_matrices=False)
        Q = U[:, s > BREAK_RANK_RTOL * s[0]] if s.size and s[0] > 0 else np.zeros((X.shape[0], 0))
        Ct = C - Q @ (Q.T @ C)
    else:
        Ct = C.copy()
    raw = np.linalg.norm(C, axis=0)
    proj = np.linalg.norm(Ct, axis=0)
    bad = [i for i, (v, w) in enumerate(zip(proj, raw)) if not np.isfinite(v) or v <= BREAK_DEGENERATE_RTOL * w]
    if bad:
        raise FitRefused("break-template-degenerate", f"break templates {bad} lie in the span of the null design: "
                         "they cannot be told from a null-parameter change and test nothing")
    return Ct / proj, proj, raw


def break_statistic(units, E):
    """q_k = max(0, z_k)^2, z_k = u_k . e (each template's amplitude >= 0), and T = max_k q_k, for rows of E."""
    Z = np.atleast_2d(np.asarray(E, dtype=float)) @ units
    Q = np.maximum(Z, 0.0) ** 2
    return Q.max(axis=1), Q, Z


def break_toys_core(X, templates, e_obs, n, seed, batch=2000):
    """N2-2 linear-Gaussian Davies test (VALIDATION.md CRFLUX-N2 toy rule). Under the null the whitened residual is
    e ~ N(0, I) and the null parameters are refitted linearly (the projection off X); each template has its own
    amplitude >= 0; T = max over templates of q. Toys: n draws of e from numpy default_rng(seed), in batches. p = (1 +
    #{T_i >= T_obs}) / (n + 1). Returns the record and the sorted toy T values."""
    units, proj, raw = break_projection(X, templates)
    T_obs, Q_obs, Z_obs = break_statistic(units, np.asarray(e_obs, dtype=float)[None, :])
    rng = np.random.default_rng(int(seed))
    m = units.shape[0]
    toys = []
    left = int(n)
    while left > 0:
        k = min(batch, left)
        toys.append(break_statistic(units, rng.standard_normal((k, m)))[0])
        left -= k
    T = np.sort(np.concatenate(toys))
    t_obs = float(T_obs[0])
    rec = {"T_obs": t_obs, "argmax": int(np.argmax(Q_obs[0])), "q_obs": Q_obs[0].tolist(), "z_obs": Z_obs[0].tolist(),
           "p_value": break_p_value(T, t_obs), "projected_norm": proj.tolist(), "raw_norm": raw.tolist(),
           "projected_fraction": (proj / raw).tolist(), "template_correlation": (units.T @ units).tolist(),
           "toys": {"n": int(n), "seed": int(seed), "mean": float(T.mean()), "fraction_zero": float(np.mean(T == 0.0)),
                    "quantiles": {q: float(np.quantile(T, float(q))) for q in ("0.5", "0.9", "0.95", "0.99", "0.999")}}}
    return rec, T


def break_p_value(T_sorted, t):
    """p = (1 + #{T_i >= t}) / (n + 1) on the sorted toy values."""
    n = len(T_sorted)
    k = n - int(np.searchsorted(T_sorted, float(t), side="left"))
    return (1 + k) / (n + 1)


def _break_toys_cfg(doc, model, family, fixed_global) -> dict:
    """Checks the break-toys configuration against the fit (names, domain, family)."""
    d = _keys(doc, {"fit", "family", "point_coordinates", "jacobian_steps", "break", "toys", "observed_fit_delta",
                    "note"}, "break-toys")
    names, scales, bounds = model.coords(family["free"])
    pc = _keys(d.get("point_coordinates"), names, "break-toys.point_coordinates")
    js = _keys(d.get("jacobian_steps"), names, "break-toys.jacobian_steps")
    if sorted(pc) != sorted(names) or sorted(js) != sorted(names):
        raise FitInputError(f"break-toys: point_coordinates and jacobian_steps need every free parameter {names}")
    t = [_num(pc[n], f"point_coordinates.{n}") for n in names]
    for n, v, (lo, hi) in zip(names, t, bounds):
        if not lo <= v <= hi:
            raise FitInputError(f"break-toys: point_coordinates.{n} {v} is outside the provider domain")
    steps = [_num(js[n], f"jacobian_steps.{n}") for n in names]
    if any(h <= 0 for h in steps):
        raise FitInputError("break-toys: jacobian_steps must be > 0")
    b = _keys(d.get("break"), {"slope", "position", "slopes", "positions_gv"}, "break-toys.break")
    slope, pos = b.get("slope"), b.get("position")
    for nm in (slope, pos):
        if nm not in model.domain or nm in names:
            raise FitInputError(f"break-toys: {nm!r} must be a provider parameter fixed in the null fit (not free)")
        if nm not in fixed_global and nm not in (family.get("fixed") or {}):
            raise FitInputError(f"break-toys: {nm!r} must be fixed in the null fit")
    slopes = [_num(v, "break.slopes") for v in (b.get("slopes") or [])]
    positions = [_num(v, "break.positions_gv") for v in (b.get("positions_gv") or [])]
    if not slopes or not positions or any(v == 0 for v in slopes):
        raise FitInputError("break-toys: break.slopes (non-zero) and break.positions_gv must be non-empty")
    for nm, vals in ((slope, slopes), (pos, positions)):
        dom = model.domain[nm]
        if any(not dom["min"] <= v <= dom["max"] for v in vals):
            raise FitInputError(f"break-toys: a {nm} value is outside the provider domain [{dom['min']}, {dom['max']}]")
    tc = _keys(d.get("toys") or {}, {"n", "seed"}, "break-toys.toys")
    out = {"names": names, "scales": scales, "bounds": bounds, "t": t, "steps": steps, "slope": slope, "position": pos,
           "slopes": slopes, "positions_gv": positions,
           "n": _int(tc.get("n", BREAK_TOYS_DEFAULT_N), "toys.n", BREAK_TOYS_MIN_N, 10_000_000),
           "seed": _int(tc.get("seed", 1), "toys.seed", 0, 2 ** 31), "observed_fit_delta": None}
    if d.get("observed_fit_delta") is not None:
        ofd = _keys(d["observed_fit_delta"], {"value", "jitter", "note"}, "break-toys.observed_fit_delta")
        out["observed_fit_delta"] = {"value": _num(ofd.get("value"), "observed_fit_delta.value"),
                                     "jitter": _num(ofd.get("jitter", 0.0), "observed_fit_delta.jitter"),
                                     "note": ofd.get("note")}
    return out


def break_toys(model, family, fixed_global, doc) -> dict:
    """N2-2 break-presence test, calibrated by linear-Gaussian toys (VALIDATION.md CRFLUX-N2 toy rule; not Wilks).

    At the null point t (fit coordinates of the null family) with the break slope 0: templates c_{b,s} = the whitened
    change of the prediction when the fixed break parameters are set to slope s and position R_b (one provider point
    each), projected off the null linear design X = [J_theta | multiplier design; prior rows] (J_theta: central
    differences with the stated steps, the points of the null fit's _fisher_full). Record mode stops at the barrier
    break-templates (the templates' points), then break-jacobian (J_theta's points). The observed statistic uses the
    profiled residual at t."""
    cfg = _break_toys_cfg(doc, model, family, fixed_global)
    if model.has_priors():
        raise FitRefused("parameter-priors-not-supported", "break-toys: the null fit has parameter priors; the linear "
                         "design would need their rows (not implemented)")
    names, scales, t = cfg["names"], cfg["scales"], cfg["t"]
    fixed = dict(fixed_global)
    fixed.update(family.get("fixed") or {})
    if float(fixed[cfg["slope"]]) != 0.0:
        raise FitInputError(f"break-toys: the null fit must fix {cfg['slope']} at 0 (it fixes {fixed[cfg['slope']]})")
    comps0 = model.ev.components(model.values(names, scales, t, fixed))
    alts = []
    for R in cfg["positions_gv"]:
        for s in cfg["slopes"]:
            f2 = dict(fixed)
            f2.update({cfg["slope"]: s, cfg["position"]: R})
            alts.append((R, s, model.ev.components(model.values(names, scales, t, f2))))
    model.ev.barrier("break-templates")
    r0, nu = model.profiled(comps0)
    J = _whitened_jacobian(model, names, scales, list(t), fixed, nu, bounds=cfg["bounds"], steps=cfg["steps"])
    model.ev.barrier("break-jacobian")
    b, A = model.pieces(comps0)
    rows = len(b)
    mult = _multipliers(model, nu)
    Jt = np.vstack([J[:, :len(names)], np.zeros((rows - J.shape[0], len(names)))])
    X = np.hstack([Jt, A]) if model.n_nu else Jt
    templates = []
    for R, s, comps in alts:
        col = [np.linalg.solve(ds.chol, (comps[ds.name] - comps0[ds.name]).T @ mult) for ds in model.datasets]
        templates.append(np.concatenate(col + [np.zeros(rows - model.n_points())]))
    rec, T = break_toys_core(X, templates, r0, cfg["n"], cfg["seed"])
    out = {"status": "ok", "test": "N2-2 break presence: Davies maximum over fixed break templates, linear-Gaussian "
                                   "toys (not Wilks)",
           "family": family["name"], "null_point": dict(zip(names, map(float, t))),
           "null_m2lnl_at_point": float(r0 @ r0), "nuisances_at_point": [float(v) for v in nu],
           "break": {"slope": cfg["slope"], "position": cfg["position"], "slopes": cfg["slopes"],
                     "positions_gv": cfg["positions_gv"]},
           "templates": [{"position_gv": R, "slope": s, "q_obs": q, "z_obs": z, "projected_fraction": f}
                         for (R, s, _), q, z, f in zip(alts, rec["q_obs"], rec["z_obs"], rec["projected_fraction"])],
           "T_obs": rec["T_obs"], "T_obs_template": {"position_gv": alts[rec["argmax"]][0],
                                                       "slope": alts[rec["argmax"]][1]},
           "p_value": rec["p_value"], "z_one_sided": float(norm_dist.isf(rec["p_value"])),
           "p_value_rule": "(1 + #{T_i >= T_obs}) / (n + 1)", "toys": rec["toys"],
           "template_correlation": rec["template_correlation"], "design_rank_columns": int(X.shape[1]),
           "wilks_local_reference": {"p": float(0.5 * chi2_dist.sf(rec["T_obs"], 1)),
                                     "note": "1/2 chi2_1 at the best template only; NOT the test (Davies), shown for "
                                             "comparison"}}
    ofd = cfg["observed_fit_delta"]
    if ofd is not None:
        v, j = ofd["value"], ofd["jitter"]
        out["observed_fit_delta"] = {"value": v, "jitter": j, "note": ofd["note"],
                                     "p_value": break_p_value(T, v),
                                     "p_band": [break_p_value(T, v + j), break_p_value(T, max(v - j, 0.0))],
                                     "role": "cross-check of the primary linear-model T_obs"}
    return out


def profile_interval(model, fit, name, opt):
    """Profile delta chi2 = 1 interval of one free parameter with the provider (the other coordinates profiled by
    least_squares, the multipliers exactly). An end on a domain bound is reported as such (kind "bound"); the width on
    each side is the one-sided interval width used at a boundary."""
    fi = fit["_internal"]
    names, scales, bounds, t_hat = fi["names"], fi["scales"], fi["bounds"], np.asarray(fi["t_hat"], dtype=float)
    i = names.index(name)
    others = [j for j in range(len(names)) if j != i]
    lo = np.array([bounds[j][0] for j in others])
    hi = np.array([bounds[j][1] for j in others])
    chi2_min = fit["chi2"]
    stated = model.steps(names)
    steps = None if stated is None else [stated[j] for j in others]

    def delta(x):
        def resid(w):
            t = t_hat.copy()
            t[i] = x
            t[others] = w
            data_part = model.profiled(model.ev.components(model.values(names, scales, t, fi["fixed"])))[0]
            return np.concatenate([data_part, model.prior_residuals(names, scales, t)])
        if others:
            res = optimize.least_squares(resid, np.clip(t_hat[others], lo, hi), bounds=(lo, hi), method="trf",
                                         jac=_difference_jacobian(resid, steps, lo, hi),
                                         x_scale="jac", max_nfev=opt["max_iterations"],
                                         xtol=1e-12, ftol=1e-12, gtol=1e-10)
            r = res.fun
        else:
            r = resid(np.zeros(0))
        return float(r @ r) - chi2_min
    sig = fit["parameters"][i]["sigma_coordinate"] or 0.05 * (bounds[i][1] - bounds[i][0])
    ends = {}
    for side, key in ((-1, "lower"), (1, "upper")):
        edge = bounds[i][0] if side < 0 else bounds[i][1]
        if abs(t_hat[i] - edge) <= 1e-9 * (bounds[i][1] - bounds[i][0]):
            ends[key] = {"value": _natural(edge, scales[i]), "kind": "bound", "width_coordinate": 0.0}
            continue
        step, x_in, x_out = sig, float(t_hat[i]), None
        for _ in range(12):
            x = float(np.clip(t_hat[i] + side * step, bounds[i][0], bounds[i][1]))
            if delta(x) >= 1.0:
                x_out = x
                break
            x_in = x
            if x == edge:
                break
            step *= 2.0
        if x_out is None:
            ends[key] = {"value": _natural(edge, scales[i]), "kind": "bound-without-crossing",
                         "width_coordinate": abs(edge - float(t_hat[i]))}
            continue
        x = optimize.brentq(lambda z: delta(z) - 1.0, min(x_in, x_out), max(x_in, x_out),
                            xtol=(1e-6 if stated is None else 1e-3) * sig)
        ends[key] = {"value": _natural(x, scales[i]), "kind": "crossing", "width_coordinate": abs(x - float(t_hat[i]))}
    return {"parameter": name, "coordinate": fit["parameters"][i]["fit_coordinate"], "threshold": 1.0, **ends}


def _exactly_flat(F, ratio=EXACT_FLAT) -> set:
    """Coordinates held for the verdict: for each eigen-direction with eigenvalue below ratio x the largest (an exact
    degeneracy, not a weakly constrained one), the coordinate with the largest component not yet held."""
    ev, vec = np.linalg.eigh(0.5 * (F + F.T))
    lam_max = max(float(ev[-1]), 1e-300)
    held: set = set()
    for lam, v in zip(ev, vec.T):
        if lam <= ratio * lam_max:
            order = [int(i) for i in np.argsort(-np.abs(v)) if int(i) not in held]
            if order:
                held.add(order[0])
    return held


def _along_flat(i, degenerate) -> bool:
    return any(abs(v[i]) > 0.1 for _, v, _ in degenerate)


def _pinv_kept(F):
    """Inverse over the constrained directions (eigenvalues above 1e-10 of the largest); mask of flat directions."""
    if F.size == 0:
        return F, np.zeros(0, dtype=bool)
    ev, vec = np.linalg.eigh(0.5 * (F + F.T))
    lam_max = max(float(ev[-1]), 1e-300)
    flat = ev <= 1e-10 * lam_max
    cov = sum((np.outer(v, v) / lam for lam, v, f in zip(ev, vec.T, flat) if not f), np.zeros_like(F))
    return cov, flat


# --------------------------------------------------------------------------- response model
# The response models live in the simulator-inference engine core/simulator_inference/engine.py (hep-statistics R3a,
# moved in R3b); these thin subclasses bind it to the provider (simulate = the provider components at the transport coordinates) and keep this
# script's refusals, messages and records.
class ResponseModel(_engine.TensorChebyshevResponse):
    """Tensor Chebyshev interpolation of the provider components on a box in fit coordinates (module docstring)."""

    def __init__(self, model, names, scales, lo, hi, fixed, nodes):
        self.model, self.names, self.scales, self.fixed = model, list(names), list(scales), dict(fixed)
        d = len(names)
        if not 1 <= d <= 3:
            raise FitRefused("response-model-dimension", f"a response model spans 1 to 3 transport coordinates, got {d}")
        super().__init__(None, model.datasets, lo, hi, nodes)

    def simulate(self, t) -> dict:
        return self.model.ev.components(self.model.values(self.names, self.scales, t, self.fixed))

    def record(self) -> dict:
        return {"kind": "tensor Chebyshev",
                "coordinates": [f"ln({n})" if s == "log" else n for n, s in zip(self.names, self.scales)],
                "box": [[_natural(a, s), _natural(b, s)] for a, b, s in zip(self.lo, self.hi, self.scales)],
                "fixed": self.fixed, "nodes_per_axis": self.nodes, "provider_evaluations": self.evaluations,
                "validation": self.validation,
                "error_component": {k: [float(x) for x in v] for k, v in self.error.items()}}


class PolynomialResponseModel(ResponseModel, _engine.TotalDegreeChebyshevResponse):
    """Total-degree Chebyshev polynomial (in ln of the component when it is positive) fitted by least squares to
    provider evaluations at the points of a scrambled Sobol design in the box: far fewer evaluations than a tensor
    grid in 4 to 6 coordinates (a total degree p in d coordinates has C(d + p, p) terms). Validated like the tensor
    model; its error enters the covariance the same way (P10)."""

    def __init__(self, model, names, scales, lo, hi, fixed, degree, design_points, seed):
        self.model, self.names, self.scales, self.fixed = model, list(names), list(scales), dict(fixed)
        d = len(names)
        if not 1 <= d <= 6:
            raise FitRefused("response-model-dimension", f"a polynomial response model spans 1 to 6 transport "
                             f"coordinates, got {d}")
        terms = _engine.total_degree_terms(d, degree)
        if design_points < 2 * len(terms):
            raise FitInputError(f"response_model.design_points {design_points} must be at least twice the "
                                f"{len(terms)} terms of total degree {int(degree)} in {d} coordinates")
        _engine.TotalDegreeChebyshevResponse.__init__(self, None, model.datasets, lo, hi, degree, design_points, seed)

    def record(self) -> dict:
        rec = super().record()
        rec.pop("nodes_per_axis", None)
        rec.update(kind="total-degree polynomial", degree=self.degree, terms=len(self.terms), design=self.design)
        return rec


class ProviderResponse(ResponseModel, _engine.DirectResponse):
    """kind "provider": no response model; the toys and families evaluate the provider itself (for a provider that is
    already a validated emulator, whose error enters the data covariance outside this script, P10). The box only
    bounds the toy fits; the error component is zero because nothing is approximated here."""

    direct_note = "no response model: the provider itself is evaluated"

    def __init__(self, model, names, scales, lo, hi, fixed):
        self.model, self.names, self.scales, self.fixed = model, list(names), list(scales), dict(fixed)
        _engine.DirectResponse.__init__(self, None, model.datasets, lo, hi)

    def record(self) -> dict:
        rec = super().record()
        rec.pop("nodes_per_axis", None)
        rec["kind"] = "provider (no response model)"
        return rec


def build_response_model(model, names, scales, centers, sigmas, fixed, rm_cfg, bounds, seed):
    """Box = union over centers of +-k sigma, clipped to the provider domain; validated; FitRefused above tolerance."""
    k = rm_cfg["half_width_sigma"]
    lo = np.min([c - k * s for c, s in zip(centers, sigmas)], axis=0)
    hi = np.max([c + k * s for c, s in zip(centers, sigmas)], axis=0)
    lo = np.maximum(lo, [b[0] for b in bounds])
    hi = np.minimum(hi, [b[1] for b in bounds])
    if rm_cfg["kind"] == "provider":   # no approximation, so no response box: the provider's domain bounds the fits
        rm = ProviderResponse(model, names, scales, [b[0] for b in bounds], [b[1] for b in bounds], fixed)
    elif rm_cfg["kind"] == "polynomial":
        rm = PolynomialResponseModel(model, names, scales, lo, hi, fixed, rm_cfg["degree"], rm_cfg["design_points"],
                                     seed + 1)
    else:
        rm = ResponseModel(model, names, scales, lo, hi, fixed, rm_cfg["nodes"])
    val = rm.validate(rm_cfg["validation_points"], rm_cfg["tolerance_sigma"], seed)
    if not val["passed"]:
        raise FitRefused("response-model-above-tolerance",
                         f"the response model's largest error is {val['max_error_over_sigma']:.3g} of the data sigma, "
                         f"above the tolerance {val['tolerance']}; toys and posteriors are not run on it")
    return rm


# --------------------------------------------------------------------------- fits on the response model
class SurrogateFit:
    """Fits in (transport fit coordinates, multipliers) on a response model, for toys, families and posteriors."""

    def __init__(self, model, rm, names, scales, fixed_t: dict, domain_bounds):
        self.model, self.rm = model, rm
        self.idx = [rm.names.index(n) for n in names]
        self.fixed_t = dict(fixed_t)   # response-model coordinate name -> fixed fit-coordinate value
        self.names, self.scales = list(names), list(scales)
        self.k = len(names)
        self.chol = rm.chol_with_error()
        lo = np.array([rm.lo[i] for i in self.idx])
        hi = np.array([rm.hi[i] for i in self.idx])
        nlo, nhi = _nu_bounds(model)
        self.lo = np.concatenate([lo, nlo])
        self.hi = np.concatenate([hi, nhi])
        dom = {n: b for n, b in zip(*domain_bounds)}
        self.domain_edge = [(abs(self.lo[i] - dom[n][0]) < 1e-9 * (dom[n][1] - dom[n][0]),
                             abs(self.hi[i] - dom[n][1]) < 1e-9 * (dom[n][1] - dom[n][0])) for i, n in enumerate(names)]
        # parameters declared enters_squared (the prediction depends on p only through p^2, domain from 0): a fit
        # that fails in p is retried in w = p^2 (L1, VALIDATION.md CRPROP-L1); index -> domain maximum
        self.squared = {i: dom[n][1] for i, n in enumerate(names) if model.params[n].get("enters_squared")}
        self.last_square = False

    def full_t(self, z):
        t = np.zeros(len(self.rm.names))
        for n, v in self.fixed_t.items():
            t[self.rm.names.index(n)] = v
        for j, i in enumerate(self.idx):
            t[i] = z[j]
        return t

    def resid(self, z, ys, aux):
        comps = self.rm.components(self.full_t(z[:self.k]))
        return self.model.residual_at(comps, z[self.k:], ys, aux, self.chol)

    def chi2(self, z, ys, aux) -> float:
        r = self.resid(z, ys, aux)
        return float(r @ r)

    def fit(self, ys, aux, start, opt, constraint=None):
        """Minimize; constraint = ("index", i, value) or ("direction", v, z_ref). Returns (chi2, z, ok, reason).
        A provider evaluated directly (kind "provider") that refuses a point out of its domain fails the fit.
        last_square tells whether the result came from the retries in w = p^2 (parameters declared enters_squared)."""
        self.last_square = False
        try:
            return self._fit(ys, aux, start, opt, constraint)
        except FitRefused as exc:
            if exc.reason != "out-of-domain":
                raise
            return float("nan"), np.asarray(start, dtype=float), False, "provider-out-of-domain"

    def _fit(self, ys, aux, start, opt, constraint=None):
        start = np.clip(np.asarray(start, dtype=float), self.lo, self.hi)
        to_z, w0, lo, hi = _constrained_map(constraint, start, self.lo, self.hi)
        rng = np.random.default_rng(opt["seed"])
        last = None
        sq = self.squared if constraint is None else {}
        steps_sq = None
        for attempt in range(opt["max_restarts"] + 1):
            try:
                res, z, ok, reason = self._attempt(ys, aux, w0, opt, to_z, lo, hi, steps_sq)
            except FitRefused as exc:
                if exc.reason != "out-of-domain" or not sq or self.last_square or attempt >= opt["max_restarts"]:
                    raise
                # the first attempt (in p) was refused: retry in w = p^2 from the start
                to_z, w0, lo, hi, steps_sq = self._square_map(start, sq, len(start))
                self.last_square = True
                last = (float("nan"), start, False, "provider-out-of-domain")
                continue
            last = (self.chi2(np.clip(z, self.lo, self.hi), ys, aux), z, ok, reason)
            if ok:
                return last
            if reason == "left-response-box":
                return last
            if attempt < opt["max_restarts"]:
                if sq and not self.last_square:   # retry in w = p^2 from the failed attempt's point, unperturbed
                    to_z, w0, lo, hi, steps_sq = self._square_map(z, sq, len(start))
                    self.last_square = True
                    continue
                w0 = res.x + rng.normal(0, 0.05, len(res.x)) * (1.0 if lo is None else (hi - lo))
                if lo is not None:
                    w0 = np.clip(w0, lo, hi)
        return last[0], last[1], False, "restart-cap"

    def _square_map(self, z, sq, n):
        """(map w -> z, w at z, bounds of w, difference steps in w) for the coordinates sq in w = p^2 (unconstrained
        fits): bounds [lo^2, hi^2]; the stated step h becomes h x max (its image at the middle of [0, max])."""
        z = np.clip(np.asarray(z, dtype=float), self.lo, self.hi)
        idx = list(sq)
        lo, hi = self.lo.copy(), self.hi.copy()
        lo[idx], hi[idx] = lo[idx] ** 2, hi[idx] ** 2
        w0 = z.copy()
        w0[idx] = z[idx] ** 2

        def to_z(w):
            out = np.array(w, dtype=float)
            out[idx] = np.sqrt(np.maximum(out[idx], 0.0))
            return out
        steps = self._w_steps(n)
        if steps is not None:
            steps = [None if h is None else (h * sq[j] if j in sq else h) for j, h in enumerate(steps)]
        return to_z, w0, lo, hi, steps

    def _attempt(self, ys, aux, w0, opt, to_z, lo, hi, steps_sq=None):
        """One optimizer run and its verdict: (least_squares result, z, ok, reason); steps_sq are the difference
        steps of a retry in w = p^2 (else the stated ones)."""
        if lo is None:
            def fun(w):
                z = to_z(w)
                c = np.clip(z, self.lo, self.hi)
                pen = 1e3 * (z - c) / (self.hi - self.lo)
                return np.concatenate([self.resid(c, ys, aux), pen])
            res = optimize.least_squares(fun, w0, method="lm" if len(w0) <= len(fun(w0)) else "trf",
                                         max_nfev=opt["max_iterations"] * (len(w0) + 1) * 4, xtol=1e-12,
                                         ftol=1e-12, gtol=1e-10)
        else:
            def fun_b(w):
                return self.resid(to_z(w), ys, aux)
            steps_w = self._w_steps(len(w0)) if steps_sq is None else steps_sq
            jac = _central_jacobian(fun_b, steps_w, lo, hi) if steps_w is not None else "2-point"
            res = optimize.least_squares(fun_b, w0, jac=jac, bounds=(lo, hi),
                                         method="dogbox" if steps_w is not None else "trf",
                                         x_scale="jac" if steps_w is not None else 1.0,
                                         max_nfev=opt["max_iterations"], xtol=1e-12, ftol=1e-12, gtol=1e-10)
        z = to_z(res.x)
        ok, reason, z = self._judge(z, res, ys, aux, to_z, lo, hi, steps_sq)
        return res, z, ok, reason

    def _judge(self, z, res, ys, aux, to_z, lo, hi, steps_sq=None):
        """(ok, reason, z). Without a constraint, a coordinate within one stated difference step of a domain bound
        is set on it first when that does not raise -ln L (as in fit_family), so boundary_kkt judges it."""
        if res.status <= 0:
            return False, "not-converged", z
        for j in range(self.k):
            span = self.hi[j] - self.lo[j]
            if z[j] <= self.lo[j] + 1e-7 * span and not self.domain_edge[j][0]:
                return False, "left-response-box", z
            if z[j] >= self.hi[j] - 1e-7 * span and not self.domain_edge[j][1]:
                return False, "left-response-box", z
        if not np.all(np.isfinite(z)):
            return False, "not-converged", z
        w = res.x

        def nll(q):
            return 0.5 * float(np.sum(res_fun(self, to_z, q, ys, aux) ** 2))
        steps = (self._w_steps(len(w)) if steps_sq is None else list(steps_sq)) if lo is not None else None
        if steps is not None:
            edge_lo = [lo[j] if j < self.k and self.domain_edge[j][0] else -np.inf for j in range(len(w))]
            edge_hi = [hi[j] if j < self.k and self.domain_edge[j][1] else np.inf for j in range(len(w))]
            w = _snap_to_bounds(nll, w, steps, edge_lo, edge_hi)
            z = to_z(w)
        bounds = list(zip(lo, hi)) if lo is not None else [(-np.inf, np.inf)] * len(w)
        if steps is not None:   # a difference step never straddles a bound the point is close to but not on
            steps = [None if h is None else (h if min(x - a, b - x) <= 0 else min(h, 0.5 * min(x - a, b - x)))
                     for h, x, (a, b) in zip(steps, w, bounds)]
        v = _verdict(nll, w, bounds, set(), steps)
        if steps is not None and v["status"] != "converged" and set(v["reasons"]) <= {"gradient_not_small",
                                                                                       "max_iterations"}:
            # a nearly flat direction (a parameter not identifiable under the toy's null, e.g. V_A near 0) leaves
            # the optimizer short of the minimum: a few damped Newton steps finish it before the verdict
            v = _verdict(nll, w, bounds, set(), steps, polish=30)
            w = np.asarray(v["x"], dtype=float)
            z = to_z(w)
        return v["status"] == "converged", ("ok" if v["status"] == "converged" else "not-converged"), z

    def _w_steps(self, n_w):
        """The stated difference steps (parameters.<name>.step) of the free coordinates when the fit is not
        constrained (n_w = all coordinates), the multipliers with none; else None. With them, the toy fits use the
        same Jacobian steps, bound snapping and verdict steps as fit_family: a provider evaluated directly
        (an emulator) has rounding noise far above scipy's default relative steps of 1e-8."""
        stated = self.model.steps(self.names)
        if stated is None or n_w != len(self.lo):
            return None
        return list(stated) + [None] * (n_w - self.k)


def _constrained_map(constraint, start, lo_all, hi_all):
    """(map from free coordinates w to the full vector z, w at the start, bounds of w or None): no constraint; one
    coordinate fixed ("index", i, value); or a fixed projection on a unit direction ("direction", v, z_ref), w then
    spanning its orthogonal complement (unbounded; the caller keeps the box with a penalty)."""
    if constraint is None:
        return (lambda w: w), start, lo_all, hi_all
    if constraint[0] == "index":
        i, val = constraint[1], constraint[2]
        keep = [j for j in range(len(start)) if j != i]

        def insert(w):
            z = np.empty(len(start))
            z[keep] = w
            z[i] = val
            return z
        return insert, start[keep], lo_all[keep], hi_all[keep]
    v, z_ref = constraint[1], constraint[2]
    comp = np.linalg.svd(v.reshape(1, -1))[2][1:].T
    return (lambda w: z_ref + comp @ w), comp.T @ (start - z_ref), None, None


def res_fun(sf, to_z, w, ys, aux):
    z = to_z(np.asarray(w, dtype=float))
    return sf.resid(np.clip(z, sf.lo, sf.hi), ys, aux)


def _toy_data(model, mu_true, aux_true, rng):
    ys = {}
    for ds in model.datasets:
        ys[ds.name] = mu_true[ds.name] + ds.chol @ rng.normal(size=len(ds.y))
    aux = [a + (n["prior_sigma"] * rng.normal() if n["prior_sigma"] is not None else 0.0)
           for a, n in zip(aux_true, model.nuisances)]
    return ys, aux


def _mu_exact(model, names, scales, t, fixed, nu):
    comps = model.ev.components(model.values(names, scales, t, fixed))
    m = _multipliers(model, nu)
    shift = [(j, n) for j, n in enumerate(model.nuisances) if n.get("kind") == RIGIDITY_SCALE]
    return {ds.name: comps[ds.name].T @ m + sum(nu[j] * model.rigidity_shift(ds, comps[ds.name]) for j, _ in shift)
            for ds in model.datasets}


def coverage_band(n, m):
    z_m = float(norm_dist.ppf(1 - FAMILYWISE_ALPHA / (2 * m)))
    se = math.sqrt(NOMINAL * (1 - NOMINAL) / n)
    return z_m, se


def _refuse_priors(model, what):
    if model.has_priors():
        raise FitRefused("parameter-priors-not-supported", f"{what} uses the response model, which does not carry the "
                         "parameter priors; nothing is run")


def run_toys(model, family, truth, tcfg, rm_cfg, opt, fixed_global):
    """Plug-in coverage toys at a true point (module docstring)."""
    _refuse_priors(model, "the toy study")
    from core.stats.toy_ensemble import EnsembleSpec, coverage, toy_seed
    names, scales, bounds = model.coords(family["free"])
    fixed = dict(fixed_global)
    fixed.update(family.get("fixed") or {})
    unknown = sorted(set(truth) - set(names) - {n["name"] for n in model.nuisances})
    if unknown:
        raise FitInputError(f"toys.truth: {unknown} are neither free parameters of family {family['name']} nor nuisances")
    t_true = np.array([_to_fit(truth.get(n, model.params[n]["start"]), s) for n, s in zip(names, scales)])
    for n, s, v, (a, b) in zip(names, scales, t_true, bounds):
        if not a - 1e-12 <= v <= b + 1e-12:
            raise FitRefused("out-of-domain", f"toys.truth {n} = {_natural(v, s):.6g} is outside the provider domain")
    nu_true = np.array([float(truth.get(n["name"], n["aux"])) for n in model.nuisances])
    aux_true = list(nu_true)
    F = _fisher_full(model, names, scales, list(t_true), fixed, nu_true)
    cov, flat = _pinv_kept(F)
    if flat.any():
        raise FitRefused("flat-direction-in-toys", f"family {family['name']} has an exactly flat direction at the truth; "
                         "coverage of a parameter along it is undefined: fix it or add data that break it")
    sig_t = np.sqrt(np.diag(cov))[:len(names)]
    rm = build_response_model(model, names, scales, [t_true], [sig_t], fixed, rm_cfg, bounds, tcfg["seed"] + 7)
    sf = SurrogateFit(model, rm, names, scales, {}, (names, bounds))
    mu_true = _mu_exact(model, names, scales, list(t_true), fixed, nu_true)
    z_true = np.concatenate([t_true, nu_true])
    ev, vec = np.linalg.eigh(0.5 * (F + F.T))
    flattest = vec[:, 0] * (1 if vec[np.argmax(np.abs(vec[:, 0])), 0] > 0 else -1)
    coords = [f"ln({n})" if s == "log" else n for n, s in zip(names, scales)] + [n["name"] for n in model.nuisances]
    tests = []
    for q in tcfg["test"]:
        if q == "flattest":
            tests.append(("flattest", ("direction", flattest, z_true)))
        elif q in names:
            i = names.index(q)
            tests.append((q, ("index", i, float(t_true[i]))))
        elif q in [n["name"] for n in model.nuisances]:
            j = len(names) + [n["name"] for n in model.nuisances].index(q)
            tests.append((q, ("index", j, float(nu_true[j - len(names)]))))
        else:
            raise FitInputError(f"toys.test: {q!r} is not a free parameter, a nuisance or 'flattest'")
    on_bound = {}
    for name, c in tests:
        if c[0] == "index" and c[1] < len(names):
            a, b = bounds[c[1]]
            on_bound[name] = abs(c[2] - a) < 1e-9 * (b - a) or abs(c[2] - b) < 1e-9 * (b - a)
        else:
            on_bound[name] = False
    spec = EnsembleSpec(kind="plug-in", seed=int(tcfg["seed"]), n_toys=int(tcfg["n"]),
                        notes={"truth": truth, "aux": "redrawn per toy from the prior around the true multipliers"})
    rows, failures, stopped = [], 0, False
    limit = TOY_FAILURE_LIMIT * spec.n_toys
    topt = dict(opt, max_iterations=tcfg.get("max_iterations", opt["max_iterations"]))
    for i in spec.indices:
        rng = np.random.default_rng(toy_seed(spec.seed, i))
        ys, aux = _toy_data(model, mu_true, aux_true, rng)
        c0, z0, ok, reason = sf.fit(ys, aux, z_true, dict(topt, seed=i))
        if not ok:
            rows.append((i, "fit_failed", None))
            failures += 1
        else:
            qs = {}
            for name, c in tests:
                cc, _, okc, _ = sf.fit(ys, aux, z0, dict(topt, seed=i), constraint=c)
                if not okc:
                    qs = None
                    break
                qs[name] = max(cc - c0, 0.0)
            if qs is None:
                rows.append((i, "fit_failed", None))
                failures += 1
            else:
                rows.append((i, "ok", qs))
        if failures > limit:
            stopped = True
            break
    result = {"ensemble": spec.record(), "generated": len(rows),
              "outcomes": {o: sum(1 for r in rows if r[1] == o) for o in ("ok", "fit_failed", "invalid_data",
                                                                            "empty_data", "timeout", "error")},
              "rows": rows}
    out = {"family": family["name"], "truth": truth, "ensemble": spec.record(), "generated": len(rows),
           "failed": failures, "failure_limit": TOY_FAILURE_LIMIT, "response_model": rm.record(),
           "fisher_eigenvalues": [float(x) for x in ev], "eigenvalue_ratio_min_max": float(ev[0] / ev[-1]),
           "flattest_direction": {c: float(x) for c, x in zip(coords, flattest)}, "tests": {},
           "rows": [{"toy": int(i), "outcome": o, "delta_chi2": q} for i, o, q in rows]}
    if stopped:
        out.update(status="failed", reason="toy-failure-threshold",
                   detail=f"{failures} of {len(rows)} toys failed, more than {TOY_FAILURE_LIMIT:.0%} of {spec.n_toys}: "
                          "the study is stopped and no coverage is reported")
        return out
    m = len(tests)
    z_m, se = coverage_band(spec.n_toys, m)
    all_pass = True
    for name, _ in tests:
        ok_q = [v[name] for _, o, v in rows if o == "ok"]
        crit_toys = float(np.quantile(ok_q, NOMINAL)) if ok_q else None
        cov_w = coverage(result, lambda v, name=name: v[name] <= 1.0, NOMINAL)
        value = cov_w["headline"]["value"]
        entry = {"coverage_wilks": cov_w, "critical_value_toys": crit_toys, "on_bound": on_bound[name],
                 "deviation": value - NOMINAL, "band_bonferroni": z_m * se, "z_bonferroni": z_m, "band_3sigma": 3 * se,
                 "pass_bonferroni": abs(value - NOMINAL) <= z_m * se, "pass_3sigma": abs(value - NOMINAL) <= 3 * se}
        if on_bound[name]:
            entry["note"] = ("the true value lies on a bound: Wilks does not hold (Chernoff); the toy 68.27% quantile "
                             "of the profile delta chi2 is the calibrated critical value")
            entry["coverage_calibrated"] = coverage(result, lambda v, name=name, c=crit_toys: v[name] <= c, NOMINAL)
        else:
            all_pass = all_pass and entry["pass_bonferroni"]
        out["tests"][name] = entry
    out["status"] = "ok"
    out["coverage_pass"] = all_pass
    return out


# --------------------------------------------------------------------------- families
def classify_families(cfg_families, model, domain):
    expressible, refused = [], []
    for k, f in enumerate(cfg_families):
        f = _keys(f, {"name", "free", "fixed"}, f"families[{k}]")
        if not isinstance(f.get("name"), str) or not isinstance(f.get("free"), list):
            raise FitInputError(f"families[{k}] needs a name and a list free")
        fixed = f.get("fixed") or {}
        unknown = sorted((set(f["free"]) | set(fixed)) - set(domain))
        if unknown:
            refused.append({"family": f["name"], "status": "not-expressible", "free": f["free"], "fixed": fixed,
                            "reason": f"parameters {unknown} are not in the domain of provider "
                                      f"{model.ev.provider_id} ({sorted(domain)})"})
            continue
        missing = [n for n in f["free"] if n not in model.params]
        if missing:
            raise FitInputError(f"family {f['name']}: free parameters {missing} need a start value under parameters")
        unset = sorted(set(model.params) - set(f["free"]) - set(fixed) - set(model.ev.fixed))
        if unset:
            raise FitInputError(f"family {f['name']}: parameters {unset} are neither free nor fixed; state them")
        for n, v in fixed.items():
            _num(v, f"families[{k}].fixed.{n}")
            if not domain[n]["min"] <= v <= domain[n]["max"]:
                raise FitRefused("out-of-domain", f"family {f['name']} fixes {n} = {v} outside the provider domain")
        expressible.append({"name": f["name"], "free": list(f["free"]), "fixed": dict(fixed)})
    return expressible, refused


def calibrate_families(model, fits, fam_cfg, rm_cfg, opt, fixed_global):
    """Toy-calibrated delta chi2 of every converged family (module docstring)."""
    _refuse_priors(model, "the family calibration")
    from core.stats.tail_estimation import toy_tail
    from core.stats.toy_ensemble import toy_seed
    usable = [f for f in fits if f["status"] == "converged"]
    if not usable:
        return {"status": "failed", "reason": "no converged family"}
    union = [n for n in model.params if any(n in f["free"] for f in usable)]
    names, scales, bounds = model.coords(union)
    centers, sigmas = [], []
    for f in usable:
        c, s = [], []
        for n, sc in zip(names, scales):
            if n in f["free"]:
                j = f["free"].index(n)
                c.append(f["best_fit_coordinates"][j])
                sig = f["parameters"][j]["sigma_coordinate"]
                s.append(sig if sig is not None else 0.0)
            else:
                c.append(_to_fit(f["fixed"][n], sc))
                s.append(0.0)
        centers.append(np.array(c))
        sigmas.append(np.array(s))
    # a coordinate free in no fitted family near its value still needs a width: use the largest sigma seen
    width = np.max(sigmas, axis=0)
    sigmas = [np.where(s > 0, s, width) for s in sigmas]
    common_fixed = {n: v for n, v in usable[0]["fixed"].items() if n not in union}
    for f in usable:
        if {n: v for n, v in f["fixed"].items() if n not in union} != common_fixed:
            return {"status": "failed", "reason": "families fix parameters outside the shared response space "
                                                  "differently; calibrate them separately"}
    starts = {f["family"]: np.concatenate([f["best_fit_coordinates"], [n["value"] for n in f["nuisances"]]])
              for f in usable}
    nulls = {}
    for f in usable:
        fi = f["_internal"]
        nulls[f["family"]] = (_mu_exact(model, fi["names"], fi["scales"], list(fi["t_hat"]), fi["fixed"], fi["nu"]),
                              list(fi["nu"]))
    width = np.max(sigmas, axis=0)
    if rm_cfg["layout"] == "per-center":
        sfs_by_null, rm_record, rm = _per_center_models(model, usable, names, scales, bounds, centers, width,
                                                        common_fixed, rm_cfg, fam_cfg, opt, nulls, starts)
    else:
        joint = rm_cfg["layout"] == "joint"
        sfs, rm_record, rm = _union_model(model, usable, names, scales, bounds, centers,
                                          [width] * len(centers) if joint else sigmas, width, common_fixed, rm_cfg,
                                          fam_cfg, opt, nulls, starts, MARGIN_TOL if joint else 1e-9)
        rm_record["layout"] = rm_cfg["layout"]
        sfs_by_null = {f["family"]: sfs for f in usable}
    chi2_obs = {f["family"]: f["chi2"] for f in usable}
    best = min(chi2_obs.values())
    out = {"status": "ok", "alpha": fam_cfg["alpha"], "n_toys": fam_cfg["n"], "seed": fam_cfg["seed"],
           "response_model": rm_record, "families": [], "_rm": rm}
    for f in usable:
        sfs = sfs_by_null[f["family"]]
        d_obs = chi2_obs[f["family"]] - best
        fi = f["_internal"]
        mu = _mu_exact(model, fi["names"], fi["scales"], list(fi["t_hat"]), fi["fixed"], fi["nu"])
        exceed, failed, done = 0, 0, 0
        why: dict = {}
        toy_rows = []
        for i in range(fam_cfg["n"]):
            rng = np.random.default_rng(toy_seed(fam_cfg["seed"], i))
            ys, aux = _toy_data(model, mu, list(fi["nu"]), rng)
            vals = {}
            retried = []   # families whose fit used the retries in w = p^2 (enters_squared; CRPROP-L1)
            for g, sf in sfs.items():
                c, _, ok, reason = sf.fit(ys, aux, starts[g], dict(opt, seed=i))
                if sf.last_square:
                    retried.append(g)
                if not ok:
                    why[f"{g}: {reason}"] = why.get(f"{g}: {reason}", 0) + 1
                    toy_rows.append({"toy": i, "outcome": "fit_failed", "family": g, "reason": reason,
                                     **({"square_retry": retried} if retried else {})})
                    vals = None
                    break
                vals[g] = c
            done += 1
            if vals is not None:
                toy_rows.append({"toy": i, "outcome": "ok", "chi2": dict(vals),
                                 "delta_chi2": vals[f["family"]] - min(vals.values()),
                                 **({"square_retry": retried} if retried else {})})
            if vals is None:
                failed += 1
                if failed > TOY_FAILURE_LIMIT * fam_cfg["n"]:
                    break
                continue
            if vals[f["family"]] - min(vals.values()) >= d_obs - 1e-12:
                exceed += 1
        entry = {"family": f["family"], "chi2": f["chi2"], "delta_chi2": d_obs, "toys": done, "failed": failed,
                 "failure_reasons": why, "toy_seed": fam_cfg["seed"], "rows": toy_rows}
        if failed > TOY_FAILURE_LIMIT * fam_cfg["n"]:
            entry.update(status="failed", reason="toy-failure-threshold", surviving=None)
        else:
            tail = toy_tail(exceed, done - failed)
            entry["p_toys"] = tail
            if tail["estimate"] is not None:
                entry["surviving"] = tail["estimate"] >= fam_cfg["alpha"]
            else:
                entry["surviving"] = False if tail["upper_bound"]["value"] < fam_cfg["alpha"] else None
            entry["status"] = "ok"
        out["families"].append(entry)
    out["surviving"] = [e["family"] for e in out["families"] if e.get("surviving")]
    if any(e["status"] != "ok" for e in out["families"]):
        out["status"] = "failed"
        out["reason"] = "toy-failure-threshold"
    return out


def _union_model(model, usable, names, scales, bounds, centers, sigmas, width, common_fixed, rm_cfg, fam_cfg, opt,
                 nulls, starts, margin_tol=1e-9):
    """layout "union": one response model on the box spanning every center +- k sigma (layout "joint": +- k times the
    largest sigma of any family, every center). The box must also hold each family's fit to every other family's
    null prediction: grow it (at most 3 passes) where such a fit stops on a box edge that is not a domain edge, or
    where its margin of k width is short by more than margin_tol of the box half-width. Returns
    ({family: SurrogateFit}, record, model)."""
    passes = []
    for _ in range(3):
        rm = build_response_model(model, names, scales, centers, sigmas, common_fixed, rm_cfg, bounds,
                                  fam_cfg["seed"] + 11)
        sfs = {}
        for f in usable:
            fixed_t = {n: _to_fit(f["fixed"][n], sc) for n, sc in zip(names, scales) if n not in f["free"]}
            f_names = [n for n in names if n in f["free"]]
            f_scales = [model.params[n]["scale"] for n in f_names]
            sfs[f["family"]] = SurrogateFit(model, rm, f_names, f_scales, fixed_t, (names, bounds))
        grow, inner = [], []
        for null, (mu, nu) in nulls.items():
            for g, sf in sfs.items():
                if g == null:
                    continue
                _, z, ok, reason = sf.fit(mu, nu, starts[g], opt)
                t = sf.full_t(z[:sf.k])
                if reason == "left-response-box":
                    half = 0.5 * (rm.hi - rm.lo)
                    push = np.where(t <= rm.lo + 1e-7 * (rm.hi - rm.lo), -half,
                                    np.where(t >= rm.hi - 1e-7 * (rm.hi - rm.lo), half, 0.0))
                    grow.append(t + push)
                else:
                    k_w = rm_cfg["half_width_sigma"] * width
                    lo_d, hi_d = [b[0] for b in bounds], [b[1] for b in bounds]
                    if not (rm.inside(np.maximum(t - k_w, lo_d), margin_tol)
                            and rm.inside(np.minimum(t + k_w, hi_d), margin_tol)):
                        inner.append(t)
        passes.append({"box": rm.record()["box"], "fits_on_box_edge": len(grow), "centers_added": len(grow) + len(inner)})
        if not grow and not inner:
            break
        centers = centers + grow + inner
        sigmas = sigmas + [width] * (len(grow) + len(inner))
    return sfs, dict(rm.record(), box_passes=passes), rm


def _per_center_models(model, usable, names, scales, bounds, centers, width, common_fixed, rm_cfg, fam_cfg, opt,
                       nulls, starts):
    """layout "per-center": one response model per center, on center +- k width (width: the largest sigma of any
    family in each coordinate), each validated on its own; the fits to the toys of a null family use the model whose
    box holds the fitted family's fit to that null with a margin of k width (up to MARGIN_TOL of the half-width). A
    union box spanning distant centers holds corners that no fit visits and where the provider is least polynomial
    (strong reacceleration at low diffusion); separate boxes avoid them. A fit to a null that no box holds adds a
    center there (at most 3 passes). Returns ({null: {family: SurrogateFit}}, record, None)."""
    k = rm_cfg["half_width_sigma"]
    lo_d, hi_d = np.array([b[0] for b in bounds]), np.array([b[1] for b in bounds])
    subs, owners = [], []

    def add(center, owner):
        rm = build_response_model(model, names, scales, [center], [width], common_fixed, rm_cfg, bounds,
                                  fam_cfg["seed"] + 11 + 101 * len(subs))
        subs.append(rm)
        owners.append(owner)

    def surrogate(rm, f):
        fixed_t = {n: _to_fit(f["fixed"][n], sc) for n, sc in zip(names, scales) if n not in f["free"]}
        f_names = [n for n in names if n in f["free"]]
        return SurrogateFit(model, rm, f_names, [model.params[n]["scale"] for n in f_names], fixed_t, (names, bounds))

    def holds(rm, t):
        return (rm.inside(np.maximum(t - k * width, lo_d), MARGIN_TOL)
                and rm.inside(np.minimum(t + k * width, hi_d), MARGIN_TOL))
    for f, c in zip(usable, centers):
        add(c, f["family"])
    assignment, passes = {}, []
    for _ in range(3):
        missing = []
        for null, (mu, nu) in nulls.items():
            for g in usable:
                key = (null, g["family"])
                if key in assignment:
                    continue
                if g["family"] == null:
                    assignment[key] = owners.index(null)
                    continue
                landed = None
                for j, rm in enumerate(subs):
                    sf = surrogate(rm, g)
                    _, z, ok, reason = sf.fit(mu, nu, starts[g["family"]], opt)
                    t = sf.full_t(z[:sf.k])
                    if ok and holds(rm, t):
                        assignment[key] = j
                        break
                    if landed is None and reason in ("ok", "left-response-box"):
                        landed = t
                if key not in assignment and landed is not None:
                    missing.append((key, landed))
        passes.append({"sub_models": len(subs), "fits_without_a_box": len(missing)})
        if not missing:
            break
        for key, t in missing:
            add(np.clip(t, lo_d, hi_d), f"{key[1]} fitted to the null of {key[0]}")
    for null in nulls:
        for g in usable:
            assignment.setdefault((null, g["family"]), owners.index(g["family"]))
    by_name = {f["family"]: f for f in usable}
    sfs_by_null = {null: {g: surrogate(subs[assignment[(null, g)]], by_name[g]) for g in by_name} for null in nulls}
    records = [dict(rm.record(), center_of=owner) for rm, owner in zip(subs, owners)]
    error = {name: [float(max(r["error_component"][name][i] for r in records))
                    for i in range(len(records[0]["error_component"][name]))] for name in records[0]["error_component"]}
    record = {"layout": "per-center", "kind": records[0]["kind"], "half_width_sigma": k,
              "sub_models": records, "box_passes": passes,
              "assignment": [{"null": n, "family": g, "sub_model": j} for (n, g), j in sorted(assignment.items())],
              "provider_evaluations": sum(r["provider_evaluations"] for r in records),
              "validation": {"points": sum(r["validation"]["points"] for r in records),
                             "max_error_over_sigma": max(r["validation"]["max_error_over_sigma"] for r in records),
                             "tolerance": records[0]["validation"]["tolerance"],
                             "passed": all(r["validation"]["passed"] for r in records)},
              "error_component": error}
    return sfs_by_null, record, None


# --------------------------------------------------------------------------- posterior
CLOSURE_LEVELS_CL = (0.68, 0.95)   # the G8 interval levels (core.simcal.closure: 68% and, at level full, 95%)


def run_engine_closure(model, family, ccfg, rm_cfg, opt, fixed_global):
    """The closure test G8 of a family through the simulator-inference engine (hep-statistics R3b, Part B section 4 R3:
    propagation_fit.py is the engine's non-simcal client; module docstring, engine_closure)."""
    _refuse_priors(model, "the closure test")
    names, scales, bounds = model.coords(family["free"])
    fixed = dict(fixed_global)
    fixed.update(family.get("fixed") or {})
    truth = ccfg["truth"]
    unknown = sorted(set(truth) - set(names))
    if unknown:
        raise FitInputError(f"engine_closure.truth: {unknown} are not free parameters of family {family['name']}")
    boundary = ccfg.get("boundary", names[0])
    if boundary not in names:
        raise FitInputError(f"engine_closure.boundary: {boundary!r} is not a free parameter of family "
                            f"{family['name']}")
    t_c = np.array([_to_fit(truth.get(n, model.params[n]["start"]), s) for n, s in zip(names, scales)])
    for n, s, v, (a, b) in zip(names, scales, t_c, bounds):
        if not a - 1e-12 <= v <= b + 1e-12:
            raise FitRefused("out-of-domain", f"engine_closure.truth {n} = {_natural(v, s):.6g} is outside the "
                             "provider domain")
    nu_true = np.array([float(n["aux"]) for n in model.nuisances])
    aux_true = list(nu_true)
    F = _fisher_full(model, names, scales, list(t_c), fixed, nu_true)
    cov, flat = _pinv_kept(F)
    if flat.any():
        raise FitRefused("flat-direction-in-closure", f"family {family['name']} has an exactly flat direction at the "
                         "truth; closure of a parameter along it is undefined: fix it or add data that break it")
    sig_t = np.sqrt(np.diag(cov))[:len(names)]
    k = len(names)
    q68, q95 = (float(chi2_dist.ppf(c, 1)) for c in CLOSURE_LEVELS_CL)
    topt = dict(opt, max_iterations=ccfg.get("max_iterations", opt["max_iterations"]))
    point_models: dict = {}

    def point_model(pt):
        """One response model and its fit per injection point (the error enters the covariance, P10)."""
        key = tuple(float(x) for x in pt)
        if key not in point_models:
            rm = build_response_model(model, names, scales, [np.asarray(pt)], [sig_t], fixed, rm_cfg, bounds,
                                      ccfg["seed"] + 7 + len(point_models))
            point_models[key] = (rm, SurrogateFit(model, rm, names, scales, {}, (names, bounds)),
                                 _mu_exact(model, names, scales, list(pt), fixed, nu_true))
        return point_models[key]

    def make_pseudo(pt, seed):
        _, _, mu_true = point_model(pt)
        return _toy_data(model, mu_true, aux_true, np.random.default_rng(seed))

    def fit_and_cover(pt, pseudo, seed):
        _, sf, _ = point_model(pt)
        ys, aux = pseudo
        z_true = np.concatenate([np.asarray(pt, dtype=float), nu_true])
        fopt = dict(topt, seed=int(seed % 2 ** 32))
        c0, z0, ok, why = sf.fit(ys, aux, z_true, fopt)
        if not ok:
            return False, None, None, None, {"n": 0, "X": 0}, True, f"fit:{why}"
        q = []
        for i in range(k):
            cc, _, okc, why = sf.fit(ys, aux, z0, fopt, constraint=("index", i, float(pt[i])))
            if not okc:
                return False, None, None, None, {"n": 0, "X": 0}, True, f"profile:{names[i]}:{why}"
            q.append(max(cc - c0, 0.0))
        q = np.asarray(q)
        return True, np.asarray(z0[:k], dtype=float) - np.asarray(pt, dtype=float), q <= q68, q <= q95, \
            {"n": 0, "X": 0}, True

    try:
        rec = _engine.closure_study(make_pseudo, fit_and_cover, names, sig_t, bounds, t_c, ccfg["seed"],
                                    ccfg["level"], names.index(boundary))
    except _engine.EngineError as exc:
        raise FitRefused("closure-input", str(exc)) from None
    coords = [f"ln({n})" if s == "log" else n for n, s in zip(names, scales)]
    rec.update(family=family["name"], truth=dict(truth), seed=ccfg["seed"], coordinates=coords,
               injection_points_natural={p: {n: _natural(v, s) for n, s, v in zip(names, scales, pt)}
                                         for p, pt in rec["injection_points"].items()},
               response_models=[m[0].record() for m in point_models.values()],
               interval="profile delta chi2 at the true value <= the chi2_1 quantile at 0.68 and 0.95 (Wilks), "
                        "constrained fit from the estimate",
               basin="not judged (basin_ok true): the remedy of a failure is plan",
               engine="core/simulator_inference/engine.py closure_study (the closure component, G8)")
    rec["status"] = "ok" if rec["decision"]["status"] == "passed" else "failed"
    if rec["status"] != "ok":
        rec["reason"] = "closure-failed"
    return rec


def _covers(rm, names, fixed, t_hat, sig, k_sigma, bounds) -> bool:
    """True when a response model can be reused: same coordinates, its fixed values among ours, and its box holds
    t_hat +- k sigma (clipped to the domain)."""
    if rm is None or rm.names != list(names) or any(fixed.get(n) != v for n, v in rm.fixed.items()):
        return False
    lo = np.maximum(t_hat - k_sigma * sig, [b[0] for b in bounds])
    hi = np.minimum(t_hat + k_sigma * sig, [b[1] for b in bounds])
    return rm.inside(lo) and rm.inside(hi)


def run_posterior(model, fit, pcfg, rm_cfg, opt, rm=None):
    _refuse_priors(model, "the posterior")
    from bayes_diagnostics import diagnose
    fi = fit["_internal"]
    names, scales, bounds = fi["names"], fi["scales"], fi["bounds"]
    if _exactly_flat(fi["Ffull"]):
        raise FitRefused("flat-direction-in-posterior", f"family {fit['family']} has an exactly flat direction; its "
                         "posterior along it is the prior")
    k = len(names)
    sig = np.sqrt(np.diag(fi["cov_full"]))
    reused = _covers(rm, names, fi["fixed"], np.asarray(fi["t_hat"]), sig[:k], rm_cfg["half_width_sigma"], bounds)
    if not reused:
        rm = build_response_model(model, names, scales, [fi["t_hat"]], [sig[:k]], fi["fixed"], rm_cfg, bounds,
                                  pcfg["seed"] + 13)
    sf = SurrogateFit(model, rm, names, scales, {}, (names, bounds))
    aux = [n["aux"] for n in model.nuisances]
    z_hat = np.concatenate([fi["t_hat"], fi["nu"]])
    prop = (2.38 ** 2 / len(z_hat)) * fi["cov_full"] + 1e-12 * np.eye(len(z_hat))
    L = np.linalg.cholesky(prop)
    chains_n, steps = pcfg["chains"], pcfg["steps"]
    burn = int(steps * pcfg.get("burn_fraction", 0.5))
    from core.stats.mcmc import random_walk_metropolis  # the shared fixed-kernel loop (R5b)
    rng = np.random.default_rng(pcfg["seed"])
    draws = np.zeros((chains_n, steps - burn, len(z_hat)))
    outside, accepted = 0, 0
    for c in range(chains_n):
        z = np.clip(z_hat + 2.0 * L @ rng.normal(size=len(z_hat)) / 2.38, sf.lo, sf.hi)
        run = random_walk_metropolis(lambda v: -0.5 * sf.chi2(v, None, aux), z, -0.5 * sf.chi2(z, None, aux), steps,
                                     rng, lambda v, g: v + L @ g.normal(size=len(v)), keep_from=burn,
                                     inside=lambda v: not (np.any(v < sf.lo) or np.any(v > sf.hi)))
        outside, accepted = outside + run["outside"], accepted + run["accepted"]
        if run["kept"]:
            draws[c] = run["kept"]
    coords = [f"ln({n})" if s == "log" else n for n, s in zip(names, scales)] + [n["name"] for n in model.nuisances]
    diag = diagnose({c: draws[:, :, j].tolist() for j, c in enumerate(coords)}, (0.16, 0.5, 0.84), RHAT_MAX,
                    math.ceil(ESS_MIN / chains_n))
    out = {"family": fit["family"], "sampler": {"name": "random-walk Metropolis (Gaussian proposal from the inverse "
                                                         "Fisher matrix, scale 2.38^2/d)", "chains": chains_n,
                                                 "steps": steps, "burn_in": burn, "seed": pcfg["seed"]},
           "priors": {**{c: "uniform in the response box" for c in coords[:k]},
                      **{n["name"]: (f"normal(aux {n['aux']}, sigma {n['prior_sigma']})" if n["prior_sigma"] else
                                     "uniform in the multiplier bounds") for n in model.nuisances}},
           "acceptance": accepted / (chains_n * steps), "proposals_outside_box": outside,
           "response_model": dict(rm.record(), reused_from_family_calibration=reused), "diagnostics": diag}
    rhats = [p["rhat"] for p in diag["parameters"].values()]
    ess = [min(p["ess_bulk"], p["ess_tail"]) for p in diag["parameters"].values()]
    out["rhat_max_seen"], out["ess_min_seen"] = float(max(rhats)), float(min(ess))
    out["fraction_outside_box"] = outside / (chains_n * steps)
    if out["fraction_outside_box"] > MAX_OUTSIDE_FRACTION:
        out["status"] = "unvalidated"
        out["reason"] = (f"{outside} proposals ({out['fraction_outside_box']:.2%}) left the response box: the posterior "
                         "would be truncated by the box, so no interval is reported")
    elif diag["status"] == "converged" and max(rhats) <= RHAT_MAX and min(ess) >= ESS_MIN:
        out["status"] = "ok"
        out["intervals_68"] = {c: {"q16": float(np.quantile(draws[:, :, j], 0.16)),
                                   "median": float(np.quantile(draws[:, :, j], 0.5)),
                                   "q84": float(np.quantile(draws[:, :, j], 0.84))} for j, c in enumerate(coords)}
    else:
        out["status"] = "unvalidated"
        out["reason"] = (f"R-hat {max(rhats):.4g} (limit {RHAT_MAX}) or ESS {min(ess):.4g} (limit {ESS_MIN}): no "
                         "posterior interval is reported")
    return out


# --------------------------------------------------------------------------- artifacts
def theory_spec_artifact(base_spec: dict, entries: list, labels, cfg_ref: str) -> dict:
    from contracts import CONTRACTS_VERSION
    doc = copy.deepcopy(base_spec)
    doc["contract_version"] = CONTRACTS_VERSION
    doc["artifact_id"] = f"{base_spec.get('artifact_id', 'theory-spec')}-propagation-fit"
    doc["objective"] = ("Theory spec with the degenerate directions found by a propagation fit (profile-likelihood "
                        "scans, object form, with the range where each holds); the rest is copied from "
                        f"{base_spec.get('artifact_id')}")
    doc.setdefault("versions", {})["contracts"] = CONTRACTS_VERSION
    doc["provenance"] = dict(doc.get("provenance") or {}, producer_skill="hep-statistics",
                             created=date.today().isoformat())
    doc["inputs"] = [{"ref": cfg_ref, "artifact_type": "theory-spec", "artifact_id": base_spec.get("artifact_id"),
                      "status": list(base_spec.get("status") or [])}]
    doc["status"] = sorted(set(doc.get("status") or []) | set(labels))
    doc["extension"]["degenerate_directions"] = entries
    return doc


def statistical_result_artifact(result: dict, labels) -> dict:
    from contracts import CONTRACTS_VERSION, trace
    from contracts.identity import plugin_release
    fits = [f for f in result["fits"] if f.get("status") == "converged"]
    results = {"provider_point_evaluations": result["provider_evaluations"]["points_sent"]}
    for f in fits:
        results[f"chi2_{f['family']}"] = f["chi2"]
        results[f"dof_{f['family']}"] = f["dof"]
        for p in f["parameters"]:
            results[f"{p['name']}_{f['family']}"] = p["best_fit"]
            if p["sigma_coordinate"] is not None:
                results[f"sigma_{p['fit_coordinate']}_{f['family']}"] = p["sigma_coordinate"]
    toys = result.get("toys") or {}
    cov = {"check": "not-checked", "method": "not run"}
    seeds = {}
    if toys.get("ensemble"):
        seeds["coverage_toys"] = toys["ensemble"]["seed"]
    if (result.get("family_calibration") or {}).get("seed") is not None:
        seeds["family_toys"] = result["family_calibration"]["seed"]
    if (result.get("posterior") or {}).get("sampler"):
        seeds["posterior"] = result["posterior"]["sampler"]["seed"]
    ec = result.get("engine_closure") or {}
    if ec.get("seed") is not None:
        seeds["engine_closure"] = ec["seed"]
    if toys.get("status") == "ok":
        first = next(iter(toys["tests"].values()))
        cov = {"check": "toys", "method": "plug-in toys at a true point; profile delta chi2 <= 1 at the true value",
               "n_toys": toys["generated"], "coverage": first["coverage_wilks"]["headline"]["value"],
               "seed": toys["ensemble"]["seed"]}
    status = result["status"]
    fit_status = {"ok": "converged", "failed": "failed"}.get(status, "converged-with-warnings")
    lab = sorted(set(labels) | ({"failed"} if status == "failed" else set()))
    prov = trace.provenance()
    return {"contract_version": CONTRACTS_VERSION, "artifact_id": "propagation-fit-result",
            "artifact_type": "statistical-result",
            "objective": "Multi-dataset propagation fit through a cr-provider/1 provider",
            "bindings": {"experiments": [], "theory": []},
            "versions": {"plugin": json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())["version"],
                         "contracts": CONTRACTS_VERSION, "plugin_release": plugin_release(), "profiles": {}},
            "provenance": {"producer_skill": "hep-statistics", **prov, "created": date.today().isoformat(),
                           "evidence_ids": []},
            "inputs": [], "outputs": [], "status": lab, "unresolved_inputs": [],
            "required_capabilities": ["stats:result-semantics"],
            "extension": {"paradigm": "frequentist",
                          "likelihood": {"form": "Gaussian with the full data covariance per dataset, Gaussian priors "
                                                 "of the component multipliers profiled exactly",
                                         "backend": "skills/hep-statistics/scripts/propagation_fit.py"},
                          "parameters_of_interest": [p["name"] for f in fits[:1] for p in f["parameters"]],
                          "nuisances": [n["name"] for f in fits[:1] for n in f["nuisances"]],
                          "fit_status": fit_status, "test_statistic": "profile delta chi2",
                          "construction": "profile-likelihood-wilks", "coverage": cov, "results": results,
                          **({"seeds": seeds} if seeds else {}),
                          **({"emulator_error": result["emulator_error"]} if result.get("emulator_error") else {}),
                          **({"engine_closure": {"gate": "G8", "family": ec.get("family"), "level": ec.get("level"),
                                                 "seed": ec.get("seed"), "status": ec.get("status"),
                                                 "decision": (ec.get("decision") or {}).get("status"),
                                                 "N_c": (ec.get("N_c") or {}).get("N_c")}} if ec else {})}}


# --------------------------------------------------------------------------- driver
def _opt_cfg(cfg) -> dict:
    o = _keys(cfg.get("optimizer") or {}, {"max_iterations", "max_restarts", "seed", "polish_steps", "noise", "search",
                                           "coordinates", "verdict_iterations", "axis_check", "diagnosis", "response_surface",
                                           "hold", "search_stages"},
              "optimizer")
    out = {"max_iterations": _int(o.get("max_iterations", 100), "optimizer.max_iterations", 1, 10000),
           "max_restarts": _int(o.get("max_restarts", MAX_RESTARTS), "optimizer.max_restarts", 0, MAX_RESTARTS),
           "seed": _int(o.get("seed", 0), "optimizer.seed", 0, 2 ** 31),
           "polish_steps": _int(o.get("polish_steps", 0), "optimizer.polish_steps", 0, 5)}
    if o.get("noise") is not None:   # K1: opt-in noise-aware convergence (VALIDATION.md CRPROP-K1)
        n = _keys(o["noise"], {"mode", "max_evaluations", "sigma_m2lnl"}, "optimizer.noise")
        if n.get("mode") == "measure":
            out["noise"] = {"mode": "measure", "max_evaluations": _int(n.get("max_evaluations", NOISE_BUDGET),
                                                                       "optimizer.noise.max_evaluations", 4, 400)}
        elif n.get("mode") == "declared":
            sig = _num(n.get("sigma_m2lnl"), "optimizer.noise.sigma_m2lnl")
            if not sig > 0:
                raise FitInputError("optimizer.noise.sigma_m2lnl must be > 0 (the noise of one -2 ln L evaluation)")
            out["noise"] = {"mode": "declared", "sigma_m2lnl": sig}
        else:
            raise FitInputError("optimizer.noise.mode must be 'measure' or 'declared'")
    # F1C (VALIDATION.md CRFLUX-F1C): opt-in; without these keys the fit is unchanged
    search = o.get("search", "least-squares")
    if search not in ("least-squares", "none", "staged-lm"):
        raise FitInputError("optimizer.search must be 'least-squares', 'none' or 'staged-lm'")
    if search in ("none", "staged-lm"):
        if out["max_restarts"] != 0:
            raise FitInputError(f"optimizer.search {search!r} needs optimizer.max_restarts 0 (no search is restarted)")
        out["search"] = search
    if search == "staged-lm":   # N2, escalation 66: at most SEARCH_MAX_STAGES stages
        out["search_stages"] = _int(o.get("search_stages", SEARCH_MAX_STAGES), "optimizer.search_stages", 1,
                                    SEARCH_MAX_STAGES)
    elif "search_stages" in o:
        raise FitInputError("optimizer.search_stages needs optimizer.search 'staged-lm'")
    if o.get("coordinates") is not None:
        if o["coordinates"] not in ("whitened", "axis"):
            raise FitInputError("optimizer.coordinates must be 'whitened' or 'axis'")
        if out["polish_steps"]:
            raise FitInputError("optimizer.coordinates replaces polish_steps (its iterations polish); set polish_steps 0")
        out["coordinates"] = o["coordinates"]
        out["verdict_iterations"] = _int(o.get("verdict_iterations", 3), "optimizer.verdict_iterations", 1, 5)
        ac = o.get("axis_check", False)
        if not isinstance(ac, bool):
            raise FitInputError("optimizer.axis_check must be true or false")
        out["axis_check"] = ac
        if o.get("response_surface") is not None:
            rs = _keys(o["response_surface"], {"rounds", "seed", "truncate", "boundary_step"},
                       "optimizer.response_surface")
            if o["coordinates"] != "whitened":
                raise FitInputError("optimizer.response_surface needs optimizer.coordinates 'whitened'")
            out["response_surface"] = {"rounds": _int(rs.get("rounds", 3), "optimizer.response_surface.rounds", 1, 3),
                                       "seed": _int(rs.get("seed", 0), "optimizer.response_surface.seed", 0, 2 ** 31)}
            if rs.get("truncate") is not None:   # F1C-R11 (option b): the design truncated to the provider domain
                if not isinstance(rs["truncate"], bool):
                    raise FitInputError("optimizer.response_surface.truncate must be true or false")
                step = _num(rs.get("boundary_step"), "optimizer.response_surface.boundary_step")
                if rs["truncate"] and not step > 0:
                    raise FitInputError("optimizer.response_surface.boundary_step must be > 0 (the boundary probes)")
                out["response_surface"].update(truncate=rs["truncate"], boundary_step=step)
            elif rs.get("boundary_step") is not None:
                raise FitInputError("optimizer.response_surface.boundary_step needs truncate true")
        if o.get("hold") is not None:   # F1C-R10: held for the verdict in addition to the exactly flat directions
            if not isinstance(o["hold"], list) or not all(isinstance(x, str) for x in o["hold"]):
                raise FitInputError("optimizer.hold must be a list of parameter names")
            out["hold"] = list(o["hold"])
    elif "verdict_iterations" in o or "axis_check" in o or "response_surface" in o or "hold" in o:
        raise FitInputError("optimizer.verdict_iterations, axis_check and hold need optimizer.coordinates")
    if o.get("diagnosis") is not None:
        d = _keys(o["diagnosis"], {"judged", "plan_from", "coordinate_lines"}, "optimizer.diagnosis")
        if search != "none" or not isinstance(d.get("judged"), list) or not d["judged"]:
            raise FitInputError("optimizer.diagnosis needs optimizer.search 'none' and a non-empty judged list")
        if not isinstance(d.get("coordinate_lines", True), bool):
            raise FitInputError("optimizer.diagnosis.coordinate_lines must be true or false")
        out["diagnosis"] = {"judged": [str(x) for x in d["judged"]], "plan_from": d.get("plan_from"),
                            "coordinate_lines": d.get("coordinate_lines", True)}
    return out


def _rm_cfg(cfg) -> dict:
    r = _keys(cfg.get("response_model") or {}, {"kind", "nodes", "degree", "design_points", "half_width_sigma",
                                                 "validation_points", "tolerance_sigma", "layout"}, "response_model")
    if r.get("layout", "union") not in ("union", "joint", "per-center"):
        raise FitInputError("response_model.layout must be 'union', 'joint' or 'per-center'")
    kind = r.get("kind", "tensor")
    if kind not in ("tensor", "polynomial", "provider"):
        raise FitInputError("response_model.kind must be 'tensor', 'polynomial' or 'provider'")
    return {"kind": kind, "degree": _int(r.get("degree", 4), "response_model.degree", 1, 8),
            "design_points": _int(r.get("design_points", 128), "response_model.design_points", 4, 4096),
            "nodes": _int(r.get("nodes", 7), "response_model.nodes", 3, 15),
            "half_width_sigma": _num(r.get("half_width_sigma", 5.0), "response_model.half_width_sigma"),
            "validation_points": _int(r.get("validation_points", 12), "response_model.validation_points", 4, 1000),
            "tolerance_sigma": _num(r.get("tolerance_sigma", 0.02), "response_model.tolerance_sigma"),
            "layout": r.get("layout", "union")}


def _per_point_requests(cfg, datasets, decomposable) -> bool:
    """provider_requests: "per-dataset" (default; one request per point and dataset) or "per-point" (one request per
    point naming every dataset's observable, so one provider run serves all datasets; the observable ids must differ,
    and only a provider that is not decomposable is supported, since its prediction is the one component)."""
    mode = cfg.get("provider_requests", "per-dataset")
    if mode not in ("per-dataset", "per-point"):
        raise FitInputError("provider_requests must be 'per-dataset' or 'per-point'")
    if mode == "per-point":
        ids = [ds.observable for ds in datasets]
        if len(set(ids)) != len(ids):
            raise FitInputError(f"provider_requests 'per-point' needs distinct observable ids, got {ids}: two "
                                "observables with the same id in one request make the predictions ambiguous")
        if decomposable:
            raise FitInputError("provider_requests 'per-point' is supported only for a provider that is not "
                                "decomposable (its components per observable are not defined in one request)")
    return mode == "per-point"


def _family(fams, name, what):
    for f in fams:
        if f["name"] == name:
            return f
    raise FitInputError(f"{what}: family {name!r} is not an expressible declared family")


def run(cfg: dict, base: Path, registry, cache_dir=None, max_evaluations=2000, allow_outside=False,
        out_dir: Path | None = None, cfg_ref="config", record_missing=False, modulation_cache=None,
        break_toys_cfg=None) -> dict:
    from core.provider.protocol import modulation_parameters, served_wants, uses_new_fields
    from core.provider.registry import RegistryError, load_registry, parse_registry
    from core.provider.runner import ProviderRunner
    _keys(cfg, CONFIG_KEYS, "the configuration")
    steps = (cfg.get("posterior") or {}).get("steps") if isinstance(cfg.get("posterior"), dict) else None
    if isinstance(steps, int) and not isinstance(steps, bool) and steps > MAX_CHAIN_STEPS:
        raise FitRefused("chain-step-cap", f"posterior.steps {steps} exceeds the cap of {MAX_CHAIN_STEPS} steps per "
                         "chain (r3 C2 loop limit); nothing is run")
    prov = _keys(cfg.get("provider"), {"id", "version"}, "provider")
    try:
        entries = parse_registry(registry) if isinstance(registry, dict) else load_registry(registry)
    except RegistryError as exc:
        raise FitInputError(str(exc)) from None
    entry = entries.get(prov.get("id"))
    if entry is None:
        raise FitRefused("unregistered-provider", f"provider {prov.get('id')!r} is not in the registry the caller passed "
                         f"in (registered: {sorted(entries)})")
    if prov.get("version") != entry.version:
        raise FitRefused("provider-version-mismatch", f"the registry lists {entry.provider_id} version "
                         f"{entry.version!r}, the configuration names {prov.get('version')!r}")
    domain = entry.declaration["domain"]
    ds_cfg = cfg.get("datasets")
    if not isinstance(ds_cfg, list) or not ds_cfg:
        raise FitInputError("datasets must be a non-empty list")
    datasets = []
    for k, d in enumerate(ds_cfg):
        d = _keys(d, {"name", "measurement", "observable", "period", "charge_sign"}, f"datasets[{k}]")
        if not isinstance(d.get("name"), str) or not isinstance(d.get("observable"), str):
            raise FitInputError(f"datasets[{k}] needs a name and an observable id")
        datasets.append(Dataset(d["name"], _load(d.get("measurement"), base, f"datasets[{k}].measurement"),
                                d["observable"], base, d.get("period"), d.get("charge_sign")))
    if len({ds.name for ds in datasets}) != len(datasets):
        raise FitInputError("dataset names must be unique")
    periods = sorted({ds.period for ds in datasets if ds.period})
    declared = entry.declaration.get("modulation") if isinstance(entry.declaration.get("modulation"), dict) else None
    declared_phi = modulation_parameters(entry.declaration)
    provider_modulates = bool(periods) and all(f"phi_{p}_gv" in declared_phi for p in periods)
    path, domain = _modulation_path(cfg.get("modulation"), periods, provider_modulates, declared, declared_phi,
                                    ISOTOPIC_LIS_WANT in served_wants(entry.declaration), entry, domain, datasets)
    provider_modulates = path == "provider"
    fixed_global = {k: _num(v, f"fixed.{k}") for k, v in _keys(cfg.get("fixed") or {}, list(domain), "fixed").items()}
    transport = None
    if cfg.get("transport") is not None:
        transport = _load(cfg["transport"], base, "transport")
        if not isinstance(transport, dict):
            raise FitInputError("transport must be a JSON object (contracts ext_theory_spec transport block) or a path")
    opt = _opt_cfg(cfg)
    rm_cfg = _rm_cfg(cfg)
    fit_side = _fit_side_modulation(cfg.get("modulation"), datasets) if path == "fit" else None
    if fit_side is not None and modulation_cache is not None:
        fit_side.cache_dir = Path(modulation_cache)
    if fit_side is not None and getattr(fit_side, "unconstrained", None):
        free = set(cfg.get("parameters") or {})
        for fam in cfg.get("families") or []:
            free |= set((fam or {}).get("free") or []) if isinstance(fam, dict) else set()
        loose = sorted(free & set(fit_side.unconstrained))
        if loose:
            fit_side.close()
            raise FitRefused("modulation-parameter-unconstrained",
                             f"{loose} would be fitted, but no term of any dataset has qA < 0, so they do not "
                             f"enter the {fit_side.model} prediction (H(-qA) = 0 everywhere): fix them instead")
    try:
        return _run_with_runner(cfg, base, registry, cache_dir, max_evaluations, allow_outside, out_dir, cfg_ref,
                                entry, domain, datasets, periods, declared, provider_modulates, fit_side,
                                fixed_global, transport, opt, rm_cfg, ProviderRunner, uses_new_fields,
                                record_missing=record_missing, break_toys_cfg=break_toys_cfg)
    finally:
        if fit_side is not None:
            fit_side.close()


def modulation_models(python: str | None = None) -> dict:
    """The model declarations of the modulation tool (its models operation, run once as a subprocess): each model's
    parameters, inputs and charge_dependent (M1)."""
    import subprocess
    if "models" not in _MODEL_DECLARATIONS:
        proc = subprocess.run([python or sys.executable, "-I", str(PLUGIN / MODULATION_TOOL_REL), "models"],
                              capture_output=True, text=True, timeout=120,
                              env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        try:
            _MODEL_DECLARATIONS["models"] = json.loads(proc.stdout)["models"]
        except (ValueError, KeyError, TypeError):
            raise FitRefused("modulation-tool-failed", f"the modulation tool's models operation exited "
                             f"{proc.returncode}: {(proc.stdout or proc.stderr)[-300:]}") from None
    return _MODEL_DECLARATIONS["models"]


_MODEL_DECLARATIONS: dict = {}


def drift_sign(polarity: str) -> str:
    """The charge sign whose particles drift in a period of field polarity A (qA < 0; cholis2016, P18)."""
    return "neg" if polarity == "pos" else "pos"


def term_signs_of(ds) -> list:
    """The charge_sign of every term of a dataset (none when it gives none)."""
    sign = getattr(ds, "charge_sign", None)
    return [] if sign is None else (list(sign) if isinstance(sign, list) else [sign])


def drift_periods(helio: dict, datasets) -> set:
    """The periods in which some term of some dataset has the drifting sign (qA < 0) of the period's polarity."""
    return {ds.period for ds in datasets if ds.period in helio
            and drift_sign(helio[ds.period]["polarity"]) in term_signs_of(ds)}


def unconstrained_parameters(model: str, helio: dict, datasets) -> list:
    """Fit parameters of a Cholis model that no datum constrains (review F2): without any term with qA < 0, phi1_gv
    (cholis2016) and R0_mod_gv (both) do not enter the prediction; they must be fixed, never fitted."""
    if model not in HELIOSPHERE_INPUTS or drift_periods(helio, datasets):
        return []
    return ["phi1_gv", "R0_mod_gv"] if model == "cholis2016" else ["R0_mod_gv"]


def fit_side_bindings(model: str, period: str, helio: dict | None, drifts: bool = True) -> dict:
    """{tool parameter: fit parameter} of one period's datasets for a model of the library (names N13, M1): the force
    field phi_<period>_gv; energy-dependent-ff corti_phi_low_<period>_gv and corti_phi_high_<period>_gv; cholis2016 the
    global phi0_gv, phi1_gv and R0_mod_gv (the period enters through its heliospheric inputs); cholis2016-per-period
    phi_<period>_gv (here the drift-free part phi0 |B| / 4 nT, not the force-field potential of every species), the
    drift amplitude of the drifting sign s, cholis_drift_<period>_<s>_gv, and the global R0_mod_gv. The drift amplitude
    exists only when some term of the period has the drifting sign (drifts; else the tool gets 0, which H(-qA) = 0
    makes irrelevant). A charge sign is never encoded in the period slot."""
    if model == FORCE_FIELD_MODEL:
        return {"phi_gv": f"phi_{period}_gv"}
    if model == "energy-dependent-ff":
        return {"low_energy_phi_gv": f"corti_phi_low_{period}_gv", "high_energy_phi_gv": f"corti_phi_high_{period}_gv"}
    if model == "cholis2016":
        return {"phi0_gv": "phi0_gv", "phi1_gv": "phi1_gv", "R0_mod_gv": "R0_mod_gv"}
    if model == "cholis2016-per-period":
        return {"phi_gv": f"phi_{period}_gv",
                "drift_gv": f"cholis_drift_{period}_{drift_sign(helio['polarity'])}_gv" if drifts else 0.0,
                "R0_mod_gv": "R0_mod_gv"}
    raise FitInputError(f"modulation.model {model!r} has no fit-side parameter names")


def _model_spec(spec, periods):
    """(model, its declaration, heliosphere per period) of modulation.model and modulation.heliosphere, checked
    against the tool's declarations: every period of a model with heliospheric inputs has exactly those inputs."""
    model = spec.get("model", FORCE_FIELD_MODEL)
    models = modulation_models() if model != FORCE_FIELD_MODEL or spec.get("heliosphere") else \
        {FORCE_FIELD_MODEL: {"parameters": {"phi_gv": "GV"}, "inputs": [], "charge_dependent": False}}
    if model not in models:
        raise FitInputError(f"modulation.model must be one of {sorted(models)}")
    wanted = HELIOSPHERE_INPUTS.get(model, ())
    helio_cfg = spec.get("heliosphere")
    side = spec.get("rigidity_side")
    if not wanted:
        if helio_cfg:
            raise FitInputError(f"modulation.heliosphere given, but model {model} takes no heliospheric inputs")
        if side is not None:
            raise FitInputError(f"modulation.rigidity_side given, but model {model} reads no rigidity")
        return model, models[model], {}
    if side not in RIGIDITY_SIDES:
        raise FitInputError(f"modulation.rigidity_side must be one of {list(RIGIDITY_SIDES)} for model {model}: the "
                            "paper does not say whether R and beta are read at TOA or at the LIS, so the side is a "
                            "stated model alternative (P25), never a default")
    helio = _keys(helio_cfg or {}, list(periods), "modulation.heliosphere")
    out = {}
    for p in periods:
        entry = helio.get(p)
        if not isinstance(entry, dict) or set(entry) != set(wanted):
            raise FitInputError(f"modulation.heliosphere.{p} must give exactly {sorted(wanted)} for model {model} "
                                "(the inputs of the period; nothing is left at a default)")
        row = {}
        for k in wanted:
            if k == "polarity":
                if entry[k] not in ("pos", "neg"):
                    raise FitInputError(f"modulation.heliosphere.{p}.polarity must be pos or neg")
                row[k] = entry[k]
            else:
                row[k] = _num(entry[k], f"modulation.heliosphere.{p}.{k}")
        if "b_tot_nt" in row and not row["b_tot_nt"] > 0:
            raise FitInputError(f"modulation.heliosphere.{p}.b_tot_nt must be > 0 nT")
        if "tilt_deg" in row and not 0.0 <= row["tilt_deg"] <= 90.0:
            raise FitInputError(f"modulation.heliosphere.{p}.tilt_deg must lie in [0, 90] degrees")
        row["rigidity_side"] = side
        out[p] = row
    return model, models[model], out


def _fit_side_modulation(spec, datasets) -> "FitSideModulation":
    """The FitSideModulation of modulation.model (default force-field, exactly G1's). A charge-dependent model needs
    each modulated dataset's charge_sign for every term (M1-6): a dataset with a period and without it is refused."""
    spec = spec or {}
    periods = sorted({ds.period for ds in datasets if ds.period})
    model, decl, helio = _model_spec(spec, periods)
    nodes = spec.get("force_field_nodes", "lis")
    if nodes not in FORCE_FIELD_NODES:
        raise FitInputError(f"modulation.force_field_nodes must be one of {list(FORCE_FIELD_NODES)}")
    if model == FORCE_FIELD_MODEL:
        return FitSideModulation({ds.name: f"phi_{ds.period}_gv" for ds in datasets if ds.period}, nodes=nodes)
    if "force_field_nodes" in spec:
        raise FitInputError(f"modulation.force_field_nodes is for model {FORCE_FIELD_MODEL!r}, not {model!r}")
    charge_dependent = bool(decl.get("charge_dependent"))
    if charge_dependent:
        lacking = [ds.name for ds in datasets if ds.period and ds.charge_sign is None]
        if lacking:
            raise FitRefused("charge-sign-missing", f"datasets {lacking} have a period but no charge_sign, and model "
                             f"{model} is charge_dependent: it needs the charge sign of every term (G3 field "
                             "charge_sign, one per term), never a default")
    drifting = drift_periods(helio, datasets)
    bindings = {ds.name: fit_side_bindings(model, ds.period, helio.get(ds.period), ds.period in drifting)
                for ds in datasets if ds.period}
    inputs = {ds.name: dict(helio[ds.period]) for ds in datasets if ds.period and ds.period in helio}
    fs = FitSideModulation(bindings, model=model, bindings=bindings, inputs=inputs,
                           signs={ds.name: ds.charge_sign for ds in datasets if ds.period},
                           charge_dependent=charge_dependent)
    fs.unconstrained = unconstrained_parameters(model, helio, datasets)
    return fs


def fit_side_names(spec, periods, datasets=None) -> list:
    """The fit-side modulation parameters of the periods for modulation.model (sorted, each once); with datasets, a
    period's drift amplitude only when one of its terms drifts (review F2)."""
    model, _, helio = _model_spec(spec or {}, periods)
    drifting = drift_periods(helio, datasets) if datasets is not None else set(helio)
    names = set()
    for p in periods:
        names.update(v for v in fit_side_bindings(model, p, helio.get(p), p in drifting).values() if isinstance(v, str))
    return sorted(names)


def _modulation_path(spec, periods, provider_modulates, declared, declared_phi, serves_isotopic, entry, domain,
                     datasets=None):
    """(path, domain) of the solar modulation (P17: fit-side or provider-side, never both). modulation.by "fit" asks
    for fit-side isotopic modulation, "provider" for the provider's declared modulation; without it, the provider's
    declared modulation when it covers every period (as before G1), else fit-side when the provider serves
    isotopic-lis, else refused. Fit-side, each phi_<period>_gv is a parameter of the fit, not of the provider: its range
    is the provider's domain entry when it declares one (a provider with a modulation block), else
    modulation.bounds.<name> [min, max] with 0 <= min < max; the domain returned holds these ranges."""
    spec = _keys(spec or {}, {"by", "bounds", "model", "heliosphere", "rigidity_side", "force_field_nodes"},
                 "modulation")
    by = spec.get("by")
    if by is not None and by not in MODULATION_PATHS:
        raise FitInputError(f"modulation.by must be one of {list(MODULATION_PATHS)}")
    if not periods:
        if spec.get("bounds") or spec.get("model") or spec.get("heliosphere") or spec.get("rigidity_side") \
                or "force_field_nodes" in spec:
            raise FitInputError("modulation.bounds, model, heliosphere or force_field_nodes given, but no dataset has "
                                "a period")
        return None, domain
    model = spec.get("model", FORCE_FIELD_MODEL)
    if model != FORCE_FIELD_MODEL and by != "fit":
        raise FitInputError(f"modulation.model {model!r} is a fit-side model: give modulation.by \"fit\" (a provider's "
                            "declared modulation is its own force field)")
    if by == "provider" or (by is None and provider_modulates):
        if not provider_modulates:
            raise FitRefused("modulation-needs-isotopic-lis",
                             f"modulation.by provider, but provider {entry.provider_id} "
                             + (f"declares modulation for {declared_phi} only" if declared else
                                "declares no modulation block (contracts 3.15.0)")
                             + f"; the periods {periods} need phi_<period>_gv")
        if spec.get("bounds"):
            raise FitInputError("modulation.bounds is for fit-side modulation; provider-side, phi ranges are the "
                                "provider's domain")
        if "force_field_nodes" in spec:
            raise FitInputError("modulation.force_field_nodes is for fit-side modulation (modulation.by \"fit\")")
        return "provider", domain
    if not serves_isotopic:
        raise FitRefused("modulation-needs-isotopic-lis",
                         f"datasets with periods {periods} need phi_<period>_gv ({[f'phi_{p}_gv' for p in periods]}) "
                         "applied per isotope before ratios are formed (P4, P17); provider "
                         f"{entry.provider_id} serves no isotopic LIS (its wants do not list isotopic-lis), so the fit "
                         "cannot modulate fit-side, and "
                         + (f"its declared modulation covers only {declared_phi}" if declared else
                            "it declares no modulation block (contracts 3.15.0)"))
    names = fit_side_names(spec, periods, datasets)
    bounds = _keys(spec.get("bounds") or {}, names, "modulation.bounds")
    out = dict(domain)
    for name in names:
        if name in bounds:
            b = bounds[name]
            if not (isinstance(b, list) and len(b) == 2):
                raise FitInputError(f"modulation.bounds.{name} must be [min, max] in GV")
            lo, hi = _num(b[0], f"modulation.bounds.{name}[0]"), _num(b[1], f"modulation.bounds.{name}[1]")
            if not 0.0 <= lo < hi:
                raise FitInputError(f"modulation.bounds.{name} must satisfy 0 <= min < max (GV)")
            if name == "R0_mod_gv" and not lo > 0.0:
                raise FitInputError("modulation.bounds.R0_mod_gv must satisfy 0 < min (the reference rigidity, GV)")
            if name in domain and (lo < domain[name]["min"] or hi > domain[name]["max"]):
                raise FitInputError(f"modulation.bounds.{name} leaves the provider's declared range "
                                    f"[{domain[name]['min']:g}, {domain[name]['max']:g}] GV")
            out[name] = {"min": lo, "max": hi}
        elif name not in domain:
            raise FitInputError(f"fit-side modulation: give modulation.bounds.{name} [min, max] in GV (the provider "
                                "declares no range for it; nothing is left at a default)")
    return "fit", out


def _run_with_runner(cfg, base, registry, cache_dir, max_evaluations, allow_outside, out_dir, cfg_ref, entry, domain,
                     datasets, periods, declared, provider_modulates, fit_side, fixed_global, transport, opt, rm_cfg,
                     ProviderRunner, uses_new_fields, record_missing=False, break_toys_cfg=None) -> dict:
    warnings = []
    labels = set()
    for ds in datasets:
        labels.update(ds.labels)
    emulator_cfg = _emulator_error_cfg(cfg)
    with ProviderRunner(registry, cache_dir=cache_dir, allow_outside=allow_outside, session="serve") as runner:
        decomposable = bool(entry.declaration.get("decomposable")) and fit_side is None
        ev = Evaluator(runner, entry.provider_id, entry.version, datasets, fixed_global, max_evaluations,
                       decomposable=decomposable, transport=transport,
                       per_point=_per_point_requests(cfg, datasets, decomposable), fit_side=fit_side,
                       record=record_missing)
        model = Model(cfg, datasets, ev, domain)
        model.restore_rigidity_remainder(base)
        modulation = None
        if periods:
            stated_phi = set(model.params) | set(fixed_global)
            for f in cfg.get("families") or []:
                stated_phi |= set((f or {}).get("fixed") or {}) if isinstance(f, dict) else set()
            wanted = sorted(fit_side.names()) if fit_side is not None else [f"phi_{p}_gv" for p in periods]
            unstated = [n for n in wanted if n not in stated_phi]
            if unstated:
                raise FitInputError(f"datasets with periods need {unstated} fitted or fixed (modulated "
                                    f"{'by the provider' if provider_modulates else 'fit-side'}; nothing is left at a "
                                    "default)")
        if fit_side is not None:
            modulation = {"by": "fit", "model": fit_side.model, "provider": entry.provider_id,
                          "implementation": "propagation_fit.py FitSideModulation: the modulation model tool contract "
                                            f"({MODULATION_CONTRACT}, model {fit_side.model}) per isotope, its command "
                                            "line as a subprocess",
                          "parameters": dict(fit_side.parameters),
                          "bounds_gv": {n: [domain[n]["min"], domain[n]["max"]] for n in sorted(fit_side.names())},
                          "note": "the provider is asked for its unmodulated isotopic LIS (want isotopic-lis) without "
                                  "any modulation parameter; the fit modulates each isotope with its Z and A, then "
                                  "integrates over the bins, sums the isotopes and forms ratios (P17); a ratio is "
                                  "never modulated"}
            if fit_side.model == "cholis2016-per-period":
                modulation["parameter_meaning"] = {
                    "phi_<period>_gv": "the drift-free part phi0 |B| / 4 nT of Cholis et al. Eq. (12), shared by both "
                                       "charge signs; not the force-field potential of every species (compare across "
                                       "models with care, P25)",
                    "cholis_drift_<period>_<s>_gv": "phi1 (|B| / 4 nT) (alpha / (pi/2))^4 for the drifting sign s "
                                                    "(qA < 0) of the period"}
            if fit_side.model != FORCE_FIELD_MODEL:
                modulation.update(charge_dependent=fit_side.charge_dependent,
                                  heliosphere={k: dict(v) for k, v in sorted(fit_side.inputs.items())},
                                  charge_sign={k: v for k, v in sorted(fit_side.signs.items())})
        elif provider_modulates:
            modulation = {"by": "provider", "provider": entry.provider_id, "model": (declared or {}).get("model"),
                          "implementation": (declared or {}).get("implementation"),
                          "parameters": {ds.name: f"phi_{ds.period}_gv" for ds in datasets if ds.period},
                          "note": "the provider applies the force field to each isotope in its own run before forming "
                                  "ratios (P4); each request carries only the phi of its datasets' periods"}
        if model.channel_nuisances() and fit_side is not None:
            raise FitRefused("not-decomposable", f"fit-side modulation gives one modulated prediction per dataset, no "
                             "channel components, so the multipliers "
                             f"{[n['name'] for n in model.channel_nuisances()]} cannot act on it "
                             "(a modulated ratio is not linear in the LIS components)")
        if model.channel_nuisances() and not decomposable:
            raise FitRefused("not-decomposable", f"provider {entry.provider_id} declares decomposable: false, so its "
                             "predictions have no channel components for the multipliers "
                             f"{[n['name'] for n in model.channel_nuisances()]}; "
                             "a cross-section change needs a provider parameter or a separate run "
                             "(a model alternative, R8)")
        bad = sorted(set(model.params) - set(domain))
        if bad:
            raise FitRefused("unknown-parameter", f"parameters {bad} are not in the domain of provider "
                             f"{entry.provider_id} ({sorted(domain)})")
        fams_cfg = cfg.get("families") or [{"name": "all-free", "free": list(model.params), "fixed": {}}]
        stated = set(model.params) | set(fixed_global)
        for f in fams_cfg:
            stated |= set((f or {}).get("fixed") or {}) if isinstance(f, dict) else set()
        defaulted = sorted(set(domain) - stated)
        if defaulted:
            warnings.append(f"provider parameters {defaulted} are neither fitted nor fixed: they keep the provider's own "
                            "default values; state them under fixed to make the choice explicit")
        families, not_expressible = classify_families(fams_cfg, model, domain)
        if not families:
            raise FitRefused("no-expressible-family", "no declared family can be expressed by provider "
                             f"{entry.provider_id}: " + "; ".join(f["reason"] for f in not_expressible))
        # first evaluation at the start of the first family: bin semantics and the gate, before any fit
        f0 = families[0]
        names0, scales0, bounds0 = model.coords(f0["free"])
        start_vals = {n: model.params[n]["start"] for n in names0}
        for n, v in start_vals.items():
            if not domain[n]["min"] <= v <= domain[n]["max"]:
                raise FitRefused("out-of-domain", f"start {n} = {v:.6g} is outside the provider domain "
                                 f"[{domain[n]['min']:.6g}, {domain[n]['max']:.6g}]; the fit starts only inside it")
        start_fixed = dict(f0.get("fixed") or {})
        ev.components({**start_fixed, **start_vals})
        start_missing = bool(ev.missing)   # record mode, start not cached: gate at a later, complete pass
        if fit_side is None and not start_missing:   # fit-side: each provider result was checked as it arrived
            _refuse_double_modulation(datasets, ev.first_predictions, provider_modulates, entry.provider_id)
        model.bind_channels(ev.channels)
        point_keys = ev.point({**start_fixed, **start_vals})
        run_ids = cfg.get("run_record_keys") or []
        if not isinstance(run_ids, list) or not all(isinstance(k, str) for k in run_ids):
            raise FitInputError("run_record_keys must be a list of parameter_point keys")
        gates = [] if start_missing else [
            _gate(ds, *ev.first_predictions[ds.name], cfg.get("gate_plan") or {}, entry, point_keys, run_ids,
                  uses_new_fields(entry.declaration))
            for ds in datasets]
        emulator_error, emulator_warnings = apply_emulator_error(datasets, ev.first_predictions, emulator_cfg,
                                                                 entry.provider_id, start_missing)
        warnings.extend(emulator_warnings)
        if break_toys_cfg is not None:   # N2-2: the break-presence toys at a stated null point, no fit
            fam = _family(families, break_toys_cfg.get("family", families[0]["name"]), "break-toys")
            bt = break_toys(model, fam, fixed_global, break_toys_cfg)
            return {"label": LABEL, "status": "ok", "provider": {"id": entry.provider_id, "version": entry.version},
                    "gate": gates, "break_toys": bt, "warnings": warnings,
                    **({"emulator_error": emulator_error} if emulator_error is not None else {})}
        fits = [fit_family(model, fam, opt, fixed_global) for fam in families]
        fits, recheck_warnings = recheck_emulator_error(
            model, ev, emulator_error, fits, lambda: [fit_family(model, fam, opt, fixed_global) for fam in families])
        warnings.extend(recheck_warnings)
        if emulator_error is not None:   # the record carries its own warnings into statistical-result.json
            emulator_error["warnings"] = list(emulator_warnings) + list(recheck_warnings)
        wanted = cfg.get("intervals") or []
        if not isinstance(wanted, list) or not all(isinstance(w, str) for w in wanted):
            raise FitInputError("intervals must be a list of parameter names")
        for f in fits:
            todo = [w for w in wanted if w in f["free"] and f["status"] == "converged"
                    and f["parameters"][f["free"].index(w)]["constrained"]]
            if todo:
                f["profile_intervals"] = [profile_interval(model, f, w, opt) for w in todo]
        status = "ok" if all(f["status"] == "converged" for f in fits) else "failed"
        result = {"label": LABEL, "provider": {"id": entry.provider_id, "version": entry.version,
                                               "component": entry.component, "user_supplied": entry.user_supplied,
                                               "decomposable": decomposable, "transport": transport},
                  "datasets": [{"name": ds.name, "observable": ds.observable, "axis": ds.axis, "bins": len(ds.y),
                                "bin_semantics": ds.bin_semantics, "covariance": ds.cov_info,
                                **({"charge_sign": ds.charge_sign} if ds.charge_sign is not None else {})}
                               for ds in datasets],
                  "gate": gates, "channels": ev.channels, "families_not_expressible": not_expressible,
                  "modulation": modulation,
                  **({"emulator_error": emulator_error} if emulator_error is not None else {}),
                  "fits": fits, "warnings": warnings,
                  "loop_limits": {"max_restarts": MAX_RESTARTS, "toy_failure_limit": TOY_FAILURE_LIMIT,
                                  "max_chain_steps": MAX_CHAIN_STEPS, "rhat_max": RHAT_MAX, "ess_min": ESS_MIN}}
        by_name = {f["family"]: f for f in fits}
        # degeneracies (A3): screen entries per fit; profile scan on request
        scan_cfg = cfg.get("degeneracy_scan")
        degeneracies, scans = [], []
        if scan_cfg is not None:
            from degeneracy import ScanInputError, parse_scan, profile_scan
            scan_cfg = dict(scan_cfg)
            fam = _family(families, scan_cfg.pop("family", families[0]["name"]), "degeneracy_scan")
            fit = by_name[fam["name"]]
            fi = fit["_internal"]
            try:
                scan = parse_scan(scan_cfg, fi["names"])
            except ScanInputError as exc:
                raise FitInputError(str(exc)) from None

            def m2ll(q, fi=fi):
                comps = model.ev.components(model.values(fi["names"], fi["scales"], q, fi["fixed"]))
                r, _ = model.profiled(comps)
                r_prior = model.prior_residuals(fi["names"], fi["scales"], q)
                return float(r @ r) + float(r_prior @ r_prior)
            level2, scans, scan_warn = profile_scan(m2ll, np.asarray(fi["t_hat"]), fi["bounds"], fi["names"],
                                                    fi["scales"], scan, fit["chi2"], fi["degenerate"])
            degeneracies = level2
            warnings.extend(scan_warn)
            result["degeneracy_scan_family"] = fam["name"]
        result["degeneracies"] = [d for f in fits for d in f["degenerate_directions"]] + degeneracies
        result["profile_scans"] = scans
        # covariance alternatives (P9)
        alt = cfg.get("covariance_alternatives")
        if alt is not None:
            result["covariance_alternatives"] = covariance_alternatives(model, families, alt, opt, fixed_global)
        if cfg.get("family_toys") is not None and len(fits) > 1:
            ft = _keys(cfg["family_toys"], {"n", "seed", "alpha"}, "family_toys")
            fcfg = {"n": _int(ft.get("n", 200), "family_toys.n", 20, 100000),
                    "seed": _int(ft.get("seed", 1), "family_toys.seed", 0, 2 ** 31),
                    "alpha": _num(ft.get("alpha", 0.05), "family_toys.alpha")}
            try:
                result["family_calibration"] = calibrate_families(model, fits, fcfg, rm_cfg, opt, fixed_global)
            except FitRefused as exc:   # the fits stay reported; the calibration is failed with its reason
                result["family_calibration"] = {"status": "failed", "reason": exc.reason, "detail": exc.detail,
                                                "alpha": fcfg["alpha"], "n_toys": fcfg["n"], "seed": fcfg["seed"]}
            if result["family_calibration"].get("status") != "ok":
                status = "failed"
        result["families"] = {"declared": [f["name"] for f in families] + [f["family"] for f in not_expressible],
                              "expressible": [f["name"] for f in families],
                              "not_expressible": [f["family"] for f in not_expressible],
                              "surviving": (result.get("family_calibration") or {}).get("surviving")}
        if cfg.get("toys") is not None:
            tc = _keys(cfg["toys"], {"family", "n", "seed", "truth", "test", "max_iterations"}, "toys")
            tcfg = {"n": _int(tc.get("n", 1000), "toys.n", 10, 1_000_000),
                    "seed": _int(tc.get("seed", 1), "toys.seed", 0, 2 ** 31), "truth": dict(tc.get("truth") or {}),
                    "test": list(tc.get("test") or [])}
            if "max_iterations" in tc:
                tcfg["max_iterations"] = _int(tc["max_iterations"], "toys.max_iterations", 1, 10000)
            if not tcfg["test"]:
                raise FitInputError("toys.test must name at least one quantity")
            fam = _family(families, tc.get("family", families[0]["name"]), "toys")
            result["toys"] = run_toys(model, fam, tcfg["truth"], tcfg, rm_cfg, opt, fixed_global)
            if result["toys"]["status"] != "ok":
                status = "failed"
        if cfg.get("engine_closure") is not None:
            cc = _keys(cfg["engine_closure"], {"family", "truth", "boundary", "level", "seed", "max_iterations"},
                       "engine_closure")
            if not isinstance(cc.get("truth") or {}, dict):
                raise FitInputError("engine_closure.truth must be an object {parameter: value}")
            ccfg = {"truth": {n: _num(v, f"engine_closure.truth.{n}") for n, v in (cc.get("truth") or {}).items()},
                    "seed": _int(cc.get("seed", 1), "engine_closure.seed", 0, 2 ** 31),
                    "level": cc.get("level", "standard")}
            if ccfg["level"] not in _engine.CLOSURE_LEVELS:
                raise FitInputError(f"engine_closure.level must be one of {list(_engine.CLOSURE_LEVELS)}")
            if "boundary" in cc:
                ccfg["boundary"] = str(cc["boundary"])
            if "max_iterations" in cc:
                ccfg["max_iterations"] = _int(cc["max_iterations"], "engine_closure.max_iterations", 1, 10000)
            fam = _family(families, cc.get("family", families[0]["name"]), "engine_closure")
            result["engine_closure"] = run_engine_closure(model, fam, ccfg, rm_cfg, opt, fixed_global)
            if result["engine_closure"]["status"] != "ok":
                status = "failed"
        if cfg.get("posterior") is not None:
            pc = _keys(cfg["posterior"], {"family", "chains", "steps", "seed", "burn_fraction"}, "posterior")
            steps = pc.get("steps", 20000)
            pcfg = {"chains": _int(pc.get("chains", 4), "posterior.chains", 2, 64),
                    "steps": _int(steps, "posterior.steps", 100, MAX_CHAIN_STEPS),
                    "seed": _int(pc.get("seed", 1), "posterior.seed", 0, 2 ** 31),
                    "burn_fraction": _num(pc.get("burn_fraction", 0.5), "posterior.burn_fraction")}
            fam = _family(families, pc.get("family", families[0]["name"]), "posterior")
            if by_name[fam["name"]]["status"] != "converged":
                raise FitRefused("not-converged", f"family {fam['name']} did not converge; no posterior is sampled")
            shared = (result.get("family_calibration") or {}).get("_rm")
            result["posterior"] = run_posterior(model, by_name[fam["name"]], pcfg, rm_cfg, opt, shared)
            if result["posterior"]["status"] != "ok":
                labels.add("unvalidated")
        labels.update(ev.labels)
        if fit_side is not None:
            best_points = [(f["family"], ev.point(model.values(f["_internal"]["names"], f["_internal"]["scales"],
                                                               f["_internal"]["t_hat"], f["_internal"]["fixed"])))
                           for f in result.get("fits") or [] if isinstance(f, dict) and "_internal" in f]
            modulation.update(fit_side.record(best_points))
        result["provider_evaluations"] = dict(runner.stats, points_sent=ev.points_sent,
                                              max_evaluations=max_evaluations,
                                              **evaluation_records(ev.records, cfg.get("computational_runs"), base))
    result["status"] = status
    if status == "failed":
        reasons = [f.get("reason") for f in fits if f.get("reason")]
        for key in ("toys", "family_calibration", "engine_closure"):
            if (result.get(key) or {}).get("reason"):
                reasons.append(result[key]["reason"])
        result["reason"] = reasons[0] if reasons else "failed"
    result["status_label"] = sorted(labels)
    for f in fits:
        f.pop("_internal", None)
    (result.get("family_calibration") or {}).pop("_rm", None)
    if out_dir is not None:
        write_outputs(result, cfg, base, out_dir, sorted(labels), cfg_ref)
    return result


def evaluation_records(records, runs_ref, base: Path) -> dict:
    """The provider's evaluation record of every result the fit used (one per point and dataset, cache hits included,
    since a cached result keeps the record of the run that made it) and, when the configuration names the folder that
    holds the provider's computational-run artifacts (computational_runs), each reference resolved there with the
    tools and versions those artifacts name."""
    out = {"records": records,
           "records_with_computational_run": sum(1 for r in records if r.get("computational_run_ref"))}
    if runs_ref is None:
        return out
    folder = Path(runs_ref) if Path(runs_ref).is_absolute() else base / runs_ref
    if not folder.is_dir():
        raise FitInputError(f"computational_runs: {folder} is not a folder")
    wanted = {r["computational_run_ref"] for r in records if r.get("computational_run_ref")}
    found: dict = {}
    for path in folder.rglob("*.computational-run.json"):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and doc.get("artifact_id") in wanted and doc.get("artifact_type") == "computational-run":
            found[doc["artifact_id"]] = doc
    tools: dict = {}
    for r in records:
        doc = found.get(r.get("computational_run_ref"))
        r["computational_run_resolved"] = doc is not None
        for t in ((doc or {}).get("extension") or {}).get("tools") or []:
            if isinstance(t, dict):
                tools[(t.get("name"), t.get("version"))] = {"name": t.get("name"), "version": t.get("version")}
    out["computational_runs"] = {"resolved": sum(1 for r in records if r["computational_run_resolved"]),
                                 "unresolved_refs": sorted(wanted - set(found)),
                                 "tools": sorted(tools.values(), key=lambda t: (str(t["name"]), str(t["version"])))}
    return out


def covariance_alternatives(model, families, alt, opt, fixed_global):
    import build_covariance
    alt = _keys(alt, {"family", "dataset", "model", "source", "lengths"}, "covariance_alternatives")
    fam = _family(families, alt.get("family", families[0]["name"]), "covariance_alternatives")
    ds = next((d for d in model.datasets if d.name == alt.get("dataset")), None)
    if ds is None:
        raise FitInputError("covariance_alternatives.dataset must name a dataset")
    lengths = alt.get("lengths")
    if not isinstance(lengths, list) or len(lengths) < 2:
        raise FitInputError("covariance_alternatives.lengths must list at least two correlation lengths")
    doc = dict(_keys(alt.get("model"), {"sources", "units"}, "covariance_alternatives.model"))
    doc["values"] = ds.y.tolist()
    doc["x"] = [math.sqrt(a * b) for a, b in zip(ds.edges, ds.edges[1:])]
    nominal = ds.cov
    rows = []
    try:
        for length in lengths:
            built = build_covariance.build(doc, {"name": alt.get("source"), "value": _num(length, "lengths")})
            if not (all(c["psd"] for c in built["checks"].values()) and built["total_check"]["psd"]):
                raise FitRefused("covariance-not-positive-definite", f"length {length}: the built covariance is not PSD")
            # the emulator error (DOM-4) is not part of the data's correlation model: it is added to every alternative
            extra = getattr(ds, "emulator_cov", None)
            ds.set_covariance(built["total"] if extra is None else built["total"] + extra)
            f = fit_family(model, fam, opt, fixed_global)
            rows.append({"length": float(length), "status": f["status"], "chi2": f["chi2"], "dof": f["dof"],
                         "parameters": {p["name"]: {"best_fit": p["best_fit"], "sigma_coordinate": p["sigma_coordinate"]}
                                        for p in f["parameters"]}})
    except build_covariance.InputError as exc:
        raise FitInputError(f"covariance_alternatives.model: {exc}") from None
    finally:
        ds.set_covariance(nominal)
    return {"family": fam["name"], "dataset": ds.name, "source": alt.get("source"), "alternatives": rows,
            **({"emulator_error_added": True} if getattr(ds, "emulator_cov", None) is not None else {}),
            "note": "model alternatives of the correlation model (P9): fitted one by one, never combined; the spread "
                    "of the best fits is the sensitivity to the assumption"}


def write_outputs(result, cfg, base, out_dir: Path, labels, cfg_ref):
    from contracts.validate import validate_artifact
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "result.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    written = {"result": "result.json"}
    if any(f.get("status") == "converged" for f in result["fits"]):
        sr = statistical_result_artifact(result, labels)
        rep = validate_artifact(sr)
        if not rep.ok:
            raise FitRefused("artifact-invalid", "statistical-result does not validate: "
                             + json.dumps(rep.as_dict())[:800])
        (out_dir / "statistical-result.json").write_text(json.dumps(sr, indent=1) + "\n", encoding="utf-8")
        written["statistical_result"] = "statistical-result.json"
    else:   # nothing to report as a statistical result: the run keeps its own reason (e.g. not-converged)
        result["warnings"].append("no fit converged: statistical-result.json is not written")
    if cfg.get("theory_spec") is not None:
        base_spec = _load(cfg["theory_spec"], base, "theory_spec")
        entries = [d for d in result["degeneracies"] if d.get("evidence") == "profile-scan" and d.get("valid_range")]
        if not entries:
            result["warnings"].append("no profile-scan degeneracy: the theory-spec is not written (a fisher-screen entry "
                                      "has no valid_range)")
        else:
            spec = theory_spec_artifact(base_spec, entries, labels,
                                        cfg["theory_spec"] if isinstance(cfg["theory_spec"], str) else "theory-spec")
            rep = validate_artifact(spec)
            if not rep.ok:
                raise FitRefused("artifact-invalid", "theory-spec does not validate: " + json.dumps(rep.as_dict())[:800])
            (out_dir / "theory-spec.json").write_text(json.dumps(spec, indent=1) + "\n", encoding="utf-8")
            written["theory_spec"] = "theory-spec.json"
    result["written"] = written
    (out_dir / "result.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")


def _jsonable(x):
    if isinstance(x, dict):
        return {k: _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if np is not None and isinstance(x, np.ndarray):
        return _jsonable(x.tolist())
    if np is not None and isinstance(x, np.generic):
        return x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


# ---------------------------------------------------------------------------------------------------------------
# Shared spline LIS with fit-side force-field modulation (cr-flux-fits N1, rule P16; subcommand spline-lis)
# ---------------------------------------------------------------------------------------------------------------
SPLINE_LIS_KEYS = {"lis", "datasets", "modulation", "fixed", "optimizer", "closure", "status"}
SPLINE_AXES = {"rigidity": "GV", "kinetic_energy": "GeV", "kinetic_energy_per_nucleon": "GeV/n"}
SPLINE_UNIT_TO_GEV = {"GV": 1.0, "GeV": 1.0, "GeV/n": 1.0, "MeV": 1e-3, "MeV/n": 1e-3}
SPLINE_GAUSS_LEGENDRE_NODES = 8          # Gauss-Legendre nodes per bin, in ln R
SPLINE_CORRELATIONS = ("uncorrelated", "fully-correlated")
SPLINE_NAME = re.compile(r"^[a-z][a-z0-9]*$")
# a record species that is one nuclide (or one particle); any other name (hydrogen, helium, carbon, ...) is an element,
# whose isotopes a single-nuclide LIS does not separate: such a fit carries SINGLE_NUCLIDE_LABEL (N1 review F3)
SPLINE_SINGLE_NUCLIDE_SPECIES = re.compile(r"^(proton|antiproton|electron|positron|\d+[A-Z][a-z]?|[a-z]+-\d+)$")
SINGLE_NUCLIDE_LABEL = "single-nuclide-approximation"


def _flux_unit_ok(unit: str, var_unit: str) -> bool:
    """A differential-flux unit per m^2 s sr per unit of the axis: 'm^-2 sr^-1 s^-1 GV^-1' or '... (MeV/n)^-1'."""
    parts = unit.replace("(", "").replace(")", "").split()
    want = {"m^-2", "s^-1", "sr^-1", f"{var_unit}^-1"}
    return len(parts) == 4 and set(parts) == want


class SplineLIS:
    """ln J_LIS(R) (flux per GV) as a natural cubic spline in ln R through the knots; never extrapolated."""

    def __init__(self, species: str, z: int, a: int, knots_gv):
        from core.constants.physical import nuclear_mass_gev
        if not SPLINE_NAME.match(species):
            raise FitInputError(f"lis species {species!r} must be lower-case letters and digits (lis_<s>_knot_<k>)")
        ks = [_num(k, f"lis.species.{species}.knots_gv") for k in knots_gv or []]
        if len(ks) < 4 or any(k <= 0 for k in ks) or any(b <= a_ for a_, b in zip(ks, ks[1:])):
            raise FitInputError(f"lis.species.{species}.knots_gv needs at least 4 increasing positive rigidities")
        self.species, self.z, self.a = species, int(z), int(a)
        if self.z < 1 or self.a < 1:
            raise FitInputError(f"lis.species.{species}: z and a must be positive integers")
        self.mass = nuclear_mass_gev(self.z, self.a)
        self.x = np.log(np.array(ks))
        self.names = [f"lis_{species}_knot_{k}" for k in range(len(ks))]

    def spline(self, y):
        from scipy.interpolate import CubicSpline
        return CubicSpline(self.x, np.asarray(y, dtype=float), bc_type="natural")

    def ln_flux(self, y, ln_r, spline=None):
        lo, hi = self.x[0], self.x[-1]
        if np.min(ln_r) < lo - 1e-12 or np.max(ln_r) > hi + 1e-12:
            raise FitRefused("lis-range", f"species {self.species}: the LIS is needed at R = "
                             f"[{math.exp(np.min(ln_r)):.6g}, {math.exp(np.max(ln_r)):.6g}] GV, outside its knots "
                             f"[{math.exp(lo):.6g}, {math.exp(hi):.6g}] GV (never extrapolated)")
        return (spline or self.spline(y))(ln_r)

    # kinematics of the nucleus (Z, A, bare-nucleus mass m): E total kinetic energy (GeV), p = sqrt(E (E + 2m)),
    # R = p / Z (GV); the same relations as core/kinematics/relativistic.py (checked in the tests)
    def rigidity_from_kinetic_energy(self, ek):
        return np.sqrt(ek * (ek + 2.0 * self.mass)) / self.z

    def kinetic_energy_from_rigidity(self, r):
        p = r * self.z
        return np.sqrt(p * p + self.mass ** 2) - self.mass

    def kinetic_energy_from_axis(self, x, axis):
        if axis == "rigidity":
            return self.kinetic_energy_from_rigidity(x)
        return x * (self.a if axis == "kinetic_energy_per_nucleon" else 1.0)

    def toa_flux_r(self, y, r, phi, spline=None):
        """Force field (Gleeson & Axford 1968, as skills/hep-measurement/scripts/solar_modulation_force_field.py):
        E' = E + Z phi, J_TOA,E(E) = E (E + 2m) / (E' (E' + 2m)) J_LIS,E(E'); per GV, J_R = J_E Z beta, so
        J_TOA,R(R) = E (E + 2m) / (E' (E' + 2m)) (beta / beta') J_LIS,R(R'). phi = 0 returns the LIS."""
        if phi == 0.0:
            return np.exp(self.ln_flux(y, np.log(r), spline))
        ek = self.kinetic_energy_from_rigidity(r)
        ek2 = ek + self.z * phi
        r2 = self.rigidity_from_kinetic_energy(ek2)
        beta = np.sqrt(ek * (ek + 2 * self.mass)) / (ek + self.mass)
        beta2 = np.sqrt(ek2 * (ek2 + 2 * self.mass)) / (ek2 + self.mass)
        jac = ek * (ek + 2 * self.mass) / (ek2 * (ek2 + 2 * self.mass))
        return jac * beta / beta2 * np.exp(self.ln_flux(y, np.log(r2), spline))


class SplineDataset:
    """One binned payload: bin edges and values in the record's units, the covariance assembled from its components
    with the correlation each is given in the configuration (never assumed), and the fixed integration nodes."""

    def __init__(self, entry: dict, base: Path, lis: dict, status_synthetic: bool):
        from core.provider.periods import period_label_problem
        entry = _keys(entry, ["name", "measurement", "payload_path", "species", "period", "unmodulated", "covariance",
                              "range"], "datasets[]")
        self.name = entry.get("name")
        if not isinstance(self.name, str) or not self.name:
            raise FitInputError("datasets[].name is required")
        doc = _load(entry.get("measurement"), base, f"datasets[{self.name}].measurement")
        ext = doc.get("extension") or {}
        payload = ext
        for k in entry.get("payload_path") or ["data"]:
            try:
                payload = payload[k]
            except (KeyError, IndexError, TypeError):
                raise FitInputError(f"datasets[{self.name}].payload_path {entry.get('payload_path')} not in the record")
        obs = ext.get("observable") or {}
        if obs.get("bin_semantics") != "bin-averaged" or obs.get("quantity") != "differential-flux":
            raise FitRefused("bin-semantics", f"dataset {self.name}: spline-lis fits bin-averaged differential fluxes")
        var = (obs.get("variables") or [{}])[0]
        self.axis, unit = var.get("name"), var.get("unit")
        if self.axis not in SPLINE_AXES or unit not in SPLINE_UNIT_TO_GEV:
            raise FitInputError(f"dataset {self.name}: axis {self.axis!r} in {unit!r} is not supported "
                                f"(axes {sorted(SPLINE_AXES)}, units {sorted(SPLINE_UNIT_TO_GEV)})")
        if not _flux_unit_ok(payload.get("unit", ""), unit):
            raise FitInputError(f"dataset {self.name}: flux unit {payload.get('unit')!r} is not m^-2 s^-1 sr^-1 {unit}^-1")
        self.unit_factor = SPLINE_UNIT_TO_GEV[unit]
        edges = [_num(e, f"{self.name}.edges") for e in payload.get("edges") or []]
        values = [_num(v, f"{self.name}.values") for v in payload.get("values") or []]
        if len(edges) != len(values) + 1 or not values:
            raise FitInputError(f"dataset {self.name}: edges and values do not match")
        comps = payload.get("uncertainties") or []
        corr = entry.get("covariance")
        if not isinstance(corr, dict) or set(corr) != {u.get("name") for u in comps}:
            raise FitIncomplete(f"dataset {self.name}: covariance must give the correlation of every uncertainty "
                                f"component {[u.get('name') for u in comps]} (none is assumed)", [self.name])
        rng = entry.get("range")
        keep = np.ones(len(values), dtype=bool)
        if rng is not None:
            lo, hi = (_num(v, f"{self.name}.range") for v in rng)
            keep = np.array([lo <= a and b <= hi for a, b in zip(edges, edges[1:])])
        idx = np.flatnonzero(keep)
        if idx.size == 0:
            raise FitInputError(f"dataset {self.name}: no bin inside range")
        self.lo = np.array(edges[:-1])[idx]
        self.hi = np.array(edges[1:])[idx]
        self.y = np.array(values)[idx]
        self.components = []
        for u in comps:
            c = corr[u["name"]]
            if c not in SPLINE_CORRELATIONS:
                raise FitInputError(f"dataset {self.name}: correlation of {u['name']} must be one of {SPLINE_CORRELATIONS}")
            s = np.array([_num(v, f"{self.name}.{u['name']}") for v in u.get("values") or []])
            if s.size != len(values):
                raise FitInputError(f"dataset {self.name}: component {u['name']} has the wrong length")
            self.components.append((u["name"], c, s[idx]))
        self.species = entry.get("species")
        if self.species not in lis:
            raise FitInputError(f"dataset {self.name}: species {self.species!r} has no LIS")
        self.unmodulated = entry.get("unmodulated") is True
        self.period = entry.get("period")
        if self.unmodulated == (self.period is not None):
            raise FitInputError(f"dataset {self.name}: give exactly one of period (modulated) or unmodulated: true")
        if self.period is not None:
            why = period_label_problem(self.period, synthetic=status_synthetic)
            if why:
                raise FitRefused("invalid-period", f"dataset {self.name}: {why}")
        self.labels = list(doc.get("status") or [])
        names = [sp.get("name") for sp in obs.get("species") or [] if isinstance(sp, dict)]
        self.element = [n for n in names if not (isinstance(n, str) and SPLINE_SINGLE_NUCLIDE_SPECIES.match(n))]
        sp = lis[self.species]
        a_gev, b_gev = self.lo * self.unit_factor, self.hi * self.unit_factor
        ra, rb = (sp.rigidity_from_kinetic_energy(sp.kinetic_energy_from_axis(v, self.axis)) if self.axis != "rigidity" else v
                  for v in (a_gev, b_gev))
        t, w = np.polynomial.legendre.leggauss(SPLINE_GAUSS_LEGENDRE_NODES)
        la, lb = np.log(ra), np.log(rb)
        half = 0.5 * (lb - la)
        self.nodes_r = np.exp(0.5 * (la + lb)[:, None] + half[:, None] * t[None, :])
        self.weights = half[:, None] * w[None, :] * self.nodes_r     # dR = R d(ln R)
        self.width_gev = b_gev - a_gev

    def relative_components(self):
        return [(n, c, s / self.y) for n, c, s in self.components]

    def covariance(self, mu=None):
        """Sum of the components (absolute, or relative times mu for synthetic data scaled to the truth)."""
        ref = self.y if mu is None else mu
        cov = np.zeros((self.y.size, self.y.size))
        for _, c, s in self.components:
            v = s / self.y * ref
            cov += np.diag(v * v) if c == "uncorrelated" else np.outer(v, v)
        return cov

    def predict(self, sp: SplineLIS, y_knots, phi: float, spline=None):
        flux = sp.toa_flux_r(y_knots, self.nodes_r.ravel(), phi, spline).reshape(self.nodes_r.shape)
        return (flux * self.weights).sum(axis=1) / self.width_gev * self.unit_factor


class SplineModel:
    def __init__(self, cfg: dict, base: Path):
        cfg = _keys(cfg, sorted(SPLINE_LIS_KEYS), "spline-lis configuration")
        lis_cfg = (cfg.get("lis") or {})
        if lis_cfg.get("form") != "spline":
            raise FitInputError('lis.form must be "spline" (the provider-propagated LIS needs Gate F; not here)')
        self.lis = {s: SplineLIS(s, d.get("z"), d.get("a"), d.get("knots_gv"))
                    for s, d in (lis_cfg.get("species") or {}).items()}
        if not self.lis:
            raise FitInputError("lis.species is empty")
        self.status = cfg.get("status")
        synthetic = self.status == "synthetic"
        self.datasets = [SplineDataset(e, base, self.lis, synthetic) for e in cfg.get("datasets") or []]
        if not self.datasets:
            raise FitInputError("datasets is empty")
        if len({d.name for d in self.datasets}) != len(self.datasets):
            raise FitInputError("dataset names must be distinct")
        periods = sorted({d.period for d in self.datasets if d.period is not None})
        bounds = ((cfg.get("modulation") or {}).get("bounds") or {})
        self.names = [n for s in self.lis.values() for n in s.names] + [f"phi_{p}_gv" for p in periods]
        self.bounds = {}
        for p in periods:
            b = bounds.get(f"phi_{p}_gv")
            if not isinstance(b, list) or len(b) != 2:
                raise FitInputError(f"modulation.bounds.phi_{p}_gv = [min, max] in GV is required (the card gives none)")
            lo, hi = (_num(v, f"phi_{p}_gv bound") for v in b)
            if not 0 <= lo < hi:
                raise FitInputError(f"modulation.bounds.phi_{p}_gv must satisfy 0 <= min < max")
            self.bounds[f"phi_{p}_gv"] = (lo, hi)
        fixed = cfg.get("fixed") or {}
        unknown = set(fixed) - set(self.names)
        if unknown:
            raise FitInputError(f"fixed names unknown parameters {sorted(unknown)}")
        self.fixed = {k: _num(v, f"fixed.{k}") for k, v in fixed.items()}
        self.free = [n for n in self.names if n not in self.fixed]
        self.y_obs = np.concatenate([d.y for d in self.datasets])
        self.labels = sorted({lab for d in self.datasets for lab in d.labels} | ({"synthetic"} if synthetic else set())
                             | ({SINGLE_NUCLIDE_LABEL} if any(d.element for d in self.datasets) else set()))
        self.approximations = [{"label": SINGLE_NUCLIDE_LABEL, "dataset": d.name, "record_species": d.element,
                                "modelled_as": f"Z = {self.lis[d.species].z}, A = {self.lis[d.species].a}"}
                               for d in self.datasets if d.element]

    def full(self, theta_free) -> dict:
        p = dict(self.fixed)
        p.update(zip(self.free, (float(v) for v in theta_free)))
        return p

    def predict(self, params: dict):
        knots = {s: [params[n] for n in sp.names] for s, sp in self.lis.items()}
        splines = {s: sp.spline(knots[s]) for s, sp in self.lis.items()}   # one spline per species and evaluation
        out = []
        for d in self.datasets:
            phi = 0.0 if d.unmodulated else params[f"phi_{d.period}_gv"]
            out.append(d.predict(self.lis[d.species], knots[d.species], phi, splines[d.species]))
        return np.concatenate(out)

    def covariance(self, mu=None):
        blocks, i = [], 0
        for d in self.datasets:
            blocks.append(d.covariance(None if mu is None else mu[i:i + d.y.size]))
            i += d.y.size
        from scipy.linalg import block_diag
        return block_diag(*blocks)

    def free_bounds(self):
        lo = [self.bounds.get(n, (-np.inf, np.inf))[0] for n in self.free]
        hi = [self.bounds.get(n, (-np.inf, np.inf))[1] for n in self.free]
        return np.array(lo), np.array(hi)


def spline_fit(model: SplineModel, y, chol, start: dict, opt: dict) -> dict:
    """Least squares of the whitened residuals L^-1 (y - mu); converged when least_squares succeeds and the EDM of
    -ln L (0.5 g^T H^-1 g, g = J^T r, H = J^T J) is at most EDM_TOL_BASE; parameter covariance (J^T J)^-1."""
    from scipy.linalg import solve_triangular
    lo, hi = model.free_bounds()
    x0 = np.clip(np.array([start[n] for n in model.free], dtype=float), lo, hi)

    def res(theta):
        return solve_triangular(chol, y - model.predict(model.full(theta)), lower=True)

    try:
        sol = optimize.least_squares(res, x0, bounds=(lo, hi), method="trf", jac="2-point", x_scale="jac",
                                     ftol=1e-12, xtol=1e-12, gtol=1e-12,
                                     max_nfev=int(opt.get("max_evaluations", 4000)))
    except FitRefused as exc:
        return {"converged": False, "reason": exc.reason, "detail": exc.detail}
    J, r = sol.jac, sol.fun
    H = J.T @ J
    g = J.T @ r
    try:
        Hinv = np.linalg.inv(H)
        edm = float(0.5 * g @ Hinv @ g)
    except np.linalg.LinAlgError:
        return {"converged": False, "reason": "singular-fisher", "x": sol.x.tolist()}
    sig = np.sqrt(np.clip(np.diag(Hinv), 0, None))
    at_bound = [n for n, v, a, b in zip(model.free, sol.x, lo, hi) if np.isclose(v, a) or np.isclose(v, b)]
    ok = bool(sol.status > 0 and edm <= EDM_TOL_BASE and not at_bound)
    corr = Hinv / np.outer(sig, sig) if np.all(sig > 0) else None
    return {"converged": ok, "reason": None if ok else ("at-bound" if at_bound else "not-converged"),
            "x": sol.x.tolist(), "sigma": sig.tolist(), "chi2": float(r @ r), "edm": edm, "nfev": int(sol.nfev),
            "at_bound": at_bound, "correlation": None if corr is None else corr.tolist()}


def run_spline_lis(cfg: dict, base: Path) -> dict:
    """The spline-lis subcommand: one fit of the datasets, or with closure a synthetic toy study (known LIS knots and
    phi series -> toys drawn from the stated covariance -> fit -> estimates and pulls per toy)."""
    from core.stats.toy_ensemble import toy_seed
    if isinstance(cfg, dict) and (cfg.get("closure") is not None) != (cfg.get("status") == "synthetic"):
        raise FitInputError('a closure study needs "status": "synthetic", and status synthetic needs a closure block')
    model = SplineModel(cfg, base)
    opt = cfg.get("optimizer") or {}
    out = {"tool": "propagation_fit.py spline-lis", "label": LABEL, "parameters": model.free, "fixed": model.fixed,
           "datasets": [{"name": d.name, "species": d.species, "period": d.period, "unmodulated": d.unmodulated,
                         "bins": int(d.y.size), "correlations": {n: c for n, c, _ in d.components},
                         "element_species": d.element}
                        for d in model.datasets],
           "lis": {s: {"z": sp.z, "a": sp.a, "mass_gev": sp.mass, "knots_gv": np.exp(sp.x).tolist()}
                   for s, sp in model.lis.items()},
           "modulation": {"model": "force-field", "path": "fit-side, in process",
                          "convention": "E' = E + Z phi on the total kinetic energy (solar_modulation_force_field.py)"}}
    closure = cfg.get("closure")
    if closure is None:
        if model.status == "synthetic":
            raise FitInputError("status synthetic needs a closure block")
        start = {n: _num(v, f"start {n}") for n, v in (opt.get("start") or {}).items()}
        missing = [n for n in model.free if n not in start]
        if missing:
            raise FitInputError(f"optimizer.start must give every free parameter; missing {missing}")
        chol = np.linalg.cholesky(model.covariance())
        fit = spline_fit(model, model.y_obs, chol, start, opt)
        out.update({"status": "ok" if fit["converged"] else "failed", "fit": fit, "labels": model.labels,
                    "approximations": model.approximations})
        return out
    closure = _keys(closure, ["truth", "n", "seed", "first"], "closure")
    if model.status != "synthetic":
        raise FitInputError('a closure study needs "status": "synthetic"')
    truth = {n: _num(v, f"closure.truth.{n}") for n, v in (closure.get("truth") or {}).items()}
    if set(truth) != set(model.names):
        raise FitInputError(f"closure.truth must give every parameter {model.names}")
    for n, v in model.fixed.items():
        if v != truth[n]:
            raise FitInputError(f"fixed {n} differs from its truth: the closure fixes at the truth")
    n = _int(closure.get("n"), "closure.n", 1, 100000)
    first = _int(closure.get("first", 0), "closure.first", 0, 10 ** 9)
    seed = _int(closure.get("seed"), "closure.seed", 0, 2 ** 31 - 1)
    mu = model.predict(truth)
    cov = model.covariance(mu)
    chol = np.linalg.cholesky(cov)
    asimov = spline_fit(model, mu, chol, truth, opt)
    rows = []
    for i in range(first, first + n):
        s = toy_seed(seed, i)
        y = mu + chol @ np.random.default_rng(s).standard_normal(mu.size)
        fit = spline_fit(model, y, chol, truth, opt)
        row = {"index": i, "seed": s, "converged": fit["converged"], "reason": fit.get("reason")}
        if "sigma" in fit:
            row.update({"x": fit["x"], "sigma": fit["sigma"], "chi2": fit["chi2"], "edm": fit["edm"],
                        "nfev": fit["nfev"]})
        rows.append(row)
    out.update({"status": "ok", "labels": model.labels, "approximations": model.approximations,
                "closure": {"truth": truth, "n": n, "first": first, "seed": seed, "n_bins": int(mu.size),
                            "asimov": {k: asimov.get(k) for k in ("converged", "x", "sigma", "chi2", "edm",
                                                                    "correlation")},
                            "toys": rows}})
    return out


def _main_spline_lis(args) -> int:
    path = Path(args.input)
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": f"cannot read {path}: {exc}"}))
        return 2
    try:
        result = run_spline_lis(cfg, path.resolve().parent)
    except FitInputError as exc:
        print(json.dumps({"status": "rejected", "error": str(exc), "label": LABEL}))
        return 2
    except FitIncomplete as exc:
        print(json.dumps({"status": "incomplete", "error": str(exc), "missing": exc.missing, "label": LABEL}))
        return 3
    except FitRefused as exc:
        print(json.dumps({"status": "failed", "reason": exc.reason, "detail": exc.detail, "label": LABEL}))
        return 1
    text = json.dumps(_jsonable(result), indent=1)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["status"] == "ok" else 1


# ---------------------------------------------------------------- cr-flux-fits P1 step 4: pbar/p, terms modulated apart
FORCE_FIELD_TOOL = Path(__file__).resolve().parents[2] / "hep-measurement" / "scripts" / "solar_modulation_force_field.py"


def _force_field_tool():
    """The force-field tool contract's implementation (skills/hep-measurement/scripts/solar_modulation_force_field.py,
    its function force_field), loaded once from its file."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("solar_modulation_force_field", FORCE_FIELD_TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _powerlaw_integral(xs, ys, a, b) -> float:
    """int_a^b of the log-log interpolant of (xs, ys) (exact on each power-law segment; linear where a value is 0)."""
    total = 0.0
    for x0, x1, y0, y1 in zip(xs, xs[1:], ys, ys[1:]):
        lo, hi = max(a, x0), min(b, x1)
        if hi <= lo:
            continue
        if y0 <= 0 or y1 <= 0:
            f = lambda x: y0 + (y1 - y0) * (x - x0) / (x1 - x0)  # noqa: E731
            total += 0.5 * (f(lo) + f(hi)) * (hi - lo)
            continue
        k = math.log(y1 / y0) / math.log(x1 / x0)
        c = y0 / x0 ** k
        total += c * (math.log(hi / lo) if abs(k + 1.0) < 1e-12 else (hi ** (k + 1) - lo ** (k + 1)) / (k + 1))
    if a < xs[0] - 1e-12 * xs[0] or b > xs[-1] * (1 + 1e-12):
        raise FitRefused("isotopic-lis-range", f"bin [{a:g}, {b:g}] GeV/n outside the modulated table "
                                                        f"[{xs[0]:g}, {xs[-1]:g}]")
    return total


def modulated_term(iso: dict, phi_gv: float, tool=None) -> tuple[list, list]:
    """Top-of-atmosphere (E_k/n nodes, flux per E_k/n) of one isotope of an isotopic_lis block, force field with its
    own |Z| and A (P17): the tool contract's force_field at every LIS node whose shifted energy stays in the table."""
    tool = tool or _force_field_tool()
    from core.constants.physical import nuclear_mass_gev
    z, a = abs(int(iso["charge"])), int(iso["mass_number"])
    mass = nuclear_mass_gev(z, a)
    xs, ys = [float(x) for x in iso["ekn"]], [float(y) for y in iso["flux"]]
    pts = [(x, y) for x, y in zip(xs, ys) if y > 0]

    def lis(x):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 <= x <= x1:
                return math.exp(math.log(y0) + math.log(x / x0) / math.log(x1 / x0) * math.log(y1 / y0))
        raise ValueError(f"LIS evaluated at {x:g} GeV/n, outside the table")
    shift = z * float(phi_gv) / a
    nodes = [x for x in xs if pts[0][0] <= x + shift <= pts[-1][0]]
    toa = [tool.force_field(x, "Ek_per_nucleon", mass, z, float(phi_gv), "modulate", lis=lis, mass_number=a)["flux_toa"]
           for x in nodes]
    return nodes, toa


def _ekn_edges(edges, axis, iso):
    if axis == "ekn":
        return list(edges)
    from core.constants.physical import nuclear_mass_gev
    z, a = abs(int(iso["charge"])), int(iso["mass_number"])
    m = nuclear_mass_gev(z, a)
    return [(math.sqrt((r * z) ** 2 + m ** 2) - m) / a for r in edges]


def pbar_over_p_fit_side(isotopic_lis: dict, edges, axis: str, epochs: list, weights_published: bool = True,
                         numerator=("1H-bar",), denominator=("1H",), tool=None) -> dict:
    """cr-flux-fits P1 step 4 (rules P17, P18): a top-of-atmosphere pbar/p as the ratio of the bin integrals of the
    separately modulated differential fluxes of numerator and denominator. Each isotope of the provider's
    isotopic_lis block (want isotopic-lis, never a provider-modulated table) is modulated fit-side by the force-field
    tool contract with its own |Z| and A and with the potential of its own charge sign. epochs: [{"weight": w,
    "phi_gv": {"pos": phi+, "neg": phi-}}, ...], one per polarity epoch the dataset's period spans; each term is the
    weight-averaged flux sum_k w_k Phi_k (w normalised; the exposure weights H1 records). A multi-epoch period without
    published weights is fitted as one era (a single epoch) and the result is flagged as an approximation
    (weights_published false). Returns {"values", "numerator", "denominator", "approximation", "epochs"}."""
    tool = tool or _force_field_tool()
    if not epochs:
        raise FitRefused("bad-config", "pbar/p fit-side: at least one epoch with phi_gv per charge sign")
    wsum = sum(float(e.get("weight", 1.0)) for e in epochs)
    if wsum <= 0:
        raise FitRefused("bad-config", "pbar/p fit-side: epoch weights must sum to a positive value")
    isotopes = isotopic_lis["isotopes"]

    def term_integrals(names):
        out = [0.0] * (len(edges) - 1)
        for name in names:
            iso = isotopes.get(name)
            if iso is None:
                raise FitRefused("isotopic-lis-missing", f"{name} not in the isotopic_lis block")
            sign = "neg" if int(iso["charge"]) < 0 else "pos"
            ek = _ekn_edges(edges, axis, iso)
            for ep in epochs:
                phi = float(ep["phi_gv"][sign])
                xs, ys = modulated_term(iso, phi, tool)
                w = float(ep.get("weight", 1.0)) / wsum
                for i in range(len(edges) - 1):
                    out[i] += w * _powerlaw_integral(xs, ys, ek[i], ek[i + 1])
        return out
    num, den = term_integrals(numerator), term_integrals(denominator)
    if any(d <= 0 for d in den):
        raise FitRefused("bad-config", "pbar/p fit-side: a denominator bin integral is 0")
    approx = len(epochs) == 1 and not weights_published
    return {"values": [n / d for n, d in zip(num, den)], "numerator": num, "denominator": den,
            "approximation": ("one era for a period across polarity epochs without published exposure weights"
                              if approx else None),
            "epochs": [{"weight": float(e.get("weight", 1.0)) / wsum, "phi_gv": dict(e["phi_gv"])} for e in epochs]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fit", help="fit a configuration (see the module docstring)")
    f.add_argument("--input", required=True, help="configuration JSON")
    f.add_argument("--provider-registry", required=True, help="registry from tools/provider_registry.py --write")
    f.add_argument("--cache-dir", help="provider cache folder (core/provider)")
    f.add_argument("--out", help="folder for result.json, statistical-result.json, theory-spec.json")
    f.add_argument("--max-evaluations", type=int, default=2000, help="cap on provider point evaluations (default 2000)")
    f.add_argument("--allow-outside-validated-range", action="store_true",
                   help="evaluate outside the provider domain; results labelled outside-validated-range")
    f.add_argument("--modulation-cache", metavar="DIR",
                   help="folder of the fit-side force-field tables kept across runs (escalation 69; results unchanged)")
    f.add_argument("--record-missing", metavar="FILE",
                   help="record mode (F1C): never call the provider; a stage that needs uncached points stops (exit 3, "
                        "status incomplete-cache) and FILE receives their requests for a batch campaign")
    bt = sub.add_parser("break-toys", help="N2-2 break-presence test with linear-Gaussian toys at a null point")
    bt.add_argument("--input", required=True, help="break-toys configuration JSON (its 'fit' names the null fit "
                                                   "configuration, relative to it)")
    bt.add_argument("--provider-registry", required=True)
    bt.add_argument("--cache-dir")
    bt.add_argument("--out", help="write the result JSON to this file as well")
    bt.add_argument("--max-evaluations", type=int, default=2000)
    bt.add_argument("--modulation-cache", metavar="DIR")
    bt.add_argument("--record-missing", metavar="FILE", help="record mode, as for fit (barriers break-templates, "
                                                             "then break-jacobian)")
    sp = sub.add_parser("spline-lis", help="shared spline LIS with fit-side force field, or its closure toys (N1)")
    sp.add_argument("--input", required=True, help="spline-lis configuration JSON (see the module docstring)")
    sp.add_argument("--out", help="write the result JSON to this file as well")
    args = ap.parse_args(argv)
    if np is None or optimize is None:
        print(json.dumps({"status": "rejected", "error": "propagation_fit.py needs NumPy and SciPy"}))
        return 2
    if args.command == "spline-lis":
        return _main_spline_lis(args)
    path = Path(args.input)
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": f"cannot read {path}: {exc}"}))
        return 2
    bt_cfg = None
    if args.command == "break-toys":
        bt_cfg = cfg
        if not isinstance(bt_cfg, dict) or not isinstance(bt_cfg.get("fit"), str):
            print(json.dumps({"status": "rejected", "error": "break-toys: 'fit' must name the null fit configuration"}))
            return 2
        path = (path.resolve().parent / bt_cfg["fit"])
        try:
            cfg = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(json.dumps({"status": "rejected", "error": f"cannot read {path}: {exc}"}))
            return 2
    try:
        result = run(cfg, path.resolve().parent, args.provider_registry, cache_dir=args.cache_dir,
                     max_evaluations=args.max_evaluations,
                     allow_outside=getattr(args, "allow_outside_validated_range", False),
                     out_dir=Path(args.out) if args.out and bt_cfg is None else None, cfg_ref=path.name,
                     record_missing=bool(args.record_missing), modulation_cache=args.modulation_cache,
                     break_toys_cfg=bt_cfg)
    except CacheIncomplete as exc:
        Path(args.record_missing).write_text(json.dumps({"stage": exc.stage, "requests": exc.requests}, indent=1)
                                             + "\n", encoding="utf-8")
        print(json.dumps({"status": "incomplete-cache", "stage": exc.stage, "missing_points": len(exc.requests),
                          "requests": args.record_missing, "label": LABEL}))
        return 3
    except FitInputError as exc:
        print(json.dumps({"status": "rejected", "error": str(exc), "label": LABEL}))
        return 2
    except FitIncomplete as exc:
        print(json.dumps({"status": "incomplete", "error": str(exc), "missing": exc.missing, "label": LABEL}))
        return 3
    except FitRefused as exc:
        print(json.dumps({"status": "failed", "reason": exc.reason, "detail": exc.detail, "label": LABEL}))
        return 1
    if bt_cfg is not None and args.out:
        Path(args.out).write_text(json.dumps(_jsonable(result), indent=1) + "\n", encoding="utf-8")
    print(json.dumps(_jsonable(result), indent=1))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
