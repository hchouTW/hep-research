# DOM-4 Bring propagation global fits into v1

- Spec: Part B §6.8 DOM-4 (phase 4, order 4.1, P3), with §4 R3 (DOM-4 is the second client; R3b accepted together with
  it) and §4 R7 (R7c later generalizes the noise-aware verdicts); A5.2 coordination: preregistration only if
  QUAINT-Vc0 is retried (A4 #5), hep-theory `cosmic-ray-propagation.md` Tool coverage (Q4, pre-approved)
- Branch / FORK: hepstats/dom-4 / 49f2c40a0d01636cfde552c9b0c545a2eccc91de (main after the 0.81.0 release)
- Status: done, ready for merge into integration (steps 8-10 complete: review findings handled, HEAD-side campaigns
  rerun at the review-fix commit 2894edcb0 and compared)

## Current state check
- Search commands (plugin root, docs/dev excluded unless named):
  `grep -n '_engine\|emulator\|ACCURACY' skills/hep-statistics/scripts/propagation_fit.py`;
  `grep -n 'uncertainties' adapters/cr-propagation/assets/*.py`; `grep -n 'RESPONSE_MODELS' -r --include=*.py .`;
  `grep -n 'propagation-global-fits' docs/capability-map.json docs/capability-matrix.md`;
  `grep -n -i 'not implemented\|fit-side' skills/hep-statistics/references/core-stats-commands.md
  skills/hep-theory/references/cosmic-ray-propagation.md`; `grep -n 'D9' docs/validation/*.md docs/dev/cr-propagation/*.md`;
  `grep -n 'F1C-R18' -r .`; `grep -n '"not-converged"\|"failed"' skills/hep-statistics/scripts/propagation_fit.py`.
- Existing implementations found:
  - `core/simcal/engine.py` (R3a): response models (tensor, total-degree, direct), quadratic response-surface helpers,
    `RESPONSE_MODELS` catalogue (incl. `quadratic-response-surface` and `emulator-pbar`); `propagation_fit.py`
    subclasses the response models and aliases `_quad_features`/`_quad_parts`/`_rs_edm` to the engine.
  - `propagation_fit.py`: the F1C campaign verdict (`_campaign_verdict`, whitened coordinates, `verdict_iterations`,
    damped Newton trials, `response_surface`), `optimizer.noise`, fit-side isotopic modulation (G1, lines 54-92 of the
    docstring). A non-converged family is `status: failed`; the run's status is `failed` (exit 1); profile intervals
    and family calibration use converged fits only (run(), "status = ok if all converged else failed").
  - Emulator providers: `adapters/cr-propagation/assets/emulator_provider.py` returns its error as numerical
    uncertainty components (13 principal components fully correlated plus the dropped part); `emulator_pbar_provider.py`
    returns none (`ACCURACY_RULE` 0.1 sigma_data). `propagation_fit.py` never read prediction uncertainties: the
    emulator error entered only if the caller put it into the dataset covariance by hand (as the C2UF emulator study
    did, component `emulator`).
  - D9: `docs/dev/cr-propagation/decisions.md` D9 (development record; source repository only); windows and rule in
    VALIDATION CRPROP-F1 (vol1 line 7464): a family passes when it converged and delta and K10 lie in their windows.
    F1C-R18 (VALIDATION-vol2 line 2289): BIG met, SLIM met, QUAINT-Vc0 failed (not retried).
  - Synthetic noise-model validation of the noise-aware rule: `F1CCampaignVerdict.
    test_f1c3_axis_verdict_fails_whitened_verdict_passes`, `NoiseAwareConvergence` in `test_propagation_fit.py`.
  - Stale sentences: `core-stats-commands.md` line 544 and `cosmic-ray-propagation.md` lines 226-227 ("fit-side
    isotopic path ... not implemented"); the hep-theory F1 paragraph predates F1C.
- Differences from the spec's "Current state": none in substance. The capability-map row is `state: none`, `v1:
  false`. `CrPropagationToolCoverageTests` lives in `tests/skills/test_cli_robustness.py` as stated. The `emulator`
  GP provider is version 1.0.0 (the spec names no version).

## Scope
As specified, narrowed where R3a already did the work: R3a moved the response models and the response-surface helpers
into the engine. DOM-4 adds the missing connection, the emulator error in the likelihood (the correctness condition):
the engine gets the error helpers and catalogues, and `propagation_fit.py` uses them through a new optional
`emulator_error`. The per-family D9 verdict is recorded from F1C-R18 (no USINE run, no retry, so no preregistration
and no A4 #5 question). The two stale sentences are corrected (the hep-theory one under Q4). The capability map stays
`v1: false` (D9 NOT MET), with a note. No contract, schema, vocabulary, CONTRACTS_VERSION or CORE_VERSION change; no
new dependency; `fit_diagnostics.py` and the verdicts are not touched (R7c).

Default behaviour (A4 #8 / Q6): additive only. Without `emulator_error`, every fit computes as before. Fits with
`emulator` or `emulator-pbar` get one new warning and a new `emulator_error` field (`entered: false`). Fits with any
other provider are unchanged. Making the emulator error mandatory (refusing an emulator fit without it) would change
the default behaviour of an existing tool, so it is left as an open issue with a recommendation, not done.

## Design
- `core/simcal/engine.py`:
  - `prediction_error_covariance(uncertainties, bins) -> (cov, names)`: kind `numerical` only; `fully-correlated`
    adds outer(v, v), `uncorrelated` diag(v^2); other kinds skipped; EngineError `emulator-error-input` on a wrong
    length, non-finite value or other correlation.
  - `accuracy_bound_covariance(sigma, fraction)`: diag((f sigma)^2), f in (0, 1].
  - `EMULATOR_ERROR_SOURCES` (provider, accuracy-bound, datasets), `EMULATOR_PROVIDERS` (emulator: provider|datasets;
    emulator-pbar: accuracy-bound|datasets, fraction 0.1 = its ACCURACY_RULE background max, tested), `CLIENTS`
    (simcal; propagation_fit with the engine names it uses and where its verdicts live until R7c).
  - `RESPONSE_MODELS` is unchanged (its test pins the set).
- `propagation_fit.py`: CONFIG_KEYS + `emulator_error` (`{"from": ..., "fraction": f}`; FitInputError, exit 2, on an
  unknown source, a fraction with another source, a missing or out-of-range fraction, an unknown key).
  `apply_emulator_error` runs after the start-point gate, before any fit or break toys: it adds the covariance to each
  dataset (`Dataset.set_covariance`, so fits, profile intervals, toys and posterior all use it; response models read
  the dataset covariance) and records it in the dataset's `cov_info.emulator_error` and the result's
  `emulator_error` (source, provider, entered, rule, per dataset the components and the added sigma per bin). Record
  mode with the start point not cached: "pending" (added on the complete pass). Refusals (exit 1):
  `emulator-error-missing` (source provider and no numerical component), `emulator-error-invalid`.
  Docstring: input block, an "Emulator error" paragraph, exit-code reasons.
- Applicability and ledger: no new applicability declaration (propagation_fit.py has no tool contract; the engine's
  contract covers only its `check` operation, unchanged). The result's `emulator_error` record is the ledger-like item;
  its labels are tested (absent key: warning and `entered: false`).
- Docs: `core-stats-commands.md` (stale sentence corrected; bullets "Emulator error" and "Global propagation fits stay
  outside v1"); hep-theory `cosmic-ray-propagation.md` Tool coverage (stale sentence corrected; one appended paragraph
  on F1C and D9); `docs/capability-map.json` note (map regenerated, table unchanged); CHANGELOG Unreleased;
  VALIDATION HEPSTATS-DOM4-D9; generated `docs/reference-inventory.*` and `tools/skill_scripts.json`.
- D9 verdict per family (rule of CRPROP-F1, evidence F1C-R16 to R18):

  | Family | Converged | delta in window | K10 in window | D9 |
  |---|---|---|---|---|
  | BIG | yes (EDM 1.86e-7 <= 1e-5) | 0.5041 in [0.45, 0.52] | 0.2814 in [0.266, 0.338] | met |
  | SLIM | yes (EDM 6.53e-6 <= 2.27e-5) | 0.5152 in [0.49, 0.53] | 0.2893 in [0.258, 0.304] | met |
  | QUAINT-Vc0 | no (EDM 3.49e-4 after 3 stencils; step-4 round Mahalanobis 0.136 > 0.055, EDM 9.25e-3) | not judged (0.4589) | not judged (0.3232) | not met |

  D9 for all three families: NOT MET. Capability stays outside v1 (gate 4: a recorded NOT MET does not block).

## Verification
- Baseline: the step-2 static check and the targeted modules run as Slurm campaigns at FORK (static-fork, units-fork),
  prepared together with the HEAD campaigns (static-head, units-head), see Batch runs; results compared there.
- Tests: `tests.skills.hep_statistics.test_propagation_fit_dom4` 13 OK, 58 s (lrun, login node): oracle (helpers;
  added sigma against an independent read of the emulator's 14 components, 1e-12; accuracy bound 0.1 sigma_data;
  sigma ratio sqrt(1.01)), coverage (4000 linear-Gaussian toys: nominal only with the error, under C - 0.03 without),
  negatives (EngineError cases, exit 2 configs, emulator-error-missing exit 1), labels (record, warning, unchanged
  output for other providers, non-converged family failed with exit 1 and no interval), capability row v1 false.
- Login-node checks at the code commit (all exit 0): `capability_map.py --check`, `check_wiring.py --since FORK`,
  `skill_scripts.py --check`, `insert_interpreter_guard.py --check`, `reference_inventory.py --check` (after
  regeneration; the >24 KB warnings for core-stats-commands.md and cosmic-ray-propagation.md predate the package:
  183,284 and 25,143 B at FORK), `measure_entrypoints.py --no-cli`, `check_routing_static.py`, `check_layering.py`
  (first run found two `skills/` path strings in engine.py CLIENTS; reworded), `check_instruction_text.py`,
  `check_naming.py --base BASE_COMMIT`, `build_applicability_table.py --check`, `check_packaging.py`; lintenv
  `ruff check core contracts` and mypy clean (ruff on propagation_fit.py reports 4 findings at lines 2918, 4182, 4741,
  all pre-existing, outside CI's ruff scope). A3.1 step-7 append-only (CHANGELOG, VALIDATION) and path-join checks
  pass; sci-fixes.json unchanged (no sci-fix: no wrong output was fixed; the emulator fix is opt-in).
- Readers on the login node before freezing (lrun, at 1b949c350): tests.core.test_simcal_engine, the ten
  test_propagation_fit* modules (incl. _dom4), tests.skills.test_cli_robustness, tests.tools.test_capability_map,
  tests.adapters.test_cr_propagation, tests.skills.test_simcal_scripts, test_core_stats_guide,
  test_documented_output_claims, test_shipped_links, test_doc_consistency, test_reference_links,
  test_reference_soft_budget, test_reference_inventory, test_skill_scripts, test_check_layering,
  tests.routing.test_routing_static, tests.routing.test_theory_routing: 533 tests OK (20 skipped), 1912 s
  (`$HUB/.hepstats/DOM-4/readers-login.txt`).
- Full checks (FORK 49f2c40a0 against HEAD 2614a88d0, Slurm; comparison script `$HUB/.hepstats/tmp/DOM-4/cmp_units.py`):
  - static: the same 33 checks at both, each with the same status (31 pass, 2 skip, 0 fail);
  - all modules: 873 at both (the same list and order), 28 chunks each. FORK 872 OK, 1 failed; HEAD 873 OK. The only
    difference, module by module (status and test count), is `tests.skills.hep_statistics.test_propagation_fit_dom4`:
    ImportError at FORK (the module does not exist there), 13 OK at HEAD. No new failure;
  - content scan of every record file of the four campaigns: no NUL byte, no truncated log (every module log has its
    `Ran` and result lines), no "Failed to find font";
  - nodes: hpa-wn19 for every chunk except one HEAD chunk on hpa-wn18; `sinfo -R` and `sacctmgr show event` for
    wn18/wn19 since 17:00Z show no drain (checked 22:19Z; the last chunks ended 21:02:07Z FORK and 21:22:27Z HEAD, so
    the 2-h window of the 2026-12-09 ruling closes at 23:22Z: the orchestrator rechecks at collection).
- Step 10 (after the review, at 2894edcb0; outputs `$HUB/.hepstats/DOM-4/final`): the login-node checks above
  rerun, all exit 0 (`reference_inventory.py` and `skill_scripts.py` regenerated first; `check_naming.py --base
  BASE_COMMIT` no new finding; ruff on propagation_fit.py still only the 4 pre-existing findings, now at lines 3022,
  4287, 4852); ruff core contracts and mypy clean; CHANGELOG and VALIDATION diffs against FORK remove no line.
  Readers on the login node (lrun), the same list plus `test_propagation_fit_dom4_coverage` (29 modules): 543 tests
  OK, 21 skipped (the extra skip is the slow-tier coverage test), 1651 s (`$HUB/.hepstats/DOM-4/final/
  readers-login.txt`). Campaigns at 2894edcb0: Batch runs, step 10.

Step-10 comparison (`$HUB/.hepstats/tmp/DOM-4/cmp_units2.py`, a copy of cmp_units.py that takes the two sides as
arguments):
- units-final (874 modules, 28 chunks, all OK) against units-head-12 (873 modules). Two modules differ:
  `test_propagation_fit_dom4` (13 to 15 tests, both OK; the review tests) and the new
  `test_propagation_fit_dom4_coverage` (3 tests, OK, slow test skipped in the fast tier). Against units-fork-10, the
  same two modules differ: dom4 has an ImportError at FORK because the module is absent there, and the coverage
  module is new. Every other module has the same status and test count. In the jobs, dom4 took 8.9 s and the
  coverage module 4.3 s.
- The known race between tests.core.test_constant_literals and tests.tools.test_g4sim_digi_packaging_scan did not
  occur: both modules are OK with 3 tests each at FORK, HEAD and final. They sit in different chunks (c0007 and c0027).
- static-final against static-fork-2 and static-head-6: the same 33 checks, each with the same status (31 pass, 2 skip
  for claude-plugin-validate and codex-plugin-load, 0 fail).
- slow-final: the section 7.1 test passed at N = 2200 per arm, seed 20261216. The test asserts the bounds and does not
  print the two coverage values, so the job record does not hold them. The disclosed login probe (0.678, k = 1492) used
  toy seed 5, a different ensemble, so the job cannot reproduce it exactly; both satisfy the band. Appended to
  VALIDATION.
- Scan of every record file of the three final campaigns: no NUL byte and no "Failed to find font". All 874 module
  logs have their `Ran` and result lines.
- Nodes: every job ran on hpa-wn19. At 01:30Z, `sinfo -R` and `sacctmgr show event` since 2026-12-16T23:00 showed no
  drain or event for wn19. The last chunk ended at 01:15:19Z, so the 2-h window of the 2026-12-09 ruling closes at
  03:15:19Z. The orchestrator rechecks at that time.

## Independent review
Fresh-context reviewer, 2026-12-16, at HEAD 374ca21c9 (findings saved verbatim by the orchestrator in
`$HUB/.hepstats/tmp/review-dom4/findings.md`): 2 blocking, 6 should-fix, 10 notes. How each was handled (code and
tests at the review-fix commit; VALIDATION section "HEPSTATS-DOM4-D9 corrections" appended):
- 1 (blocking) `covariance_alternatives` replaced the covariance built by `apply_emulator_error`, so every
  alternative treated the emulator as exact. Fixed: the dataset keeps its emulator covariance (`emulator_cov`, and
  `cov_without_emulator`) and each alternative is `built["total"] + emulator_cov`; the alternatives block records
  `emulator_error_added: true` (absent when no error was added, so other output is unchanged). Test
  `test_propagation_fit_dom4_coverage.test_every_covariance_alternative_keeps_the_emulator_error`: before the fix it
  fails (alternative sigma / nominal 0.894 = 1/sqrt(1.25) at both lengths), after it passes (1 within 1e-4). Every
  other `set_covariance` call site checked: `Dataset.__init__` (the data covariance, before any error);
  `Model.restore_rigidity_remainder` (adds the rigidity-scale remainder before `apply_emulator_error`, so the error is
  added on top of it); `apply_emulator_error` and the new recheck (through `_set_emulator_cov`, which keeps the
  covariance without the error, so a second reading replaces the error instead of adding it twice); the `finally` of
  `covariance_alternatives` (restores the nominal covariance, which holds the error). One related gap predates DOM-4
  and is left as an open issue: an alternative also drops the rigidity-scale remainder (FORK line 4492).
- 2 (blocking) hep-theory in-place correction: RESOLVED by the user's decision of 2026-12-16 to keep it (progress
  Notes, A4 #2). Nothing changed.
- 3 the `provider` error was read at the start point only. Chosen: the preferred fix, re-evaluation at the best fit of
  the first converged family with one refit (`recheck_emulator_error`). Tolerance `EMULATOR_RECHECK_TOLERANCE` 0.10
  `[Proposal]`: the largest relative change of the added sigma over the bins; a 10% change of the added sigma changes
  the total sigma of a bin by at most 10% (less when the data error dominates), below the precision at which a
  covariance is usually known. Above it the covariance is rebuilt at the best fit and every family is fitted once
  more; never a loop. `emulator_error.best_fit_check` records the tolerance, the family, both readings (the entry's
  `start_point.added_sigma` and `added_sigma_best_fit`), the change and the change after the refit, with a warning
  if that is still above the tolerance. Not checked (recorded, with a warning) under fit-side modulation, in record
  mode, or when the evaluation budget is used up. The other families share the covariance of the first converged
  family's best fit (one covariance per dataset). In the oracle fit the change is 0.66 (the reviewer's 2.05-2.94x),
  so the refit runs; after it the change is 3e-7. Tests: `test_provider_error_enters_the_covariance` (refit; the
  added sigma equals an independent read at the truth within 1e-4 and the start-point reading within 1e-12) and
  `test_best_fit_recheck_within_tolerance_keeps_the_start_point` (tolerance patched to 10).
- 4 `statistical-result.json` carried no `emulator_error`. Fixed: `extension.emulator_error` is the record, with
  its own `warnings` (the not-declared warning, recheck warnings); tested for the provider case and the no-key case
  (`entered: false` and the warning downstream; the artifact validates). VALIDATION correction appended.
- 5 the 4000-toy test was tautological. Kept, renamed `test_helper_covariance_whitens_the_error_it_describes` and
  described as a consistency check of the helper, not a coverage claim. New coverage test through propagation_fit.py's
  own toys/interval path (`run_toys`: response model, toy fits, profile delta chi2 of delta, coverage count) with and
  without the error: closed-form provider, `accuracy-bound` fraction 1.0, the toy draw replaced by data noise plus a
  fresh emulator deviation (data covariance x 2), so the truth holds the error and only the fit's covariance differs.
  m = 2 (with: C - delta <= cov <= C + delta; without: cov < C - delta), delta 0.03: N >= 925 by the z-rule and N >=
  2167 by the binomial error <= 0.01 of section 7.1, so N = 2200 per arm. That is about 100 s, over the 60 s fast tier,
  so the acceptance test is slow tier (`HEP_SLOW_TESTS=1`, run as a Slurm job, request in Batch runs); the fast tier
  runs the same path at N = 200 per arm (0.700 with, 0.525 without; asserts the gross separation only, never the
  acceptance). A login probe of the with-error arm at N = 2200 gave 0.678 (k = 1492; not a claim).
- 6 labelled: `EMULATOR_PROVIDERS["emulator-pbar"]` note, `EMULATOR_ERROR_SOURCES["accuracy-bound"]`, the
  propagation_fit.py docstring and core-stats-commands.md now say that 0.1 sigma_data bounds only the background part
  (a maximum), the dark-matter part is bounded by 5% relative, a null-sigma_data observable (the pbar flux) is not
  judged, and accuracy-bound uses a maximum bound as an uncorrelated 1-sigma error, an approximation. The record
  entry of an accuracy-bound dataset carries `approximation`.
- 7 BIG qualifier appended to VALIDATION (converged in 8 judged coordinates, indices 0, 1, 3-8, with V_A held at
  69.14 km/s, index 2, in `r16-BIG-6`); verdict unchanged.
- 8 `emulator-error-invalid` now tested (`test_unusable_component_or_fraction_is_refused_invalid`: a malformed
  component and, past the configuration check, a fraction 2.0; reason asserted, covariance unchanged);
  `test_negative_inputs` asserts `emulator-error-input` for the bad fractions; the accuracy-bound call is wrapped
  (both sources go through `_emulator_cov_of`).
- 9, 10, 13, 14: no action (confirmations: D9 recomputed, no threshold relaxed; output without the key unchanged; an
  emulator fit without the key stays `ok` with a warning, as ruled; doc facts).
- 11 the "wider sigma" assertion is replaced by the Fisher bounds sqrt(1 + l_min) <= ratio <= sqrt(1 + l_max), l the
  eigenvalues of the whitened added covariance (here l_max 3.5e-4, ratio 1.00008, to 1e-5), plus ratio > 1.
- 12 `entered` is now always a boolean (the fit added the error), with `state` (`added`, `not-declared`,
  `stated-by-caller`, `pending`); `from: datasets` gives `entered: false`. `supported_sources` stays advisory and says
  so (`supported_sources_note`); refusing another source would change behaviour (left with the open issue on making
  `emulator_error` mandatory).
- 15 open issue (below): R3's phase-4 closure by a non-simcal client is not evidenced here.
- 16 open issue (below): the F1C campaign verdict stays in propagation_fit.py until R7c.
- 17 resume.json's "largest about 603 s" corrected (c0000 about 1,205 s, as in Batch runs).
- 18 no action (the reviewer's stray empty folder was removed by the reviewer).
- Sci-fix registration: none. The alternatives defect and the other fixes touch only `emulator_error`, which DOM-4
  added and which is not released (Unreleased); no released output was wrong. The pre-existing remainder gap is not
  fixed here (it would be a sci-fix).

## Step 0 default tools

## Test timings and optional modules
- New: `tests.skills.hep_statistics.test_propagation_fit_dom4` 58 s (login node, lrun). No module needs pyhf or ROOT.
- After the review: `test_propagation_fit_dom4` 15 tests, 35-46 s (login node, lrun; setUpClass about 9 s);
  new `tests.skills.hep_statistics.test_propagation_fit_dom4_coverage` 3 tests, 27 s fast tier (the slow-tier test
  skipped), about 100 s more with `HEP_SLOW_TESTS=1` (login probe of one arm at N = 2200: 51 s).

## Deferred metamorphic tests
None: DOM-4 is P3, and T1 is integrated.

## Batch runs
Module-list rule (approver item 7): the diff changes `propagation_fit.py` and `core/simcal/engine.py` (imported by
every simcal script and their tests), `docs/capability-map.json` (routing and capability tests), CHANGELOG, VALIDATION,
two references and generated inventories (whole-tree scanners, VALIDATION and CHANGELOG readers), so the list is ALL
test modules, as R3a's: `$HUB/.hepstats/DOM-4/units-all.txt`, 873 modules (every `tests/**/test_*.py`, incl. the new
`tests.skills.hep_statistics.test_propagation_fit_dom4`, absent at FORK; plus `docs:dev:cr-propagation:
test_workflow_check`). Left out, with reasons: the registered profiles' test modules (all profiles with tests are in
`profiles/registry.json`, incl. cr-positron-phenomenology 0.1.1; covered by the static campaigns' `profile-tests:<id>`
checks, user ruling 2026-12-07); `skills/hep-computing/assets/event-display/test_page.py` (a page helper with no test
cases; reads no changed file). Same list at FORK and HEAD; chunks of 32 balanced by `tools/module_timings.json`
(missing timing taken as 10 s; script `$HUB/.hepstats/tmp/DOM-4/mklist.py`): 28 chunks (estimates per chunk below), total
about 14,765 s of CI time; throttle 12; 1 CPU / 2000 MB / 01:00:00 (S6 pilot). Exclude list by
`add_exclude_wn11.sh`; `sinfo -R` at freezing: hpa-wn05, wn17 (12-16 morning) and wn10 (17:14Z) drained
ceph_write_problem, wn10 already excluded. Reserved core-hours (max): static 48 + 48, units 57 + 57 = 210 for this
package (share 2000).

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-4-static-fork-1 | full | 49f2c40a0 | static-fork | superseded by -2 (exclude list) | | | | | |
| DOM-4-static-fork-2 | full | 49f2c40a0 | static-fork | submitted by the orchestrator | 8451157 | COMPLETED on hpa-wn19, ended 18:17:47Z, 491 s, MaxRSS 1934 MB | max 48 | c0000 | 33 checks: 31 pass, 2 skip (claude-plugin-validate, codex-plugin-load), 0 fail; scan clean |
| DOM-4-units-fork-3 | pilot | 49f2c40a0 | units-fork | superseded by -4 (exclude list, throttle 12) | | | | | |
| DOM-4-units-fork-4 | pilot (c0000) | 49f2c40a0 | units-fork | submitted by the orchestrator | 8451709 | COMPLETED on hpa-wn19, 36 s, 71 MB | max 57 (campaign) | c0000 | 32/32 modules OK |
| DOM-4-static-head-5 | full | 2614a88d0 | static-head | superseded by -6 (exclude list) | | | | | |
| DOM-4-static-head-6 | full | 2614a88d0 | static-head | submitted by the orchestrator | 8452016 | COMPLETED on hpa-wn19, ended 18:37:34Z, 417 s, MaxRSS 1971 MB | max 48 | c0000 | 31 pass, 2 skip, 0 fail: every check equal to FORK; scan clean |
| DOM-4-units-head-7 | pilot | 2614a88d0 | units-head | superseded by -8 (exclude list, throttle 12) | | | | | |
| DOM-4-units-head-8 | pilot (c0000) | 2614a88d0 | units-head | submitted by the orchestrator | 8452528 | COMPLETED on hpa-wn19, 33 s, 60 MB | max 57 (campaign) | c0000 | 32/32 modules OK, equal to FORK |
| DOM-4-units-fork-9 | full (c0001-c0027) | 49f2c40a0 | units-fork | superseded by -10 (exclude list) | | | | | |
| DOM-4-units-fork-10 | full (c0001-c0027) | 49f2c40a0 | units-fork | submitted by the orchestrator | 8459768 | 27 COMPLETED on hpa-wn19, 11-486 s, MaxRSS 397 MB, last end 21:02:07Z | max 57 (campaign) | 28/28 | 872 OK, 1 failed (test_propagation_fit_dom4 absent at FORK); scan clean |
| DOM-4-units-head-11 | full (c0001-c0027) | 2614a88d0 | units-head | superseded by -12 (exclude list) | | | | | |
| DOM-4-units-head-12 | full (c0001-c0027) | 2614a88d0 | units-head | submitted by the orchestrator | 8460875 | 27 COMPLETED (26 hpa-wn19, 1 hpa-wn18), 17-484 s, MaxRSS 493 MB, last end 21:22:27Z | max 57 (campaign) | 28/28 | 873 OK, equal to FORK except the new module; scan clean |

Static comparison (step 2 / step 7): the check-run records of both commits list the same 33 checks with the same
status each (31 pass, the two plugin-load checks skip, none fails); hpa-wn19 had no drain event (`sinfo -R` at
collection: wn05, wn17, wn10 only); NUL/truncation/font scan of every record file clean.
Full units requests (c0001-c0027, same config hash and bundle as the pilots): RES 1 CPU / 2000 MB / 01:00:00, the S6
pilot values. Correction (approver finding): the sizing text first said "521-603 s, largest c0000/c0001 at 603 s",
taken from `units-all.estimates.json`, whose per-bin sums do not match the 32-module slices the job runs (the balancing
filled bins unevenly before concatenation). Summed over the actual slices of `units-all.txt` with
`tools/module_timings.json`: c0000 about 1,205 s (it holds test_partial_pooling and test_unfolding_coverage_gate),
c0001 about 522 s, c0002-c0026 about 521-522 s, c0027 (9 modules) about 2 s. At the login node's factor of about 2.1
the largest, c0000, would be about 2,500 s, still under the 3,600 s limit; c0000 was the pilot. Actual elapsed: pilots
c0000 36 s (FORK) and 33 s (HEAD); full chunks c0001-c0027 11-486 s (FORK, job 8459768) and 17-484 s (HEAD, job
8460875), MaxRSS 397 / 493 MB (2000 MB limit), 0 quarantined. Resume file:
`$HUB/.hepstats/jobs/DOM-4/resume.json`.

Step 10 (after the review, at the review-fix commit 2894edcb0; outputs under `$HUB/.hepstats/DOM-4/final`). The FORK
campaigns (static-fork-2, units-fork-10) stay valid; the HEAD side runs again. Same placement: static check job,
all-modules list, and a slow-tier job for the new section 7.1 coverage test. List: `$HUB/.hepstats/DOM-4/
units-final.txt`, 874 modules (units-all plus `tests.skills.hep_statistics.test_propagation_fit_dom4_coverage`, in
chunk c0019; same builder): 28 chunks, slices c0000 about 1,205 s, c0001-c0026 about 521-522 s, c0027 about 3 s
(summed over the actual 32-module slices), total about 14,775 s; throttle 12; exclude list by `add_exclude_wn11.sh`.
The plain block-5 requests (-13, -15, -17, -19, -21) are superseded by the exclude-list ones. Approver result
(2026-12-17): -14 and -16 approved and submitted. -18 is refused by block 6 and -20 is rejected because the full
request was written before its pilot ran; the new pilot -22 replaces both. The full request c0001-c0027 is written
only after -22 completes, sized from it, and approved separately. The login-node probe of the with-error arm at
N = 2200 (0.678, k = 1492), run before the module was committed, is disclosed here; when slow-final-16 is collected,
the record states whether the job reproduces it. Full request -24, sized from the pilot -22: 1 CPU / 2000 MB / 01:00:00. Time: the worst of
c0001-c0027 is about 522 s by `tools/module_timings.json`, about 1,100 s at the 2.1x node factor (the units-head
full run took 17-484 s), so 01:00:00 leaves a margin of more than 3x. Memory: the pilot MaxRSS was 62 MB, and the
units-head full maximum 493 MB, under the S6 2000 MB, which is kept. At 00:33Z `sinfo -R` showed no drain on hpa-wn19
(drained: wn05, wn10 and wn17, ceph_write_problem, and hp-rtx6kp01). Reserved core-hours (max):
48 + 3 + 57 = 108.

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-4-static-final-13 | full | 2894edcb0 | static-final | superseded by -14 (exclude list) | | | | | |
| DOM-4-static-final-14 | full | 2894edcb0 | static-final | approved, submitted by the orchestrator | 8473077 | COMPLETED on hpa-wn19, 437 s, MaxRSS 1835 MB, ended 00:37:02Z | max 48 | c0000 | 33 checks: 31 pass, 2 skip, 0 fail, each check the same status as static-fork-2 and static-head-6; scan clean |
| DOM-4-slow-final-15 | full (1 slow module, own pilot) | 2894edcb0 | slow-final | superseded by -16 (exclude list) | | | | | |
| DOM-4-slow-final-16 | full (1 slow module, own pilot) | 2894edcb0 | slow-final | approved, submitted by the orchestrator | 8471733 | COMPLETED on hpa-wn19, 52 s, MaxRSS 109 MB, ended 00:09:28Z | max 3 | c0000 | 3 tests OK, none skipped (the section 7.1 coverage test ran and passed), 36 s; scan clean |
| DOM-4-units-final-17 | pilot (c0000) | 2894edcb0 | units-final | superseded by -18 (exclude list, throttle 12) | | | | | |
| DOM-4-units-final-18 | pilot (c0000) | 2894edcb0 | units-final | superseded by -22 (approved, but block 6 refuses it: the later requests -19 and -20 exist for the campaign) | | | max 57 (campaign) | | |
| DOM-4-units-final-19 | full (c0001-c0027) | 2894edcb0 | units-final | superseded by -20 (exclude list) | | | | | |
| DOM-4-units-final-20 | full (c0001-c0027) | 2894edcb0 | units-final | rejected (a full request is sized from a completed pilot; it was written before the pilot ran); superseded | | | | | |
| DOM-4-units-final-21 | pilot (c0000) | 2894edcb0 | units-final | superseded by -22 (exclude list, throttle 12) | | | | | |
| DOM-4-units-final-22 | pilot (c0000) | 2894edcb0 | units-final | submitted by the orchestrator (config hash 059b72694a9d and bundle 83dd2a99b2ba, the same as -18) | 8472892 | COMPLETED on hpa-wn19, 47 s, MaxRSS 62 MB, exit 0 | max 57 (campaign) | c0000 | 32/32 modules OK; every log has its Ran line; no NUL, no font error |
| DOM-4-units-final-23 | full (c0001-c0027) | 2894edcb0 | units-final | superseded by -24 (exclude list, throttle 12) | | | | | |
| DOM-4-units-final-24 | full (c0001-c0027), the last request of units-final | 2894edcb0 | units-final | submitted by the orchestrator (same config hash 059b72694a9d and bundle 83dd2a99b2ba) | 8474995 | 27 COMPLETED on hpa-wn19, 12-628 s, MaxRSS up to 615 MB, last end 01:15:19Z | (in the 57 above) | 28/28 with the pilot | 874 OK; scan clean |

## Open issues
- The slow-tier coverage test asserts its bounds but does not print the two coverage values, so the job record does not
  hold them. Recommendation: have the test report them (for example in the assertion message), in a later package or
  in R7c; no change is needed for the acceptance itself.
- The 2-h drain window for hpa-wn19 closes at 03:15:19Z on 2026-12-17; the orchestrator rechecks it.
- (Review 15) R3's phase-4 closure needs evidence that a client other than the simcal scripts uses the engine; DOM-4
  adds `CLIENTS["propagation_fit"]` and the use (tested: every listed name is reached through `_engine.`), but the
  R3 closure itself is the orchestrator's (R3b with DOM-4) and is not claimed here.
- (Review 16) The noise-aware newton_fit verdict and the F1C campaign verdict stay in propagation_fit.py; R7c
  generalizes them into `core/stats/fit_diagnostics.py`.
- (Found in the review of finding 1, predates DOM-4) `covariance_alternatives` also drops the rigidity-scale remainder
  added by `restore_rigidity_remainder` (FORK line 4492): an alternative built from the record's source model replaces
  the whole covariance. Fixing it changes released output (a sci-fix). Recommendation: register and fix in a FIX
  package, adding the remainder to every alternative as the emulator error now is.
- Orchestrator rulings 2026-12-16 (progress Notes 39bb5262b, standing "auto continue with your recommendation"):
  (1) `emulator_error` stays optional (making it mandatory for emulator providers changes a default, A4 #8); open item,
  to be proposed with R7c with a CHANGELOG notice. (2) No QUAINT-Vc0 retry in phase 4, so no prereg (A4 #5 not
  triggered); the gate accepts the recorded D9 NOT MET (A6.2). (3) The in-place correction of the stale sentence in
  hep-theory cosmic-ray-propagation.md Tool coverage is accepted under Q4 (it states this skill's own tool coverage).
- (Recommendation, not blocking) Make `emulator_error` mandatory for the providers of `EMULATOR_PROVIDERS`, i.e.
  refuse an emulator fit without it (exit 1, `emulator-error-undeclared`). That changes the default behaviour of an
  existing tool (A4 #8), beyond Q6's additive outline, so it is not done here. Options: (a) keep the additive warning
  (current); (b) refuse from the next minor release with a CHANGELOG notice. Recommendation: (b), together with R7c.
- QUAINT-Vc0 retry: not requested; it needs a rule registered before any USINE result and the user's confirmation
  (A4 #5). Recommendation: no retry in phase 4; D9 stays NOT MET and the capability outside v1.
