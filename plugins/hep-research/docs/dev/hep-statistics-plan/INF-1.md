# INF-1 General intervals and tests

- Spec: Part B §6.2 INF-1 (with §2, §3.5–§3.8, §4 R1/R2/R8, §5, §7.1–§7.4; cited by §3.7 "intervals `route` to a
  toy-calibrated profile likelihood ratio or FC (INF-1)" and by UNC-4 "toy CLs in the pyhf adapter … added by INF-1")
- Branch / FORK: hepstats/inf-1 / 49eb6d038 (INTEGRATION 49eb6d038; R1a, R1b, R2, R6a, R6b, R8 integrated)
- Status: WAITING_JOBS (2026-12-09, resumed at step 6). All 7 requests frozen and prepared, none approved or
  submitted: INF-1-static-fork-1, INF-1-static-head2-8, INF-1-units2-fork-9, INF-1-units2-head-10,
  INF-1-toy-cls2-11, INF-1-boundary-cov2-12, INF-1-grid-cov2-13 (Batch runs). Requests 2-7 withdrawn, never
  submitted. Integration moved to d7b346168 (TST-3, R7b merged); INF-1's FORK stays 49eb6d038 as recorded.

## Current state check
- Search commands (plugin root, `docs/dev/` read only for records): `grep -rniE 'def .*wald|def .*cls|def .*neyman|def
  .*pcl|power.constrained|feldman|likelihood.ratio.test|def profile_scan|def boundary_minimum'` over `*.py`;
  `grep -rn 'cls-toys|toy CLs|datacard|Combine'`; `grep -rn 'INF-1'`; `python3 -c 'import pyhf'`, `import ROOT`;
  `ls /cvmfs/sft.cern.ch/lcg/views/`; reading of `core/stats/{model_spec,model_adapters,toy_ensemble,applicability,
  extension_points,fit_diagnostics,likelihood_limits,poisson_diagnostics,statistical_toys}.py`,
  `adapters/pyhf-combine/assets/model_card.py`, `skills/hep-statistics/scripts/{pcl_efficiency_ratio,efficiency,
  roofit_fit_check}.py`, `tests/core/test_published_tables.py`, `references/extension-points.md`, and the records
  R1b, R2, R6b, R8, INF-2 (pattern of a new `core/stats` subcommand module) and R7b (Open issues, M3; in `$HUB/R7b`).
- Existing constructions, each bound to one tool's model (the spec's statement holds):
  - Wald: only binomial (`efficiency.py:196 wald`, on request with a warning) and Hessian errors inside fits
    (`fit_diagnostics.py:112 hessian_report`; `template_fit.py`, `covariance_fit.py`).
  - Profile likelihood: `likelihood_limits.py:266 profile_limit` (single bin, q-tilde), `:1323 shape_limit`
    (asymptotic CLs, Asimov bands; `shape-limit` model only), `:1715 profile_contour` (two POIs);
    `fit_diagnostics.py:500 profile_scan` (R7b; used by `isotope_fraction.py` only, no CLI).
  - Neyman/FC: `poisson_diagnostics.py:309 fc_interval` (single count, known b, 0.005 grid, FC-MONOTONE
    `_fc_upper_monotone`, `sigma_b` marginalized), `likelihood_limits.py:634 profile_fc` (single bin, toys at the
    profiled background), `:1819 neyman_limit` and `:1858 neyman_coverage` (Berger–Boos over the background);
    R8 `extension_points.py:576 acceptance_region` / `:604 central_region` (single Poisson count with background;
    orderings `feldman-cousins`, `central`, `upper`).
  - CLs: `poisson_diagnostics.py:418 cls_limit` (known or marginalized b), `likelihood_limits.py:714 profile_cls`
    (single bin, toys), `:1241 _toy_cls` (`shape-limit --cls-toys`), asymptotic CLs in `multibin-limit` and
    `shape-limit` (`:394`).
  - PCL: `pcl_efficiency_ratio.py:74 pcl` (counting, known b; EXPERIMENTAL, NumPy and SciPy), hep-measurement
    `anisotropy.py` (PCL upper limits of the dipole amplitude; other skill).
  - LRT / significance: `likelihood_limits.py:304 profile_significance` (single bin q0: half-chi2, toys, Wilks),
    `:1463 shape_significance`, `statistical_toys.py:151 boundary`; `covariance_fit.py break-scan` (Davies case,
    toys); nested/non-nested comparison is INF-4.
  - Test statistics and orderings as R8 components: `q-mu`, `q-tilde-mu` (`statistic`, `calibration` returns
    `asymptotic` or `toys` from `asymptotic-counts`), orderings as above; `extension-points.md` names INF-1 as a user
    of the API (select → use → fulfil → finish).
  - Model specification (R1b): `model_spec.ModelSpec` (`nll`, `toy_generator(kind, theta, aux_obs)` → `Toy(main, aux,
    theta_gen)`, four ensemble kinds, `ledger_items`); builtins `binned-poisson` (card form; code4, log-normal and
    Poisson constraints; generator for all four kinds), `binned-poisson-bb`, `gaussian-chi2/<f>`; adapters
    `likelihood-limits-shape`, `template-fit` (NLL; generator with `bb_toy_draw`), `covariance-fit`,
    `unbinned-gauss-exp`, `counting-on-off`, `modulation-series`, `tail-extrapolation`, `pyhf-workspace`.
  - Toy harness (R2): `toy_ensemble.run_model(spec, model, theta, evaluate, aux_obs)`, `EnsembleSpec` with a declared
    kind, `partition`/`merge`, `coverage`, `coverage_gate`.
  - Applicability (R6b): `applicability.Context` (`check`, `davies`, `ensemble`, `flip_flopping`, `finish`), tool
    contracts 1.2.0 under `contracts/tool_contracts/`, generated `core/stats/applicability_table.json`.
  - Numerical guards (R7a/R7b): `fit_diagnostics.newton_fit`, `boundary_kkt`, `:360 boundary_minimum`,
    `multistart`, `boundary_ledger_item`; `shape-limit` and `covariance_fit.py fit` write the `boundary-minimum` item.
- Gaps found (the spec's "Current state" plus repository facts):
  1. No construction accepts an arbitrary `model-spec`; none offers a declared choice of sidedness or ordering beyond
     its own subcommands.
  2. pyhf adapter: `model_card.py:211 _model_spec_factory` returns a Binding without a generator (`generator None`,
     kinds `()`), so no toy CLs on a pyhf workspace (§1.1 gap confirmed). `backend_comparison.py:27`: Combine is
     never run ("no Combine in the environment checked"); `combine_datacard_template.txt` is checked only
     structurally unless `combine` is on PATH (`tests/adapters/test_combine_datacard_template.py`).
  3. **Environment (differs from the spec's premise):** pyhf and ROOT are not installed in the S3 interpreter
     (`ModuleNotFoundError` for both, 2026-12-08); Combine is not available. `/cvmfs/sft.cern.ch/lcg/views/` lists
     LCG_105–LCG_110 (el9 platforms), but reading inside a view gave I/O errors on the login node, so whether a view
     with ROOT and pyhf is usable here is not verified. The acceptance clause "pyhf toy CLs agree with the core
     result and with the existing RooStats cross-check (`roofit_fit_check.py crosscheck --cls-toys`)" cannot be run
     in this environment (A4, Open issues item 1).
  4. `tests/core/test_published_tables.py` exists (slow tier, about 6 min): FC Tables IV and VI for n0 = 0..10,
     b = 0..5 against `poisson_diagnostics.fc_interval` at a 0.005 grid; it passes only with FC-MONOTONE (the
     published entries use FC 1998's adjustment of the upper limits for monotonicity in b).
  5. R7b M3 (open, handed to INF-1 or phase 2): `isotope_fraction.py` (hep-measurement) reports the asymptotic
     Delta(-ln L) = 0.5 interval at a valid boundary minimum (pure A, [0.9932, 1]) with a warning, where §3.7 asks for a
     toy-calibrated PLR or FC interval. `isotope_fraction.py` has no model-spec adapter.
- Differences from the spec: item 3 (environment) and the FC table range of item 4 (the existing test covers n0 ≤ 10,
  b ≤ 5, not the whole tables; INF-1 reuses that range).

## Scope
(a) As specified, narrowed as follows; the pyhf/RooStats/Combine part follows the user's decision of 2026-12-08
(option (b), Open issues item 1).
- One new `core/stats` subcommand module for the general engine (pattern of INF-2's `resample.py`): every
  construction takes any model-spec (document through `model_spec.from_document`, or a `ModelSpec` in Python).
- Existing tools keep their behaviour and outputs; they are the oracles of the agreement tests (R1 tolerances). No
  existing CLI is rewired to the engine (R5b merges tools in phase 4).
- §3.7 boundary route: implemented in the engine (a valid boundary minimum of the POI or a nuisance routes the
  asymptotic intervals to the toy-calibrated profile construction (FC) or, for one-sided limits, toy CLs/CLs+b).
  `isotope_fraction.py` (R7b M3) is not changed in INF-1: it is hep-measurement's tool, has no model-spec adapter,
  and switching its intervals would be a cross-owner verdict change outside the Q3 outline (A4 #2). Recorded as a
  follow-up (Open issues item 2).
- No contract schema, vocabulary or version change expected: one new tool-contract instance (1.2.0) and the
  regenerated applicability table, as INF-2.

## Design
Files (planned):
- `core/stats/intervals.py` (new, standard library; NumPy not needed; subcommand module, CLI and importable engine):
  - Input: `--model MODEL.json` (model-spec document, validated by the caller as in R1b; adapters imported:
    `core.stats.model_adapters`), `--poi NAME` (default: the single `poi` row), `--cl`, `--sides upper|lower|two-sided`
    (declared; see flip-flopping), `--ordering feldman-cousins|central|upper|<user id>` (R8 ordering point; for
    models beyond a single count the ordering selects the test statistic: two-sided profile LR t_mu (FC), one-sided
    q_mu / q-tilde-mu (upper), two one-sided tests at (1 - cl)/2 (central)), `--statistic q-mu|q-tilde-mu|<user id>`
    (R8 test-statistic point), `--ensemble <kind>` (required for toys; `EnsembleSpec`, no default), `--toys`,
    `--seed`, `--grid`/`--step` (POI scan), `--applicability`, `--extension-registry`, `--allow-plugin`.
  - Subcommands:
    | Subcommand | Construction | Notes |
    |---|---|---|
    | `wald` | mu-hat ± z sigma from the finite-difference Hessian at the MLE (`fit_diagnostics.hessian_report`) | `regular-mle` route → `fc`; `hessian-pd` refuse |
    | `profile` | Delta(-ln L) crossings at chi2_1 quantile / 2 (two-sided) or z^2/2 (one-sided, q-tilde); bracketing by scan then bisection | `regular-mle` route → `fc`; `asymptotic-counts` calibrate (with `--toys`: toy-calibrated critical value at each endpoint, the R1 approximation rule decides `calibrated` or `method-switched`) |
    | `neyman` / `fc` | toy Neyman construction on a POI grid: per grid point the critical value of the chosen statistic from toys generated by `run_model` at (mu, nuisances per the declared ensemble: profiled at mu for the conditional kinds, the plug-in point, or drawn from the constraints); `fc` = ordering by the profile LR (the profile construction with nuisances) | exact enumeration path (no toys) for a binned-poisson card without nuisances and small total expectation: the published-table path, with the FC 1998 monotone-in-b adjustment as `poisson_diagnostics.fc_interval` (option, default on for FC as there) |
    | `cls` | CLs = p_{s+b} / (1 - p_b) with q-tilde-mu; asymptotic (CCGV 2011 with the Asimov data set, as `_asymptotic_cls_results`) or toys (s+b toys at mu, b-only toys at mu = 0, common random numbers across the grid, log-interpolated crossing as `_log_cls_crossing`); expected bands; MC error of CLs propagated as R1 (sigma^2_CLs / CLs^2 ≈ sigma^2(p_sb)/p_sb^2 + sigma^2(p_b)/(1 - p_b)^2) | `--cls-plus-b` gives the CLs+b limit from the same ensemble |
    | `pcl` | CLs+b upper limit constrained by the power threshold (default 0.16, the -1 sigma expected limit; CCGV 2011), as `pcl_efficiency_ratio.pcl` but on any model; asymptotic or toys | threshold stated in the result |
    | `lrt` | nested LRT of a POI value mu0 (q0 for discovery at mu0 = 0, t_mu0 otherwise): reference chi2_1 (interior), half chi2_0 + half chi2_1 (one boundary parameter, Chernoff), or toys | `davies` (shared) route → toys when the model declares parameters not identified under H0; `boundary-reference` chooses the mixture |
  - Importable: `fit_global`, `fit_conditional`, `profile_curve`, `wald_interval`, `profile_interval`,
    `neyman_interval`, `cls_limit`, `pcl_limit`, `lrt`, `critical_value`; every function takes a `ModelSpec`.
  - Fits: `fit_diagnostics.newton_fit` from the init and from the previous grid point; every stop on a bound goes
    through `fit_diagnostics.boundary_minimum` (§3.7); a valid boundary minimum gives the `boundary-minimum` ledger
    item (`boundary_ledger_item`), no Hessian errors, and the route of the asymptotic intervals; a failed fit on the
    data is `failed`; failed toy fits are counted by the toy harness and never dropped.
- `contracts/tool_contracts/intervals.json` (tool contract 1.2.0 instance; no schema change) and the regenerated
  `core/stats/applicability_table.json` (`tools/build_applicability_table.py`).
- pyhf and Combine (depends on Open issues item 1; recommended option (b)): a toy generator for the `pyhf-workspace`
  adapter in `adapters/pyhf-combine/assets/model_card.py` (main counts Poisson around `expected_actualdata`,
  auxiliary data per pyhf's constraint types: Gaussian for normsys/histosys/staterror, Poisson for shapesys; drawn
  with the toy harness's `numpy-pcg64` stream, not pyhf's global sampler, so toys are seeded per index; kinds
  `plug-in`, `conditional-fixed-aux`, `conditional-fluctuated-aux`); and a pure-Python reader of counting datacards
  (`imax/jmax/kmax`, `bin`, `observation`, `process`, `rate`, `lnN` and `gmN` systematics; `shapes` lines refused,
  since reading the shape histograms needs ROOT) to the card form, so the engine's toy CLs runs on both.
- Docs: `core-stats-commands.md` section "General intervals and tests (`intervals.py`)" (Contents n + 1), Caps rows;
  `core-stats-guide.md` one Exit-codes row (about 55 B; quick load now 17,834 B) and, if room is wanted, one
  `| Question |` row; `references/inference-recipes.md` appended paragraph on sidedness declaration and the boundary
  route; `extension-points.md` appended note (INF-1 consumes the ordering and test-statistic points);
  `applicability.md` appended paragraph; `skills/hep-statistics/README.md` counts if a reference is added (none
  planned); `core/OWNERS.json` `modules.stats.files`; capability matrix row and applicability rows; capability map
  (`INF-1` in the `fits-and-limits` items); generated inventory and `tools/skill_scripts.json`; CHANGELOG (Unreleased);
  VALIDATION section HEPSTATS-INF1.
- Registries: `SUBCOMMAND_MODULES` and `HELPERS`/`VALIDATORS` as applicable (`test_core_stats_guide.py`), `FILL` and
  `VALIDATORS` (`test_cli_input_fuzz.py`), `MISSING_FILE_ARGS` (`test_cli_robustness.py`) if a skill script is
  added (none planned), `LATER_CONTRACTS` (`test_reconstruction_old_recipes.py`, appended line, as INF-2), T14 of
  `test_applicability_contracts.py` unchanged in wording.

Applicability conditions (contract `intervals.json`; thresholds `[Proposal]` where marked):

| Operation | Conditions (on_fail) |
|---|---|
| all | `model-binds` (reject: `ModelSpecError`), `poi-declared` (reject), `fit-converged` (fail on the data; toys counted), shared `ensemble-consistency` (toy paths), shared `flip-flopping` (sidedness: without a decision record the default is the unified FC construction, and the ledger records it) |
| wald | `regular-mle` (route → `fc`: POI or a nuisance at a valid boundary minimum), `hessian-pd` (refuse), `hessian-conditioning` (warn, condition number > 1e10, the R7b value), `asymptotic-counts` min expected count ≥ 10 `[Proposal]` (calibrate) |
| profile | `regular-mle` (route → `fc`), `asymptotic-counts` (calibrate; with `--toys` the R1 approximation rule decides), `profile-bracketed` (fail: an endpoint not bracketed inside the POI range is reported as the range end with `open: true`, never clipped silently) |
| neyman, fc | `coverage-toys` (obligation, user orderings only, R8), `grid-resolution` (warn: step larger than 1% of the interval), `toy-failure-rate` (warn, as R7b), `exact-enumeration-tail` (reject when the truncated Poisson tail mass exceeds 1e-12, not overridable) |
| cls | `asymptotic-counts` (route → toys when toys are given, else calibrate), `toy-cls-mc-error` (warn: the MC error of CLs at the limit above 0.1 CLs `[Proposal]`) |
| pcl | `power-threshold-declared` (reject outside (0, 0.5)) |
| lrt | `nested-hypotheses` (declared; route → toys when not declared), `boundary-reference` (route: half chi2_0 + half chi2_1 when the tested parameter is at its bound and the others are interior), shared `davies` (route → toys) |

Ledger items: one per condition that applied (R6b `Context`); `boundary-minimum` (R7b item); model-spec items
(`ModelSpec.ledger_items`); extension records from `xp.finish`. No new ledger action or vocabulary value.

Test plan (§7.1 four parts; P1 item: property and metamorphic tests, T1 integrated, so INF-1 adds its own):
- Oracles (fast tier, `tests/core/test_intervals.py`): Gaussian chi2 model (`gaussian-chi2/line`): Wald = profile =
  exact Gaussian interval (1e-6); single-bin Poisson without nuisance: profile interval against the closed form
  Delta(-ln L) crossings, CLs against `poisson_diagnostics.cls_limit` (exact), FC by enumeration against
  `poisson_diagnostics.fc_interval` (equal within the 0.001 step), PCL against `pcl_efficiency_ratio.pcl` (skips
  without NumPy and SciPy); shape model through the `likelihood-limits-shape` adapter: asymptotic observed and
  expected CLs limits against `shape-limit` (R1 deterministic tolerance: relative 1e-4 or 0.01 sigma); LRT reference
  distributions against closed forms.
- FC tables (slow tier, `HEP_SLOW_TESTS=1`): `tests/core/test_published_tables.py` gains a class running Tables IV
  and VI (n0 = 0..10, b = 0..5, the existing range) through `intervals.neyman_interval` on the exact path with step
  0.001, within 0.01.
- Negative benchmarks: malformed model, missing POI, undeclared ensemble for toys, sides without a decision record
  (FC default, ledger), POI at a boundary with Wald (routed, never an `ok` Wald interval), user ordering without the
  coverage obligation (incomplete, exit 3), Davies (route, never Wilks), toy-failure rate.
- Label and ledger propagation: ledger items and `extension_components` through `result_artifact.py`; gate outcomes
  (`ledger_summary`).
- Property (Hypothesis, skipped without it): interval nesting in CL; CLs upper limit ≥ CLs+b limit on the same
  ensemble; LR interval contains the constrained MLE. Metamorphic: monotone reparametrization mu → log mu for
  profile and FC endpoints (Wald difference recorded), doubling the NLL (profile interval of the doubled NLL equals
  the original at Delta NLL 0.25; Wald errors / sqrt 2), bin reordering.
- Agreement with existing toy tools and coverage: studies (A9.6 tier 3), below.

Studies (pre-registered in `docs/dev/hep-statistics-plan/studies/INF-1/`, committed before the first request; seeds
via `toy_ensemble.toy_seed(seed, i)`; tolerances from the spec, no new rule):
1. `toy_cls_agreement`: the engine's toy CLs against `likelihood_limits.profile_cls` (single bin, Gaussian
   background) and `shape-limit --cls-toys` (`_toy_cls`, a three-bin shape card through the `likelihood-limits-shape`
   adapter), m = 10 points (CLs evaluated at fixed mu, both ensembles), the R1 agreement rule |Δ| ≤
   z_{1−α/(2m)} σ_comb, α = 0.05, β = 0.2, tolerance 0.1 CLs at CLs ≈ 0.05, CLb ≈ 0.5: about 1.2×10^5 toys per
   ensemble per implementation (R1 example; recomputed for m = 10 in the prereg).
2. `boundary_coverage`: coverage of the engine's routed construction at a boundary (true mu = 0 and one point within
   0.5 sigma of it; FC two-sided and CLs+b upper limit; 68% and 95% CL); §7.1 CMB-2 rule Ĉ ≥ C − δ, δ = min(0.03,
   0.3(1 − C)), N ≥ z²_{1−α/m} C(1 − C)/δ² and binomial error ≤ 0.01; the Wald interval at the boundary is recorded,
   not tested.
3. `nuisance_grid_coverage`: FC (profile construction) and the Neyman upper limit with one Gaussian-constrained
   background nuisance at true nuisance values {−2, −1, 0, +1, +2} sigma of the auxiliary measurement (the declared
   grid), mu_true at the limit-relevant value, 68% and 95% CL; same CMB-2 rule. Coverage is evaluated at mu_true
   only (an interval covers mu_true iff mu_true is accepted), so each outer toy needs one inner critical-value
   ensemble, not the whole interval.
4. (Open issues item 1) `pyhf_toy_cls`: pyhf-workspace toy CLs against the engine on the builtin twin and against
   `roofit_fit_check.py crosscheck --cls-toys`, same R1 rule; runs only where pyhf and ROOT exist.

Tier decision (A9.6; login-node micro-benchmark, lrun, 2026-12-08, before implementation): one global plus one
conditional `newton_fit` on the `binned-poisson` builtin (one bin, one Gaussian-constrained normalization), on a
`conditional-fluctuated-aux` toy: 1.9 ms per toy (200 toys). Study 1: about 1.2×10^5 toys × 2 ensembles × 2
implementations × 10 points × 2 ms ≈ 2.7 CPU-hours; study 3: about 2,200 outer × 2,000 inner toys × 2 fits ≈ 2.4
CPU-hours per configuration, 20 configurations ≈ 50 CPU-hours. Both far above the fast and slow tiers: studies. The
benchmark is repeated on the engine itself at step 6 before the preregs are frozen.

## Implementation (step 6, as built)
Differences from the planned design (the plan above is kept as written):
- Subcommands: `wald`, `profile`, `neyman` (ordering `feldman-cousins`, `central`, `upper` or a user ordering;
  exact single-count path or toys), `cls`, `pcl`, `lrt`, `lrt-toys`. `lrt-toys` is separate so the Davies route of
  `lrt` (to toys) and the route of `lrt-toys` (to `neyman`) do not form a cycle in the contract.
- Contract conditions as in `contracts/tool_contracts/intervals.json`: `fit-converged`, `boundary-minimum`,
  `regular-mle` (route `neyman`), `asymptotic-counts` (min expected count 10 `[Proposal]`: warn for `wald`, route
  `neyman` for `profile`, `lrt-toys` for `lrt`), `hessian-pd` (refuse), `hessian-conditioning` (warn, 1e6),
  `profile-bracketed` (fail), `exact-enumeration-range` (reject above total mean 500), `grid-resolution` (warn, 1%),
  `toy-failure-rate` (warn, 1%), `toy-cls-mc-error` (warn, 0.1 CLs), `chernoff-single-boundary` (route
  `lrt-toys`); shared `davies`, `ensemble-consistency`, `flip-flopping`.
- Exact single-count path (FC tables): the R8 ordering's acceptance regions; for the built-in `feldman-cousins` a
  cached membership test with the same rank, tie rule and x_max as `extension_points.acceptance_region` (equality
  is a unit test). Lower and plain upper ends are scanned one grid step at a time (0.001), as
  `poisson_diagnostics`; the monotone-in-b upper end is the supremum of the plain upper end over b' in [b, b + 6]
  (FC 1998 Sec. IV.A) by a coarse 0.05 b' scan, 0.005 rescans of the cells that can beat the running maximum (the
  plain end falls with slope >= -1 between jumps), bisection of a jump, and a step/5 signal refinement just
  before the jump. A faster bisection variant tried first missed narrow accepted islands (IV n = 0, b = 2: 1.232
  against 1.26) and was replaced. Full Tables IV and VI (420 entries: n0 = 0..20, b in {0, 0.5, ..., 4, 5}) agree within
  0.0052 (login node, lrun, 1564 s under contention); the slow tier runs n0 = 0..10, b = 0..5 as
  `test_published_tables.py`.
- pyhf: `model_card.toy_generator` (lazy pyhf; main Poisson around `expected_actualdata`, auxiliary data per
  constraint row: normal theta + sigma N(0, 1), poisson Poisson(tau theta); `numpy-pcg64`; kinds plug-in,
  conditional-fixed-aux, conditional-fluctuated-aux, unconditional-prior). Tests use a fake pyhf model (no pyhf).
- Combine: `adapters/pyhf-combine/assets/datacard_card.py` (standard library) translates counting datacards (lnN
  symmetric, kappa < 1 flips theta and is listed, gmN N > 0) to the card form; shapes, autoMCStats, rateParam,
  shape systematics, asymmetric lnN, per-column kappas, gmN 0 and observation -1 are refused. The translated card's
  NLL equals its hand-written `binned-poisson` twin (unit test).
- Fixed during step 6: a fit with every free parameter pinned at a bound returned the stale failed Newton result
  (now no Newton step; one retry released from a point moved inward); `neyman_grid` at a single POI value (the
  coverage studies' use) indexed a second grid point.

Tier decision (A9.6), engine micro-benchmark (login node, lrun, 2026-12-08): coverage, one outer toy with 1000
inner toys for FC and upper together 3.57 s; toy CLs (shape model S, one s+b and one b toy with fits) 5.6 ms;
existing `_toy_cls` one toy pair 3.1 ms. Studies: toy_cls_agreement 57,500 toys x 10 comparisons ≈ 1.4 CPU-h;
boundary_coverage 6,528 outer toys ≈ 6.5 CPU-h; nuisance_grid_coverage 10,880 ≈ 10.8 CPU-h. Above the fast and
slow tiers: studies (A9.6 tier 3).

Studies (pre-registered and committed before the first request; `docs/dev/hep-statistics-plan/studies/INF-1/`):
| study | criterion part | m | toys | chunks | rule |
|---|---|---|---|---|---|
| toy_cls_agreement | agreement with the existing tools (R1), toy CLs | 10 (2 models x 5 POI values) | 57,500 per ensemble per implementation (N from the R1 power formula, tolerance 0.1 CLs, pilot of the old implementation, R1b precedent) | 23 x 2500 | R1 |
| boundary_coverage | boundary-case coverage with toys | 12 (mu_true = 0, theta in {-2, 0, 2}, FC and upper, 68% and 95%) | 2176 per configuration | 24 x 272 | §7.1 CMB-2 |
| nuisance_grid_coverage | FC and Neyman with nuisances on a declared grid incl. +-2 sigma | 20 (mu_true = 1, theta in {-2..2}) | 2176 per configuration | 40 x 272 | §7.1 CMB-2 |
| pyhf_toy_cls | pyhf vs core and vs RooStats (R1) | 10 | 47,500 | 19 x 2500 | R1; NOT RUN (spec deviation, Open issues item 1) |

Step-8 review r1 fixes (REJECT of 2026-12-09, `$HUB/.hepstats/reviews/INF-1-step8.md`; orchestrator instructions of
the same day). Code: `core/stats/intervals.py`, `adapters/pyhf-combine/assets/datacard_card.py`,
`contracts/tool_contracts/intervals.json` (+ regenerated `core/stats/applicability_table.json`), docs. Each fix has a
regression test in `tests/core/test_intervals.py` (`ReviewFixTests`, `DatacardTests.test_non_integer_process_id_is_refused`)
that fails with the 8be53fdad code (all 10 tests: 10 failures incl. subtests, 2 errors;
`$HUB/.hepstats/INF-1/r1_tests_before_fix.txt`) and passes now.
- B1: `_lrt_base` uses the half chi2(0) + half chi2(1) reference whenever `--sides` is not `unified` (and, as
  before, when mu0 is on its bound); `lrt-toys` `p_asymptotic_for_comparison` and the `not_used` value follow.
  Test: one-bin card n = 100, b = 50, s = 1, POI unbounded, mu0 = 70: q = 3.5357, p = 0.03003, Z = 1.880 for
  `--sides upper`; 0.06006 with chi2(1) for the two-sided t. CHANGELOG correction appended (the entry is not
  rewritten); `core-stats-commands.md` and the module docstring corrected.
- B2: `expected_band_limit_asymptotic`: the asymptotic expected CLs+b limit of band N is m = z + N in Asimov sigma
  units for every N (CCGV eq. (66), second branch below the median), the POI's lower bound when z + N <= 0. `cls`
  (`expected_clsb`) and `pcl` (the power constraint, band or not) use it; neither takes `expected_clsb` from
  `likelihood_limits` any more. Test (the reviewer's repro, b = 10000, s = 1, POI >= 0, cl 0.95, `--poi-range 0
  2000`): the -1 sigma band equals the observed CLs+b limit of the n = 9900 data set within 1.0 (about 64.7; was
  92.78), -2 sigma is 0 (was 59.07) as the n = 9800 data set's observed limit (< 0.05). The same formula in
  `likelihood_limits._asymptotic_cls_results` is NOT changed here (Open issues item 7).
- B3: an empty exact acceptance set is a result: `"empty": true`, both ends null, an `empty-interval` warning,
  status ok (the toy path now carries the same flag and warning). The boundary route of `wald`/`profile` with
  `--sides upper` runs Feldman-Cousins (Part B §6.2), as for `unified`; `--sides lower` still has no route. Tests:
  n = 0, b = 3, `neyman --ordering upper` at 0.9 and 0.95 and `central` at 0.9 give exit 0, empty; b = 0.5 still
  gives 2.495 at 95%; `wald --sides upper --cl 0.9` routes to FC, upper 1.078 (FC Table IV: 1.08).
- N1 (fixed): the toy CLs observed curve no longer uses p_sb n_b (a lower bound of CLs) when no b-only toy reaches
  q_obs: the point is unresolved and skipped in the crossing (conservative), listed in `grid_flags` with a warning;
  an observed or CLs+b limit beyond `--poi-range` makes the run `incomplete` (`limit-beyond-grid`; also for `pcl`
  without a power constraint inside the range and an asymptotic limit beyond the scan), a limit at the first grid
  value warns.
- N2 (fixed): a failed fit on the data inside a construction raises `FitFailed` (a subclass of `IntervalsError`, so
  library callers such as the studies see no change); the CLI reports `failed`, exit 1, with `fit-converged`
  failed in the ledger. `neyman` declares `fit-converged` (fail) and checks it on the toy path (the exact path fits
  nothing); capability-matrix row updated.
- N3 (fixed): a boundary stop that is not a valid minimum now fails `boundary-minimum` (before `fit-converged`) in
  `wald` and `profile`.
- N4 (fixed): non-integer process ids are refused. A `shapes * * FAKE` line stays refused (conservative; recorded).
- N5 (fixed): the capability-matrix row states the scope: n0 = 0..10, b <= 5 (`fc1998_tables.json`, slow tier);
  the 420 entries with n0 = 0..20 are the login-node run above.
- N6 (fixed): the Spec deviation section names `pyhf_toy_cls2.prereg.json`.
- N7: `toy_cls_agreement` checks the engine's parts (the model-spec toy generator, `Problem`'s bounded fits, R8
  q-tilde) with the study's own toy loop, not `cls_scan`/`run_cls`; the grid logic, the b-only seed + 1 and the
  curve handling of `cls_scan` are covered by unit tests only (`ClsTests`, `ReviewFixTests`).
- N8: in `boundary_coverage2` the six `upper` (q-mu) tests at mu_true = 0 cannot fail (mu-hat >= 0 gives q_mu = 0
  at mu = 0, p = 1); the boundary verdict rests on the six FC tests. The prereg is not edited; the verdict text
  will say so.
- N9: the coverage studies use 1000 inner toys per test; their MC noise in p (about 0.007 at p = 0.05) smears the
  accept decision, so the verdicts are about the procedure as run. Ties count as exceeding (`>= t_obs - 1e-9`,
  conservative).
- N10 (fixed): `chernoff-single-boundary` is also checked at an interior mu0 when a nuisance sits on its bound under
  H0 (chi2(1) is not valid there either); it routes to `lrt-toys`.
- N11: no change (the reviewer found INF-1 does not use `multiplicity.py`).
- Also: `check_naming --base FORK` found `new` in `test_intervals_studies.py` (from 8be53fdad) and three new names;
  renamed (`current`, `expected_band_limit_asymptotic`, test names). `docs/reference-inventory.*` regenerated.
- Observation (not changed, outside the review): `lrt-toys --ensemble plug-in --theta-gen {}` on a model without
  nuisances fails `ensemble-consistency` (status failed), because the toy signature of a model with no constraint
  matches the conditional kinds too. The B1 test therefore checks only the reference and p.

Study closure after the r1 fixes. The three study scripts import `core/stats/intervals.py`, so their file-level
closure reaches the changed file. The functions they execute are `Problem` (fits), `expected_counts`,
`toy_dataset`, `neyman_grid` and `IntervalsError`; none of them changed behaviour. The only edit in their path:
`neyman_grid` raises `FitFailed`, a subclass of the `IntervalsError` the scripts catch, with the same message, on
a failed data fit. Check: `run` at 8be53fdad (a temporary export) and at the fix commit, same preregs (`*2`), item
ranges toy_cls [0, 20) and [50000, 50020), boundary [0, 2) and [3000, 3002), grid [0, 2) and [8000, 8002): the six
output files are byte-identical (`$HUB/.hepstats/INF-1/r1_study_equivalence.txt`).

Step-8 review r2 (ACCEPT conditional, 2026-12-09, `$HUB/.hepstats/reviews/INF-1-step8-r2.md`) and its fixes. Each
code fix has a regression test (`ReviewRoundTwoTests` in `tests/core/test_intervals.py`) that fails with the
094d6da98 code (2 failures, 1 error; `$HUB/.hepstats/INF-1/r2_tests_before_fix.txt`) and passes now.
- R2-1: Open issues item 7 corrected and decided (documentation note only).
- R2-2 (fixed): `pcl` with toys accepts a threshold within 5e-6 (`BAND_MATCH_TOL`) of Phi(k), so the printed
  5-digit values (0.02275, 0.15866, ...) work; the refusal message prints the exact values with their band names;
  the docstring default reads Phi(-1) = 0.158655.
- R2-3 (fixed): on a model with no nuisance and no auxiliary data, `plug-in` toys pass `ensemble-consistency` (plug-in
  and the conditional kinds generate the same toys there; the conditional point is not used to tell them apart).
- R2-4 (fixed; the "empty" reading is superseded by R3-1 below): a toy construction (`upper`/`central`) that accepts
  only the POI's lower bound, by the q-mu test that is identically 0 there (q_obs = 0, every toy at or above it), is
  reported empty (`degenerate_bound_only`, warning),
  as the exact path. This is in `run_neyman`, not in `neyman_grid`, so the coverage studies (which call
  `neyman_grid` and count the trivial upper tests, N8) are unchanged.
- R2-5 (fixed, docs): the `--sides upper` route's FC upper end is conservative at the boundary (docstring,
  `core-stats-commands.md`).
- Study closure for the r2 fix commit: AST comparison against 094d6da98 of every function on the studies' call path
  (`Fit`, `Problem`, `_bounded_fit`, `_card`, `_main_block`, `_ok_values`, `_stat_on`, `_theta_gen`, `_toy_values`,
  `one_sided`, `expected_counts`, `toy_dataset`, `neyman_grid`, `IntervalsError`, `FitFailed`, `_Verdict`): all
  unchanged; changed only `run_pcl`, `run_neyman`, `_ensemble_check`, the new `_degenerate_bound_only` and the
  constant `BAND_MATCH_TOL` (`$HUB/.hepstats/INF-1/r2_study_closure.txt`). The study campaigns at 094d6da98
  (toy-cls3-17, boundary-cov3-19, grid-cov3-21) stay valid evidence for the final code.

Step-8 review r3 (REJECT on R3-1, 2026-12-09, `$HUB/.hepstats/reviews/INF-1-step8-r3.md`; R2-1, R2-2, R2-3, R2-5 and
the study closure confirmed) and its fix:
- R3-1 (fixed): the R2-4 rule called a set empty whenever only the bound was accepted, also when the grid is coarser
  than the true upper end (10% Gaussian background uncertainty, upper, cl 0.9, 300 toys, `--poi-range 0 100`, 41
  points: n = 0, b = 0.5 and n = 1, b = 3 gave empty, status ok, while the exact intervals are [0, 1.802] and
  [0, 0.889]). Now, in `run_neyman` only (not `neyman_grid`), such a construction is `incomplete` (exit 3, reason
  `refine-grid`): both ends null, no `empty` key, a `refine-grid` warning ("the upper end lies below the next grid
  value x, or the set is empty; refine the grid between the bound and x"), and `degenerate_bound_only` plus
  `upper_end_below` = x in the construction. The genuine empty case (n = 0, b = 3) stays consistent with the exact
  path's empty set: incomplete with x = 1 on the 4-point grid and x = 0.1 on `0 1 --points 11` (mu = 0.1 rejected);
  it is never reported as a non-empty interval. Tool contract `intervals.json`: the neyman exit-3 meaning names
  refine-grid (the applicability table does not carry failure states; `--check` current).
- Tests: `ReviewRoundThreeTests` (both repros) and the rewritten R2-4 test fail on the acf09ba1e code (3 failures:
  exit 0, status ok, empty; `$HUB/.hepstats/INF-1/r3_tests_before_fix.txt`) and pass now; `tests.core.test_intervals`
  44 tests OK.
- Documents: `core-stats-commands.md` (`neyman`) corrected; VALIDATION `HEPSTATS-INF1` gets an appended correction
  bullet (no line rewritten); CHANGELOG gets a new correction bullet for the R2-2 and R2-4/R3-1 user-visible
  behaviour (earlier entries unchanged); the module docstring states the refine-grid case and exit 3.
- Study closure for the R3-1 fix: AST comparison of the working tree against 094d6da98, closure from the study
  scripts' entry points (`IntervalsError`, `Problem`, `expected_counts`, `neyman_grid`, `toy_dataset`; 19 items, as
  the r3 reviewer's): none changed; changed top-level items `BAND_MATCH_TOL`, `_degenerate_bound_only`,
  `_ensemble_check`, `run_neyman`, `run_pcl` (`$HUB/.hepstats/INF-1/r3_study_closure.txt`). The study campaigns at
  094d6da98 stay valid.
- Login-node runs with the fix (lrun): 20 modules (the INF-1 modules, doc and reference readers, contracts and
  applicability readers, handoffs, packaging size, skill scripts, python compat) OK (`$HUB/.hepstats/INF-1/r3_login_tests.txt`);
  `docs/reference-inventory.*` regenerated; applicability table `--check` current; layering clean. Timing update for
  `tools/module_timings.json` (orchestrator): `tests.core.test_intervals` 108 s (the two R3-1 tests run 41-point toy
  constructions with 300 toys).

Step 9 (documentation and registries, A3.1): `core-stats-commands.md` documents every subcommand (Contents entry from
step 6), the R2 notes and the `likelihood_limits` note; `core/OWNERS.json` lists `intervals`; `test_core_stats_guide`
and `test_cli_robustness` registries hold the new module and script (step 6); capability matrix and map rows (step 6,
r1 scope note); `docs/reference-inventory.*` regenerated; VALIDATION section `HEPSTATS-INF1` appended to the current
volume (study verdicts and batch evidence pending). Test timings for `tools/module_timings.json` (orchestrator):
`tests.core.test_intervals` 32 s, `tests.core.test_intervals_studies` 3 s, `tests.core.test_intervals_tables` 3 s
(fast tier; slow tier 1566 s). Optional modules (pyhf): `tests.core.test_intervals_studies` (the pyhf study run is
skipped without pyhf); no module needs ROOT. No sci-fix entry: the corrected behaviour was never released (INF-1 is
new in this package).

## Verification
- Baseline: static-fork and modules-fork campaigns at FORK 49eb6d038, requested together with the HEAD campaigns
  (brief-common "Parallelism"); results in Batch runs.
- Tests (login node, lrun, 2026-12-08): `tests.core.test_intervals`, `test_intervals_tables`,
  `test_intervals_studies`: 40 tests OK, 2 skipped (pyhf run of the pyhf study; slow FC tier), 39.6 s. FC Tables IV
  and VI (all 420 entries) through the engine at step 0.001: worst 0.0052, none above 0.01.
- Static (login node, 2026-12-08, at the working tree of 733da0e75): check_layering, check_instruction_text,
  check_routing_static, check_wiring --since FORK, insert_interpreter_guard --check, build_applicability_table
  --check, tool_contract.py intervals.json, check_ownership, reference_inventory --check, skill_scripts --check,
  capability_map --check, check_naming --base FORK (after renames: lrt_test -> likelihood_ratio_test, run_lrt ->
  run_likelihood_ratio, generic names in tests and studies): pass.
- Targeted modules: 57 at FORK, 60 at HEAD (the three new INF-1 modules), in the modules campaigns: the INF-2 set
  (registries, contracts, docs, capability map) minus `test_stats_resample`, plus the pyhf-combine adapter modules,
  model-spec and toy-ensemble modules, extension points, CLI contract, CI plan and pyproject modules.
- **Study verdicts (2026-12-09, campaigns at code 094d6da98, valid for the final code cc1817752: study call path
  unchanged, r3 and r4 closure).** Merged by block 7 (status complete, 23/23, 24/24, 40/40 chunks, no problems); each
  verdict computed with the study's own command at its run worktree (`<study>.py verdict --prereg <study>2.prereg.json
  --merged <campaign>.merged.json`, lrun; `$HUB/.hepstats/INF-1/verdicts/*.verdict.json`) and recomputed independently
  (own merge of the chunk outputs, equal to block 7's; formulas written from the prereg text;
  `verdicts/independent_recompute.txt`). Every criterion as preregistered; nothing relaxed.
  - **toy_cls_agreement2: pass** (m = 10, z_{1-alpha/(2m)} = 2.807, z_beta = 0.842, tolerance 0.1 CLs; 57500 toys
    per ensemble and implementation, every ensemble n + failed = 57500; failed fits only on the new side, at most 4
    per ensemble). All ten comparisons agree under all 9 x 9 report-bounds variants: largest |CLs_new - CLs_old| /
    sigma_comb 1.56 (c04, S at mu 1.5: 0.15357 against 0.15744); all powered, tightest c10 (P at mu 7: 0.05743
    against 0.05772, (z + z_beta) sigma_comb 0.00547 <= 0.00576).
  - **boundary_coverage2: pass** (m = 12, 2176 toys per configuration, mu_true = 0, theta_true -2, 0, 2). FC 68%:
    0.6829, 0.6714, 0.6834; FC 95%: 0.9554, 0.9499, 0.9444 (smallest margin over C - delta: 0.0094, b2 at 95%).
    Upper: 0.9995, 0.9995, 1.0000 at both CLs. N8: these six upper (q-mu) tests cannot fail (q_mu is identically 0
    at mu = 0 when mu-hat >= 0, p = 1); their only misses are the observed fits that failed (1 in b0, 1 in b1,
    counted as not covering), so the boundary verdict rests on the six FC tests. Inner fit failures 778, 324, 183 of
    2.176e6 inner toys per configuration.
  - **nuisance_grid_coverage2: pass** (m = 20, 2176 toys per configuration, mu_true = 1, theta_true -2..2). FC 68%
    0.6599-0.6889, FC 95% 0.9416-0.9568, upper 68% 0.6562-0.6815, upper 95% 0.9398-0.9559; smallest margin 0.0048
    (n1 upper at 95%: 0.9398 against 0.935); no observed fit failed; inner fit failures 22-32 per configuration.
  - N9: the coverage studies use 1000 inner toys per test; the MC noise of a p-value near 1 - cl (about 0.007 at
    p = 0.05) smears the accept decision, so the verdicts describe the procedure as run (and as a user runs it with
    that toy count); ties of a toy statistic with q_obs count as exceeding (conservative). Several estimates lie
    below nominal by up to 0.024 at 68% and 0.010 at 95%, inside the preregistered delta (0.03, 0.015).
  - Binomial error: the prereg ties "binomial error <= 0.01" to the toy count (N >= C (1 - C) / 0.01^2 at the nominal
    C: 2176 at 68%), which holds; at the estimated coverage the error is 0.0099-0.0102 at 68% (printed in the verdict
    rows), no separate test in the preregistered rule.
- **Step-10 comparison at the final commit cc1817752 against FORK.** static-final2 (job 8309404_0) against
  static-fork-1: identical, 30 pass, 0 fail, 2 skip (`claude-plugin-validate`, `codex-plugin-load`: `--no-cli`) on
  both sides, the same 32 checks. privacy-final2 (job 8309440_0) against units3-fork c0022:
  `tests.adapters.test_batch_privacy` OK on both sides (4 tests; 253 s and 248 s). units-final2: pilot c0000 32/32
  OK (job 8309499_0); full campaign requested (Batch runs); the comparison with units3-fork follows it.
- **Step-10 targeted modules at cc1817752 against FORK (2026-12-09 14:08Z).** units-final2 (pilot -39 c0000, full -43
  c0001-c0024, jobs 8309499_0 and 8309952; merged complete 25/25, 780 modules, 776 OK, 4 FAILED) plus privacy-final2
  (`test_batch_privacy` OK) against units3-fork (781 modules, 775 OK, 6 FAILED), module by module
  (`$HUB/.hepstats/INF-1/units_compare_final2_vs_fork.txt`): the same 781 modules on both sides.
  - FORK only: `tests.core.test_intervals`, `test_intervals_studies`, `test_intervals_tables` (ModuleNotFoundError at
    FORK; OK at final, the studies and tables modules with their 1 expected skip each: pyhf, slow tier).
  - Both sides, same failing tests: `tests.examples.test_geant4_thin_silicon` (7 J14Replay failures, 1 skip),
    `tests.examples.test_published_comparison` (T24 `test_files_read_match_the_committed_output`),
    `tests.tools.test_run_all_checks` (`test_at_most_a_tenth_of_the_modules_lack_a_timing`: 87 untimed modules at FORK,
    90 at final against the limit 79; the 3 more are the new INF-1 test modules, whose timings are in Step 9 and r3
    for `tools/module_timings.json`).
  - Final only: `tests.skills.hep_statistics.test_multiple_testing` (Hypothesis `test_adjusted_bounds_and_nesting`,
    falsifying example `('bonferroni', 'sidak', [0.25], 0.25)`): the known random Sidak tie failure named before the
    campaigns (brief-common, step 10); `core/stats/multiplicity.py` and `scripts/multiple_testing.py` are unchanged
    FORK..cc1817752 and INF-1 changes nothing they import. Not an INF-1 regression.
  - No other difference; no new failure.
  - Redo after the hpa-wn15 drain (units-final2 c0001-c0004 suspect, A4 #14 (a)): units-final3 (pilot -45 c0000,
    full -47 c0001-c0003; 128 modules) equals both the suspect chunks and units3-fork module by module (the one
    failure, `test_published_comparison`, is the known FORK failure); the comparison above stands with the redo.

## Independent review

## Step 0 default tools

## Test timings and optional modules

## Spec deviation (A6.1 item 1, agreed by the user 2026-12-08)
The INF-1 acceptance clause "pyhf toy CLs agree with the core result and with the existing RooStats cross-check
(`roofit_fit_check.py crosscheck --cls-toys`) within the R1 criterion" is **not verified in this environment**:
pyhf and ROOT are not installed, and installs, network access and CVMFS ROOT stay forbidden (user decision of
2026-12-08, option (b)). Delivered instead: the pyhf toy generator and the Combine counting-datacard reader with
unit tests, the core-side verification (toy_cls_agreement; the translated card against its builtin twin), and the
committed pre-registration `studies/INF-1/pyhf_toy_cls2.prereg.json` (it supersedes `pyhf_toy_cls.prereg.json`, seeds only, A4 #5) with its script, runnable where pyhf 0.7.x,
NumPy and PyROOT exist. Listed for the final report.

## Deferred metamorphic tests
None (T1 is integrated; INF-1 adds its own property and metamorphic tests).

## Batch runs
Requested 2026-12-08 (block 5; none submitted by INF-1). FORK 49eb6d038, HEAD 02077cad1. Study pilots run chunk
c0000 first; full requests follow after the pilot check.
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-static-fork-1 | full | 49eb6d038 | static-fork (8 CPU, 2 h) | | | requested | | | |
| INF-1-static-head-2 | full | 02077cad1 | static-head (8 CPU, 2 h) | | | requested | | | |
| INF-1-modules-fork-3 | pilot | 49eb6d038 | modules-fork (57 modules, 15 chunks of 4) | | | requested | | | |
| INF-1-modules-head-4 | pilot | 02077cad1 | modules-head (60 modules, 15 chunks of 4) | | | requested | | | |
| INF-1-toy-cls-5 | pilot | 02077cad1 | toy-cls (57500 toys, 23 chunks of 2500) | | | requested | | | |
| INF-1-boundary-cov-6 | pilot | 02077cad1 | boundary-cov (6528 items, 24 chunks of 272) | | | requested | | | |
| INF-1-grid-cov-7 | pilot | 02077cad1 | grid-cov (10880 items, 40 chunks of 272) | | | requested | | | |

Self-check of 2026-12-08 (Open issues item 4): requests INF-1-static-head-2 to INF-1-grid-cov-7 are **withdrawn,
never approved or submitted** (module lists too narrow; study seeds collided, superseded preregs). INF-1-static-fork-1
stays valid (FORK unchanged). New requests (block 5), HEAD 8be53fdad (new preregs and study tests):
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-static-fork-1 | full | 49eb6d038 | static-fork (8 CPU, 2 h; unchanged) | | | requested | | | |
| INF-1-static-head2-8 | full | 8be53fdad | static-head2 (8 CPU, 2 h) | | | requested | | | |
| INF-1-units2-fork-9 | pilot | 49eb6d038 | units2-fork (778 modules, 39 chunks of 20, 1 CPU, 2000 MB, 1 h; throttle 39) | | | requested | | | |
| INF-1-units2-head-10 | pilot | 8be53fdad | units2-head (the same 778-module list and order) | | | requested | | | |
| INF-1-toy-cls2-11 | pilot | 8be53fdad | toy-cls2 (`toy_cls_agreement2.prereg.json`, 57500 toys, 23 chunks of 2500) | | | requested | | | |
| INF-1-boundary-cov2-12 | pilot | 8be53fdad | boundary-cov2 (`boundary_coverage2.prereg.json`, 6528 items, 24 chunks of 272, seed 202614010; 1 CPU, 2000 MB, 1 h; max 49 core-hours) | | | requested | | | |
| INF-1-grid-cov2-13 | pilot | 8be53fdad | grid-cov2 (`nuisance_grid_coverage2.prereg.json`, 10880 items, 40 chunks of 272, seed 202614030; 1 CPU, 2000 MB, 1 h; max 81 core-hours) | | | requested | | | |

Consistency check of the 7 requests (2026-12-09, before return): each run worktree `run-INF-1-<campaign>` is at the
request's commit (FORK 49eb6d038 for static-fork and units2-fork; 8be53fdad for the other five) with no tracked
changes; each freeze's approval-request config hash equals the request's; no submissions, polls or collected chunks;
no `exclude_nodes` in any config; resources are the site defaults (static: check-job defaults). The `--list` argument
of units2-fork and units2-head is byte-identical (778 modules, sha256 prefix 9ae00d7170dbd75a, equal to `units2.list`),
and the rest of the two command lines differs only in the run worktree path. The study commands name
`toy_cls_agreement2`, `boundary_coverage2` and `nuisance_grid_coverage2` `.prereg.json`; 8be53fdad..de32e1e1c changes
only this record.

Approver result (2026-12-09). APPROVED and submitted by the orchestrator: INF-1-static-fork-1, INF-1-static-head2-8,
INF-1-toy-cls2-11, INF-1-boundary-cov2-12, INF-1-grid-cov2-13 (waiting). **REJECTED: INF-1-units2-fork-9 and
INF-1-units2-head-10** (never submitted; withdrawn, superseded by units3): (a) item 7, three class-1 modules missing
from units2.list, excluded in modules.tsv with a wrong "no import edge" reason: `tests.adapters.test_timing_pid`
(subprocess `fixture_tools/t10_stage2.py` -> `timing_recipe.counts` -> `contracts.reconstruction` ->
contracts/__init__ and recipe_semantics, the reader of every tool_contracts/*.json incl. the new intervals.json),
`tests.adapters.test_g4proto_conservation` (conservation.py -> `HERE.parent / "reacquire"` regress.py ->
spec_from_file_location g4sim_translate.py -> core.canonical/core.geometry -> core/__init__.py, the OWNERS.json
reader), `tests.adapters.test_g4sim_card_extracts` (`load_gate('s7')` loads `f"g4sim_cases_gate_{phase}.py"`, whose
function-level `from core.geometry import fieldmap` loads core/__init__.py); (b) throttle 39 above the limit 25 for
targeted-modules campaigns.

Builder fix (`$HUB/.hepstats/INF-1/modlist.py`, units3). The three misses had one cause each: sys.path entries built
from `HERE.parent`/`HERE.parents[3]` (not literals), a single-word folder literal next to sys.path (`"reacquire"`),
and a file name built by an f-string. The builder now follows (1) non-literal sys.path entries: the file's own folder
and every ancestor up to the plugin root; (2) single-word folder literals naming at most 3 plugin folders; (3) file
names built at run time: f-strings, str.format and glob patterns ending in .py matched against plugin file names, and
for patterns without a fixed stem (`f"{tool}.py"`, `name + ".py"`, `with_suffix(".py")`) every identifier literal of
the file as `<literal>.py`. Function-level imports and package `__init__` closure were already followed. Class 4: every
module selected in units2 stays selected (`modules.units2.tsv`). Result at HEAD: 868 test modules, **781 selected**
(the 778 of units2 plus exactly the three above; no other module reaches a changed file by these edges), 87 excluded:
66 registry-profile tests under hyphenated folders (static profile-tests checks, ruling 2026-12-07) and 21 with a
per-module reason in `modules.tsv` (closure size and direct plugin edges; none reaches a changed file, a reader or a
whole-folder loader). Cross-check: the 21 excluded modules were run on the login node at HEAD with an audit-hook trace
that follows subprocess children (`units3_trace_sitecustomize.py`): none opened a changed file, a hot file or a file
whose closure reaches one (`units3_login_runs.txt`; supporting evidence only, not an exclusion reason). The three added
modules ran once at HEAD on the login node (lrun): all OK (test_timing_pid 13 s, the other two < 1 s).
Chunks: 25 contiguous chunks (24 of 32 modules, 1 of 13), balanced by recorded module times (`order3.py`, LPT with
size caps; estimate 995-1069 s of test time per chunk, the largest single module 843 s), pilot c0000 = a heaviest
chunk. `units3.list` (sha256 dacaee5899da1b31...) is byte-identical in both frozen commands. No `exclude_nodes`.
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-units2-fork-9 | pilot | 49eb6d038 | units2-fork | never | | **rejected 2026-12-09 (item 7 list, throttle 39); withdrawn** | | | |
| INF-1-units2-head-10 | pilot | 8be53fdad | units2-head | never | | **rejected 2026-12-09 (same); withdrawn** | | | |
| INF-1-static-fork-1 | full | 49eb6d038 | static-fork | approved, submitted by the orchestrator | | waiting | | | |
| INF-1-static-head2-8 | full | 8be53fdad | static-head2 | approved, submitted by the orchestrator | | waiting | | | |
| INF-1-toy-cls2-11 | pilot | 8be53fdad | toy-cls2 | approved, submitted by the orchestrator | | waiting | | | |
| INF-1-boundary-cov2-12 | pilot | 8be53fdad | boundary-cov2 | approved, submitted by the orchestrator | | waiting | | | |
| INF-1-grid-cov2-13 | pilot | 8be53fdad | grid-cov2 | approved, submitted by the orchestrator | | waiting | | | |
| INF-1-units3-fork-14 | pilot | 49eb6d038 | units3-fork (781 modules, 25 chunks of 32, 1 CPU, 2000 MB, 1 h; throttle 25; max 51 core-hours; config 11f5ad6a10207d18...) | | | requested | | | |
| INF-1-units3-head-15 | pilot | 8be53fdad | units3-head (the same 781-module list and order; throttle 25; max 51 core-hours; config 352c0a026d4497b0...) | | | requested | | | |
At FORK the three INF-1 modules (`tests.core.test_intervals`, `_tables`, `_studies`) do not exist and fail, as expected.

After the step-8 r1 REJECT (2026-12-09): INF-1-units3-head-15 (at 8be53fdad) is stale; the step-10 campaigns at the
final commit replace it. INF-1-units3-fork-14 stays the FORK baseline. The study pilots toy-cls2-11,
boundary-cov2-12 and grid-cov2-13 (at 8be53fdad) run the code paths the r1 fixes leave unchanged (Verification:
study closure; byte-identical outputs on six item ranges). No new campaign is frozen before the r2 review.
Login-node runs at the fix commit (lrun, 2026-12-09): 43 modules (the changed test modules, the contract-folder and
table readers, routing, docs, CHANGELOG and adapter readers of the reviewer's lists, plus test_timing_pid): all OK
(`$HUB/.hepstats/INF-1/r1_login_tests.txt`). The full class-1 set of the regenerated applicability table (about 780
modules) runs in the step-10 campaigns.

Requests of 2026-12-09 (after the r1 fixes; orchestrator decisions of the same day). Ledger (orchestrator):
INF-1-toy-cls2-11 closed (pilot 8298497 failed on hpa-wn21, site fault); INF-1-units3-head-15 closed (failed on
hpa-wn24, and stale); INF-1-boundary-cov2-12 and INF-1-grid-cov2-13 withdrawn, never submitted (queue stopped).
User decision A4 #14 (2026-12-09 ~11:00Z): every new config carries `slurm.exclude_nodes` [hpa-wn06, -07, -08, -09,
-21, -22, -23, -24], added by hand after block 5's freeze, then check-config and re-freeze (bundle unchanged;
`$HUB/.hepstats/INF-1/exclude_refreeze.sh`); each pre-exclusion request is withdrawn.
Studies run at **094d6da98** (the fix commit), not 8be53fdad: the `*2` preregs are byte-unchanged between the two
commits, the campaign names are new (no A4 #5), and running the code that ships removes the closure question.
units3-fork pilot c0000 (job 8298315_0, hpa-wn14, 393 s, max RSS 411 MB, 32 modules OK; scan: no NUL byte, no
truncated log, no "Failed to find font") sizes the full request: 1 CPU, 1000 MB, 1 h (largest chunk estimate 1069 s
of test time; c0000, estimated as a heaviest chunk, took 393 s). The full request names no chunks; c0000 is done
and is not submitted again.
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-toy-cls3-16 | pilot | 094d6da98 | toy-cls3 (no exclusion) | never | | withdrawn (re-frozen with the exclusion as -17) | | | |
| INF-1-toy-cls3-17 | pilot | 094d6da98 | toy-cls3 (`toy_cls_agreement2.prereg.json`, 57500 toys, 23 x 2500, seed 202614000; 1 CPU, 2000 MB, 1 h; max 47 core-hours; config 73809623cb480b71...; exclusion) | | | requested | | | |
| INF-1-boundary-cov3-18 | pilot | 094d6da98 | boundary-cov3 (no exclusion) | never | | withdrawn (-19) | | | |
| INF-1-boundary-cov3-19 | pilot | 094d6da98 | boundary-cov3 (`boundary_coverage2.prereg.json`, 6528 items, 24 x 272, seed 202614010; max 49 core-hours; config 071f46e92401ed2e...; exclusion) | | | requested | | | |
| INF-1-grid-cov3-20 | pilot | 094d6da98 | grid-cov3 (no exclusion) | never | | withdrawn (-21) | | | |
| INF-1-grid-cov3-21 | pilot | 094d6da98 | grid-cov3 (`nuisance_grid_coverage2.prereg.json`, 10880 items, 40 x 272, seed 202614030; max 81 core-hours; config d644ee19c535d837...; exclusion) | | | requested | | | |
| INF-1-units3-fork-22 | full | 49eb6d038 | units3-fork (no exclusion) | never | | withdrawn (-23) | | | |
| INF-1-units3-fork-23 | full | 49eb6d038 | units3-fork (remaining 24 chunks; 1 CPU, 1000 MB, 1 h; throttle 25; config 5f06b041dadd9fdb...; exclusion) | | | requested | | | |
| INF-1-toy-cls2-11 | pilot | 8be53fdad | toy-cls2 | 8298497 | | closed (hpa-wn21 site fault) | | | |
| INF-1-boundary-cov2-12, INF-1-grid-cov2-13 | pilot | 8be53fdad | | never | | withdrawn (queue stopped; replaced by -19, -21) | | | |
| INF-1-units3-head-15 | pilot | 8be53fdad | units3-head | | | closed (hpa-wn24; stale) | | | |
Head-side module campaigns are not frozen: step 10 at the final commit replaces them, after the r2 review.

Step 10 (2026-12-09), final commit **acf09ba1e** (r2 fixes and step-9 documentation). Module list: `modlist.py` at
acf09ba1e (classes as before, plus class 4 = units2 and units3 lists and the step-10 readers of UNC-4's
`valreaders.list`): 868 test modules, 781 selected, 87 excluded (66 registry-profile tests, 21 with their reasons in
`modules.final.tsv`); the selection is identical to units3 (781), so units3-fork-23 is the FORK side of the same list,
and every module of `valreaders.list` is in it. `tests.adapters.test_batch_privacy` runs as its own single-chunk
campaign (brief-common step-10 rule); the other 780 modules form `units-final.list` (sha256 ca910fbaff088849...;
`order_final.py`: 25 contiguous chunks, 24 of 32 and 1 of 12, estimated 968-1060 s each; pilot c0000). Static: the
check-job layout as static-fork-1. FORK baselines: INF-1-static-fork-1 and INF-1-units3-fork (pilot done, full -23
requested). Slow FC tier: cited (VALIDATION HEPSTATS-INF1; reviewer run 1566 s), not in a campaign. Known random
failure on both sides: `tests.skills.hep_statistics.test_multiple_testing` (Hypothesis, Sidak tie bug, not INF-1).
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-static-final-24 | full | acf09ba1e | static-final (no exclusion) | never | | withdrawn (-25) | | | |
| INF-1-static-final-25 | full | acf09ba1e | static-final (`--layout static --shards 1 --jobs 2`; 8 CPU, 16000 MB, 2 h; max 48 core-hours; config 0538b8fba424d569...; exclusion) | | | requested | | | |
| INF-1-units-final-26 | pilot | acf09ba1e | units-final (no exclusion) | never | | withdrawn (-27) | | | |
| INF-1-units-final-27 | pilot | acf09ba1e | units-final (780 modules, 25 chunks of 32; 1 CPU, 2000 MB, 1 h; throttle 25; max 51 core-hours; config e0645b949261c172...; exclusion) | | | requested | | | |
| INF-1-privacy-final-28 | pilot | acf09ba1e | privacy-final (no exclusion) | never | | withdrawn (-29) | | | |
| INF-1-privacy-final-29 | pilot | acf09ba1e | privacy-final (`tests.adapters.test_batch_privacy`, 1 chunk, its own pilot; 1 CPU, 2000 MB, 1 h; max 3 core-hours; config a1c547d9fa02a322...; exclusion) | | | requested | | | |
Login-node runs at acf09ba1e (lrun): 20 reader modules of the r2 and step-9 changes (docs, VALIDATION readers,
handoffs, packaging size, skill scripts, python compat, the INF-1 modules) all OK (`$HUB/.hepstats/INF-1/r2_login_tests.txt`).

Collected 2026-12-09 (orchestrator; block 7 closed units3-fork; static-fork-1 collected earlier). Content scan and
2-h rule (user ruling A4 #14 of 2026-12-09): `$HUB/.hepstats/INF-1/scan_chunks.py` reads every file of each collected
attempt (records, outputs, the attempt's Slurm logs) for NUL bytes, "Failed to find font", empty or bad JSON and
truncated unit logs (no `Ran N tests` or no final OK/FAILED line), checks the outputs' module counts, and looks up
`sacctmgr show event` (since 2026-12-08) for a ceph_write_problem drain of the chunk's node from its start to 2 h after
its end (`$HUB/.hepstats/INF-1/scan_20261209_pilots_fork.txt`, scan at 12:13Z).
- Content scan: clean for all 30 attempts (toy-cls3, boundary-cov3, grid-cov3 c0000; units3-fork c0000-c0024;
  static-fork c0000): no NUL byte, no font message, no empty or bad JSON, no truncated unit log, every last attempt
  `done` with exit 0, no earlier attempt.
- 2-h rule: no ceph_write_problem drain on hpa-wn14, -15, -16 or -20 after 07:58:59Z (the last such event in the
  history, before every chunk here started). Windows closed: static-fork c0000 (hpa-wn14, ended 09:34:59Z) and
  units3-fork c0000 (hpa-wn14, 10:04:57Z). Windows open at the scan: units3-fork c0001-c0024 (hpa-wn16 and -15, ended
  11:42:59Z-11:49:51Z, open until 13:42Z-13:49Z) and the three study pilots (until 13:30Z, 13:47Z, 13:44Z); a rescan
  with the same script after 13:50Z settles them (to be recorded with the step-10 comparison).
- **static-fork-1** (FORK 49eb6d038): job 8296754_0, hpa-wn14, 537 s, max RSS 1753 MB; check record 30 pass, 0 fail,
  2 skip (`claude-plugin-validate`, `codex-plugin-load`: `--no-cli`). FORK baseline for step 10.
- **units3-fork** (pilot -14, full -23; FORK): 25 chunks, jobs 8298315_0 and 8305256_0-23 (hpa-wn14, -16, -15),
  194-606 s, max RSS 113-924 MB (limit 1000 MB); 781 modules: 775 OK, 6 FAILED. Three are the INF-1 modules, absent at
  FORK (`tests.core.test_intervals`, `_studies`, `_tables`: ModuleNotFoundError). Three fail at FORK as in other
  packages' baselines (INF-3 record, Batch runs): `tests.examples.test_geant4_thin_silicon` (J14Replay digests),
  `tests.examples.test_published_comparison` (T24 `test_files_read_match_the_committed_output`),
  `tests.tools.test_run_all_checks` (`test_at_most_a_tenth_of_the_modules_lack_a_timing`, 87 untimed modules against
  the limit 79). FORK baseline for step 10.
- Study pilots (code 094d6da98; plausibility only, no verdict; the preregs fix the toy counts and allow no extension):
  `$HUB/.hepstats/INF-1/pilot_plausibility_toy_cls3.txt`, `pilot_plausibility_cov3.txt`.
  - toy-cls3 c0000 (job 8304595_0, hpa-wn15, 124 s, max RSS 67 MB): items 0-2499 of all ten comparisons; every
    ensemble n + failed = 2500 (one failed fit, c02 new s+b); CLs of both implementations within 1-2 sigma of the
    prereg's 1000-toy pilot of the old implementation (for example c01 0.622/0.622 against 0.613, c10 0.053/0.055
    against 0.054); per-chunk new-old differences |z| <= 1.76.
  - boundary-cov3 c0000 (job 8304801_0, hpa-wn20, 968 s, max RSS 61 MB): items 0-271 = configuration b0
    (mu_true = 0, theta_true = -2) by the item map, b1 and b2 counters 0; FC covered 191/272 (0.70) at 68%, 262/272
    (0.96) at 95%; upper 271/272 at both CLs (the trivial q-mu test, N8; the one miss is the one failed observed fit,
    counted as non-covering); inner fit failures 104 of 272000 (3.8e-4).
  - grid-cov3 c0000 (job 8304993_0, hpa-wn20, 567 s, max RSS 36 MB): items 0-271 = configuration n0 (mu_true = 1,
    theta_true = -2), n1-n4 counters 0; FC 179/272 (0.66) and 263/272 (0.97), upper 187/272 (0.69) and 260/272
    (0.96); inner fit failures 2 of 272000.
- Full study requests (KIND=full, same campaigns, code 094d6da98 unchanged and run worktrees clean; chunks
  c0001-c(N-1) named, c0000 done and not submitted again; block 5 with RES, then `exclude_refreeze.sh`, which now
  carries the chunk list; bundles unchanged). Resources from the pilots: memory 512 MB for all three (pilot RSS
  36-67 MB, at least 7x headroom); time 30 min for toy-cls3 (equal chunks of the same ten comparisons, 124 s: 14x),
  1 h for boundary-cov3 (968 s: 3.7x; b1/b2 have higher counts but the same per-toy grid work) and grid-cov3 (567 s:
  6.3x). The pre-exclusion requests -30, -32, -34 are withdrawn. An accidental first run of the script (block 5
  skipped for a missing variable) re-froze the three pilot configs unchanged (config hashes equal to -17, -19, -21)
  and appended no request.
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-toy-cls3-17 | pilot | 094d6da98 | toy-cls3 c0000 | | 8304595_0 | done (hpa-wn15, 124 s, 67 MB), scan clean | | | pilot |
| INF-1-boundary-cov3-19 | pilot | 094d6da98 | boundary-cov3 c0000 | | 8304801_0 | done (hpa-wn20, 968 s, 61 MB), scan clean | | | pilot |
| INF-1-grid-cov3-21 | pilot | 094d6da98 | grid-cov3 c0000 | | 8304993_0 | done (hpa-wn20, 567 s, 36 MB), scan clean | | | pilot |
| INF-1-units3-fork-23 | full | 49eb6d038 | units3-fork c0001-c0024 | | 8305256_0-23 | done, collected, closed (block 7), scan clean | | | FORK baseline |
| INF-1-static-fork-1 | full | 49eb6d038 | static-fork c0000 | | 8296754_0 | done, collected, scan clean | | | FORK baseline |
| INF-1-toy-cls3-30 | full | 094d6da98 | toy-cls3 (no exclusion) | never | | withdrawn (-31) | | | |
| INF-1-toy-cls3-31 | full | 094d6da98 | toy-cls3 c0001-c0022 (1 CPU, 512 MB, 30 min; max 24 core-hours; config ef6d583729744a58...; exclusion) | | | requested | | | |
| INF-1-boundary-cov3-32 | full | 094d6da98 | boundary-cov3 (no exclusion) | never | | withdrawn (-33) | | | |
| INF-1-boundary-cov3-33 | full | 094d6da98 | boundary-cov3 c0001-c0023 (1 CPU, 512 MB, 1 h; max 49 core-hours; config 167aaa522d473249...; exclusion) | | | requested | | | |
| INF-1-grid-cov3-34 | full | 094d6da98 | grid-cov3 (no exclusion) | never | | withdrawn (-35) | | | |
| INF-1-grid-cov3-35 | full | 094d6da98 | grid-cov3 c0001-c0039 (1 CPU, 512 MB, 1 h; max 81 core-hours; config 6e31f2950437621c...; exclusion) | | | requested | | | |

Step 10 after the r3 REJECT (2026-12-09): the final commit is **cc1817752** (R3-1 fix). The campaigns at acf09ba1e are
stale: INF-1-static-final-25 was submitted and is running (it will be collected and kept as superseded, not used for
the comparison); INF-1-units-final-27 and INF-1-privacy-final-29 were never submitted and are withdrawn. Module list:
`modlist.py` at cc1817752 (`$HUB/.hepstats/INF-1/modules.final2.tsv`): 868 test modules, 781 selected, 87 excluded,
the selection identical to modules.final.tsv (the R3-1 fix touches files already in the closure), so
`units-final.list` (780 modules, same order, sha256 ca910fbaff088849...) and the single-chunk
`tests.adapters.test_batch_privacy` are reused; the frozen `--list` equals the file. Run worktrees at cc1817752,
clean; each config carries the 8-node exclusion (re-frozen, bundle unchanged; pre-exclusion requests withdrawn).
FORK baselines: INF-1-static-fork-1 and INF-1-units3-fork (above).
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-static-final-25 | full | acf09ba1e | static-final | orchestrator | | running; superseded (stale after R3-1), collected but not used | | | |
| INF-1-units-final-27 | pilot | acf09ba1e | units-final | never | | withdrawn (stale after R3-1; -39) | | | |
| INF-1-privacy-final-29 | pilot | acf09ba1e | privacy-final | never | | withdrawn (stale after R3-1; -41) | | | |
| INF-1-static-final2-36 | full | cc1817752 | static-final2 (no exclusion) | never | | withdrawn (-37) | | | |
| INF-1-static-final2-37 | full | cc1817752 | static-final2 (`--layout static --shards 1 --jobs 2`; 8 CPU, 16000 MB, 2 h; max 48 core-hours; config 021836d88eb5e439...; exclusion) | | | requested | | | |
| INF-1-units-final2-38 | pilot | cc1817752 | units-final2 (no exclusion) | never | | withdrawn (-39) | | | |
| INF-1-units-final2-39 | pilot | cc1817752 | units-final2 (780 modules, 25 chunks of 32, pilot c0000; 1 CPU, 2000 MB, 1 h; throttle 25; max 51 core-hours; config a47d0ff98c4517dd...; exclusion) | | | requested | | | |
| INF-1-privacy-final2-40 | pilot | cc1817752 | privacy-final2 (no exclusion) | never | | withdrawn (-41) | | | |
| INF-1-privacy-final2-41 | pilot | cc1817752 | privacy-final2 (`tests.adapters.test_batch_privacy`, 1 chunk, its own pilot; 1 CPU, 2000 MB, 1 h; max 3 core-hours; config 75cb83b73816bd93...; exclusion) | | | requested | | | |

Collected 2026-12-09 ~13:45Z (orchestrator) and scanned (`scan_chunks.py`, fresh `sacctmgr show event`, 13:50:34Z;
`$HUB/.hepstats/INF-1/scan_20261209_final.txt`): content clean for every attempt of toy-cls3 (23), boundary-cov3 (24),
grid-cov3 (40), units3-fork (25), static-fork, static-final2 and privacy-final2 (no NUL byte, no font message, no
empty or bad JSON, no truncated log, every last attempt done with exit 0, no earlier attempt); units-final2 c0000
(36 files, 32 unit logs, all OK) scanned the same way before its state was polled. 2-h rule: no ceph_write_problem
event in the history after 07:58:59Z, so no chunk is suspect. Windows closed: all of units3-fork, static-fork and the
three study pilots c0000. Windows still open at 13:50Z: the study full chunks (toy-cls3 until 15:24Z, grid-cov3 until
15:39Z, boundary-cov3 until 15:42Z), static-final2 and privacy-final2 (15:41Z), units-final2 c0000 (15:46Z): a
rescan after 15:46Z closes them (with the units-final2 full scan).
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-toy-cls3-31 | full | 094d6da98 | toy-cls3 c0001-c0022 | | 8309199_0-21 | done (hpa-wn16, -17; 114-133 s; max RSS 38-45 MB), scan clean | | complete 23/23 | pass |
| INF-1-boundary-cov3-33 | full | 094d6da98 | boundary-cov3 c0001-c0023 | | 8309253_0-22 | done (hpa-wn13, -14; 827-1065 s; 34-41 MB), scan clean | | complete 24/24 | pass |
| INF-1-grid-cov3-35 | full | 094d6da98 | grid-cov3 c0001-c0039 | | 8309324_0-38 | done (hpa-wn16, -17; 504-614 s; 33-41 MB), scan clean | | complete 40/40 | pass |
| INF-1-static-final2-37 | full | cc1817752 | static-final2 | | 8309404_0 | done (hpa-wn17, 515 s, 2244 MB), scan clean | | complete | = static-fork-1 (30/0/2) |
| INF-1-privacy-final2-41 | pilot | cc1817752 | privacy-final2 | | 8309440_0 | done (hpa-wn14, 264 s, 366 MB), scan clean | | complete | OK, = units3-fork c0022 |
| INF-1-units-final2-39 | pilot | cc1817752 | units-final2 c0000 | | 8309499_0 | done (hpa-wn19, 6:17), 32/32 OK, scan clean | | | pilot |
| INF-1-units-final2-42 | full | cc1817752 | units-final2 (no exclusion) | never | | withdrawn (-43) | | | |
| INF-1-units-final2-43 | full | cc1817752 | units-final2 c0001-c0024 (pilot resources 1 CPU, 2000 MB, 1 h: the pilot passed within them and units3-fork chunks reached 924 MB; throttle 25; max 51 core-hours; config a47d0ff98c4517dd..., equal to the pilot's; exclusion) | | | requested | | | |

units-final2 collected 14:08Z (block 7; merged complete 25/25) and scanned at 14:08:11Z
(`$HUB/.hepstats/INF-1/scan_20261209_units_final2.txt`): content clean (880 files, 780 unit logs all complete, no NUL
byte, font message, bad JSON or truncated log; every last attempt done with exit 0, no earlier attempt); nodes hpa-wn14
(20 chunks), -15 (4), -19 (c0000); no ceph_write_problem event after 07:58:59Z, so no chunk is suspect. Windows open at
the scan: 15:46Z (c0000) to 16:06Z; the orchestrator rechecks them before merging.
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-units-final2-43 | full | cc1817752 | units-final2 c0001-c0024 | | 8309952 | done (hpa-wn14, -15), scan clean | | complete 25/25 (776 OK, 4 FAILED) | matches units3-fork (Verification) |

**2-h rule fired (2026-12-09, orchestrator; A4 #14 (a)).** `sinfo -R` shows hpa-wn15 drained with reason
ceph_write_problem at 15:45:40Z (not yet in the `sacctmgr show event` history, so sinfo and sacct are used). Within 2 h
before that time hpa-wn15 ran four INF-1 chunks, units-final2 c0001-c0004 (jobs 8309952_0-3, ended 14:06:30Z,
14:04:31Z, 14:03:49Z, 14:05:09Z): they are **suspect** although their content scan was clean, and the units-final2
comparison in Verification is on hold for those 128 modules. Checked with sacct (all INF-1 jobs): the other hpa-wn15
attempts (toy-cls3 c0000, 11:30:25Z; units3-fork c0018-c0024, 11:42:59Z-11:49:02Z) ended more than 2 h before the
drain; every other INF-1 chunk ran on another node. Redo campaign **units-final3** (block 5, then the exclusion by hand,
check-config, re-freeze; bundle unchanged): exactly the 128 modules of c0001-c0004 in the same order
(`$HUB/.hepstats/INF-1/units-final3.list`, sha256 d9ca66c642cb0b32..., equal to units-final.list items 32-159; the
chunk logs of c0001-c0004 name the same modules), 4 chunks of 32, at cc1817752 in a fresh run worktree (clean), the
original campaign's resources (1 CPU, 2000 MB, 1 h; redo-pilot ruling: a redo pilot may use the original campaign's
full resources), throttle 4, requested at once as its own pilot (one small redo). Pre-exclusion request -44 withdrawn.
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-units-final2-43 c0001-c0004 | full | cc1817752 | units-final2 | | 8309952_0-3 | suspect (hpa-wn15 ceph_write_problem 15:45:40Z, within 2 h of their end); redone by units-final3 | | | |
| INF-1-units-final3-44 | pilot | cc1817752 | units-final3 (no exclusion) | never | | withdrawn (-45) | | | |
| INF-1-units-final3-45 | pilot | cc1817752 | units-final3 (redo of units-final2 c0001-c0004: 128 modules, 4 chunks of 32, all in this request; 1 CPU, 2000 MB, 1 h; throttle 4; max 9 core-hours; config 90205d636710ad62...; exclusion) | | | requested | | | |

Correction (2026-12-09 16:40Z; the lines above stay as written): "requested at once as its own pilot" and "all in this
request" are wrong. A `pilot` request submits one chunk only (`submit --pilot`); the remaining chunks need a separate
`full` request (orchestrator ruling written down in brief-common.md, last bullet: a redo pilot may use the original
campaign's per-chunk resources, and still runs pilot then full). INF-1-units-final3-45 ran c0000 only: job 8319051_0,
hpa-wn17, 771 s, max RSS 374 MB, 32/32 modules OK; content scan clean (36 files, no NUL byte, font message, bad JSON
or truncated log; `$HUB/.hepstats/INF-1/scan_units_final3_c0000.txt`); no ceph_write_problem drain of hpa-wn17
(sinfo -R and the event history at 16:40Z); its 2-h window is open until 18:38Z. The full request names c0001-c0003
with the same resources and the config unchanged (hash equal to the pilot's after the exclusion re-freeze); the
pre-exclusion request -46 is withdrawn.
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-units-final3-45 | pilot | cc1817752 | units-final3 c0000 | | 8319051_0 | done (hpa-wn17, 771 s, 374 MB), 32/32 OK, scan clean | | | pilot |
| INF-1-units-final3-46 | full | cc1817752 | units-final3 (no exclusion) | never | | withdrawn (-47) | | | |
| INF-1-units-final3-47 | full | cc1817752 | units-final3 c0001-c0003 (1 CPU, 2000 MB, 1 h; throttle 4; max 9 core-hours; config 90205d636710ad62..., equal to the pilot's; exclusion) | | | requested | | | |

units-final3 collected (orchestrator; merged complete 4/4, 128 modules, 127 OK, 1 FAILED) and scanned at 17:27:49Z
(`$HUB/.hepstats/INF-1/scan_units_final3.txt`): content clean for all 4 chunks (144 files, every unit log complete,
no NUL byte, font message or bad JSON; every attempt done with exit 0, no retry); nodes hpa-wn17 (c0000, c0003) and
hpa-wn05 (c0001, c0002); no ceph_write_problem drain of either node (sinfo -R: only hpa-wn15 15:45:40Z and hpa-wn22;
event history unchanged). 2-h windows open: c0000 until 18:38Z, c0001-c0003 until 19:23Z-19:25Z; the orchestrator
does the final drain check before merging. Module comparison (`$HUB/.hepstats/INF-1/units_compare_final3_redo.txt`):
the redo's 128 modules equal, in status and failing tests, both the suspect units-final2 c0001-c0004 and units3-fork;
the one failure is `tests.examples.test_published_comparison` (T24 `test_files_read_match_the_committed_output`),
failing the same way on all three. The step-10 targeted-modules result (Verification) therefore stands with the redo
in place of c0001-c0004.
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-1-units-final3-47 | full | cc1817752 | units-final3 c0001-c0003 | | 8322440_0-2 | done (hpa-wn05, -17; 468-555 s; max RSS 285-909 MB), scan clean | | complete 4/4 (with c0000) | = original c0001-c0004 = units3-fork |

## Open issues
1. **A4 #10 (with #6): pyhf, ROOT and Combine are not available.** State: the deliverable "toy-based CLs support both
   pyhf and Combine workspaces" and the acceptance clause "pyhf toy CLs agree with the core result and with the
   existing RooStats cross-check (`roofit_fit_check.py crosscheck --cls-toys`) within the R1 criterion" need pyhf
   and ROOT (and Combine for real Combine workspaces). None is installed in the S3 interpreter; R1a Q9 (orchestrator,
   2026-12-07) decided not to install pyhf for R1b, whose acceptance did not need it; INF-1's does. Options:
   - (a) Install pyhf (pinned, for example 0.7.6, the version the repository's pyhf numbers come from) from PyPI into a
     separate study virtual environment under `$HUB/.hepstats/`, and use ROOT from a CVMFS LCG view
     (`/cvmfs/sft.cern.ch/lcg/views/LCG_10x`, not verified readable) for the RooStats side. Network download, a new
     dependency and a second job interpreter besides S3 (A4 #10, A9 site change). Combine stays unavailable.
   - (b) No new dependency. INF-1 implements the pyhf toy generator in the `pyhf-workspace` adapter (lazy import;
     its tests skip without pyhf, listed for `tools/optional_modules.json`) and a pure-Python counting-datacard
     reader (shape datacards refused), so the engine's toy CLs runs on pyhf workspaces and Combine counting
     datacards. The pyhf-vs-core and pyhf-vs-RooStats agreement clause is recorded as not verified in this
     environment (A6.1 item 1, the criterion adjusted with the user's agreement): its pre-registered study script is
     committed and runnable where pyhf and ROOT exist (CI optional job or the user's machine), and is listed in the
     final report. The core side is verified without pyhf: engine toy CLs against `profile_cls` and `_toy_cls`
     (study 1), and the card the pyhf adapter translates (`to_pyhf`) against its `binned-poisson` builtin twin.
   - (c) As (b) without the datacard reader: Combine support stays "not covered" (documented).
   Recommendation: (b). It closes the code gap of §1.1, keeps the environment unchanged, and leaves one clearly
   named unverified clause instead of a second interpreter in the batch setup.
2. R7b M3 (decided here, no A4 needed unless the orchestrator wants the cross-owner change): `isotope_fraction.py`
   (hep-measurement) is not changed in INF-1. INF-1 provides the general route (a valid boundary minimum routes the
   asymptotic interval to the toy-calibrated profile construction for any model-spec). Wiring `isotope_fraction.py`
   to it needs a model-spec adapter of its fraction model and changes its verdicts (A4 #2, outside the Q3 outline):
   a follow-up package, or phase 2 as R7b suggested.
   - **User answer (2026-12-08, relayed by the orchestrating agent): option (b), no new dependencies.** In scope: a
     toy generator in the `pyhf-workspace` adapter (lazy pyhf import, tests skip without pyhf); a pure-Python reader
     of Combine counting datacards that refuses shape datacards; the core-side verification (`profile_cls`,
     `shape-limit --cls-toys`, and the translated card against its `binned-poisson` builtin twin). Recorded, not run
     here: the pyhf/RooStats agreement clause of the INF-1 acceptance is **not verified in this environment**; the
     user agreed to this adjustment under A6.1 item 1 on 2026-12-08 (spec deviation). Its pre-registered study script
     is committed so it can run wherever pyhf and ROOT exist. Still forbidden: installs, network access, CVMFS ROOT.
     Pre-registrations follow the spec's own rules only and are committed before any run.
3. Follow-up for the final report (R7b M3, decision confirmed by the orchestrating agent 2026-12-08):
   `isotope_fraction.py` stays unchanged in INF-1; wiring its boundary-minimum intervals to the INF-1 route (a
   model-spec adapter of the fraction model, then the toy-calibrated profile construction) is a follow-up package.
4. **Pending coordinator self-check (2026-12-08; work stopped at the user's request before it was done).**
   None of the 7 requests (INF-1-static-fork-1 to INF-1-grid-cov-7) has been approved or submitted. Nothing has
   changed for the self-check yet. On resume:
   - Module-list coverage: the 57/60-module lists are too narrow.
     - Readers of the regenerated `applicability_table.json`: every test module whose static import closure reaches
       `core/stats/applicability.py` (via poisson_diagnostics, statistical_toys, likelihood_limits, resample,
       tail_estimation, contracts.validate, contracts.tool_contract, contracts.conditions; about 269 for INF-3).
     - Users of `contracts/design.py` `Registry()` and recipe_semantics (new `intervals.json`): evaluate_design.py
       runners, design_fixtures, test_contract_baseline_gaps, the hep_detector design modules.
     - Readers of model_card.py, datacard_card.py and extension points; docs, the capability map and SKILL.md
       routing; CHANGELOG/VALIDATION readers; whole-tree scanners; `--help` runners; modules outside tests/.
     - Same list at FORK and HEAD (the 3 new modules fail at FORK), throttle <= 50, chunks under 1 h, refrozen under
       new campaign names.
   - Seed disjointness.
     - `toy_seed` hashes `hep-research-toy:{seed}:{index}`, so streams collide only on equal base integers.
     - INF-1 bases:
       - toy_cls: 20261208 + 100c + {0, 25, 50}, c = 1..10;
       - boundary: 20261218..20261220, inner 20261718..20261720;
       - grid: 20261228..20261232, inner 20261728..20261732;
       - pyhf: 20261238 + 100c + {0, 25, 50, 75}.
     - Check them against every `studies/**/*.prereg.json` on the integration and all package branches (INF-2,
       INF-3, R1b, R2, SEL-1, TST-1), each with its own derivation.
     - On any overlap: new prereg files with only the seeds changed; the old ones marked superseded and never
       edited (A4 #5 ruling, 2026-12-08); the decision recorded.
   - **Result, seeds (2026-12-08).** Scan of all 14 `studies/**/*.prereg.json` on the 30 local branches (integration
     and every package branch, incl. INF-2, INF-3, R1b, R2, SEL-1, TST-1), each with its own derivation
     (`$HUB/.hepstats/INF-1/seed_check.py`, output `seed_check.txt`): the old INF-1 bases collide 10 times:
     boundary 20261218-20 and grid 20261228-32 with TST-1 uniformity (20261207 + c, c <= 27) and R1b toy_cls
     (20261207 + 1000 mi + 10 pi + 0..3); toy_cls c = 8 (20262008/33/58) and pyhf (20262013/38/63) with TST-1 power
     (20262001-20262069); toy_cls 20262208 and pyhf 20262238 with R1b. Under the A4 #5 ruling: new files
     `toy_cls_agreement2`, `boundary_coverage2`, `nuisance_grid_coverage2`, `pyhf_toy_cls2` `.prereg.json` (commit
     8be53fdad) with only the seed bases changed (plus the documentary fields `supersedes`, `seed_disjointness`):
     toy_cls seed 202614000 (streams 202614100-202615050, offsets 0/25/50), boundary 202614010 + k / inner 202614020
     + k (k = 0..2), grid 202614030 + k / inner 202614040 + k (k = 0..4), pyhf 202614060 (202614160-202615135, offsets
     0/25/50/75). **INF-1 seed range: 202614000-202615999**, apart from INF-3's new range around 202613000-202613399
     and from every 8-digit base; 0 collisions, also between the four INF-1 studies (the new
     `SupersededPreregTests` check both). **The 2026-12-08 files `toy_cls_agreement.prereg.json`,
     `boundary_coverage.prereg.json`, `nuisance_grid_coverage.prereg.json` and `pyhf_toy_cls.prereg.json` are
     superseded, unedited and never run.** Seeds the studies pass on to the engine (neyman_grid, b-only seed + 1) are
     63-bit toy_seed hashes, not small integers.
   - **Result, module coverage (2026-12-08).** Rule and builder `$HUB/.hepstats/INF-1/modlist.py`; one row per test
     module (868, tests/ and outside) with class and evidence or exclusion reason in `$HUB/.hepstats/INF-1/modules.tsv`.
     Edges: imports at module and function level (transitive through package `__init__`), sys.path folders by literal
     tails, importlib/run_module/run_path/spec_from_file_location literals, string literals naming a plugin .py file
     (subprocess) or a dotted module (`-m`). Hot files: changed .py files; any file naming a changed data/doc file,
     the INF-1 study folder or preregs, CHANGELOG.md or VALIDATION.md, counting mentions in comments and docstrings
     (the INF-3 approver's rule; contracts/__init__.py names applicability_table.json); loaders (tool_contracts,
     Registry(), recipe_semantics, applicability_table, capability-map, reference-inventory, skill_scripts.json,
     OWNERS.json). Plus whole-tree scanners, --help runners, routing/SKILL.md and CHANGELOG/VALIDATION readers, the
     brief's fixed list, the pyhf-combine adapter's tests (model_card.py, datacard_card.py changed) and the INF-3
     approver's `cov.py` reader set (run on this tree: 0 missing apart from the profile-registry exclusions,
     `cov_approver_check.json`). Selected: 778 (incl. every Registry()/recipe_semantics user and the closure of
     core/stats/applicability.py). Excluded: 66 tests of registry profiles under hyphenated folders (static
     profile-tests checks, ruling 2026-12-07) and 24 with no edge of any kind listed above (names in modules.tsv).
     8 fixed-list names do not exist as modules. Same list and order at FORK and HEAD (`units2.list`); the 3 new
     modules fail at FORK as expected. Chunks: 39 of 20, ordered by recorded per-module times (max of earlier
     campaigns' logs, `module_timings.json`, 60 s if unknown): estimated 678-843 s of test time per chunk, < 1 h.
     Login-node pre-run of the direct readers under 30 s each (24 modules incl. test_intervals*, lrun): all OK
     (`login_readers.txt`); slower direct readers (test_skill_scripts, test_core_stats_guide, test_toy_ensemble_model,
     test_check_retired_names, test_reference_soft_budget, test_check_layering, test_efficiency, test_cap_override_s7,
     test_ci_plan, test_applicability_tools, test_cli_robustness) run in the campaigns only.
5. **Node-fault risk (2026-12-08/09).** hpa-wn06 failed jobs with exit 53 and no logs and is not drained; hpa-wn19
   is drained (ceph_write_problem). The user allowed node exclusion for INF-3 only, so INF-1's configs carry no
   `exclude_nodes`. Risk: INF-1 chunks may land on hpa-wn06 and fail. Handling (user ruling 2026-12-08, A4 #14): a
   chunk that fails from a node or filesystem fault is not reset; a new campaign is frozen (same list and resources,
   new config hash), pilot then full, and the failed one closed with the reason. Every collected chunk gets the NUL
   and truncated-log scan, and chunks on a node that later shows ceph_write_problem are redone.
6. **units2 rejected (2026-12-09), superseded by units3.** The module-coverage result in item 4 (778 modules, 39
   chunks, throttle 39) is replaced by the units3 list (781 modules, 25 chunks, throttle 25) described under Batch
   runs; the 24 "no edge" exclusions there are now 21, each with its own reason in `modules.tsv`.
7. **likelihood_limits `clsb` expected bands (decided 2026-12-09, option (a)).** The r1 premise ("wrong formula") was
   corrected by the r2 review (R2-1): within `likelihood_limits` the `clsb` bands (N + sqrt(N^2 + z^2) below the
   median) are the bands of that tool's own observed limit, defined by `q-tilde = z^2`, and they match it (one bin,
   b = 100, s = 1, cl 0.95: observed 9.616 at n = 90 against band 9.537; 6.058 at n = 80 against 6.011). They are not
   the CCGV CLs+b (p_s+b = alpha) bands that `intervals.py` reports (6.588 and 0 there). The earlier repro at
   b = 10000 compared different quantities and lies outside `multibin-limit`'s domain (b <= 200). Decision
   (orchestrator): a documentation note only, additive, no number or label change (`core-stats-commands.md`, under
   `multibin-limit`). The draft sci-fix is dropped. Option (b), changing `likelihood_limits`' observed limit and
   bands together to the CCGV CLs+b definition (a sci-fix with an advisory and a re-pinned toy-closure test), is a
   gate-2 item for the user. The `likelihood_limits` docstring sentence "a q-tilde limit never reaches 0" (true for
   `q-tilde = z^2` only) is left unchanged: editing that file is outside this decision.
8. **Follow-ups from the step-8 r4 review (ACCEPT conditional, 2026-12-09; no code change, cc1817752 stays final).**
   (a) N1: on the toy path with a fluctuated auxiliary measurement, upper ends for n >= 1 lie below the exact
   discrete ones (n = 1, b = 3: 0.3 against 0.889 without a nuisance); the continuous q-mu splits the ties of the
   count, a legitimate Neyman ordering of the full data, not the conservative discrete one; pre-existing (identical at
   acf09ba1e); its coverage is what boundary_coverage2 and toy_cls_agreement2 measure (both pass, Verification).
   (b) Optional wording for `core-stats-commands.md` (`neyman`): a truly empty set stays `incomplete` on the toy path
   at any refinement. Both left for a later documentation pass.

## Follow-up FIX-INF1-LEDGER (gate 2) (2026-12-09, appended)

Orchestrator fix package on branch `hepstats/fix-inf1-ledger` (forked at 6730dcc90). Gap: part 4 of the section 7.1
test set (label and ledger propagation, planned under Design) had no test; `tests/core/test_intervals*.py` checked
`assumption_ledger` in the CLI output only. Added `tests/core/test_intervals_ledger.py` (fast tier, 4 tests, CLI run
in-process), modelled on the part-4 tests of R8 (`test_extension_points.LabelAndLedgerPropagation`), TST-2 and INF-4
(`Ledger`). Each test builds the statistical-result artifact with `result_artifact.build` and runs
`contracts.validate.publication_gate`; it checks that `extension.assumption_ledger` equals the CLI ledger and that
`ledger_summary` holds exactly the items that are not a plain pass (R6a-design 8.2 rule). Paths:
- `neyman` exact Feldman-Cousins (n = 4, b = 3, cl 0.9): `extension_components` = builtin ordering feldman-cousins,
  no `component_label`, valid artifact, no `gate.component_unclosed`; `model-analytic-gradient` (optional,
  not-checked) in the summary, the plain pass `exact-enumeration-range` not.
- `cls` asymptotic with one Gaussian-constrained nuisance: builtin test statistic q-tilde-mu, valid artifact,
  `flip-flopping` not-checked in the summary.
- `profile` on the boundary (n = 1, b = 3) routed to the exact Neyman construction: `regular-mle` method-switched
  and `boundary-minimum` (asks for the summary) in `ledger_summary`, valid artifact.
- `neyman --ordering probability --extension-registry tests/core/data/extension_points/components.json
  --allow-plugin` (user ordering, closure missing): `component_label` component-unclosed reaches the artifact status,
  `coverage-toys` calibrated is in the summary, the gate gives `gate.component_unclosed` and does not pass.

Open issue (defect found, not fixed here; a code change needs review): on the exact single-count path with a user
ordering, `neyman` fulfils `coverage-toys` with `calibration.n_toys = 0` (`core/stats/intervals.py`, the
`sel.fulfil("coverage-toys", {"method": "exact acceptance probability", "n_toys": 0, ...})` call in the neyman
runner). The statistical-result schema (`contracts/schemas/ext_statistical_result_v3_32.json`, ledger item
`calibration.n_toys`: integer, minimum 1, optional) refuses it, so the artifact fails `validate_artifact`
(`schema.minimum` at `$.extension.assumption_ledger[1].calibration.n_toys`) and the publication gate reports
`failed` instead of `unresolved`. Options: (a) omit `n_toys` on the exact path (the method string already says
"exact acceptance probability"); (b) allow 0 in the schema for exact calibrations (contract change). Recommendation:
(a), with the user-ordering test above then also asserting `validate_artifact(art).ok`. The new test does not assert
artifact validity on that path until the fix.

Also in this package (orchestrator note N1): the INF-3 part-4 test `test_bayes_inference.test_artifact_carries_the_ledger`
now asserts that the ledger reaches the gate's `ledger_summary` (INF-3.md, follow-up section).

Open issue resolved (2026-12-09): option (a), orchestrator choice (A4 auto-continue, on this package's
recommendation). `core/stats/intervals.py` neyman runner, exact single-count path with a user ordering: the
`coverage-toys` calibration no longer carries `n_toys` (it was 0; exact enumeration runs no toys). Method, outcome,
verdict and all other behaviour unchanged. No other place in `intervals.py` writes a calibration toy count: the toy
paths (neyman/cls/lrt-toys) give their `--toys` value (1 to 100000) in the output, not in a ledger calibration, and
user orderings are refused off the exact path. Tests: `test_intervals_ledger` test 4 now also asserts
`validate_artifact(art).ok` and gate status `unresolved`; new
`test_exact_user_ordering_calibration_has_no_zero_toy_count` pins that no `n_toys` key is present (method and verdict
kept). CHANGELOG entry under Unreleased. History note: the Gap 2 appends (INF-4.md, VALIDATION.md) landed in commit
122972a00 together with the INF-1 test, as they had been staged; the history is left as it is.

## Follow-up 2026-12-10: Open issues item 2 closed (package FIX-ISOTOPE-BOUNDARY)
User decision 2026-12-10 (gate 2; authorizes the cross-owner change, A4 #2): R7b M3 is closed by wiring
`isotope_fraction.py` to this package's boundary route. The tool gives the engine a model-spec/1 model of each bin's
fraction likelihood (`fraction_model`: an opaque `ModelSpec` with the tool's Barlow-Beeston NLL, POI the fraction in
[0, 1], a `conditional-fixed-aux` toy generator) and calls `Problem.fit` (valid boundary minimum by KKT) and
`neyman_grid` (ordering feldman-cousins) on it; the engine itself is unchanged. Difference from the engine's own route:
failed toy fits (about 1.4% for pure A, `boundary_not_a_minimum` with the minimum within `BOUND_TOL` of the bound) are
counted as accepting (never narrower) instead of making the run incomplete; see FIX-ISOTOPE-BOUNDARY.md, Open issues.
