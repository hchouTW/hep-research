# R7c Generalize the noise-aware verdicts of `propagation_fit.py` into `fit_diagnostics.py`

- Spec: Part B §4 R7 (phase-4 part), §3.7, §6.8 DOM-4 (phase 4, order 4.2, P3); A5.2 row R7c (depends on R7b, DOM-4;
  no coordination column entry)
- Branch / FORK: hepstats/r7c / 65e40205a492ccc7488f5b0ed3ff2b52fb69dd14 (integration with DOM-4 and DOM-11)
- Status: steps 2-9 done (A4 #8 decided by the user 2026-12-17 and implemented in 3c335767f; step-7 campaigns
  complete and compared; step-8 review 2026-12-18: 1 blocking, 6 should-fix, 8 notes, all dispositioned in step 9,
  see Open issues); step 10 done: the HEAD campaigns at the step-9 code commit 4f7fa13d8 are complete and match FORK
  (Verification). Status: done-ready-for-merge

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
    `_response_surface_truncated`, `_diagnosis_record`, constants); `test_simcal_engine.py` (`_rs_edm`). Two callers
    patch these names: `f1c_campaign.py` (lines 505 and 724, `pool` and `scan`) replaces `_response_surface_truncated`
    by a probe, and `test_propagation_fit.py` patches `_verdict`. (The first version of this record said no test
    patches them; the step-8 review found the F1C probe, and step 9 restored it, B1.)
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
- Baseline: the step-2 static check and the all-modules list run as Slurm campaigns at FORK (static-fork,
  units-fork), prepared together with the HEAD campaigns (brief "Parallelism"); see Batch runs. On the login node at
  FORK, before any edit: the replay below (486 tests OK, 24 skipped).
- Output identity (the task message's condition: `propagation_fit.py`'s output byte for byte the same). Recorder
  `$HUB/.hepstats/R7c/replay/record.py` runs 17 test modules in one process (the eleven `test_propagation_fit*`,
  `tests.core.test_simcal_engine`, `tests.examples.test_pbar_r2_setup1` (r2_driver.py),
  `tests.skills.hep_statistics.test_p2_likelihood`, `tests.examples.test_bc_propagation_fit`,
  `tests.adapters.test_cr_propagation`, `tests.core.test_numerical_guards`) with the script's `run`, `fit_family`,
  `_verdict`, `_campaign_verdict`, `_noise_floor`, `_noise_steps`, `_stencil_*`, `_edm`, `_response_surface*`,
  `_interior`, `_diagnosis_record`, `profile_interval`, `run_toys`, `calibrate_families`, `covariance_alternatives`,
  `write_outputs` and `main` wrapped: the outermost call of each is recorded (JSON of the result, or the exception),
  and every Python subprocess the tests start (argv, exit code, stdout, stderr, the files of an `--out` folder), with
  the worktree path, the temporary folders and object addresses replaced. FORK (the worktree at 65e40205a, before any edit;
  1346 s) and HEAD (the code of 3209b752a; 1300 s): 486 tests OK, 24 skipped each; 5175 records each (662 `_verdict`,
  47 `_campaign_verdict`, 32 `_noise_floor`, 76 `_noise_steps`, 3 `_edm`, 3 `_stencil_derivatives`, 4
  `_stencil_offsets`, 4 + 3 + 1 response-surface calls, 44 `_diagnosis_record`, 42 returns and 78 exceptions of
  `run`, 4175 subprocess runs, 34 of them `propagation_fit.py`). `compare.py`: 2 differences, both the
  `generated_at` time stamp of the naming gate's report in `test_propagation_fit_m1.NamingGate` (a subprocess of
  tools/check_naming.py); with that field masked, 0 differences. Evidence: `$HUB/.hepstats/R7c/replay/`
  (record.py, compare.py, modules.txt, logs, fork.jsonl.gz, head.jsonl.gz).
- Tests: `tests.core.test_noise_aware_verdicts` 16 OK, 14 s (login node, lrun).
- Login-node checks at 3209b752a (all exit 0 except check_naming, fixed in e724cad57): `capability_map.py
  --check`, `check_wiring.py --since FORK`, `skill_scripts.py --check` (after regeneration: line-number shifts only),
  `insert_interpreter_guard.py --check`, `reference_inventory.py --check` (after regeneration; the >24 KB warnings
  predate the package), `measure_entrypoints.py --no-cli`, `check_routing_static.py`, `check_layering.py`,
  `check_instruction_text.py`, `build_applicability_table.py --check`, `check_packaging.py`; `check_naming.py --base
  BASE_COMMIT` found one new finding, the loop variable `new` in the new test (`naming.common.forbidden`), renamed
  (`alias`, `target`); rerun at e724cad57: pass, no new finding (`$HUB/.hepstats/R7c/naming-head2.json`). Lintenv `ruff check core contracts` and mypy (223 files) clean; ruff on propagation_fit.py
  shows only its 4 pre-existing findings (B007 x2, UP037, B904; the removed `import warnings` would otherwise have
  been F401). A3.1 step-7: append-only (CHANGELOG +14, VALIDATION +36, no line removed), signed-off sci-fix entries
  unchanged (none), no path join into a left-out folder; sci-fixes.json unchanged (no wrong output fixed).
- Readers on the login node (lrun, at the 3209b752a tree, `$HUB/.hepstats/R7c/readers-login.txt`): 67 modules
  (every module that names a changed file or `fit_diagnostics`/the engine/`propagation_fit`, outside the replay set,
  plus the whole-tree scanners test_documented_output_claims, test_shipped_links, test_check_layering,
  test_check_packaging_size, test_reference_inventory, test_reference_soft_budget, test_subprocess_timeouts,
  test_pyproject, test_metamorphic, test_intervals_studies, test_routing_static, test_capability_map,
  test_skill_resources, test_check_ownership): 1225 tests, 1 failure, 70 skipped, 2378 s. Left to the campaign:
  test_cli_input_fuzz (717 s) and test_batch_privacy (506 s). The failure:
  `tests.adapters.test_g4sim_digi_assess.WithBinary.test_recommends_g4sim_digi_and_apply_writes_a_plan_digi_jobs_passes`
  (`saving_core_minutes` -0.395, a measured time saving of a hep-computing benchmark on the loaded login node; the
  module reads CHANGELOG, nothing of this package's code); rerun alone with test_noise_aware_verdicts,
  test_handoffs and docs.dev.cr-propagation.test_workflow_check (`readers-login-rerun.txt`): the same test fails
  again (-0.471), the other 63 tests OK; at FORK (a checkout of 65e40205a through a temporary index under TMPDIR,
  `g4sim-assess-fork.txt`) the same test fails too (-0.066; 22 tests, 1 failure): a pre-existing, load-dependent
  failure of the login node, not caused by this package; the campaigns compare it FORK against HEAD on compute
  nodes.
- A4 #8 change (user decision 2026-12-17, code commit 3c335767f; evidence `$HUB/.hepstats/R7c/replay/`,
  `step7-login-undeclared.txt`, `readers-login-undeclared.txt`):
  - replay: the same 17 modules (486 tests) rerun at 3c335767f (`head3.jsonl.gz`, `head3.log`: 486 OK, 24 skipped,
    5176 records) and compared with FORK test by test (`compare_undeclared.py`, `compare-undeclared.txt`;
    `generated_at` masked; exit 0): 147 of 150 tests identical byte for byte. The differences: (i) FORK's one
    emulator fit without the key (`test_without_the_key_an_emulator_is_flagged`, a `run` result with state
    not-declared) is refused at HEAD, in the renamed test `test_without_the_key_an_emulator_is_refused` (a
    `FitRefused` record and a command-line run with exit 1, `emulator-error-undeclared`); (ii) the comparison fits of
    `test_provider_error_enters_the_covariance` and `test_datasets_statement_is_recorded_and_changes_nothing` now
    declare the key, and each equals FORK once the `emulator_error` record and the "not declared" warning are
    removed. No other record differs. No other caller in these modules fits an emulator without the key;
  - tests: dom4 15 + noise-aware 16, 31 OK (62 s, lrun); readers (lrun): test_cli_robustness, both
    test_cli_contract, test_documented_output_claims, test_doc_consistency, test_reference_inventory,
    test_skill_scripts, test_validation_volumes, test_core_stats_guide, test_shipped_links, test_reference_links,
    test_reconstruction_old_recipes, test_capability_map, test_emulator_pbar, test_provider_g3, test_check_layering,
    test_routing_static, test_theory_routing, test_simcal_scripts, test_reference_soft_budget,
    test_noise_aware_verdicts: 259 OK, 1108 s; after the VALIDATION append, test_validation_volumes,
    test_doc_consistency and test_documented_output_claims 27 OK;
  - step-7 login checks at the change (the 12 tools as above, incl. `check_naming.py --base BASE_COMMIT`), all exit
    0, no new naming finding; lintenv ruff core contracts and mypy (223 files) clean; ruff on the three changed
    Python files: only the 4 pre-existing propagation_fit.py findings; CHANGELOG and VALIDATION against FORK remove no
    line; `reference_inventory` and `skill_scripts` regenerated (line shifts). Registries: no tool contract or
    reason vocabulary lists the propagation_fit reasons (they are in its docstring, `core-stats-commands.md`, the
    tests, CHANGELOG and VALIDATION); `MISSING_FILE_ARGS` and `test_reconstruction_old_recipes` need no change (no
    new script, no new contract); hep-theory's `cosmic-ray-propagation.md` sentence ("enters such a fit with its
    error") stays true and is not edited. sci-fixes.json unchanged (a policy change, not a fix of wrong output).
- Step 9 (at 4f7fa13d8): the replay set rerun (`$HUB/.hepstats/R7c/replay/head4.jsonl.gz`, `compare-step9.txt`:
  486 OK, 24 skipped, 5176 records). Against FORK, test by test, with `generated_at` and the run date in
  `provenance.created` masked (the comparison now masks the date because the replays ran on different days), 147 of
  150 tests are identical. The differences are the same three expected ones as at 3c335767f.
  test_noise_aware_verdicts 20 OK and dom4 15 OK (35); doc readers 51 OK; step-7 login checks all exit 0
  (`step7-login-step9.txt`, no new naming finding); ruff core contracts and mypy (223 files) clean; ruff on the changed
  files: only the 4 pre-existing propagation_fit.py findings; CHANGELOG and VALIDATION remove no line against FORK.
- Full checks (Slurm, FORK 65e40205a against HEAD 3c335767f; comparison `$HUB/.hepstats/R7c/cmp_full.py`, output
  `cmp-full.txt` and `cmp-full.json`):
  - static: static-fork-2 and static-head3-18 complete. The same 33 checks run at both, with the same status for
    each: 31 pass, 2 skip (claude-plugin-validate, codex-plugin-load), 0 fail;
  - all modules: FORK is units-fork (c0000 from pilot -6, 38 chunks from full -24) plus units-fork-c29 (c0029 from
    -27). HEAD is units-head3 (c0000 from -20, full -25) plus units-head3-c29 (-29). That is 40 of 40 chunks per side,
    876 modules each, matching the units-all.txt slices chunk by chunk. Every chunk is done in 1 attempt; the longest
    takes 584 s (c0029: 396 s FORK, 343 s HEAD); the largest RSS is 542 MB. FORK 875 OK, 1 failed; HEAD 876 OK. Module by
    module (status, test count, skips), the only difference is `tests.core.test_noise_aware_verdicts`: ImportError at
    FORK (the module is absent there, as expected), 16 OK at HEAD. `test_propagation_fit_dom4` has 15 tests OK at both
    (the refusal test replaces the flagging test). The login-node failure of `test_g4sim_digi_assess` does not occur:
    29 OK at both sides;
  - record scan of all four units campaigns: no NUL byte, no truncated log (every module log has its `Ran` and result
    lines), no font message, one record run per chunk;
  - nodes: FORK c0000 on hpa-wn22, every other chunk on hpa-wn05. The coordinator's drain recheck at 12:51:40Z was
    clean (`sinfo -R` only hp-rtx6kp01; no hpa event since 12-18 00:00), after the last chunk ended at 03:27:25Z;
  - slow tier: slow-head3-22 is complete, 3 tests OK in 37.8 s. The section 7.1 coverage at N = 2200 per arm (seed
    20261216) is 0.6714 with the error and 0.5059 without, inside the band [0.6527, 0.7127] for the arm with the error;
  - sizing check: test_dom11_engines took 14.6 s and 16.8 s in the jobs, not the 256 s assumed, so c0029's 01:30:00 was
    conservative.

- Step 10 full checks (HEAD 4f7fa13d8 against FORK 65e40205a; `cmp_full.py units-head4`, output
  `$HUB/.hepstats/R7c/cmp-full-units-head4.txt` and `cmp-full-units-head4.json`):
  - static-head4: the same 33 checks with the same status as static-fork and static-head3 (31 pass, 2 skip);
  - all modules: units-head4 has 40 of 40 chunks (c0000 from pilot -33, c0001-c0039 from full -36), 876 modules,
    every chunk done in 1 attempt on hpa-wn05; the longest took 408 s (c0029: 282 s) and the largest RSS was
    500 MB. 876 OK. Against FORK (units-fork c0000 + -24 + units-fork-c29), module by module (status, test count,
    skips), the only difference is the expected one: `tests.core.test_noise_aware_verdicts` is an ImportError at
    FORK and 20 OK at HEAD. `test_propagation_fit_dom4` has 15 tests OK at both;
  - record scan: no NUL byte, no truncated log, no font message, one record run per chunk;
  - slow-head4: the same coverage values as slow-head3 (0.6714 with the error, in band; 0.5059 without);
  - drain windows (end + 2 h): static-head4 16:26:31Z, units-head4 pilot 16:36:42Z, slow-head4 16:45:24Z,
    units-head4 full 17:32:58Z (the orchestrator rechecks after 17:33Z).

## Independent review

## Step 0 default tools

## Test timings and optional modules
- New `tests.core.test_noise_aware_verdicts`: 16 tests, 14 s (login node, lrun). No module needs pyhf or ROOT.

## Deferred metamorphic tests
None: R7c is P3, and T1 is integrated.

## Batch runs
Module-list rule (approver item 7): the diff changes `core/stats/fit_diagnostics.py` (its import closure reaches
`likelihood_limits.py`, `applicability.py` and about 270 modules, ruling (a) of 2026-12-08), `core/simcal/engine.py`
(every simcal script and test), `propagation_fit.py`, `core-stats-commands.md`, CHANGELOG, VALIDATION, generated
inventories and two test modules, so the list is ALL test modules, as DOM-4's and R3a's:
`$HUB/.hepstats/R7c/units-all.txt`, 876 modules (every `tests/**/test_*.py` outside fixtures, incl. the new
`tests.core.test_noise_aware_verdicts`, absent at FORK, so an ImportError is expected there; plus
`docs:dev:cr-propagation:test_workflow_check`). Left out, with reasons: the registered profiles' test modules (all
profiles with tests are in `profiles/registry.json`; covered by the static campaigns' `profile-tests:<id>` checks,
user ruling 2026-12-07); `skills/hep-computing/assets/event-display/test_page.py` (a page helper with no test cases).
Same list at FORK and HEAD. Builder `$HUB/.hepstats/tmp/R7c/mklist.py`: per-module time = max(`tools/
module_timings.json`, DOM-5's `tmax.json`, every measured "Ran ... in" of DOM-4's units campaigns, the brief's floors
181 s and 132 s for `test_cli_input_fuzz_scripts_a`/`_b`; missing: 10 s, only for the two new modules), greedy
balance into fixed slices (the job runs items [22 k, 22 k + 22)): 40 chunks of 22 (c0039: 18), each slice 1,240-1,266
s by those times (total about 50,525 s, inflated by the 600 s time-outs that tmax.json records), so the worst slice
x 2.1 = about 2,659 s, under 3,000 s (1.2 x below 1:00:00): 1 CPU / 2000 MB / 01:00:00 (S6 pilot values). c0000,
the pilot, holds `test_propagation_fit_m1` (924 s), the slowest module. Throttle 12; exclude list by
`add_exclude_wn11.sh` (8 nodes). `sinfo -R` at freezing (05:54Z and 06:42Z, again 06:50Z): only hp-rtx6kp01 (Kill task failed, 12-14).
Reserved core-hours (max): static 48 + 48, units 81 + 81, slow 3 = 261 (share 2000).

The first HEAD freeze (at 3209b752a: R7c-static-head-4, R7c-units-head-8, R7c-slow-head-10) is withdrawn: the
step-7 `check_naming` found a forbidden name in the new test, fixed in e724cad57, and the HEAD side was refrozen at
e724cad57 (static-head2, units-head2, slow-head2; same lists and resources). The plain block-5 requests (-1, -3, -5,
-7, -9, -11, -13, -15) are superseded by the `add_exclude_wn11.sh` ones.

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| R7c-static-fork-1 | full | 65e40205a | static-fork | superseded by -2 (exclude list) | | | | | |
| R7c-static-fork-2 | full (check, 8 CPU / 16000 MB / 02:00:00) | 65e40205a | static-fork | submitted; complete | 8492302 | | max 48 | | |
| R7c-static-head-3, -4 | full | 3209b752a | static-head | withdrawn (refrozen at e724cad57) | | | | | |
| R7c-units-fork-5 | pilot | 65e40205a | units-fork | superseded by -6 (exclude list, throttle 12) | | | | | |
| R7c-units-fork-6 | pilot (c0000) | 65e40205a | units-fork | submitted; complete (c0000) | 8492180 | | max 81 (campaign) | | |
| R7c-units-head-7, -8 | pilot | 3209b752a | units-head | withdrawn (refrozen at e724cad57) | | | | | |
| R7c-slow-head-9, -10 | full | 3209b752a | slow-head | withdrawn (refrozen at e724cad57) | | | | | |
| R7c-static-head2-11 | full | e724cad57 | static-head2 | superseded by -12 (exclude list) | | | | | |
| R7c-static-head2-12 | full (check, 8 CPU / 16000 MB / 02:00:00) | e724cad57 | static-head2 | withdrawn, superseded by -18 (A4 #8 code change); never submitted | | | max 48 | | |
| R7c-units-head2-13 | pilot | e724cad57 | units-head2 | superseded by -14 (exclude list, throttle 12) | | | | | |
| R7c-units-head2-14 | pilot (c0000) | e724cad57 | units-head2 | withdrawn, superseded by -20 (A4 #8 code change); never submitted | | | max 81 (campaign) | | |
| R7c-slow-head2-15 | full | e724cad57 | slow-head2 | superseded by -16 (exclude list) | | | | | |
| R7c-slow-head2-16 | full (1 slow module, own pilot: `test_propagation_fit_dom4_coverage` with HEP_SLOW_TESTS=1, now printing its two coverage values) | e724cad57 | slow-head2 | withdrawn, superseded by -22 (A4 #8 code change); never submitted | | | max 3 | | |

A4 #8 refreeze (2026-12-17, user decision; coordinator instruction): the code changed again (3c335767f), so the HEAD
side is refrozen at 3c335767f as static-head3, units-head3 and slow-head3 (same lists, resources, throttle and the
8-node exclude list; `sinfo -R` at 08:03Z: only hp-rtx6kp01, Kill task failed, 12-14). R7c-static-head2-12,
R7c-units-head2-14 and R7c-slow-head2-16 are withdrawn, superseded by -18, -20 and -22, and were never submitted.
The FORK requests R7c-static-fork-2 and R7c-units-fork-6 were approved and are being submitted by the orchestrator;
they stay valid (FORK did not change). Approver notes: `tests.core.test_noise_aware_verdicts` is an expected
ImportError at FORK (the module is absent there; counted in modules_failed of units-fork); it and
`tests.skills.hep_statistics.test_dom11_engines` have no timing entry (the list builder gave them 10 s). Measured
on the login node (lrun): noise-aware about 14 s, dom11_engines 81 s wall with 256 s user time (multi-threaded), so up
to about 256 s on 1 CPU. dom11_engines sits in c0029 (estimate 1,263 s): with 256 s it is about 1,509 s, x 2.1 =
3,169 s, above 3,000 s, so a full request sized before the pilots measure it gives c0029 01:30:00 (or all chunks,
if one time limit is used); the noise-aware module (c0017) adds about 4 s.

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| R7c-static-head3-17 | full | 3c335767f | static-head3 | superseded by -18 (exclude list) | | | | | |
| R7c-static-head3-18 | full (check, 8 CPU / 16000 MB / 02:00:00) | 3c335767f | static-head3 | submitted; complete | 8493400 | | max 48 | | |
| R7c-units-head3-19 | pilot | 3c335767f | units-head3 | superseded by -20 (exclude list, throttle 12) | | | | | |
| R7c-units-head3-20 | pilot (c0000; 1 CPU / 2000 MB / 01:00:00) | 3c335767f | units-head3 | submitted; complete (c0000) | 8493233 | | max 81 (campaign) | | |
| R7c-slow-head3-21 | full | 3c335767f | slow-head3 | superseded by -22 (exclude list) | | | | | |
| R7c-slow-head3-22 | full (1 slow module, `test_propagation_fit_dom4_coverage` with HEP_SLOW_TESTS=1, printing its two coverage values; 1 CPU / 2000 MB / 01:00:00) | 3c335767f | slow-head3 | submitted; complete | 8493484 | | max 3 | | |

Full units requests (2026-12-18). Pilots: R7c-units-fork-6 (c0000, hpa-wn22, 279 s, 134 MB, exit 0) and
R7c-units-head3-20 (c0000, hpa-wn05, 273 s, 155 MB, exit 0), both collected, 22 modules OK each, no NUL byte, every
log with its `Ran` and result lines (`$HUB/.hepstats/R7c/pilotscan.out`); `sinfo -R` shows only hp-rtx6kp01 and
`sacctmgr show event` has no event for hpa-wn22 or hpa-wn05 since 2026-12-17 07:00Z. Sizing by the 2026-12-18 ruling
(`size_full.py`, `size-full.json` in `$HUB/.hepstats/R7c/`): the pilots' own times replace tmax.json for their 22
modules (test_propagation_fit_m1 229 s instead of 924 s); tmax.json for 819 modules; tools/module_timings.json for
21 without a tmax entry; the login measurements for test_dom11_engines (256 s, its user time) and
test_noise_aware_verdicts (14 s); 10 s for 10 modules with no entry (each at most 8.9 s in DOM-4's jobs); fuzz floors
181/132 s. Fixed slices of 22: worst chunk outside c0029 is c0001, 1,284 s x 2.1 = 2,696 s (x 1.2 = 3,235 s, under
3,600 s): 01:00:00. c0029: 1,509 s x 2.1 = 3,169 s: 01:30:00. One campaign config holds one time limit and block 6
refuses a request that has a later one for the same campaign, so c0029 runs in its own campaigns units-fork-c29 and
units-head3-c29 (same commit, list, plan and seed; new run worktrees), and the 38 other chunks run in the existing
units-fork and units-head3 campaigns at their frozen configs.

Incident (2026-12-18, 01:45-01:49Z): my first attempt reran block 5 on the open campaign units-fork. Block 5 rewrote
`units-fork.batch.json` (throttle 40, no exclude list), froze it (reusing bundle file `6a21b028...json`) and wrote
R7c-units-fork-23 (config_hash 55329c53). `add_exclude_wn11.sh` then rewrote the config back to the exclude list
and throttle 12, and started a freeze, which I killed after the coordinator's warning; that left
`units-fork.freeze.json` at 0 bytes. Restored: the config now gives check-config `e4923f7f...` again, the -6 value
in the ledger and approval. I rebuilt `units-fork.freeze.json` from the bundle document of the -6 freeze
(`bundles/6a21b028...-cb2f4510d8c8.json`: bundle 6a21b028, config_hash e4923f7f, 6320 files, the same limits and
scope). verify-bundle 6a21b028 reports identical, with no difference. The bundles directory was not modified; state.json keeps its
collected c0000. R7c-units-fork-23 is withdrawn and is never submitted. units-head3 was not touched. The main full
requests below were written from the existing freezes with the request code of block 5 only, so neither config
nor freeze was rewritten.

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| R7c-units-fork-23 | full | 65e40205a | units-fork | withdrawn (block 5 rerun on the open campaign; see incident); never submitted | | | | | |
| R7c-units-fork-24 | full (38 chunks c0001-c0039 except c0029; 1 CPU / 2000 MB / 01:00:00; throttle 12) | 65e40205a | units-fork | submitted, job 8517308; complete (38 chunks, last end 02:42:06Z) | 8517308 | | max 81 (campaign) | | |
| R7c-units-head3-25 | full (the same 38 chunks; 1 CPU / 2000 MB / 01:00:00; throttle 12) | 3c335767f | units-head3 | submitted, job 8517355; complete (38 chunks, last end 03:04:03Z) | 8517355 | | max 81 (campaign) | | |
| R7c-units-fork-c29-26 | full | 65e40205a | units-fork-c29 | superseded by -27 (exclude list) | | | | | |
| R7c-units-fork-c29-27 | full (c0029; 1 CPU / 2000 MB / 01:30:00; throttle 12) | 65e40205a | units-fork-c29 | submitted, job 8517396; complete (03:16:16Z) | 8517396 | | max 122 (cap), 1.5 for one chunk | | |
| R7c-units-head3-c29-28 | full | 3c335767f | units-head3-c29 | superseded by -29 (exclude list) | | | | | |
| R7c-units-head3-c29-29 | full (c0029; 1 CPU / 2000 MB / 01:30:00; throttle 12) | 3c335767f | units-head3-c29 | submitted, job 8517406; complete (03:27:25Z) | 8517406 | | max 122 (cap), 1.5 for one chunk | | |

All campaigns are complete and compared (Verification, Full checks). Campaigns for the ledger close rows (the
orchestrator writes them):
- evidence (submitted, complete, collected and compared): static-fork, units-fork (including the withdrawn,
  never-submitted request -23), units-fork-c29, static-head3, units-head3, units-head3-c29, slow-head3 (step 7, at
  3c335767f), and static-head4, units-head4, slow-head4 (step 10, at 4f7fa13d8). The units campaigns are subsets of
  the chunks, so they are compared across campaigns and never merged as whole campaigns;
- never submitted (no ledger submission rows; superseded by refreezes): static-head, units-head, slow-head (at
  3209b752a) and static-head2, units-head2, slow-head2 (at e724cad57). Their run worktrees can be removed.

Step 10 (2026-12-18, at the step-9 code commit 4f7fa13d8; `sinfo -R` at 13:55Z: only hp-rtx6kp01). The code changed
in `core/stats/fit_diagnostics.py`, `propagation_fit.py` and two test modules, and no test module was added, so the
module-list rules give the same all-modules list (`units-all.txt`, 876 modules, the same 40 slices). The slow test
reaches `propagation_fit.py` (`_campaign_verdict`, the refusal), so it is rerun. New campaign names, built with
block 5 plus `add_exclude_wn11.sh` (units throttle 12), then check-config. No submitted campaign was touched.

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| R7c-static-head4-30 | full | 4f7fa13d8 | static-head4 | superseded by -31 (exclude list) | | | | | |
| R7c-static-head4-31 | full (check, 8 CPU / 16000 MB / 02:00:00) | 4f7fa13d8 | static-head4 | submitted; complete (7:29, end 14:26:31Z) | 8530896 | | max 48 | | |
| R7c-units-head4-32 | pilot | 4f7fa13d8 | units-head4 | superseded by -33 (exclude list, throttle 12) | | | | | |
| R7c-units-head4-33 | pilot (c0000; 1 CPU / 2000 MB / 01:00:00; throttle 12) | 4f7fa13d8 | units-head4 | submitted; complete (c0000, 3:45, end 14:36:42Z) | 8531127 | | max 81 (campaign) | | |
| R7c-slow-head4-34 | full | 4f7fa13d8 | slow-head4 | superseded by -35 (exclude list) | | | | | |
| R7c-units-head4-36 | full (c0001-c0039, 39 chunks; 1 CPU / 2000 MB / 01:00:00; throttle 12; from the existing freeze) | 4f7fa13d8 | units-head4 | submitted; complete (39 chunks, last end 15:32:58Z) | 8531883 | | max 81 (campaign) | | |
| R7c-slow-head4-35 | full (`test_propagation_fit_dom4_coverage` with HEP_SLOW_TESTS=1; 1 CPU / 2000 MB / 01:00:00) | 4f7fa13d8 | slow-head4 | submitted; complete (0:41, end 14:45:24Z) | 8531295 | | max 3 | | |

Step-10 results so far (`$HUB/.hepstats/R7c/scan-head4.txt`). All three are collected on hpa-wn05 and exited 0. The
scan found no NUL byte, no truncated log and no font message.
- static-head4: the same 33 checks as static-fork and static-head3, with the same status for each (31 pass, 2 skip).
- units-head4 c0000: the same 22 modules as units-fork c0000, all OK, with the same test counts.
- slow-head4: 3 tests OK. The coverage values equal slow-head3's: 0.6714 with the error (in band [0.6527, 0.7127]) and
  0.5059 without. Same seed, same verdict.
Drain-window close times (end + 2 h, ruling of 2026-12-09): static-head4 16:26:31Z, units-head4 c0000 16:36:42Z,
slow-head4 16:45:24Z. At 15:10Z `sinfo -R` showed only hp-rtx6kp01 and there was no hpa-wn05 event since 12-18 00:00.

units-head4 full (R7c-units-head4-36), sized by the 2026-12-18 ruling (`size_head4.py`, `size-head4.json`). All 876
modules now have an own time (the maximum over units-fork, units-fork-c29, units-head3, units-head3-c29 and the
units-head4 pilot), with the fuzz floors as minimums. The worst chunk is c0002: 613.5 s x 2.1 = 1,288 s, far below
3,000 s, so 01:00:00 for all 39 chunks in one request. c0029 is 360 s x 2.1 = 755 s. The request was written by
`b5_request_part.sh` from the existing units-head4 freeze; the config and freeze files are unchanged (mtimes
13:57:10Z and 13:57:14Z, config_hash 9bc5661a).

The units-head4 full request (c0001-c0039) is written only after its pilot completes. It is sized by the 2026-12-18
ruling from this package's own times (the units-head3 and units-fork campaigns), so every chunk is expected to fit
01:00:00. It is compared against FORK's units-fork + units-fork-c29.

The full units requests (c0001-c0039) are written only after the two pilots complete, sized from them (phase-4
lesson of 2026-12-17). Resume file: `$HUB/.hepstats/jobs/R7c/resume.json`.

## Open issues
- Step 9 (review of 2026-12-18, `$HUB/.hepstats/tmp/review-r7c/findings.md`), dispositions:
  - B1 (blocking), fixed: `iterated_verdict(..., surfaces=None)` takes the two response surfaces. `propagation_fit.py`
    `_campaign_verdict` is a thin wrapper that passes the script's `_response_surface` and
    `_response_surface_truncated`, looked up at call time, so `f1c_campaign.py`'s probe (`pool`, `scan`) is called
    again. The alias test no longer lists `_campaign_verdict`. A new test patches each name and checks that it is
    called. CHANGELOG (R7c entry) and this record's Current state check are corrected.
  - S1, fixed: `test_iterated_verdict_kkt_at_a_bound` covers a valid upper bound, a valid lower bound, and a lower bound
    with the minimum inside the box (`kkt_lower_0`). The `for i in []` mutant fails it (checked in-process).
  - S2, fixed: `_check_sigma` makes `noise_edm_threshold`, `noise_steps` and `iterated_verdict` raise ValueError for an
    infinite, NaN or negative sigma_m2lnl; the docstrings state it; tested. The replay is unchanged (Verification).
  - S3, fixed: dom4 has 15 tests (VALIDATION HEPSTATS-R7C-A4-8 and this record).
  - S4, fixed: the job ids are in Batch runs. VALIDATION HEPSTATS-R7C-FULL appends the full-check result and the
    slow-tier values with job id, node and commit.
  - S5, fixed: the status line and the Current state check claim.
  - S6, fixed: the refusal lists every accepted form as JSON, including `{"from": "accuracy-bound", "fraction": 0.1}`
    for emulator-pbar. The dom4 test checks the forms and that each is accepted by `_emulator_error_cfg` as it stands.
  - N3, done: a comment says the script's constants are copies and that patching them has no effect.
  - N4, done: the docstrings name the public functions (`bounded_verdict`, `stencil_offsets`, `response_surface`);
    provenance notes keep the old names.
  - N5, done: one sentence in the CHANGELOG notice on the recorded C2UF fixture (`usine-emulator-family-study.json`,
    provider `emulator`, no `emulator_error`).
  - N6, done: the test module's docstring says the response surfaces are tested there only through their names
    (behaviour: the F1C tests).
  - N7, done (cheap): a property test (threshold monotone and at least EDM_TOL; step factor in NOISE_STEP_RANGE).
  - N1, recorded: the refusal stays in `_run_with_runner` (before the provider starts) and in `apply_emulator_error`.
    Moving it into `run()` after the registry lookup is optional and not done.
  - N2, recorded: the refusal keys on the provider id, as `EMULATOR_PROVIDERS` does at FORK; an emulator registered
    under another id is not refused. A registry-level emulator flag would be a separate change.
  - N8, recorded: the long lines (`core-stats-commands.md` around line 561, `propagation_fit.py` docstring lines 138
    and 141) are within the checks' limits. The capability-matrix `fit_diagnostics` row in `core-stats-commands.md`
    does not mention the noise-aware verdicts; they have their own bullet. Left for a documentation pass.
- A4 #8: DECIDED by the user 2026-12-17, "Refuse from 0.82.0 (Recommended)" (option (b); progress commit fe59f9bd7),
  implemented in 3c335767f: `require_emulator_error` refuses `emulator` and `emulator-pbar` without `emulator_error`
  before the provider starts (exit 1, status `failed`, reason `emulator-error-undeclared`; the draft said status
  `refused`, but the script reports every `FitRefused` as `failed` with its reason, as for `emulator-error-missing`);
  `{"from": "datasets"}` is the declared escape; other providers unchanged; CHANGELOG behaviour-change notice;
  VALIDATION HEPSTATS-R7C-A4-8 appended; the C2UF driver and the 3 dom4 tests changed as drafted. The draft
  (options (a) to (c)) is in this file's history (commit ffe3dc455).
- Not done, recorded: no other engine is switched to the noise-aware rule (it stays opt-in; switching a tool would
  change its verdicts, A4 #8). A calibration of the noise floor's estimator (bias and spread against a known white
  noise over many seeds) would be a study needing a preregistration (A4 #5); not needed for this package, whose code
  is moved unchanged and whose rule was judged in CRPROP-K1/CRFLUX-F1C.
- From DOM-4 (Review 16): resolved here (the verdicts now live in `fit_diagnostics.py`; CLIENTS text updated).
- From DOM-4 (slow-tier coverage values not printed): the test now prints both values (stderr and the assertion
  messages); the slow-tier campaign at HEAD records them (Batch runs).
