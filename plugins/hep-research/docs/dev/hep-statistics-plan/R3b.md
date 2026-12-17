# R3b Second client of the simulator-inference engine (accepted together with DOM-4)

- Spec: Part B §4 R3 (phase 4, order 4.2, P3; Deliverables, Clients, Correctness condition, Acceptance "Phase 4: at
  least one non-simcal client (DOM-4) completes closure"); Appendix C (`core/simulator_inference/`, L4); A3.1
  Ownership (the R3b steward entry); A5.2 row R3b (coordination: none)
- Branch / FORK: hepstats/r3b / 65e40205a492ccc7488f5b0ed3ff2b52fb69dd14 (integration with DOM-4 and DOM-11)
- Status: done-ready-for-merge (steps 8-10 done; study verdict PASS; gate-4 items in Open issues)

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
  `core/simulator_inference/`. In the repository three of them import simcal workflow modules: design (chain,
  linear), emulator (design, linear) and pooling (identify, validate, use, toys_linear, closure); moving those would
  drag simcal modules into the new package or make it import back into `core/simcal`. closure, fit and likelihood do
  not: `closure_study` loads only `core.simcal.{closure, fit, likelihood}` and `core.stats.multiplicity`, so those
  three could move (corrected at step 9 after review SF4; the first text said all six import workflow modules). fit
  carries simcal's sigma_mc / V_MC handling and gates G1-G7, a reason to keep it with simcal. R3a's accepted design
  extracted the engine inside `core/simcal/` behind its final interface; R3b moves that interface only (Open issues).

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
  returns the G8 record with the points, N_c and per point the additive counts (completed, converged, not converged,
  seeds drawn, covered at 68% and 95% and the sums of the error and its square per parameter). An ensemble stopped by
  its ratio test before N_c converged sets gives `g8.ratio_test` (closure.g8 would otherwise divide by the count).
  The interior point must lie 2 sigma_design inside every bound (else closure-input). `CLIENTS["propagation_fit"]
  ["uses"]` gains `closure_study`.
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
- Applicability and ledger: no new applicability declaration. propagation_fit.py has no tool contract (as DOM-4);
  the engine's contract covers only its CLI `check` (unchanged apart from the entry path). The `engine_closure` record
  carries the G8 decision, the injection points, the response models' records with their error components, the
  interval rule and the basin note (labels tested in test_propagation_fit_closure).
- Tiers (A9.6): fast tier for the mechanics (test_simulator_inference 13 s, test_propagation_fit_closure 37 s, lrun);
  the acceptance (one G8 at level full, 2 x 483 pseudo-data sets of 1 + 2 fits, about 40 s by the level-standard probe
  of 7.7 s) is a preregistered single-chunk study,
  `docs/dev/hep-statistics-plan/studies/R3b/engine_closure.prereg.json` and `engine_closure.py` (commit ba8276a07).

## Verification
- Baseline: the step-2 static check and the all-modules list run as Slurm campaigns at FORK (static-fork,
  units-fork), prepared together with the HEAD campaigns (static-head, units-head) at ba8276a07 (Batch runs).
  - static (static-fork-2 vs static-head-4): the same 33 checks with the same status each (31 pass, 2 skip:
    claude-plugin-validate, codex-plugin-load; 0 fail). R3b has no separate batch-privacy campaign:
    tests.adapters.test_batch_privacy is on the all-modules list.
  - units pilots c0000 (32 modules each): every module the same test count and status at FORK and HEAD, all OK. The
    known items (test_constant_literals / test_g4sim_digi_packaging_scan race, the t04 deadline of 6b540b2de, the
    pre-existing test_g4sim_digi_fuzz seed 3386122464 failure) are not in c0000; they are judged in the full chunks.
  - Full units (units-fork c0000 + fork-12, units-head c0000 + head-14; 28/28 chunks each, merged complete, no
    problems): 877 modules each, every module with its "Ran" line. HEAD 877 OK; FORK 875 OK, 2 FAILED. The only
    differences are the two new R3b modules, ImportError at FORK (module not present): test_simulator_inference
    (FORK errors=1, HEAD OK 11) and test_propagation_fit_closure (FORK errors=1, HEAD OK 4). Every other module has
    the same status and test count at both sides. tests.adapters.test_batch_privacy: OK 4 at FORK (122.8 s) and OK 4
    at HEAD (91.7 s), c0018. Known items, none occurred: test_constant_literals OK 3 at both (c0022) and
    test_g4sim_digi_packaging_scan OK 3 at both (c0010); t04 modules (evaluation_tasks 42, core 87 with 5 skips,
    layout 55) OK at both; test_g4sim_digi_fuzz OK 1 at both. No not-attributable failure.
- Study (coverage part, acceptance): PASS (VALIDATION HEPSTATS-R3B-CLOSURE result; verdict output
  `$HUB/.hepstats/R3b/engine-closure.verdict.json`). Prereg file SHA-256 e29836e2766abbda... identical in the run
  worktree and on the branch; merged 1/1 chunk, items [0, 1) covered. G8 passed; all-run check passed (smallest p
  0.577, no Holm-significant test). Counts: interior 483/483 converged, boundary 483 of 484 (1 replaced); covered at
  68% interior 337 and 330 of 483, boundary 338 and 339 of 484; at 95% 462, 462, 464, 465; interior mean errors
  0.009 and 0.0007 sigma_design. The capability row records the pass and stays demonstrated-on-synthetic-data
  (no tool contract for propagation_fit.py, R6a row test).
- Tests (login node, lrun): `tests.core.test_simulator_inference` 11 OK (13 s);
  `tests.skills.hep_statistics.test_propagation_fit_closure` 4 OK (37 s); `tests.core.test_simcal_engine` 13 OK.
  Four-part set: oracle (closure_study's record against closure.n_c, injection_points and toy_seed; the additive
  counts reproduce G8's b-bar; the exact linear-Gaussian client passes at both levels; propagation_fit's record
  against the engine), coverage (the preregistered study, pending), negatives (biased, undercovering and failing
  clients; pseudo-data 1.5 sigma off in propagation_fit fail on bias; closure-input and configuration refusals;
  priors refused), labels (record fields, run status failed with reason closure-failed).
- Readers on the login node before freezing (lrun, 23 modules, `$HUB/.hepstats/tmp/R3b/dev/login-readers.txt`):
  test_simcal_engine, test_simulator_inference, test_propagation_fit_closure, _dom4, _dom4_coverage,
  test_applicability_contracts, test_tool_contract, test_reconstruction_old_recipes, test_check_ownership,
  test_check_layering, test_skill_scripts, test_python_compat, test_capability_map, test_reference_inventory,
  test_documented_output_claims, test_doc_consistency, test_reference_links, test_applicability_tools,
  test_simcal_scripts, test_recipe_semantics, test_design_contracts, test_simcal_g4sim_eval_base,
  tests.tools.test_shipped_links: 330 tests OK (2 skipped), 1349 s. The other readers run in the all-modules
  campaigns.
- Login-node checks at 05a6f563c (all exit 0): `check_layering.py`, `check_naming.py --base BASE_COMMIT` (pass, no
  new finding after renaming NEW, OLD and tmp in the new test and study script), `check_wiring.py --since FORK`,
  `skill_scripts.py --check`, `capability_map.py --check`, `check_instruction_text.py`,
  `build_applicability_table.py --check`, `measure_entrypoints.py --no-cli`, `insert_interpreter_guard.py --check`;
  lintenv `ruff check core contracts` (all checks passed) and mypy (no issues, 225 files). A3.1 step-7 checks:
  append-only CHANGELOG and VALIDATION, path joins into left-out folders: pass; `docs/evidence/sci-fixes.json`
  unchanged (no sci-fix: no released output was wrong).
- Study smoke (non-study seed 909001, level standard): exit 0, counts only (prereg disclosure).

## Independent review
Step 8 (fresh-context reviewer, 2026-12-17; findings `$HUB/.hepstats/tmp/review-r3b/findings.md`): 0 blocking,
6 should-fix, 10 notes; the engine_closure PASS recomputed exactly (N_c 483, ratio test k* 22 with X 1, G8 min p 0.636,
all-run min p 0.5774). Step 9 dispositions:
- SF1 (scope: truth-centred response model, fits started at the injected point, error ~1e-5 sigma): stated in
  VALIDATION (appended section "HEPSTATS-R3B-CLOSURE scope and correction"), the capability row,
  `core-stats-commands.md` and the propagation_fit docstring; new test `test_emulator_error_enters_the_fit`
  (3 nodes over +-40 sigma, error 1.9 sigma: covariance widened, chi2 lowered; the design's model below 1e-4 sigma,
  chi2 ratio 1 within 1e-6).
- SF2 (four-part set): `test_refusal_reasons` asserts the reasons out-of-domain (delta 5.0), closure-input (a 2000%
  error record: sigma_design above a quarter of the span), flat-direction-in-closure (disc_halfwidth_pc free: the
  closed form does not depend on it), response-model-above-tolerance (3 nodes over +-40 sigma);
  `test_negative_control_through_the_command_line` (`main fit`: exit 1, reason closure-failed in stdout, result.json
  and statistical-result.json); ledger: statistical-result.json carries `extension.seeds.engine_closure` and
  `extension.engine_closure` (gate, family, level, seed, status, decision, N_c), `test_labels_and_ledger` (validates).
  The engine test docstring's "record's labels" replaced by what it tests (reason counts).
- SF3: CHANGELOG bullet appended (names R3b.md, the prereg and the study script); the first bullet unchanged.
- SF4: deviation text corrected (Current state check, Open issues); option (b') recorded as a gate-4 choice; nothing
  moved.
- SF5: `core/OWNERS.json` `simulator_inference` purpose reworded (admission on R3a's Q2 pre-approval, the user
  confirms at gate 4; the entry is R3b's own); Open issues item added.
- SF6: the reason of a non-converged fit passes through (`closure_study` takes an optional seventh entry; counts
  `not_converged_reasons`; propagation_fit gives `fit:<why>` / `profile:<parameter>:<why>`; the study script counts
  `<point>.not_converged_count.<reason>`, additive by its "count" token); tests `test_failure_reasons_are_counted`
  and the forced failure in the propagation_fit base run; VALIDATION states this run did not record it.
- Study rerun check: the changes touch the code path the study used (closure_study, fit_and_cover, counts) but only
  add a field; the study script at seed 31, level standard (not a study seed) gives identical counts at ba8276a07 and
  at the step-9 code (`$HUB/.hepstats/tmp/R3b/inv9/`), so the study is not rerun.
- N6: `all_run_check` fails (not a crash) below 2 converged interior sets; tested. N7: not changed: exit 3 means a
  missing input (nothing sent to the provider) in propagation_fit's contract, and G8 "incomplete" (the interval-toys
  ratio test) is unreachable for this client (it reports no interval toys), so closure-failed exit 1 stays.
- N8: `core-stats-commands.md` helper path and the `max_iterations` key corrected; the R3a capability row (hep-statistics'
  own) names `core/simulator_inference/engine.py` with the alias. The tool id `simcal-engine` stays (renaming it would
  change the contract id). N9: `tests/skills/hep_statistics/test_engine_closure_study.py` (small N, seed 31).
  N1-N5 and N10: no action (N4 and N5 stated in the VALIDATION scope section).
- Step-9 checks on the login node (lrun): 15 reader modules OK (`$HUB/.hepstats/tmp/R3b/dev/login-readers9.txt`;
  test_simcal_engine 13, test_simulator_inference 12, test_propagation_fit_closure 7, test_engine_closure_study 3,
  test_propagation_fit_dom4 15, test_check_ownership, test_skill_scripts, test_capability_map,
  test_reference_inventory, test_documented_output_claims, test_doc_consistency, test_reference_links, test_pyproject,
  test_shipped_links, test_python_compat; 173 s). check_layering, check_naming --base FORK, check_wiring --since
  FORK, capability_map --check, check_instruction_text, build_applicability_table --check (not stale: no contract
  change), insert_interpreter_guard --check all exit 0; skill_scripts.json and the reference inventory regenerated
  (docstring and reference text), then --check ok; ruff (core contracts) clean, mypy no issues in 225 files.

## Step 0 default tools

## Test timings and optional modules
- New: `tests.core.test_simulator_inference` 11 tests, 13 s; `tests.skills.hep_statistics.test_propagation_fit_closure`
  4 tests, 37 s (login node, lrun). Both need NumPy and SciPy (skip without); no pyhf or ROOT.

## Deferred metamorphic tests
None: R3b is P3, and T1 is integrated.

## Batch runs
Module-list rule (approver item 7): the diff moves `core/simcal/engine.py` (imported by every simcal script and their
tests, and by propagation_fit.py) and regenerates `core/stats/applicability_table.json` (every module whose import
closure reaches applicability.py is class 1), changes a tool contract (whole-folder readers), core/OWNERS.json,
capability-matrix, CHANGELOG, VALIDATION, two references and the generated inventories: the list is ALL test modules,
as R3a's and DOM-4's: `$HUB/.hepstats/R3b/units-all.txt`, 877 modules (every `tests/**/test_*.py` except fixtures,
plus `docs:dev:cr-propagation:test_workflow_check`; DOM-4's 874 plus `test_dom11_engines` from the integration and the
two new modules `tests.core.test_simulator_inference` and `tests.skills.hep_statistics.test_propagation_fit_closure`,
absent at FORK: ImportError expected there). Left out, with reasons: the registered profiles' test modules (covered
by the static campaigns' `profile-tests:<id>` checks, user ruling 2026-12-07);
`skills/hep-computing/assets/event-display/test_page.py` (no test cases; reads no changed file). Built by
`$HUB/.hepstats/tmp/R3b/mklist.py`: contiguous 32-module slices balanced by `tools/module_timings.json` (missing 10 s;
the new modules at 13 and 37 s), 28 chunks, slice sums 501-604 s of CI time (`units-all.estimates.json`), total about
14,835 s; at the node factor 2.1 the worst slice is about 1,270 s, under 01:00:00. Same list at FORK and HEAD;
throttle 12; S6 pilot resources (1 CPU / 2000 MB / 01:00:00) for the pilots c0000; the full requests (c0001-c0027)
are written only after the pilots complete (phase-4 lesson), sized by the phase-4 sizing rule. Static campaigns at
the S6 check values (`--layout static --shards 1 --jobs 2`, full). Study `engine_closure`: one item, one chunk, at the
S6 pilot resources, its own pilot (user ruling 2026-12-07); it may be submitted only after the preregistration is
approved. Every config carries the 8-node exclude list (`add_exclude_wn11.sh`); `sinfo -R` at freezing
(2026-12-17): only hp-rtx6kp01 drained. The plain block-5 requests are superseded by the exclude-list ones.

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| R3b-static-fork-1 | full | 65e40205a | static-fork | superseded by -2 (exclude list) | | | | | |
| R3b-static-fork-2 | full | 65e40205a | static-fork | submitted by the orchestrator | | COMPLETED on hpa-wn05, 523 s, MaxRSS 2173 MB, 07:01:20Z | max 48 | c0000 | 31 pass, 2 skip, 0 fail; scan clean |
| R3b-static-head-3 | full | ba8276a07 | static-head | superseded by -4 (exclude list) | | | | | |
| R3b-static-head-4 | full | ba8276a07 | static-head | submitted by the orchestrator | | COMPLETED on hpa-wn05, 452 s, MaxRSS 2099 MB, 07:20:07Z | max 48 | c0000 | 31 pass, 2 skip, 0 fail, each check equal to FORK; scan clean |
| R3b-units-fork-5 | pilot (c0000) | 65e40205a | units-fork | superseded by -6 (exclude list, throttle 12) | | | | | |
| R3b-units-fork-6 | pilot (c0000) | 65e40205a | units-fork | submitted by the orchestrator | | COMPLETED on hpa-wn22, 47 s, MaxRSS 111 MB, 06:19:49Z | max 57 (campaign) | c0000 | 32/32 OK; scan clean |
| R3b-units-head-7 | pilot (c0000) | ba8276a07 | units-head | superseded by -8 (exclude list, throttle 12) | | | | | |
| R3b-units-head-8 | pilot (c0000) | ba8276a07 | units-head | submitted by the orchestrator | | COMPLETED on hpa-wn05, 55 s, MaxRSS 98 MB, 06:41:05Z | max 57 (campaign) | c0000 | 32/32 OK, equal to FORK; scan clean |
| R3b-engine-closure-9 | pilot (single chunk, own pilot) | ba8276a07 | engine-closure | superseded by -10 (exclude list) | | | | | |
| R3b-engine-closure-10 | pilot (single chunk, own pilot) | ba8276a07 | engine-closure | submitted by the orchestrator | 8491076 | COMPLETED on hpa-wn05, 34 s, MaxRSS 128 MB, 06:24:21Z | max 3 | 1/1 | PASS; scan clean |

Collection (2026-12-17 16:3xZ): all five ended COMPLETED exit 0. Scan of every record and output file: no NUL byte,
no "Failed to find font", every module log has its "Ran" line, valid JSON, runner_error null. Nodes hpa-wn05 and
hpa-wn22: `sinfo -R` and `sacctmgr show event` since 05:00Z show no drain of either (only hpa-wn06, excluded,
07:27-07:36Z); the last chunk ended 07:20:07Z, so every 2-h window has closed.

Full units requests (written after the pilots completed, into the existing campaigns; c0000 not resubmitted): sizing
`$HUB/.hepstats/R3b/units-full-sizing.json`. Per module the max of the MAX table `$HUB/.hepstats/DOM-6/tmax.json`
(SHA-256 3f2cf1813451..., the table DOM-2 used), the "Ran ... in" times of this package's own units-fork and
units-head pilots, and the fixed 181 s and 132 s for test_cli_input_fuzz_scripts_a and _b; 38 list modules have
neither a tmax entry nor an own measurement (new or recent modules) and take max(tools/module_timings.json, the
login-node time for the two R3b modules, 10 s), 594 s in all. Chunk sums c0001-c0027: 820-2853 s; worst c0026
2853 s (test_simcal_phase5_gates and test_acts_track_outputs at their 600 s timeout entries, test_geant4_a1 486 s),
times 2.1 = 5991 s: above 1:30:00 (5400 s), so 02:00:00 (7200 s, 1.2x over 5991 s). Memory 2000 MB (pilots 111 and
98 MB; DOM-4's full all-modules maximum 615 MB). The configs keep throttle 12 and the 8-node exclude list
(`add_exclude_wn11.sh`); the resources change gives new config hashes, the bundles are unchanged (f8ebfe1835e4...
FORK, d5429a271731... HEAD). `sinfo -R` at freezing: only hp-rtx6kp01.

| R3b-units-fork-11 | full (c0001-c0027) | 65e40205a | units-fork | superseded by -12 (exclude list) | | | | | |
| R3b-units-fork-12 | full (c0001-c0027) | 65e40205a | units-fork | submitted by the orchestrator | 8508228 | 27 COMPLETED 0:0 (wn18 12, wn05 10, wn22 5), 33-541 s, MaxRSS max 1211 MB, 17:05:26-17:48:18Z | max 114 (campaign) | 28/28 with c0000 | 875 OK, 2 FAILED (new modules, ImportError); scan clean |
| R3b-units-head-13 | full (c0001-c0027) | ba8276a07 | units-head | superseded by -14 (exclude list) | | | | | |
| R3b-units-head-14 | full (c0001-c0027) | ba8276a07 | units-head | submitted by the orchestrator | 8511909 | 27 COMPLETED 0:0 (wn05 12, wn18 7, wn19 4, wn22 4), 49-537 s, MaxRSS max 1117 MB | max 114 (campaign) | 28/28 with c0000 | 877 OK; scan clean |

Reserved core-hours (max): static 48 + 48, units 114 + 114, study 3 = 327 (package share 2000). Resume file:
`$HUB/.hepstats/jobs/R3b/resume.json`.

Full units collection (2026-12-17 18:00Z): both arrays 54/54 COMPLETED exit 0, one attempt each. Scan of all 933
files per campaign: no NUL byte, no "Failed to find font", no missing "Ran" line, valid JSON, runner_error null.
Worst chunk 541 s against the 02:00:00 limit (the estimate 5991 s was very conservative). Drain windows (2 h after the
last full chunk per node): hpa-wn05 19:46:11Z, hpa-wn18 19:48:18Z, hpa-wn19 19:37:56Z, hpa-wn22 19:47:38Z; at 18:00Z
`sinfo -R` shows only hp-rtx6kp01 and `sacctmgr show event` since 16:00Z no event on these nodes. The windows were
still open at collection; a drain before 19:48:18Z would need a recheck.

Step 10 (final code commit 894194619; prepared 2026-12-17 ~19:00Z with block 5 + `add_exclude_wn11.sh`, exclude list
of 8 nodes; `sinfo -R` at freezing: only hp-rtx6kp01):
- static-head2: full at the S6 check values (8 CPU, 16000 MB, 02:00:00, 1 chunk, throttle 1, max 48 core-hours).
- units-head2: a NEW campaign, pilot c0000 (1 CPU, 2000 MB, 01:00:00, throttle 12, max 57). List
  `$HUB/.hepstats/R3b/units-head2.txt`, 884 modules in 28 chunks of 32: the units-head list (877, same order, so
  c0000 holds the same 32 modules) plus the 7 modules modlist2 adds (`$HUB/.hepstats/R3b/ml2/`, DOM-5's modlist2.py
  under lrun, FORK ba8276a07, HEAD 894194619, the units-head list as the earlier list and the brief's whole-tree
  scanners as the fixed list; 143 s): tests.skills.hep_statistics.test_engine_closure_study (new, class 1),
  skills.hep-computing.assets.event-display.test_page (class 2 through core/simulator_inference/engine.py; an
  out-of-tree module that the earlier all-modules rule, tests/** only, missed: it ran in neither units-fork nor
  units-head) and the 5 modules of the registered profile experiment:eic (class 2; registered profiles are covered by
  the static profile-tests check, ruling 2026-12-07, listed anyway). The union equals modlist2's set; its 68
  exclusions (`modlist2.excluded.tsv`) are all registered-profile test modules. Changed since ba8276a07: JSON files
  (core/OWNERS.json, docs/reference-inventory.json, tools/skill_scripts.json; test_coupled_backgrounds_m4 listed), test
  files (test_pyproject and test_subprocess_timeouts listed), no tool contract and no applicability table change (the
  applicability.py importers are in the list anyway: it holds every tests/** module).

| request | kind | commit | campaign | state | job | result | core-hours | chunks | notes |
|---|---|---|---|---|---|---|---|---|---|
| R3b-static-head2-15 | full | 894194619 | static-head2 | superseded by -16 (exclude list) | | | | | |
| R3b-static-head2-16 | full | 894194619 | static-head2 | submitted by the orchestrator | 8514600 | COMPLETED on hpa-wn12, 495 s, MaxRSS 2358 MB, 22:47:50Z | max 48 | 1 | 31 pass, 2 skip, 0 fail, each check equal to static-head; scan clean |
| R3b-units-head2-17 | pilot (c0000) | 894194619 | units-head2 | superseded by -18 (exclude list) | | | | | |
| R3b-units-head2-18 | pilot (c0000) | 894194619 | units-head2 | submitted by the orchestrator | 8514790 | COMPLETED on hpa-wn12, 29 s, MaxRSS 40 MB, 23:03:03Z | max 57 (campaign) | c0000 | 32/32 OK, each module's status and test count equal to units-head c0000; scan clean |
| R3b-units-head2-19 | full (c0001-c0027) | 894194619 | units-head2 | superseded by -20 (exclude list) | | | | | |
| R3b-units-head2-20 | full (c0001-c0027) | 894194619 | units-head2 | superseded by -22 (sizing ruling 2026-12-18) | | | | | |
| R3b-units-head2-21 | full (c0001-c0027) | 894194619 | units-head2 | superseded by -22 (exclude list) | | | | | |
| R3b-units-head2-22 | full (c0001-c0027) | 894194619 | units-head2 | submitted by the orchestrator | 8514953 | 27 COMPLETED 0:0 (wn05 14, wn12 13), 27-508 s, MaxRSS max 1042 MB, 23:23:14-23:37:24Z | max 57 (campaign) | 28/28 with c0000 | 883 OK, 1 no tests (test_page, not attributable); scan clean |

units-head2 collection (2026-12-17 23:45Z): merged 28/28 chunks, no problems, 884 modules (883 OK, 1 counted failed).
Scan of all 940 files: no NUL byte, no "Failed to find font", every module log has its "Ran" line, valid JSON,
runner_error null. Module by module against units-head (and units-fork): every module of the 877 has the same status
and test count except the two R3b modules that gained tests at step 9 (test_propagation_fit_closure OK 4 -> OK 7,
test_simulator_inference OK 11 -> OK 12; at FORK both ImportError, the module absent). The 7 added modules:
test_engine_closure_study OK 3; the 5 eic profile modules OK (14, 34, 12, 8, 30);
skills.hep-computing.assets.event-display.test_page "Ran 0 tests ... NO TESTS RAN", counted failed: it is a
command-line browser test script (`test_page.py BUNDLE_DIR`, Playwright) named test_*, with no TestCase; the file is
unchanged since FORK and has no edge to R3b's change (modlist2 listed it by an import-closure edge through the
event-display tools); not attributable, a list-rule false positive. Known items: none occurred
(test_constant_literals OK 3, test_g4sim_digi_packaging_scan OK 3, the t04 modules OK 42 / 87 (5 skipped) / 55,
test_g4sim_digi_fuzz OK 1, test_g4sim_digi_assess OK 29); test_batch_privacy OK 4 (c0018). Drain windows (2 h after
each node's last full chunk): hpa-wn05 2026-12-18T01:37:24Z, hpa-wn12 01:33:47Z (also 00:47:50Z and 01:03:03Z for
static-head2 and the pilot); at 23:45Z `sinfo -R` shows only hp-rtx6kp01 and `sacctmgr show event` since 22:00Z no
event on hpa-wn05 or hpa-wn12.

Step-10 collection (2026-12-17 23:11Z): both COMPLETED exit 0; records scanned (no NUL byte, no "Failed to find
font", every module log has its "Ran" line, valid JSON, runner_error null). static-head2 equals static-head check by
check (33: 31 pass, 2 skip); units-head2 c0000 equals units-head c0000 module by module (32 OK, same test counts).
Drain windows (2 h after the chunk's end, hpa-wn12): 00:47:50Z (static-head2) and 01:03:03Z (units-head2 c0000); at
23:11Z `sinfo -R` shows only hp-rtx6kp01 and `sacctmgr show event` since 22:00Z no event on hpa-wn12.
modlist2 note (approver, step 10): `$HUB/.hepstats/R3b/ml2/modlist2.tsv` was run over ba8276a07..894194619 (the files
changed since the units-head campaign), so its reasons come from that narrower diff (46 reader lines); the approver's
rerun over FORK..894194619 (`$HUB/.hepstats/tmp/approver-r3bd/a/`, 57 reader lines) gives the identical module set.
Full request units-head2-20 (sizing `$HUB/.hepstats/R3b/units-head2-sizing.json`): per module the max of tmax.json
(`$HUB/.hepstats/DOM-6/tmax.json`), this package's own "Ran ... in" times (units-fork, units-head, units-head2: 877 of
the 884 modules measured) and the fuzz floors 181 s and 132 s; test_engine_closure_study (no tmax entry, not in a
campaign yet) at its login time 18.4 s. Worst chunk c0026 2825 s (test_simcal_phase5_gates and
test_acts_track_outputs at their 600 s tmax entries, test_geant4_a1 486 s), times 2.1 = 5933 s: above 1:30:00, so
02:00:00 (1.2x over). From the own times alone the worst chunk is c0013, 540 s (x 2.1 = 1133 s). Memory 2000 MB
(units-head maximum 1117 MB); throttle 12; exclude list of 8 nodes; bundle 872a62e7d364... unchanged.
Resized under the Phase 4 ruling (2026-12-18, R3b units-head2 full; brief-common): a module's own units-campaign time
REPLACES its tmax.json value (tmax only without an own time; none here), fuzz floors 181 s and 132 s as minimums,
test_engine_closure_study at 18.4 s. Worst chunk c0013 540 s (test_momentum_scale_fit 339 s), times 2.1 = 1133 s:
01:00:00 (3.2x over). Request units-head2-22 (1 CPU, 2000 MB, 01:00:00, throttle 12, exclude list of 8 nodes, max 57
core-hours; config hash ec082a2b1b7b..., the pilot's; bundle unchanged) supersedes -20; -21 was the plain block-5
request. Sizing file updated (`used: own_only`).

## Open issues
- (A4 #5, approved and run: verdict PASS, 2026-12-17) Preregistration
  `docs/dev/hep-statistics-plan/studies/R3b/engine_closure.prereg.json` (commit ba8276a07): one G8 at level full of
  propagation_fit.py `engine_closure` on the closed-form B/C provider (D0 log, delta; truth 3e28, 0.5; boundary
  delta), seed 202671801, N_c 483 per point; verdict pass = G8 passed and the all-run check (ruling 2026-12-14 (a):
  non-converged sets counted as not covering, against the nominal c) passed; no extension on fail. Options: (a)
  approve as committed; (b) ask for changes (a new study file, as A9.6 requires). Recommendation: (a). The rule adds no
  new decision rule (G8 of core/simcal/closure.py), so the standing "auto continue" may let the orchestrator approve
  it, recorded, as for DOM-4's preregistration clause.
- (Spec deviation, A2 point 1; gate-4 choice for the user, orchestrator 2026-12-17; corrected at step 9) §4 R3 asks
  to extract the six components (design, emulator, likelihood, fit, closure, pooling) into `core/simulator_inference/`.
  design, emulator and pooling import simcal workflow modules (chain, linear, identify, validate, use, toys_linear);
  closure, fit and likelihood do not (fit holds simcal's sigma_mc / V_MC and G1-G7). R3b moved the engine interface
  only; the components stay in `core/simcal/`, reached through the engine (as R3a). Nothing else is moved before the
  user decides. Options: (a) keep this (done); (b') move closure and likelihood (the generic G8 and the likelihood it
  needs) into `core/simulator_inference/`, with alias modules at their `core/simcal` paths (as for engine.py), fit and
  the workflow-bound components staying; a small package, the aliases keep every importer working; (b) move all six
  with aliases and split their simcal-specific parts out (a large rename, A4 #8, and the simcal task's code); (c) undo
  the move. Recommendation: (a), or (b') if the user wants the generic closure in the new package now.
- (Gate 4, needs the user) Admission of `core/simulator_inference/` (review SF5): every direct consumer is in
  `skills/hep-statistics/scripts` (one top-level component; `core/simcal/engine.py` is an alias inside core), so the
  admission rule is not met by its consumers. The admission rests on R3a's pre-approval of the engine as a core
  module (Q2, user 2026-12-07); `core/OWNERS.json` `purpose` says so. Options: (a) confirm the package; (b) keep the
  engine in `core/simcal/` and drop the package (undo the move, option (c) above). Recommendation: (a).
- (Recorded) R3a review N7 (`inside-box` of `check` compares exactly, `inside()` keeps 1e-9): not aligned here; the
  closure path does not use either.
- (Recorded) The new capability row is `demonstrated-on-synthetic-data` until the study's verdict; propagation_fit.py
  has no tool contract, so the R6a row test does not allow `tested` for a propagation_fit row. After a pass the row
  states the verdict; R3's phase-4 acceptance (with DOM-4) is then met.
- (Recorded) The engine's interface package depends on `core/simcal` for its components (the reverse of the usual
  core/client direction); `check_layering.py` passes.

## Resume
- Done: steps 3-10 (code 05a6f563c and 894194619, prereg ba8276a07, study PASS, review fixes, final campaigns).
- Before merge: confirm no drain of hpa-wn05 up to 2026-12-18T01:37:24Z and of hpa-wn12 up to 01:33:47Z.
- Gate 4: the component-move deviation (keep, or option (b')) and the admission of core/simulator_inference.
