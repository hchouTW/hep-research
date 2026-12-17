# R3b Second client of the simulator-inference engine (accepted together with DOM-4)

- Spec: Part B §4 R3 (phase 4, order 4.2, P3; Deliverables, Clients, Correctness condition, Acceptance "Phase 4: at
  least one non-simcal client (DOM-4) completes closure"); Appendix C (`core/simulator_inference/`, L4); A3.1
  Ownership (the R3b steward entry); A5.2 row R3b (coordination: none)
- Branch / FORK: hepstats/r3b / 65e40205a492ccc7488f5b0ed3ff2b52fb69dd14 (integration with DOM-4 and DOM-11)
- Status: in progress

## Current state check
- Search commands (plugin root): `grep -rn 'simcal\.engine\|simcal/engine\|simcal_engine' --include=*.py --include=*.json
  --include=*.md .`; `grep -rn 'simulator_inference' .`; `grep -n '^from \.\|from core' core/simcal/{design,emulator,
  likelihood,fit,closure,pooling}.py`; `grep -n -i 'closure\|inject' skills/hep-statistics/scripts/propagation_fit.py`;
  `grep -n '_engine\.' skills/hep-statistics/scripts/propagation_fit.py`; `python3 -c 'core.simcal.closure.n_c(...)'`.
- Existing implementations found:
  - `core/simcal/engine.py` (R3a, DOM-4): the engine interface. COMPONENTS design, emulator, likelihood, fit, closure,
    pooling (PEP 562, the `core.simcal.<name>` modules); response models; quadratic response surface; emulator-error
    helpers and catalogues (DOM-4); `CLIENTS` = simcal (all COMPONENTS) and propagation_fit (response models,
    quadratic_*, emulator-error helpers, EMULATOR_PROVIDERS); CLI `check` (contract `simcal_engine.json`, entry
    `core/simcal/engine.py`, applicability table key of the same name).
  - `core/simcal/closure.py`: G8 is generic over two callables: `run_point(make_pseudo, fit_and_cover, n_req, seeds)`,
    `g8(level, names, sigma_design, interior, boundary)`, `injection_points(...)`, `n_c(d, level)` (d = 2: N_c 93 at
    standard, 483 at full level).
  - `propagation_fit.py` reaches the engine only for response models, the quadratic helpers and the emulator error.
    Its own toy paths are `run_toys` (plug-in coverage at one true point, profile delta chi2 <= 1), `run_posterior`,
    `family_toys`, `break-toys` and the spline-lis `closure` (N1, its own toy study, no engine). No path of
    propagation_fit.py reaches `engine.closure` (or `fit`, `design`, `likelihood`, `pooling`).
  - DOM-4 evidence: `test_propagation_fit_dom4_coverage` (section 7.1 coverage of `run_toys` with and without the
    emulator error, slow tier, passed in job 8471733). It is a coverage test of propagation_fit's own toys at one
    point, not a closure through the engine; DOM-4's record (review note 15) states it does not claim R3's closure.
  - `core/OWNERS.json` simcal purpose: "its own core package waits for the second client (R3b)". No
    `core/simulator_inference/` exists.
  - The six components are not self-contained: `design.py` imports `core.simcal.chain` and `linear`; `emulator.py`
    imports `design` and `linear`; `pooling.py` imports `identify`, `validate`, `use`, `toys_linear`, `closure`; `fit`
    and `closure` use `likelihood`, `fit` and `core.stats.multiplicity`. 6-35 test or script modules import each one
    by its `core.simcal` path.
- Differences from the spec: the spec calls the six components domain independent and asks for their extraction into
  `core/simulator_inference/`. In the repository they import simcal workflow modules (chain, linear, identify,
  validate, use, toys_linear), so moving them would either drag those simcal modules into the new package or make the
  new package import back into `core/simcal`. R3a's accepted design already settled this ("the engine is extracted
  inside `core/simcal/` behind its final interface"; the move of that interface happens in R3b).

## Scope
Decision (made before any code, from the spec and the code above): DOM-4 does NOT already satisfy R3's phase-4 items,
so R3b is not only a verification-and-record package. Basis:
1. Acceptance "at least one non-simcal client (DOM-4) completes closure": no non-simcal client runs closure through
   the engine. DOM-4 made propagation_fit.py a client of the response-model and emulator-error parts only; its coverage
   test is propagation_fit's own `run_toys` at one point, not the engine's closure (G8), and DOM-4's review note 15
   says so. Missing: a closure of propagation_fit.py through the engine.
2. Deliverable "the move to `core/simulator_inference/` happens in R3b" (§4 R3; Appendix C; A3.1 Ownership names
   R3b's package and its steward; the simcal OWNERS entry says the package waits for R3b): not done.

Narrowed: the engine interface module moves to `core/simulator_inference/engine.py` (the response models, quadratic
helpers, emulator-error helpers, catalogues, CLIENTS, the generic closure driver and the CLI `check`);
`core/simcal/engine.py` stays as a compatibility alias (the same module object). The six component modules stay in
`core/simcal/` and are reached through the engine as since R3a, because they depend on simcal workflow modules (see
Current state); moving them is a large-scale rename of simcal code with many readers (A4 #8) and is not needed for the
acceptance. Recorded as a spec deviation under Open issues, with options. Not in scope: R7c (the noise-aware and F1C
verdicts stay in propagation_fit.py), DOM-4's open items (mandatory emulator_error, the rigidity-remainder gap).

## Design
- `core/simulator_inference/__init__.py` (package docstring) and `core/simulator_inference/engine.py` (git mv of
  `core/simcal/engine.py`, then): `ENTRY = "core/simulator_inference/engine.py"`; new `closure_study(make_pseudo,
  fit_and_cover, names, sigma_design, bounds, center, seed, level, which)`: G8 for any client through the engine's
  closure component: injection points (`closure.injection_points`), N_c (`closure.n_c`), two disjoint seed streams
  `toy_seed(seed, i)` (interior i >= 0, boundary i >= 10^6), `closure.run_point` at each point and `closure.g8`;
  returns the G8 record with the points, N_c, the ensembles' X and seeds counts. `CLIENTS["propagation_fit"]["uses"]`
  gains `closure_study` and `closure`.
- `core/simcal/engine.py`: alias (`sys.modules[__name__]` = the new module; run as a script it runs the new `main`), so
  every `core.simcal.engine` import, patch and the documented CLI path keep working.
- Callers re-pointed to `core.simulator_inference.engine`: the simcal scripts, propagation_fit.py.
- `propagation_fit.py` fit: new optional configuration key `engine_closure` {"family", "truth", "boundary", "level"
  (standard | full), "seed", "max_iterations"}: `run_engine_closure` builds the Fisher sigma at the truth
  (sigma_design), one response model per injection point (the error enters the covariance, P10), and gives the engine
  `make_pseudo` (propagation_fit's `_toy_data` at the point) and `fit_and_cover` (SurrogateFit fit from the point; per
  transport parameter the constrained fit at the true value, profile delta chi2 <= chi2_1 quantile at 0.68 and 0.95;
  error = estimate - truth in the fit coordinate). The result's `engine_closure` holds the G8 record; G8 failed or
  incomplete makes the run `failed` (reason `closure-failed`), as `run_toys` does. Additive (Q6): no other output
  changes.
- Contract `simcal_engine.json`: entry re-pointed to the new path (tool_id and operations unchanged);
  `tools/build_applicability_table.py` PREFIXES + `core/simulator_inference/`; `core/stats/applicability_table.json`
  regenerated (every module whose closure reaches applicability.py is class 1: all-module campaigns, as R3a/DOM-4).
- `core/OWNERS.json`: new module `simulator_inference` (steward hep-statistics; A3.1 names this R3b entry); the simcal
  entry's purpose gets an appended sentence on the alias.
- Docs: `references/simcal.md` engine bullet re-pointed; `core-stats-commands.md` propagation_fit bullet appended;
  capability-matrix rows; CHANGELOG Unreleased; VALIDATION section; generated inventories.
- Tests (four-part set, §7.1): `tests/core/test_simulator_inference.py` (move and alias identity, closure_study on a
  linear-Gaussian toy client: oracle, negatives, labels) and
  `tests/skills/hep_statistics/test_propagation_fit_closure.py` (propagation_fit engine_closure on the closed-form
  provider at small N with seeds outside the study stream: mechanics, record, a biased-fit negative control that
  fails G8, refusal paths). Acceptance (the closure at the preregistered N_c) is a preregistered study (A4 #5), not a
  committed test.
