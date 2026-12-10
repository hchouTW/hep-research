# R3a Simulator-inference engine: connect simcal (integrating the response model of `propagation_fit.py`)

- Spec: Part B §4 R3 (phase 3.1, P2); A5.2 row R3a (coordination: `core/OWNERS.json` admission rule, pre-approved as Q2)
- Branch / FORK: hepstats/r3a / 42a3692ecc66ccc7d3f9e91ea601720642e0fd52
- Status: done, ready for review (campaigns collected and compared; review r1 conditions handled; step-10 readers 92/92 OK)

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
Narrowed (as planned): the engine is extracted inside `core/simcal/` behind its final interface (`core/simcal/engine.py`);
the simcal scripts reach the engine components through it; propagation_fit's response models and quadratic helpers move
into the engine (bit-identical, verdicts unchanged); `optimizer.response_surface` (F1C verdict) and emulator-pbar enter
the engine's response-model catalogue as entries. emulator-pbar keeps its provider path (changing it would change CRFLUX
verdicts, A4 #8); full integration with DOM-4/R3b. No design document needing the user's confirmation: the only
coordination item (the `core/OWNERS.json` admission rule, A4 #2) is pre-approved as Q2 (user, 2026-12-07); the new tool
contract adds no schema, vocabulary or version change (contract 1.2.0, existing fields only).

## Design
- `core/simcal/engine.py` (NumPy imported in a try; `--help` works without NumPy, tested):
  - `COMPONENTS` = design, emulator, likelihood, fit, closure, pooling; module `__getattr__` (PEP 562) returns the
    module `core.simcal.<name>` itself (same object, so patches and state are shared); unknown names raise AttributeError,
    a missing NumPy raises ImportError (the scripts' `except ImportError` still reports it).
  - Response models generic over `simulate(t) -> {target: channels x bins}` and targets (`name`, `y`, `sigma`, `cov`;
    `Target` dataclass): `TensorChebyshevResponse`, `TotalDegreeChebyshevResponse` (+ `from_table` for a given design,
    `validate_table` for given held-out outputs), `DirectResponse`; code moved verbatim from propagation_fit.py
    (FORK lines 2974-3168), only `model.ev.components(model.values(...))` -> `self.simulate(t)`, `model.datasets` ->
    `self.targets`, and the error accumulation of `validate` factored into `_keep_error` (same operations, same order).
    The simulator callable is stored as `_simulator` (check_naming uniqueness: a method and an attribute may not share
    a name). `covariance_with_error`/`chol_with_error` (P10); `summary()` (generic record).
  - `quadratic_features`, `quadratic_parts`, `quadratic_edm` (FORK lines 2144-2171, verbatim, renamed).
  - `RESPONSE_MODELS` catalogue: kriging, tensor-chebyshev, total-degree-chebyshev, direct, quadratic-response-surface
    (F1C-R7 verdict), emulator-pbar (declared ACCURACY_RULE, error added to the data covariance by the caller), each
    with its error-entry rule.
  - CLI operation `check` (argparse subcommand; `--input`, `--applicability`): fits the total-degree model to a design
    table, predicts the held-out table, prints max error over sigma, the error component and the covariance rule.
    Applicability (method `emulator-response-model`): `design-size` (reject, points/terms >= 2, not overridable),
    `held-out-points` (reject, >= 1), `inside-box` (reject), `held-out-fraction` (warn, >= 0.2, overridable, proposal),
    `response-within-tolerance` (refuse, <= 0.02 sigma, overridable); shared davies, ensemble-consistency and
    flip-flopping do not apply (reasons in the contract). Ledger items: the five conditions, source
    `applicability:emulator-response-model`. Exit 0 ok, 1 refused, 2 rejected, 3 incomplete.
- `propagation_fit.py`: imports `core.simcal.engine as _engine`; `ResponseModel(_engine.TensorChebyshevResponse)`,
  `PolynomialResponseModel(ResponseModel, _engine.TotalDegreeChebyshevResponse)`,
  `ProviderResponse(ResponseModel, _engine.DirectResponse)` keep the FitRefused/FitInputError pre-checks with their
  exact messages, `simulate` = the provider components, `record()` verbatim, the provider note via `direct_note`;
  `_quad_features`/`_quad_parts`/`_rs_edm` are the engine functions.
- simcal scripts (simcal_closure, _design, _emulator, _fit, _identify, _interval, _kernel_check, _likelihood, _reweight,
  _shift, _validate): every import of a component goes through `core.simcal.engine`; other `core.simcal` modules are
  imported as before.
- Contract `contracts/tool_contracts/simcal_engine.json` (1.2.0); `tools/build_applicability_table.py` PREFIXES +
  `core/simcal/`; `core/stats/applicability_table.json` regenerated (one new entry; every module whose import closure
  reaches `core/stats/applicability.py` is class 1, hence all-module campaigns).
- `core/OWNERS.json` simcal: engine appended to purpose and files, propagation_fit.py consumer (Q2).
- Docs: capability-matrix Capabilities row (names `simcal_engine.json`) and Applicability declarations row;
  `references/simcal.md` "Engine interface" bullet (makes engine.py a skill script: `tools/skill_scripts.json`
  regenerated, guard present); reference inventory regenerated; CHANGELOG Unreleased; VALIDATION HEPSTATS-R3A-ENGINE.
- Tests `tests/core/test_simcal_engine.py` (fast tier, 19 s): oracle, coverage, negatives, ledger/label, structure.
  R3a is P2: no property/metamorphic test required.

## Verification
- Baseline: the step-2 static check and the targeted modules run as campaigns at FORK (static-fork, units-fork;
  see Batch runs), compared with the same campaigns at HEAD.
- Tests: `tests.core.test_simcal_engine` 13 OK, 19 s (lrun, login node). Login node, with the changes:
  `tests.contracts.test_applicability_contracts` 20 OK (after adding the Applicability declarations row; first run
  found the missing row), `tests.contracts.test_tool_contract`, `tests.tools.test_skill_scripts`,
  `tests.tools.test_check_ownership`, `tests.tools.test_python_compat`, `tests.tools.test_check_layering` OK;
  `contracts/tool_contract.py` all contracts pass; `check_layering`, `capability_map --check`, `check_wiring --since FORK`,
  `skill_scripts --check`, `insert_interpreter_guard --check`, `check_routing_static`, `build_applicability_table --check`
  pass; `check_naming --base BASE_COMMIT`: the 2 new uniqueness findings (`simulate` method and attribute) fixed, see below.
- Readers run once on the login node before freezing (lrun): test_propagation_fit, _p1, _p2, _g3, _g1, _n1,
  _n2_breaktoys, tests.skills.test_simcal_scripts, tests.core.test_applicability_tools,
  tests.skills.test_cli_robustness: 204 tests OK (3 skipped), 926 s. Step-7 checks of A3.1 (append-only CHANGELOG and
  VALIDATION, signed-off sci-fix entries, path joins into left-out folders): pass.
- Bit identity FORK/HEAD (one-off, login node): `$HUB/.hepstats/R3a/bitid.py` loads propagation_fit.py from FORK and from
  HEAD and digests (SHA-256 over the array bytes) components at 6 points, validation, error component, Cholesky factors,
  record JSON, inside() and evaluation counts for 27 synthetic cases (positive and signed providers, d = 1, 2, 3, 4, 6;
  polynomial degree 3, tensor 6 nodes, provider; quadratic helpers): 27/27 identical
  (`$HUB/.hepstats/R3a/bitid-fork-head.json`; rerun after the `_simulator` rename: identical).
- Full checks (Slurm; FORK 42a3692ec vs HEAD fbdc54397; nodes wn11/wn14, no drain within 2 h of any chunk end;
  NUL/truncation/font scan clean on all four campaigns):
  - static (static-fork2 vs static-head2): 32 checks, identical; 30 pass, 2 skip (plugin validate/load) at both.
  - modules (units-fork vs units-head, 809 modules): FORK 807 OK / 2 failed, HEAD 806 OK / 3 failed. Differences:
    `tests.core.test_simcal_engine` (absent at FORK, 13 OK at HEAD); `tests.contracts.test_reconstruction_old_recipes`
    (HEAD regression: its tool-contract classification lacked `simcal_engine.json`; my pre-freeze reader run missed this
    whole-folder reader; fixed test-only by adding it to LATER_CONTRACTS, 4 OK after); known flakes
    `test_executor_b2` (fails at both) and `test_t04_evaluation_tasks` TimedOutIsIncomplete (HEAD only). All other
    modules identical in test count and status.
  - g4sim_digi (spec Constraint): the 12 `g4sim_digi` modules RAN at FORK and HEAD (Linux x86_64 nodes) with identical
    counts (4 modules skip one slow-tier/compiler test each, at both); no test in this tree reads HEP_G4SIM_DIGI_BIN.
    `test_simcal_g4sim_eval_base` and `test_simcal_toy_ppf` OK at both.
  - After the test/doc commit (login node, lrun): test_simcal_engine, test_reconstruction_old_recipes,
    test_applicability_contracts 37 OK; step-10 readers at 8e8399c1e (readers-final2, Slurm job 8342248, hpa-wn13):
    92/92 modules OK, test_batch_privacy included; scan clean.

## Independent review
- r1 (2026-12-10, `$HUB/.hepstats/tmp/review-R3a/review-r1.md`): ACCEPT-CONDITIONAL, no blockers. Conditions: (1)
  campaigns collected, scanned and equal FORK/HEAD apart from the new module: done (Verification; one HEAD regression in
  test_reconstruction_old_recipes found and fixed test-only); (2) g4sim_digi run/skip stated: done; (3) notes handled:
  - N1 handled: coverage test estimates the error out of sample (t0 not a held-out point); docstring and capability row
    reworded to "conservative (rejection at most nominal)"; VALIDATION HEPSTATS-R3A-ENGINE-CAMPAIGNS.
  - N2 recorded: the bit-identity check stays a one-off outside the tree (`$HUB/.hepstats/R3a/bitid.py`, 27/27); the
    reviewer's own check `$HUB/.hepstats/tmp/review-R3a/extra.py` adds 20/20 identical cases over build_response_model end
    to end (provider, polynomial degree 2/4, tensor 2/4 nodes, d = 1, 2, 4, 7), a log-scale coordinate and the refusal
    paths. No frozen-copy regression test is added (the moved code is now tested through the engine and the subclasses).
  - N3 recorded, not changed: the geant4 adapter consumers missing from `core/OWNERS.json` simcal `consumers` predate
    R3a; changing the registry now would make the collected campaigns stale; left for the simcal steward (the list is
    not checked by tools).
  - N4 recorded: propagation_fit.py now imports `core.simcal.engine` at module import time (FORK imported `core.*` only
    inside functions); harmless inside the plugin (the engine imports only the standard library and NumPy in a try);
    the widened import closure is covered by the all-module campaigns.
  - N5 recorded for R3b/DOM-4: the engine keeps `targets` as a snapshot list of the dataset objects; propagation_fit
    never rebinds `model.datasets` afterwards, so nothing changes.
  - N6 handled: the override test pins the whole ledger override record (kind, default 0.02, value, justification).
  - N7 recorded: `inside-box` of `check` compares user points with the box exactly (a point outside by any amount is
    extrapolation and rejected), while `inside()` keeps the 1e-9 tolerance of propagation_fit; left as is (a code change
    would make the campaigns stale; R3b may align them).
  - N8 recorded: the capability row sits after the simcal row; block 3 should watch the merge.
  - N9: Verification and Batch runs completed here.

## Test timings and optional modules
- New module `tests.core.test_simcal_engine`: 19.3 s (login node, lrun). Needs NumPy and SciPy (skips without); no pyhf or
  ROOT.

## Deferred metamorphic tests
None (P2 item).

## Batch runs
Coverage rule for the module list (approver item 7): `applicability_table.json` is regenerated, so every module whose
import closure reaches `core/stats/applicability.py` is class 1 (about 270, user decision TST-1 A4 #14), and the
changed propagation_fit.py, simcal scripts and core/OWNERS.json have many readers and whole-tree scanners: the list is
ALL test modules, `$HUB/.hepstats/R3a/units-all.txt` (809 = 806 `tests/` modules incl. the new
`tests.core.test_simcal_engine`, which is absent at FORK, plus `docs.dev.cr-propagation.test_workflow_check` and the two
modules of the unregistered profile cr-positron-phenomenology). Left out, with reasons: the registered profiles' test
modules (covered by the static campaigns' `profile-tests:<id>` checks, user ruling 2026-12-07);
`skills/hep-computing/assets/event-display/test_page.py` (a page helper with no test cases, "NO TESTS RAN"; not a
reader of any changed file). Same list at FORK and HEAD, chunks of 32 modules balanced by
`tools/module_timings.json` (25 x about 448 s + 1 x 126 s of CI time), 26 chunks, throttle 25, 1 CPU / 2000 MB /
01:00:00 (S6 pilot).

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| R3a-static-fork-1 | full | 42a3692ec | static-fork | superseded by -2 (exclude list) | | | | | |
| R3a-static-fork-2 | full | 42a3692ec | static-fork | submitted by the orchestrator | 8335423 | COMPLETED on hpa-wn12, ended 08:48:06Z | max 48 | | suspect: wn12 drained ceph_write_problem 08:56:33Z (2-h rule); redone as static-fork2 |
| R3a-static-head-3 | full | fbdc54397 | static-head | superseded by -4 (exclude list) | | | | | |
| R3a-static-head-4 | full | fbdc54397 | static-head | submitted by the orchestrator | 8335921 | FAILED exit 120 on hpa-wn12 08:55:49Z (ceph fault) | max 48 | | site fault; redone as static-head2 |
| R3a-units-fork-5 | pilot | 42a3692ec | units-fork | superseded by -6 (exclude list, throttle 25) | | | | | |
| R3a-units-fork-6 | pilot (c0000) | 42a3692ec | units-fork | submitted by the orchestrator | 8335593 | COMPLETED on hpa-wn14, 1:48 | about 0.03 | c0000 | 32/32 modules OK (441 tests); scan clean |
| R3a-units-head-7 | pilot | fbdc54397 | units-head | superseded by -8 (exclude list, throttle 25) | | | | | |
| R3a-units-head-8 | pilot (c0000) | fbdc54397 | units-head | submitted by the orchestrator | 8335933 | COMPLETED on hpa-wn14, 1:50 | about 0.03 | c0000 | 32/32 modules OK (441 tests), every module equal to FORK; scan clean |

| R3a-static-fork2-9 | full | 42a3692ec | static-fork2 | superseded by -10 (exclude list) | | | | | |
| R3a-static-fork2-10 | full | 42a3692ec | static-fork2 | waiting for approval | | | max 48 | | redo of static-fork-2 |
| R3a-static-head2-11 | full | fbdc54397 | static-head2 | superseded by -12 (exclude list) | | | | | |
| R3a-static-head2-12 | full | fbdc54397 | static-head2 | waiting for approval | | | max 48 | | redo of static-head-4 |
| R3a-units-fork-13 | full (c0001-c0025) | 42a3692ec | units-fork | superseded by -14 (exclude list) | | | | | |
| R3a-units-fork-14 | full (c0001-c0025) | 42a3692ec | units-fork | waiting for approval | | | max 53 (campaign) | | |
| R3a-units-head-15 | full (c0001-c0025) | fbdc54397 | units-head | superseded by -16 (exclude list) | | | | | |
| R3a-units-head-16 | full (c0001-c0025) | fbdc54397 | units-head | waiting for approval | | | max 53 (campaign) | | |

Pilot sizing for the full units requests: c0000 (32 modules, about 448 s of CI time by module_timings) took 108 s and
110 s on hpa-wn14. The chunks are balanced at about 448 s of CI time each (the last one 126 s); the largest single module
is about 355 s (test_simcal_toy_ppf). The 01:00:00 limit therefore holds about 8 times the observed chunk time, and it
also holds one module reaching the default --module-timeout of 1800 s plus the rest of its chunk (about 448 s of CI
time). The resources are unchanged (S6 pilot values; same list, order, configs and bundles as the pilots).
Node check 09:30Z: wn14 not drained (`sacctmgr show event`; its 2-h window ends 10:56Z, checked again at collection);
the drained nodes are wn12 and wn22, neither in the units pilots.
| R3a-static-fork2-10 / -12 / units-fork-14 / units-head-16 | | | | collected by block 7 | 8337327, 8339384, 8340838, 8341717 | all COMPLETED (wn11, wn14) | | 1/1, 1/1, 26/26, 26/26 | compared in Verification; campaigns closed by block 7 (ledger) |

Step-10 readers at the final head (test- and doc-only commit after fbdc54397): one single-chunk campaign `readers-final`
(63 modules, `$HUB/.hepstats/R3a/readers-final.txt`: UNC-4's VALIDATION/doc reader list `valreaders.list`, the
whole-tree scanners test_handoffs, test_pyproject, test_subprocess_timeouts, test_no_bytecode, test_constant_literals,
test_check_naming, test_capability_map, and the changed or contract-folder readers test_simcal_engine,
test_reconstruction_old_recipes, test_applicability_contracts, test_tool_contract, test_recipe_semantics,
test_design_contracts; about 961 s of CI time; includes test_batch_privacy, which puts the set over the lrun budget).
1 CPU / 2000 MB / 01:00:00 (S6 pilot; a single-chunk campaign is its own pilot), exclude list, throttle 1.

| R3a-readers-final-17 | pilot (single chunk) | 8e8399c1e | readers-final | superseded by -18 (exclude list) | | | | | |
| R3a-readers-final-18 | pilot (single chunk) | 8e8399c1e | readers-final | REJECTED by the approver (item 7, coverage: test_validation_volumes, test_adapter_declarations, test_calo_stated_text, test_photon_likelihood_stated_text, test_check_ownership missing) | | | | | not run |
| R3a-readers-final2-19 | pilot (single chunk) | 8e8399c1e | readers-final2 | superseded by -20 (exclude list) | | | | | |
| R3a-readers-final2-20 | pilot (single chunk, own pilot) | 8e8399c1e | readers-final2 | approved, submitted by the orchestrator | 8342248 | COMPLETED on hpa-wn13, 19:36 | about 0.33 | 1/1 | 92/92 modules OK; NUL/truncation/font scan clean; 2-h drain window closes about 17:55Z |

readers-final2 list rule (after the rejection of -18): `$HUB/.hepstats/R3a/readers-final2.txt`, 92 modules = the 63 of
readers-final plus 29 from a grep for VALIDATION, capability-matrix/capability_matrix, hep-statistics-plan, R3a.md,
test_simcal_engine, test_reconstruction_old_recipes and old_recipe_results over tests, docs, profiles, tools,
contracts, core, skills and adapters (every test module hit kept, even docstring-only mentions), plus the test modules
that run a hit tool or helper (check_ownership, check_wiring, check_instruction_text, check_retired_names,
reference_inventory, validation_volumes, workflow_check, metamorphic, the usine studies, band_scan, the cr-propagation
campaign fixtures). It includes the five modules the approver named.

Configs: static campaigns `--layout static --shards 1 --jobs 2` at the check-job resources (8 CPU / 16000 MB / 02:00:00);
every config carries the 8-node `slurm.exclude_nodes` list (wn06-09, wn21, wn23, wn24, wn10) set by
`add_exclude_wn10.sh` after the block-5 freeze, then check-config and re-freeze (orchestrator ruling 2026-12-10).

## Open issues
None.

## Resume
- Done: steps 3-7, 9 and 10. Code at fbdc54397; tests and docs at 8e8399c1e; this record commit on top. All campaigns
  are collected and closed. The last 2-h drain window (readers-final2 on hpa-wn13) closes about 17:55Z.
- Next: orchestrator: step 8 r2 if wanted, merge after the window closes.
