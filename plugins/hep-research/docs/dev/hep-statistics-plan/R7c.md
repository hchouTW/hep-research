# R7c Generalize the noise-aware verdicts of `propagation_fit.py` into `fit_diagnostics.py`

- Spec: Part B §4 R7 (phase-4 part), §3.7, §6.8 DOM-4 (phase 4, order 4.2, P3); A5.2 row R7c (depends on R7b, DOM-4;
  no coordination column entry)
- Branch / FORK: hepstats/r7c / 65e40205a492ccc7488f5b0ed3ff2b52fb69dd14 (integration with DOM-4 and DOM-11)
- Status: steps 2-7 done on the login node; the step-2/7 static and all-modules campaigns are frozen (pilots and check
  jobs, FORK and HEAD), WAITING_JOBS; one question for the user (A4 #8, `emulator_error` mandatory), drafted below

## Current state check
- Search commands (plugin root): `grep -n 'noise\|_campaign_verdict\|_verdict(\|NOISE_\|EDM_TOL_BASE\|_edm(\|_stencil'
  skills/hep-statistics/scripts/propagation_fit.py`; `grep -rn 'pf\.\(_noise\|_stencil\|_edm\|_campaign\|_verdict\|
  _response\|NOISE\|EDM_TOL\)' tests examples` (every external caller of the internals); `grep -n 'quadratic_'
  core/simcal/*.py`; `grep -n 'chi2_roughness\|_roughness' skills/hep-detector/scripts/momentum_scale_fit.py`;
  `grep -rln fit_diagnostics --include=*.py .`; `grep -n 'R7c' core/simcal/engine.py docs/dev/hep-statistics-plan/*.md`.
- Existing implementations found (FORK line numbers, `propagation_fit.py`):
  - `_offset` (1782) and `_verdict` (1788): `fit_diagnostics.newton_fit`'s verdict in offsets from the best fit,
    stated steps, `boundary_kkt` at the bounds, `edm_tol` and `grid` for `optimizer.noise`.
  - `optimizer.noise` (K1, VALIDATION.md CRPROP-K1): `_interior` (2044), `_noise_floor` (2054), `_noise_steps`
    (2097); the threshold `max(EDM_TOL_BASE, NOISE_EDM_FACTOR sigma)` computed inline in `fit_family` (2781);
    constants `EDM_TOL_BASE`, `NOISE_EDM_FACTOR`, `NOISE_STENCIL`, `NOISE_STEP_RANGE`, `NOISE_BUDGET` (321-328).
  - The F1C campaign verdict (CRFLUX-F1C): `_stencil_offsets` (2127), `_stencil_derivatives` (2145), `_edm` (2164),
    `_campaign_verdict` (2176: whitened or axis coordinates, `verdict_iterations`, damped Newton trials, record-mode
    barrier, `axis_check`, `hold`, `boundary_kkt` at the accepted point), `_response_surface` (2339, F1C-R7) and
    `_response_surface_truncated` (2431, F1C-R11), constants `RESPONSE_SURFACE_*`; the quadratic regression helpers
    `quadratic_features`, `quadratic_parts`, `quadratic_edm` in `core/simcal/engine.py` (R3a), used through aliases.
  - Callers outside the script: `examples/pbar-r2-setup1/r2_driver.py` (`_stencil_offsets`, `_stencil_derivatives`,
    `_edm`, `EDM_TOL_BASE`, `NOISE_EDM_FACTOR`, `NOISE_STEP_RANGE`, as the spec says); the fixture
    `tests/adapters/fixtures/cr_propagation/f1c/f1c_campaign.py` (`_noise_floor`, `_response_surface_truncated`);
    `test_propagation_fit.py` (`_verdict`, `_noise_floor`, `_noise_steps`, `_campaign_verdict`, `_response_surface`,
    `_response_surface_truncated`, `_diagnosis_record`, constants); `test_simcal_engine.py` (`_rs_edm`). No test
    patches these names.
  - `core/simcal/engine.py` CLIENTS["propagation_fit"]["verdicts"] said the verdicts stay in the script until R7c.
  - hep-detector `momentum_scale_fit.py cosmics` `_chi2_roughness` / `_roughness` (lines 1211, 1285): see Design,
    "Comparison with chi2_roughness".
- Differences from the spec's "Current state": none. The DOM-4 record's open items handed over: review note 16 (this
  package), the `emulator_error` default (Open issues, A4 #8), and the slow-tier coverage test that does not print its
  values (in scope: a test change).

## Scope
As specified, with one boundary: the code is moved, not changed, so that `propagation_fit.py`'s output stays byte
for byte the same (the task message's condition; proven by a replay, Verification). Moved into
`core/stats/fit_diagnostics.py`: the noise floor, the noise-sized steps and threshold (`optimizer.noise`), the offset
verdict, the stencil derivatives and EDM, the iterated F1C verdict and both response surfaces, and the quadratic
regression helpers (from the engine, so that `core/stats` does not import `core/simcal`). Not moved: the F1C step-1
diagnosis `_diagnosis_record` (`optimizer.diagnosis`: line scans and causes A/B of a provider fit, a propagation-fit
study tool, not a verdict) and the fit loop `fit_family` (provider specific). No other tool is switched to the
noise-aware rule (that would change verdicts: A4 #8); the rule stays opt-in. No contract, schema, vocabulary,
CONTRACTS_VERSION or CORE_VERSION change; no new tool contract (so `test_reconstruction_old_recipes`/LATER_CONTRACTS
are untouched); no new dependency; no file of another skill edited. `emulator_error` stays optional: making it
mandatory changes a default (A4 #8), drafted under Open issues. In scope from DOM-4: the slow-tier coverage test now
prints its two coverage values (stderr and assertion messages).

## Design
- `core/stats/fit_diagnostics.py`, new section "noise-aware verdicts (R7c)" (module docstring bullet added; import
  stays standard library only, NumPy and SciPy imported inside the functions; `warnings` imported for the response
  surface):
  - constants `NOISE_EDM_FACTOR` 0.5, `NOISE_STENCIL` 0.02, `NOISE_STEP_RANGE` (0.1, 1.0), `NOISE_BUDGET` 40,
    `RESPONSE_SURFACE_MAHALANOBIS_MAX` 0.055, `_CHECK_QUANTILE` 0.99, `_CHECK_OFFSET` 0.5, `_CANDIDATES` 4096
    (values unchanged; all from CRPROP-K1 / CRFLUX-F1C);
  - `round_sig(x)` (10 significant digits, the script's `_r`), `noise_edm_threshold(sigma)` = max(EDM_TOL, 0.5 sigma)
    (the inline expression of `fit_family`, now one function), `grid_offset` (`_offset`), `bounded_verdict`
    (`_verdict`), `interior_coordinates` (`_interior`), `noise_floor`, `noise_steps`, `stencil_offsets`,
    `stencil_derivatives`, `stencil_edm` (`_edm`), `iterated_verdict` (`_campaign_verdict`; `barrier` now optional,
    default a no-op), `quadratic_features`, `quadratic_parts`, `quadratic_edm`, `response_surface`,
    `response_surface_truncated` (`barrier` optional). Bodies copied verbatim (extracted by script from the FORK
    file, names substituted); only docstrings generalized (what the arguments are, for a caller that is not a
    propagation fit).
- `propagation_fit.py`: imports `core.stats.fit_diagnostics as _fd`; every moved name is an alias (`_verdict =
  _fd.bounded_verdict`, ..., `NOISE_EDM_FACTOR = _fd.NOISE_EDM_FACTOR`, `EDM_TOL_BASE = _fd.EDM_TOL`); `fit_family`
  calls `_fd.noise_edm_threshold`; the unused module-level `import warnings` removed (ruff F401 otherwise). The
  `_engine.quadratic_*` aliases stay (DOM-4's `test_catalogue_and_clients` checks that the script reaches the
  engine's names through `_engine.`).
- `core/simcal/engine.py`: `quadratic_features`, `quadratic_parts`, `quadratic_edm` are imported from
  `fit_diagnostics` (same objects; `RESPONSE_MODELS`' "where" text still holds); CLIENTS["propagation_fit"]["verdicts"]
  now names the fit_diagnostics functions.
- Applicability and ledger: no new applicability declaration (the moved functions are helpers without a CLI or tool
  contract; propagation_fit.py has no tool contract), no ledger item, no label. The verdict records (`convergence`,
  `noise`) keep their fields.
- Comparison with chi2_roughness (spec §4 R7: before generalizing `optimizer.noise`, compare it with hep-detector's
  `momentum_scale_fit.py cosmics` check):

  | | `optimizer.noise` (`noise_floor`) | `chi2_roughness` (`_chi2_roughness`, `_roughness`) |
  |---|---|---|
  | noise model | white: independent per evaluation (a deterministic provider's rounding) | random walk: chi2 of a histogram template whose cells step (variance grows with the lag) |
  | measured on | -ln L at 5 points per coordinate, 0.02 conditional sigma apart | chi2 at 4 points per fit-point spacing over +-min(12 L, 3 errors) |
  | smooth part removed | a quadratic in j per coordinate (exact over +-0.04 sigma) | a degree-6 polynomial in kappa from the second differences at lag L |
  | statistic | RSS / (2 dof per coordinate): sigma of one -2 ln L | mean square over its exact expectation for a unit walk; Satterthwaite dof; one-sided bounds at 3.09 |
  | use | sizes the steps and sets the EDM threshold max(1e-5, 0.5 sigma) | refuses a fit whose chi2 is rougher than the template's step model (template-step-noise) |

  The two estimate different noise models and answer different questions (how loose a convergence threshold must
  be, against whether a template's step noise invalidates a fit). For random-walk noise the residual of a quadratic
  over 5 closely spaced points measures only the walk's increments over that short span (their variance grows with
  the spacing), not the departure of -ln L from its smooth part over a sigma, so it is the wrong estimator there; the
  generalized docstring and
  `core-stats-commands.md` state that it assumes white noise and point to `chi2_roughness` for correlated noise. No
  change to hep-detector (A4 #2 not triggered); `chi2_roughness` is not moved (it is the detector tool's model
  check).
- Docs: `core-stats-commands.md` (new bullet "Noise-aware verdicts" after "Numerical guards"; the propagation fit's
  Convergence bullet names `bounded_verdict`); CHANGELOG Unreleased; VALIDATION HEPSTATS-R7C; generated
  `docs/reference-inventory.*` (reference changed). README counts, SKILL.md, `core-stats-guide.md` (budget),
  capability map and matrix unchanged (no new capability, script, reference or helper module).
- Test plan (four-part set §7.1; fast tier; no study, no prereg): new `tests/core/test_noise_aware_verdicts.py`:
  oracles (a quadratic plus a perturbation orthogonal to every quadratic on the stencil: sigma = 2 eps sqrt(35)
  exactly; stencil gradient, Hessian and EDM of a quadratic; the step rule by hand; the regression EDM of a known
  quadratic; the threshold); coverage not applicable (no estimator added; the moved rule's operating
  characteristics were judged in CRPROP-K1 and CRFLUX-F1C); negative benchmarks (a noisy objective that is not a
  propagation fit: newton_fit's 1e-5 rule refuses its true minimum, the noise-aware rule accepts it, a point 3 sigma
  away is refused by both; saddle, Fisher matrix not positive definite, non-finite values, KKT sign test failed at a
  bound, no room for the stencil); propagation (the script's names are the fit_diagnostics objects, the engine's
  quadratic helpers too, `import core.stats.fit_diagnostics` loads neither NumPy nor SciPy). The pseudo-noise is a
  hash of the evaluated point (a deterministic provider), drawn from no seed stream. Byte identity of the script's
  output: the replay (Verification).

## Verification
- Baseline: PENDING
- Tests: PENDING
- Full checks: PENDING

## Independent review

## Step 0 default tools

## Test timings and optional modules
- New `tests.core.test_noise_aware_verdicts`: 16 tests, 14 s (login node, lrun). No module needs pyhf or ROOT.

## Deferred metamorphic tests
None: R7c is P3, and T1 is integrated.

## Batch runs
PENDING

## Open issues
PENDING
