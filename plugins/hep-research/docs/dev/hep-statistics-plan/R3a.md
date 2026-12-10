# R3a Simulator-inference engine: connect simcal (integrating the response model of `propagation_fit.py`)

- Spec: Part B §4 R3 (phase 3.1, P2); A5.2 row R3a (coordination: `core/OWNERS.json` admission rule, pre-approved as Q2)
- Branch / FORK: hepstats/r3a / 42a3692ecc66ccc7d3f9e91ea601720642e0fd52
- Status: in progress (stopped at a safe point on the coordinator's request, 2026-12-10; nothing implemented yet)

## Current state check
- Search commands: `grep -rln 'from core.simcal' --include=*.py .`; `grep -n '^def \|^class ' core/simcal/{emulator,likelihood,fit,design,closure,pooling}.py`;
  `grep -n 'ResponseModel\|_quad_features\|_quad_parts\|_rs_edm\|response_surface' skills/hep-statistics/scripts/propagation_fit.py`.
- Existing implementations found:
  - `core/simcal/fit.py` already is a generic engine over a `Problem` (h, H, reference, bounds, prior): minimize, §7.3
    iteration, §7.4 multistart (`sobol_starts`, `find_extremum`), gates G1/G2/G6/G7.
  - `core/simcal/design.py` `sobol_points`/`design_points`; `core/simcal/emulator.py` `Surrogate` (kriging, `predict` returns
    `V_emu`) and the `SurrogateModel` protocol; `core/simcal/likelihood.py` (V_G = V_data + V_MC + V_emu + V_learn, also
    `evaluator_problem.py:130`); `core/simcal/closure.py` (G8); `core/simcal/pooling.py`.
  - `propagation_fit.py:2974-3168`: `ResponseModel` (tensor Chebyshev, 1-3 coords), `PolynomialResponseModel` (total-degree
    Chebyshev on scrambled Sobol, 1-6 coords), `ProviderResponse` (kind provider), `build_response_model`; per-bin error added
    as an uncorrelated covariance component in `chol_with_error` (P10). They use only `model.ev.components(model.values(...))`
    and `model.datasets` (`name`, `sigma`, `cov`); no reader outside the script. `propagation_fit.py:2144-2171`
    `_quad_features`/`_quad_parts`/`_rs_edm` (optimizer.response_surface, F1C-R7/R11) are pure NumPy.
  - `adapters/cr-propagation/assets/emulator_pbar_model.py`: stdlib-only adapter, quadratic(source)+linear(transport) on ln y,
    ACCURACY_RULE 0.1 sigma_data; fitted by propagation_fit through a provider (response_model kind provider).
- Differences from the spec: `core/OWNERS.json` simcal already has a consumer outside hep-statistics (geant4 adapter);
  `tools/build_applicability_table.py` only tables entries under `core/stats/` and `skills/hep-statistics/scripts/`
  (PREFIXES, line 37), so an applicability operation with entry `core/simcal/engine.py` needs `"core/simcal/"` added there.

## Scope
Narrowed (planned): the engine is extracted inside `core/simcal/` behind its final interface (`core/simcal/engine.py`);
simcal scripts reach the engine components through it; propagation_fit's response models and quadratic helpers move into
the engine (bit-identical, verdicts unchanged); `optimizer.response_surface`, the F1C campaign verdict and emulator-pbar enter
the engine's response-model catalogue; emulator-pbar keeps its provider path (changing it would change CRFLUX verdicts,
A4 #8), full integration with DOM-4/R3b.

## Design (planned, not started)
- `core/simcal/engine.py` (NumPy imported in try, `--help` without NumPy):
  - `COMPONENTS` (design, emulator, likelihood, fit, closure, pooling) with lazy module `__getattr__` (PEP 562);
  - response models generic over `simulate(t) -> {target: channels x bins}` and targets (`name`, `sigma`, `cov`):
    `TensorChebyshevResponse`, `TotalDegreeChebyshevResponse`, `DirectResponse` (code moved verbatim from propagation_fit,
    same call order and RNG use), `covariance_with_error`/`chol_with_error` (P10), `quadratic_features/parts/edm`;
  - `RESPONSE_MODELS` catalogue: kriging, tensor-chebyshev, total-degree-chebyshev, direct, quadratic-response-surface
    (F1C verdict), emulator-pbar (declared accuracy, error added to the data covariance by the caller), each with its
    error-entry rule;
  - CLI operation `check` (total-degree model from a design table + held-out validation table): conditions
    `design-size` (reject, ratio >= 2), `held-out-points` (reject), `inside-box` (reject), `response-within-tolerance`
    (refuse); shared davies/ensemble-consistency/flip-flopping not applying.
- `propagation_fit.py`: `ResponseModel`, `PolynomialResponseModel`, `ProviderResponse` become thin subclasses (domain
  messages, FitRefused/FitInputError pre-checks, `record()` and provider `validate()` text unchanged); `_quad_*` = engine.
- simcal scripts (simcal_fit, _emulator, _closure, _identify, _interval, _shift, _validate, _likelihood, _design,
  _kernel_check, _reweight): import fit/emulator/likelihood/design/closure/pooling via `core.simcal.engine`.
- contract `contracts/tool_contracts/simcal_engine.json` (1.2.0, applicability on `check`); `tools/build_applicability_table.py`
  PREFIXES + `core/simcal/`; regenerate `core/stats/applicability_table.json` (makes ~270 modules class 1: run all modules).
- `core/OWNERS.json` simcal: append engine to purpose, add propagation_fit.py consumer (Q2); capability-matrix row naming
  `simcal_engine.json`; CHANGELOG, VALIDATION, `references/simcal.md` appends.
- Tests `tests/core/test_simcal_engine.py`: oracle (exact polynomial recovery, quadratic EDM), coverage (GLS pulls with vs
  without the error component), negatives (dimension, design size, outside box, above tolerance), ledger/label through CLI;
  structure (scripts import through engine, catalogue resolves, subclasses/aliases).

## Verification
- Baseline: not run yet.
- Tests: none yet.
- Full checks: none yet.

## Independent review

## Test timings and optional modules

## Deferred metamorphic tests

## Batch runs
None prepared; no block 5 run, no request frozen.

## Open issues
None.

## Resume
- Done: steps 3 (current state) and the step-5 design outline above; record committed. No code changed, nothing uncommitted,
  no command running, no campaign or request.
- Next: (1) write `core/simcal/engine.py` and the propagation_fit/simcal-script changes per Design; (2) one-off login-node
  FORK-vs-HEAD bit-identity check of the response models on a synthetic model; (3) tests, contract, table regen, docs;
  (4) commit, then block 5 + add_exclude_wn10.sh for static-fork/static-head (check) and units-fork/units-head (all
  modules, pilot first), write resume.json, return WAITING_JOBS.
