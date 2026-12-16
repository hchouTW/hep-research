# Physics review: `crsr:primary_spectrum` of the closed-form provider (escalation 17 part 2, escalation 20 item 2)

Reviewer: one fresh-context reviewer (Agent-tool subagent), non-author of the reviewed code. Date 2026-12-07.
Protocol: hep-review/1 discipline, recorded as a static file (see "Tier achieved" for what that does and does not
mean). Domain rules: hep-theory (cosmic-ray propagation).

## Layer 1: verdicts

| Q | Question (escalations.md rows 17 and 20) | Verdict |
|---|---|---|
| 1 | Is Φ_C ∝ R_C^-2.3 / (σ_C + D/(h n_H v L)) consistent with the profile's own thin-disc model (dimensions, escape vs spallation, R vs E_k/n, limits)? | **PASS with stated limits** (F1 info, F2 minor) |
| 2 | Is the injection variable (dQ/dE_k/n vs dQ/dR) consistent between source, weight and numerator/denominator, and does it change the bin-integrated B/C materially? | **PASS** (F3 info): consistent; the alternative changes the committed bins by at most 2.3e-3 relative |
| 3 | Is "ratio of bin-integrated fluxes weighted by this carbon flux" the right estimator for AMS-02-style binned B/C? | **PASS with stated limits** (F4 minor): right estimator for data binned in E_k/n; not for rigidity bins, which the provider refuses |
| 4 | Do README, profile.json, derivation records, CHANGELOG lines naming `crsr:primary_spectrum` / `crsr:bin_average` overstate or misstate the physics? | **PASS with stated limits** (F5-F8 minor/info): no overstatement of physics validity; one misleading allowed transformation, one stale docstring, missing convention definition |

**Required fixes: none** (no blocker or major finding). Recommendations R1-R6 below.

Within the scope of this check and at the tier stated below (static review, no hep-review store; not R1 or R2): no
still-valid defect of blocker or major severity was observed in the convention `crsr:primary_spectrum`.

## Material reviewed

Branch `fix/closed-form-version`, HEAD `ea57818eb4a47714fc14bda3ccea8407b59e6e79` (PR #468). Paths relative to the
plugin root; SHA-256 of the files read:

| File | SHA-256 |
|---|---|
| `profiles/theory/cr-secondary-ratio/scripts/provider.py` | `db8e0234841492047fe3110a03136cc05b6a727fb33d929a9eba15b1e0b1d98e` |
| `profiles/theory/cr-secondary-ratio/scripts/predict.py` | `fe7acb0117feff12e7107b1a625f4dae3fca188d08675a9ab43624ff9f3b183d` |
| `profiles/theory/cr-secondary-ratio/profile.json` | `57638620cb64c22e8548a0cebb68c5490b33d72991d5133370e13fe06e743ba1` |
| `profiles/theory/cr-secondary-ratio/conventions.json` | `441fa4e4d1e26009314a3da345bd07ae502663ddf3bd3d518ad23f875262202f` |
| `profiles/theory/cr-secondary-ratio/derivations/derivation-record.md` | `d83e1f3e0f33a4faa0edcca28bb0fd647b6357be32972d7509a23e3dac298d2f` |
| `profiles/theory/cr-secondary-ratio/README.md` | `392c4a98f4569138087a393dc6c3a494750067067f2bfcf09b07e57faeff8b69` |
| `profiles/theory/cr-secondary-ratio/tests/test_bin_integrals.py` | `7c57107f07832ec99c7ca7cae239b3f564b0147947a04081ef2cae0f7e1a22f2` |
| `tests/adapters/fixtures/cr_propagation/specs/harmonized-v1.json` | `3271a1591a8646d1e53f186f411763218e2d38c59061d9ec19b08f4e8f9736c2` |
| `CHANGELOG.md` | `8a570397baa49b76bc21d39bdd1dda8edc67eff1eecfb84e5bf338334f6ac18e` |

Also read (not hashed): `examples/propagation-fit/run.py` and `README.md`, `examples/bc-propagation-fit/run.py`
lines 14-20, `core/provider/protocol.py` (axes checks), `contracts/comparison/gate.py` lines 400-425,
`docs/dev/cr-propagation/cr-propagation-plan.md` §5.5 and rule P2, `docs/dev/cr-flux-fits/cr-flux-fits-plan.md`
Appendix A, the benchmark settings `benchmarks/bc-benchmark.json` and `models/xs-illustrative-A.json`. No literature
was consulted; no statement below rests on a cited paper.

Numerical checks were run with the repository's Python 3.13 environment against the code at HEAD (scripts in the
Appendix; all inputs ILLUSTRATIVE, labels `synthetic`, `unvalidated` apply to every number below).

## Findings

### F1 (info, Q1): the carbon flux is the thin-disc solution of the profile's own equation

Derivation. The profile's 1D equation (derivation-record.md:48-49) for a parent i with source S_i:
-D_i N_i'' + 2h δ(z) n_H v σ_i N_i = 2h δ(z) S_i, N_i(±L) = 0. Off the disc N_i'' = 0, so N_i = N_i(0)(1 - |z|/L);
the jump across z = 0 gives 2 D_i N_i(0)/L + 2h n_H v σ_i N_i(0) = 2h S_i (derivation-record.md:49-50), hence

N_C(0) = S_C / (n_H v (σ_C + D_C / (h n_H v L))).

The flux per unit E_k/n is Φ_C = v N_C / 4π = S_C / (4π n_H (σ_C + D_C/(h n_H v L))): the velocity cancels, so with
S_C ∝ R_C^-2.3 per unit E_k/n, Φ_C ∝ R_C^-2.3 / (σ_C + D_C/(h n_H v L)), exactly `reference_flux`
(provider.py:87-97) and the docstring (provider.py:15-19, 89-90). Checks:

- **Dimensions.** D/(h n_H v L): (cm² s⁻¹)/(cm · cm⁻³ · cm s⁻¹ · cm) = cm², the dimension of σ_C (mb converted to cm²
  in predict.py:100). The escape term equals m_H/λ_esc with λ_esc = n_H m_H h v L / D (predict.py:127-131), which
  test_bin_integrals.py:71-81 uses; that test is a rearrangement of the same expression, not an independent solution.
- **Independent check (run here).** The finite-thickness disc solution `halo_finite_disc_exact` (predict.py:199-230;
  sources uniform in |z| < h, a separate closed form checked in the benchmark) with q_C = 1 per unit E/n gives
  v N_C(0) n_H / (Φ_C R_C^2.3) = 0.99342, 0.99047, 0.98861, 0.98787 at E/n = 1, 10, 100, 1000 GeV/n for h = 100 pc;
  0.99935…0.99879 for h = 10 pc (n_H × 10); 0.999935…0.999879 for h = 1 pc (n_H × 100). The shape of Φ_C matches the
  finite disc up to a finite-thickness term linear in h (0.6 % across 1-1000 GeV/n at the benchmark h), the same
  behaviour the derivation record documents for B/C (derivation-record.md "Finite disc tends to thin disc" row).
- **Escape vs spallation.** Both loss channels enter additively in the denominator, as they must for a steady state
  with a linear loss operator. Escape uses D at the carbon rigidity R_C (provider.py:92-96; `kinematics(e_n, ref)`),
  spallation the energy-independent σ_C; at the benchmark point escape/σ_C = 1.79, 4.54, 13.8, 43.5 at
  E/n = 1, 10, 100, 1000 GeV/n.
- **Limits.** D → 0 (or L → ∞): Φ_C → S_C/(4π n_H σ_C), the source shape; the local slope d ln Φ_C / d ln R_C over
  10-100 GeV/n is -2.300 at D0 = 1e20 cm²/s. D → ∞ (or L → 0): Φ_C ∝ S_C h n_H v L / D ∝ R^-(2.3+δ) (β cancels
  between v and D = D0 β (R/R0)^δ); measured slope -2.800 at D0 = 1e32 cm²/s for δ = 0.5. Intermediate: -2.742 at the
  benchmark D0 = 3e28. The overall normalization (h, n_H, 4π) cancels in the ratio (provider.py:145-146).
- **Variables.** The weight is a density per unit E_k/n, and the bin integral is over E_k/n
  (dE = E d ln E, provider.py:113-114); R_C is used only inside the source law and D. Fragmentation at fixed E/n
  and masses A·u give B and C the same β at the same E/n (conventions.json `mass_approximation`), so
  Φ_B = (N_B/N_C) Φ_C at the same E/n (provider.py:19) is the flux ratio, not only the density ratio.
- **No energy-changing process** (no reacceleration, losses, convection: `crsr:transport_model`) makes the
  transport local in energy, so a density per unit E_k/n stays a density per unit E_k/n. This is what makes the
  closed-form weight exact within the model; any extension with reacceleration or losses invalidates it (R5).

Status: analytic derivation (thin-disc jump condition) plus numerical evidence (finite-disc comparison), under the
profile's model assumptions.

### F2 (minor, Q1/Q4): only carbon is "the model's own" primary; O enters at a fixed ratio

The weight uses the model's carbon flux, but the parents keep fixed observed ratios r_j (benchmark O/C = 0.9 at all
E/n; predict.py:113-119, provider.py:18-19). Under the same thin-disc model and the same harmonized-v1 injection, the
model's own O/C (same A/Z = 2, same R at fixed E/n) is r_O(E) ∝ (σ_C + esc_C)/(σ_O + esc_O). Normalised to 0.9 at
10 GeV/n (the normalisation harmonized-v1.json states for the USINE translator), r_O = 0.8775, 0.9000, 0.9149, 0.9210
at 1, 10, 100, 1000 GeV/n, which shifts the local B/C by -0.78 %, 0, +0.51 %, +0.72 %. This is a pre-existing
convention of the profile (observed parent ratios as inputs, derivation-record.md "Model and notation"), not a defect
of `crsr:primary_spectrum`; but the phrase "the model's own carbon flux" (profile.json:98, provider.py:15) could be
read as a self-consistent primary network, which it is not. Also not modelled: the secondary contribution to C
(O → C), since C is a pure primary in this profile. Recommendation R1.

### F3 (info, Q2): the injection variable is consistent; its choice is immaterial for the committed bins

Consistency. The source is dQ/dE_k/n ∝ R^-2.3 in three places that agree: harmonized-v1.json
(`sources.injection[0].spectrum_variable: "kinetic_energy_per_nucleon"`, and its description), `INJECTION_GAMMA`
(provider.py:57) and `reference_flux` (provider.py:97, no Jacobian), and the declaration (profile.json:98). The
numerator and the denominator share the same weight: in the closed form the local ratio N_B/N_C at fixed E/n
(provider.py:74-84, predict.py:146-152) does not depend on the source spectrum at all (straight-ahead fragmentation,
no energy change, fixed r_j), so the injection variable enters the binned B/C only through the within-bin weight
Φ_C, identically for numerator and denominator (provider.py:114-117).

Size of the alternative. Injecting dQ/dR ∝ R^-2.3 instead gives dQ/dE_k/n = dQ/dR · dR/d(E_k/n) ∝ R^-2.3 (A/Z)/β, since
R = (A/Z) p_n and dp_n/dT_n = (T_n + m)/p_n = 1/β. The weight changes by 1/β (1/β - 1 = 0.142, 0.055, 0.0126, 0.0037 at
E/n = 1, 2, 5, 10 GeV/n). Relative change of the bin-integrated B/C (dR minus dE_k/n convention), benchmark point,
8-node quadrature (8 vs 32 nodes agree to < 1e-15 on these bins):

| Binning (where it is used) | max relative change | bin |
|---|---|---|
| benchmark edges 1, 3, 10, 30, 100, 300, 1000 GeV/n (`bc-benchmark.json`, test_bin_integrals.py:39) | 2.33e-3 | [1, 3] |
| example set A, 12 log bins 1-1000 GeV/n (`examples/propagation-fit/run.py` DATASETS) | 8.0e-4 | [1, 1.78] |
| example set B, 8 log bins 10^0.5-10^2.5 GeV/n | 2.5e-4 | [3.16, 5.62] |
| hv1 cost request, 60 bins 1-1000 GeV/n (`tests/adapters/fixtures/cr_propagation/cost/closed-form/hv1-request.json`) | 3.8e-5 | [1, 1.12] |
| set A at δ = 0.2 / 0.9 / D0 = 1e27 / (D0 = 1e30, L = 1) | 2.8e-4 / 1.7e-3 / 8.1e-5 / 1.15e-3 | first bin |
| stress: one bin 1-1000 GeV/n | 6.7e-3 | — |

The change is always positive (1/β up-weights the low-energy end, where B/C is larger) and confined to the bins
below ~5 GeV/n. Against the synthetic uncertainties of the examples (3 % + 2 %, 5 % + 3 %) it is not material. It
is not the same quantity as the "factor β (up to 3 % on B/C at 2-3 GV, VALIDATION CRPROP-D3)" quoted in
harmonized-v1.json: in this closed form the local B/C is independent of the injection, so a percent-level effect in a
full code must enter through parent-ratio normalisation or energy-changing processes; that attribution would need
verifying in CRPROP-D3 and is outside this review.

For comparison (context, not a finding): the G3 change itself, bin-integrated against the uniform ln(E/n) average,
is up to 9.9 % on the benchmark edges and 2.4 % on set A, so the bin semantics matter far more than the injection
variable.

### F4 (minor, Q3): right estimator for E_k/n bins; rigidity-binned data need another quantity

A measured ratio per bin that is the ratio of the bin-integrated fluxes is, for bins on the E_k/n axis,
∫_bin Φ_B dE / ∫_bin Φ_C dE = Φ_C-weighted mean of B/C. The provider computes exactly this (provider.py:125-131), with
the model's own Φ_C as the weight (G3-6 identity checked to 1e-12 in test_bin_integrals.py:41). With the true
spectra of the model, this is the estimator to compare with E_k/n-binned data. Whether a given AMS-02 B/C table is
defined as a ratio of bin-integrated fluxes (rather than, e.g., a ratio at a bin's representative rigidity) is a
statement about the publication that would need verifying against its text; it is not assumed here.

AMS-02 bins are in rigidity. At fixed R, B (A/Z = 11/5 for the effective single B-11 of this profile) and C
(A/Z = 2) sit at different E/n, so the rigidity-binned ratio is ∫_Rbin Φ_B(R) dR / ∫_Rbin Φ_C(R) dR with
Φ_i(R) = Φ_i(E_n,i(R)) dE_n,i/dR, not the provider's E/n-bin value at mapped edges. Computed at the benchmark point
for log bins 3.5-1000 GV: the provider's value at E/n edges mapped with carbon's A/Z is 15-19 % below the
rigidity-binned ratio (13-16 % with boron's A/Z); pointwise, B/C at the same R exceeds B/C at the carbon E/n of that R
by a factor 1.19-1.24 over 5-1000 GV. No silent misuse is possible through the provider: it declares only the `ekn`
axis (profile.json `axes`), and a request on another axis is refused (core/provider/protocol.py:254-255, 496); the
isotopic fit-side path of propagation_fit.py (lines 746, 1077-1118) is a different provider capability
(`isotopic-lis`) that this provider does not serve. In addition a real B is ¹⁰B + ¹¹B with different A/Z, so even a
rigidity axis would need isotopic fluxes. Recommendation R2.

Solar modulation (relevant to any comparison with TOA data): force-field modulation acts on each isotope's flux,
pointwise in energy, and does not commute with bin integration or with taking the ratio, so a modulated
rigidity-binned ratio cannot be obtained from this provider's output. See F5.

### F5 (minor, Q4): an allowed transformation that the output cannot support

provider.py:166-167 lists `"solar modulation per isotope (outside this provider; force field in hep-measurement)"`
under `allowed_transformations` of the prediction, whose values are LIS bin-integrated ratios. Per-isotope
modulation needs the unbinned per-isotope fluxes, which the prediction does not carry (F4). The string does not
match a transformation `kind`, so contracts/comparison/gate.py:407-412 would not let it authorise anything (no
machine effect found); it is a documentation misstatement. examples/bc-propagation-fit/run.py:19-20 states the
correct position for the grid prediction ("would need solar modulation and a variable change, which the prediction
does not allow"). Recommendation R3.

### F6 (minor, Q4): `crsr:primary_spectrum` is registered but not defined in the profile's conventions

profile.json:45 registers `crsr:primary_spectrum` as a vocabulary extension, and provider.py:152-154 emits it, but
`conventions.json` (whose `crsr:*` keys define bin_average, observable, cross_sections, transport_model) and
`derivations/theory-spec.json` do not define it, and the derivation record has no step for the primary flux or the
bin weighting (step 2 gives N_i(0) only implicitly). The physics is right (F1); the record of it is missing from the
place the profile keeps its conventions and derivations. The README (lines 1-60) does not mention the provider or
its bin-integrated semantics at all; index.md:12 routes only to `predict.bin_averaged`. Recommendation R4.

### F7 (minor, Q4): stale docstring in predict.py

predict.py:310-311: "not the ratio of bin-averaged fluxes (that needs the primary spectra and is excluded)". Since G3
the profile's provider computes exactly that with a model primary spectrum, so "is excluded" is no longer true for the
profile (it is still true for `bin_averaged`). Recommendation R4.

### F8 (info, Q4): CHANGELOG wording and tolerance scope

- CHANGELOG.md:14-15 says the example "describe[s] the provider's values as ratios of bin-integrated fluxes
  (`crsr:primary_spectrum`)". `crsr:primary_spectrum` names the weighting flux; the bin semantics is
  `bin_semantics: bin-integrated` (r3 P2). Not a physics overstatement; a precision of wording ("weighted by the
  model's carbon flux, `crsr:primary_spectrum`") would match examples/propagation-fit/README.md:23-25, which is
  correct.
- provider.py:27-28 states numerical_tolerance 1e-6 from 8 vs 32 nodes. On every committed binning the difference is
  < 1.2e-15; for a single bin spanning the whole declared range 1-1000 GeV/n it is 1.2e-6, just above the stated
  tolerance. Bins that wide are not used anywhere; recommendation R6.
- No document found claims physical validity: every description carries ILLUSTRATIVE / synthetic / unvalidated
  (provider.py:27, profile.json:98, README.md:9-11), which this review supports.

## Required fixes vs recommendations

Required fixes: **none**.

Recommendations (not gating):

- **R1** (F2): in the `crsr:primary_spectrum` text (provider.py:152-154, profile.json:98) say "the model's carbon
  flux; oxygen at the fixed observed ratio r_O, not propagated with the same source; C is a pure primary".
- **R2** (F4): state in the provider description or README that the values are for E_k/n bins only, that
  rigidity-binned (AMS-02-style) B/C needs per-isotope fluxes on the rigidity axis and differs by ~15-20 % from
  the E/n-bin value at mapped edges in this model, and that the axis gate refuses such requests.
- **R3** (F5): replace the solar-modulation entry in `allowed_transformations` by a statement that modulation
  requires the unbinned per-isotope fluxes and cannot be applied to these values (or drop it).
- **R4** (F6, F7): add `crsr:primary_spectrum` to conventions.json and theory-spec.json; add a short step to the
  derivation record (Φ_C = v N_C/4π with N_C(0) from step 2, v cancels; Φ_B = (N_B/N_C) Φ_C at equal E/n; weight per
  unit E_k/n; D → 0 and D → ∞ slopes -γ and -(γ+δ)), with the finite-disc shape comparison of F1 as an
  independent check; add the provider to README and index.md; fix predict.py:310-311.
- **R5** (F1): when reacceleration, energy losses or convection are added to a closed-form provider, the weight
  must be recomputed from the extended transport (the energy-local solution used here no longer holds).
- **R6** (F8): either limit the stated 1e-6 numerical tolerance to bins up to about one decade, or raise the
  node count for wider bins.

## Layer 2: attestation and tier achieved

- **Target** (caller): an R1/R2-style recorded review by one fresh-context reviewer.
- **Achieved: static recorded review (below R1 of hep-review/1).** No hep-review store was used: the protocol's
  default store location is on a network (NFS) home filesystem, which the protocol refuses as a live backend, and no
  local location was offered within this task; so there is no adopted plan revision, material snapshot record, commit
  log or checkpoint line in the protocol's sense. The git commit of this file and the SHA-256 table above stand in as
  an informal material binding only. R1 is therefore not claimed, and R2 is not claimed.
- **R2 floor conditions, as they stand:** non-author — declared (the reviewer wrote none of the reviewed code or
  documents); fresh context — the reviewer is a newly dispatched Agent-tool subagent (observed by the dispatching
  session, not by this reviewer; self-report does not count); no other evaluations seen — the reviewer was
  instructed to review independently and read no other review of this provider; this was neither observed nor
  enforced (the filesystem was shared). The reviewer did read the escalation rows that describe the worker's choice
  (the question itself, not an evaluation of it). Submission fidelity: written directly by the reviewer and
  committed; not admitted through `review.py ingest`.
- **Single reviewer, same model family as the author**; no adjudication or verification records; numerical checks
  are numerical evidence on ILLUSTRATIVE inputs, not proof, and say nothing about the Galaxy.

## Appendix: numerical checks (reproduction)

Run from the plugin root with the repository's Python 3.13 environment (numpy, scipy). Each snippet inserts
`profiles/theory/cr-secondary-ratio/scripts` (and the plugin root) into `sys.path`, imports `provider as P, predict`,
and uses `cfg = dict(predict.load_json(P.CONFIG), model="diffusion-1d")`,
`xs = predict.load_cross_sections(cfg)`, `params = predict.model_parameters(cfg, {})`.

- Q2: replace `P.reference_flux` by `orig(params, e, cfg, xs) * (A/Z) / beta` (carbon kinematics from
  `predict.kinematics`) and compare `P.bin_integral_ratios(params, edges, cfg, xs)` between the two.
- Q3: Φ_i(R) = Φ_i(E_n(R)) dE_n/dR with `core.kinematics.relativistic.convert(R, "rigidity",
  "kinetic_energy_per_nucleon", species)` (central difference for the Jacobian), Φ_B(E) = Σ channel_terms(E) ·
  reference_flux(E); 16-node Gauss-Legendre in ln R per rigidity bin; compared with `P.bin_integral_ratios` at edges
  mapped by carbon's and boron's A/Z.
- Q1: `predict.halo_finite_disc_exact(params, E, cfg, xs)["parents"][0]` (q_C = 1) times β c n_H, divided by
  `P.reference_flux(...) * R_C**2.3`, for (h, n_H) = (0.1 kpc, 1), (0.01, 10), (0.001, 100); local slopes of
  `P.reference_flux` between 10 and 100 GeV/n for D0 = 1e20, 1e27, 3e28, 1e32 cm²/s; the model's own O/C from
  (σ_C + esc_C)/(σ_O + esc_O) normalised to 0.9 at 10 GeV/n.

## Recommendations applied (2026-12-07)

Applied after the review by the author side (not by the reviewer), on branch `fix/primary-spectrum-recs` from main
`88ff6c193` (0.78.0). Documentation only: no computed value, bin semantics or provider version changes, and
`make_artifacts.py --check` stays clean. Paths relative to the plugin root; `P` = `profiles/theory/cr-secondary-ratio`.

| R | Change |
|---|---|
| R1 | `P/scripts/provider.py`: the `crsr:primary_spectrum` text of each prediction and the module docstring say "the model's carbon flux; C a pure primary; O at the fixed observed ratio r_O, not propagated with the same source". `P/profile.json` `provider.description` says the same. |
| R2 | Provider docstring, `P/profile.json` description and `P/README.md` ("Provider"): values for E_k/n bins only; a rigidity-binned B/C needs per-isotope fluxes on the rigidity axis and differs by about 15-20 % from the value at mapped edges (F4); the axis gate refuses other axes. |
| R3 | The solar-modulation entry is dropped from the provider's `allowed_transformations` (only "rebin" remains); docstring, README and description state that modulation needs the unbinned per-isotope fluxes. |
| R4 | Partly. Done: derivation step 5 in `P/derivations/derivation-record.md` (Φ_C = v N_C/4π, v cancels, Φ_B = (N_B/N_C) Φ_C, weight per unit E_k/n, D → 0 and D → ∞ slopes, stated limits) with the F1 finite-disc comparison and slopes as check rows; the provider in `P/README.md` and `P/index.md`. **Not done (stopped):** (a) `crsr:primary_spectrum` in `P/conventions.json` / `P/derivations/theory-spec.json`: `make_artifacts.py` copies every `crsr:*` convention into both the theory-spec and the bin-averaged benchmark prediction, so adding it makes both committed artifacts stale (checked) and would put the provider's weight into a `crsr:bin_average` artifact where it does not apply; this needs a maintainer decision (regenerate, or exclude the key from the bin-averaged prediction in `make_artifacts.py`). (b) The `predict.py` docstring (F7): `predict.py`'s SHA-256 is recorded in the input manifests of the committed A4 cost run records (`tests/adapters/fixtures/cr_propagation/cost/runs/closed-form-*.computational-run.json`, `grid-convergence`), and docs/maintenance.md asks to regenerate outputs that record a changed script's hash; left for a maintainer decision. The same records' `provider.py` hash has differed from the file since G3 (`b45af243d`) without regeneration, which suggests they are kept as historical measurements of that run; if so, the one-line docstring fix is safe. |
| R5 | Recorded as a rule for future authors in the provider docstring ("Energy-local weight"), in `P/README.md` and in derivation step 5. No code change. |
| R6 | The stated 1e-6 tolerance is limited to bins up to about one decade in E/n (docstring, README, derivation check row); the node count is unchanged. |

Version decisions: `theory:cr-secondary-ratio` 0.1.2 → 0.1.3 (patch for the `profile.json` text, as for 0.1.2 in PR
#468; registry, README and `examples/bc-propagation-fit/output/results.json` `profile.version` follow, A54
precedent). The provider stays 0.2.0: its values, axes, bin semantics and components are unchanged; only description
and convention text and the dropped non-authorising `allowed_transformations` string change, and the runner's point
hash does not cover them.
