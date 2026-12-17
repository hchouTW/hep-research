# DOM-3 State-space time series

- Spec: Part B §6.8 DOM-3 (A5.2 row 4.1, P3; dependency R1, merged); rules: §2, §3.1-§3.8 (applicability, ledger,
  guards, vocabularies; §3.5 Davies), §4 R1 (agreement and approximation rules), §5, §7.1-§7.4, §8
- Branch / FORK: hepstats/dom-3 / bf9f6f7c68d79d196e0c4d833dc76b6482bf5e96 (main 0.81.0 plus PR #483)
- Status: done, ready to merge (steps 8 and 9 done at b5f00c25d; step 10 collected: static-head2, batch-privacy-head2
  and units-head3 agree with the FORK side; drain windows close 17:50-17:52Z on 2026-12-17)

## Current state check
- Search commands (worktree at FORK): `rg -l -i 'kalman|state[-_ ]space|local[-_ ]level|ljung'` over the plugin
  (docs/dev, CHANGELOG, VALIDATION excluded), then the hits read: `core/stats/change_point.py` (`weighted_fit`
  constant and linear), `skills/hep-statistics/scripts/periodicity_scan.py` (`_null`, `_surrogate`: the AR(1) and
  OU red-noise nulls), `skills/hep-statistics/scripts/modulation_series_fit.py` (`residual_acf`, Ljung-Box with
  lags min(10, max(1, n // 4)) and df = lags), `skills/hep-statistics/scripts/build_covariance.py` (`series`,
  source `exp-time`), `references/time-series-inference.md` (24572 B, 4 B under the soft budget), the Kalman track
  fits of hep-detector (tracking only).
- Findings, matching the spec's "Current state": no time-series state-space model, filter or smoother exists; the
  noise models, the change-point fits and the Ljung-Box test exist as listed. No other package has a state-space tool
  in progress.

## Scope
- As specified: `state_space.py` with linear Gaussian state-space models (level, local linear trend, AR(1) or OU,
  irregular), Kalman filtering and smoothing for flux evolution and trend decomposition, the residual whiteness
  condition, the Gaussian-error condition and the toy-calibrated zero-variance test.
- Reuse is by equality tests, not by moving code (R5b not triggered): the OU likelihood equals the `build_covariance.py`
  exp-time covariance, the AR(1)/OU recursions equal `periodicity_scan._surrogate`, the Ljung-Box statistic equals
  `modulation_series_fit.py`'s, the zero-noise limit equals `change_point.weighted_fit`. Nothing in another skill is
  changed.
- The new detail is in a new reference `references/state-space-models.md`; `time-series-inference.md` gets one clause
  in its status line (now 24682 B, 106 B over the 24 KB soft budget, which warns only; the spec notes it warns).

## Design
- Files: `skills/hep-statistics/scripts/state_space.py` (standard library), `contracts/tool_contracts/state_space.json`
  (1.2.0, operations `smooth` (method state-space-smooth) and `test` (state-space-test)), regenerated
  `core/stats/applicability_table.json`, reference `skills/hep-statistics/references/state-space-models.md`, tests
  `tests/skills/hep_statistics/test_state_space.py` and `test_state_space_study.py`, study
  `docs/dev/hep-statistics-plan/studies/DOM-3/state_space_calibration.py` with `state_space_calibration.prereg.json`;
  registrations (CHANGELOG Unreleased, LATER_CONTRACTS, MISSING_FILE_ARGS, skill_scripts.json, capability matrix rows
  (capability and two applicability rows) and map (`time-series`: state tool, item DOM-3), README (sixty-seven helpers,
  twenty-five references), skill-scripts.md, core-stats-commands.md section 42, reference inventory).
- Merge collisions: DOM-2, DOM-6 and TST-4 also add a section 42 to core-stats-commands.md and set the README helper
  count to sixty-seven (and DOM-2 the reference count); the final section number and counts are set at merge.
- Filter: augmented Kalman filter (de Jong 1991) with an exact diffuse start for the level and slope; diffuse NLL
  ½[(n - d) log 2π + Σ log F + Σ v²/F - sᵀS⁻¹s + log|S|] (the restricted likelihood); `initial: fixed` drops log|S|
  (profile likelihood, initial state as ML parameters). A scalar fast path for one-state models (identical results,
  about 18x faster). Smoother: Durbin-Koopman backward recursion on the augmented filter, Var = P - PNP + G S⁻¹ Gᵀ,
  so the smoothed variances include the initial-state uncertainty. Slope: continuous-time integrated random walk.
- Hyperparameters: every subset of free variances at 0 is a candidate; the others are fitted by
  `fit_diagnostics.newton_fit` in log/atanh coordinates from two starts; the lowest NLL wins (ties within 1e-8 go to
  more zeros, so no argmax over rounding); a candidate with zeros must pass `fit_diagnostics.boundary_minimum` in
  scaled natural coordinates (CI lesson (1) of PR #481).
- Test: LR = 2(NLL₀ - NLL₁), every other free hyperparameter refitted under both; the p-value is always from plug-in
  toys of the null fit (`model_spec.from_callable` opaque model with a plug-in generator; toy j from
  `toy_seed(seed, j)`), failed toy fits counted as exceeding; the pile-up fraction of the toys is reported; the
  chi-bar-square reference is reported (never used) only for a stationary component with fixed dynamics; with phi or
  tau free a Davies note is given instead. Caps: 20000 points (validated range, `--allow-outside-validated-range`),
  10000 toys (refuse, kind partitioning).
- Conditions (contract): times-ordered rejects; measurement-errors-independent (max off-diagonal correlation of a
  given covariance above 0.05) and gaussian-measurement-errors (given counts below 20) refuse; boundary-minimum and
  fit-converged fail; variance-on-boundary and hyperparameters-known warn; residual-whiteness warns below p = 0.01
  with the p-value in the ledger; residual-whiteness-strict fails only above a threshold declared in advance (default
  0, overridable); `test` also boundary-null-calibrated (calibrate, calibration input toys; without `--toys`:
  incomplete) and toy-fits-converged (fail above 1%). Shared: davies `applies: false` in both (the p-value is never
  asymptotic), ensemble-consistency applies to `test`, flip-flopping false. Thresholds `[Proposal]`.
- Design deviations (recorded for review): (1) gaussian-measurement-errors refuses instead of the spec's `route` to a
  non-Gaussian state-space method: no such method is shipped, and `tool_contract.py` forbids a `route_to` naming a
  missing operation (as DOM-2's deviation (1)); (2) the measurement covariance is used only for the independence check
  (correlated errors are refused, not filtered); (3) the per-period φ validation uses a synthetic per-period series,
  because `examples/modulation-series-fit` has no committed per-period outputs; (4) without counts or a covariance the
  two measurement conditions are `not-checked` ledger items, which leave the publication gate unresolved.

## Verification
- Baseline: static and units campaigns at FORK (below, `## Batch runs`), prepared with the HEAD ones.
- Tests (`tests/skills/hep_statistics/test_state_space.py`, 27 tests, about 9 s with lrun on the login node):
  analytic local level (steady-state predicted variance (q + sqrt(q² + 4q))/2 σ², gain, interior smoothed variance
  σ² sqrt(q/(q + 4)), smoothing weights (1 - θ)/(1 + θ) θ^|j|, the zero-noise limit equal to `change_point.weighted_fit`
  constant and linear, the infinite-noise limit, the CLI standard deviation); a dense oracle (REML likelihood and
  kriged signal for 5 component configurations, diffuse and fixed, within 1e-8; the scalar path equal); reused models
  (OU NLL = `build_covariance.py` exp-time; OU/AR(1) recursion = `periodicity_scan._surrogate`; OU with long tau =
  local level; Ljung-Box = `modulation_series_fit.py`); a per-period φ series; known-variance coverage (400 toys,
  seeds 9000-9399, outside the study stream); negatives (unordered times, malformed inputs, correlated covariance and
  low counts refused, test without toys incomplete, toy cap, seed checks, non-white residuals warned and failed under
  a declared strict threshold, a zero variance on its bound); the zero-variance test (random walk p = 1/20 at 19
  toys, reproducible, estimate at zero p = 1, chi-bar-square reference for AR(1) with fixed φ, Davies note with φ
  free); labels and ledger (artifact and gate, declarations equal the contract, --help and runs without NumPy).
- Study test (`test_state_space_study.py`, 4 tests, about 7 s): seed 999/998 runs with 9 inner toys, partition
  independence, verdict on synthetic counts (pass, fail on coverage, size and pile-up, inconclusive on missing or
  failed runs, reported rows never change it), required keys, the committed preregistration's derivations.
- Static checks on the login node: ruff (new files, core, contracts) clean; mypy (222 files) no issues; check_naming
  `--base BASE_COMMIT`: 7 new findings at c24c33d5f (forbidden `data` twice in the study script; vocabulary `SS`, `sd`,
  `ou`, `ar` in test names), renamed in 0f4c8a8d1 (the preregistration's code_commit updated in f3d7f782e, disclosed in it); rerun at f3d7f782e: pass, no new findings; check_wiring `--since FORK` no findings;
  check_layering, check_instruction_text, measure_entrypoints `--no-cli`, check_routing_static ok;
  `build_applicability_table --check`, `capability_map --check`, `skill_scripts --check` ok; `reference_inventory`
  status ok (warnings only, among them time-series-inference.md 24682 B); `tool_contract.py` on the new contract
  pass; `insert_interpreter_guard --check` ok; no removed lines against FORK in CHANGELOG.md, VALIDATION.md or
  docs/dev; no path joins by string in the new files.
- Readers on the login node (lrun, before the freeze): the 39 class-1 modules of the list at c24c33d5f: 588 tests OK (37 skipped), 1058 s (`$HUB/.hepstats/DOM-3/login-readers.txt`); after the renames `test_state_space` and `test_state_space_study` 31 tests OK.
- Targeted modules (brief rule, `$HUB/.hepstats/T2/modlist2.py` copied to `$HUB/.hepstats/DOM-3/`, FORK..HEAD, old
  list UNC-4's `valreaders.list`, fixed list `$HUB/.hepstats/T2/fixed.list`): 773 modules (`modlist2.tsv`: class1
  39, class2 684 (including the closures of applicability.py, as the table was regenerated, and
  `tests.core.test_intervals_studies`), class3 glob 33, iterates-skills 4, fixed 4, help-runner 9).
  `tests.adapters.test_batch_privacy` runs alone (batch-privacy campaigns): units-head 772, units-fork 770 (without
  the two new modules). 175 excluded (`modlist2.excluded.tsv`, the same set as DOM-2's): 68 registered-profile tests
  (the static campaigns' profile-tests check) and 107 "no edge"; every excluded module grepped for the changed file
  names (state_space, time-series-inference, core-stats-commands, skill-scripts, capability-matrix,
  reference-inventory): no hit. The renames of 0f4c8a8d1 touch only files already in the diff, so the list at
  f3d7f782e is the same. Chunks: `order_max.py` (DOM-2's, per-module MAX table `tmax.json`, new modules 30 s), 34
  chunks of 23 with at most one module over 300 s per chunk; worst estimated chunk 1436 s (head) and 1434 s (fork),
  3016 s with the 2.1x node factor, below the 1-h limit.

## Independent review
- Step 8 (fresh-context reviewer, 2026-12-17; findings `$HUB/.hepstats/tmp/review-dom3/findings.md`, scripts
  `review-dom3/scripts/`): 1 blocking, 4 should-fix, 12 notes; the study verdict PASS confirmed independently (40
  chunks re-sum to the merged file, the verdict rerun byte-identical). Step 9 dispositions (orchestrator instructions
  2026-12-17):
- Blocking 1 (no test makes fit-converged, boundary-minimum or toy-fits-converged fail): fixed. `FailurePaths` in
  `test_state_space.py`: a non-converged fit (smooth and test), a boundary check that fails, and every third toy fit
  failing; each asserts exit 1, status failed and the ledger item (result fail, action none: the applicability
  vocabulary gives action none for on_fail fail).
- Should-fix 2 (two fit starts; item 1416 failed on a bimodal likelihood): fixed. `fit` starts at 1e-3, 0.1 and 1 times
  the data scale (`FIRST_STARTS`) and, when the chosen zero variance fails its boundary check, refits every candidate
  from four more starts (`RESTART_STARTS`) and repeats the choice once (`restarted` in the fit record). Regression test
  with item 1416's series (rounded to 1e-12): the global minimum q = 6.965e-4, NLL 161.4851, LR 0.1558; the restart
  alone (with the old two starts) also finds it.
  - Effect on evidence (login node, lrun; `$HUB/.hepstats/DOM-3/outer/`): the study's outer fits (no inner toys) of 400
    items (item 1416, all of chunk c0014 (items 1400-1499) and every 13th item elsewhere, 300 items) in all
    configurations (A and B diffuse fits, the H0 likelihood ratio, the fixed-initial fit, the AR(1) likelihood ratio:
    2000 fits) with the code before (f3d7f782e's tool) and after: every fit that converged before gives the same
    convergence, estimate, NLL, statistic and at-zero flag within 1e-6 relative (0 changed, 0 newly failed); the one
    failure (item 1416, H0) now converges (LR 0.1558, not at zero). In the study this item counted as a rejection in
    S1 and as not at zero in P1; P1 is unchanged, and S1 can only lose a rejection (204 -> 203 or 204; no inner toys
    were run, no verdict recomputed). No previously converged outcome changed, so the study stands at its code.
  - Inner failures (out of stream, seed 777, 15000 white-noise series, T = 100): the code before fails 1 likelihood
    ratio (series 13063, 6.7e-5); the code after converges on it and fails none of the 15000 (671 s against 455 s: the extra start costs about 1.5x). The fix therefore removes the
    observed failure mode; the study's 111 inner failures were not rerun.
- Should-fix 1 (the study does not apply the CLI rule toy-fits-converged): accepted as argued by the reviewer and
  ruled by the orchestrator (expected about 1.6 affected items against a margin of 23 rejections), no rerun. Recorded
  as a deviation: the study's size rows use the toy p-value with failed inner fits counted as exceeding, not the
  command line's toy-fits-converged rule. The study script's docstring (lines 9-10, "exactly as the command line") is
  corrected (docstring only, no code; a change after the preregistration, recorded here).
- Should-fix 3 (a failed run still prints p_value): fixed. When the run is failed after toy-fits-converged, `p_value`
  is null and the computed value is kept as `p_value_not_a_result`; tested in `FailurePaths`; command reference updated.
- Should-fix 4 (the docs said the spec's AR(1) setting cannot be identified): fixed. VALIDATION.md "HEPSTATS-DOM3
  correction" (appended) and `state-space-models.md` state the setting the reviewer identified (constant mean by ML,
  `initial: fixed`, known errors: 0.5955 / 0.0321; noise variance free: 0.590 / 0.0337) beside the study's zero-mean
  figures.
- Notes:
  - 1, 2, 10, 11, 12 (correctness confirmations, reuse by equality tests, scope and append-only checks): no action.
  - 3 (cite the undercoverage in the hyperparameters-known warning): fixed; the message cites 0.927 at nominal 0.95
    and 0.657 at 0.683 (q = 0.1, T = 100, unit errors).
  - 4 (phi or tau of a zero-variance component reported as its start value): fixed; estimate null with `identified`
    false (tested).
  - 5 (capability-map time-series row changed from documentation to tool in place): kept. The capability map is a
    plugin-level registry, not another skill's file, and the `time-series` row is owned by hep-statistics; DOM-3 adds a
    tool to that capability (item DOM-3), so the state follows the owner's evidence (orchestrator ruling 2026-12-17).
  - 6 (the preregistration's code_commit edited after its commit, c24c33d5f -> f3d7f782e): recorded as a deviation
    from A9.6 ("a preregistration is never edited"); the edit preceded every run on the study seeds, was disclosed in
    the file and was approved with the file (Notes 03bfe9212).
  - 7 (time-series-inference.md 106 B over the soft budget): accepted; warning only, the spec foresaw it.
  - 8 (gaussian-measurement-errors refuses instead of routing): accepted; recorded design deviation (1).
  - 9 (speed: about 2.5 s per likelihood ratio at n = 60 in the reviewer's setting; the 20000-point range not
    exercised): recorded as an open issue; the cap stays as the validated-range bound, and the fit now uses up to
    three starts (more on a restart), so the test operation is slower than before.

## Test timings and optional modules
- `tests.skills.hep_statistics.test_state_space` about 9 s and `test_state_space_study` about 7 s (login node, lrun);
  neither needs NumPy, SciPy, pyhf or ROOT. Not added to `tools/module_timings.json` or `tools/optional_modules.json`.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-3-static-fork-2 | full | bf9f6f7c6 | static-fork (check, static layout; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config a26641e4f700, bundle a4dff2cdab1b; cap 48 core-hours | submitted (approved) | 8474608 | COMPLETED 0:0, 6:59, MaxRSS 2.37 GB, hpa-wn19, end 2026-12-17T01:01:18Z | 0.93 | 1 of 1 | 31 pass, 0 fail, 2 skip |
| DOM-3-static-head-4 | full | f3d7f782e | static-head (same); 8-node exclusion (add_exclude_wn11); config 31c115dee062, bundle 1fc05038a2ba; cap 48 core-hours | submitted (approved) | 8476510 | COMPLETED 0:0, 7:39, MaxRSS 2.33 GB, hpa-wn19, end 01:31:42Z | 1.02 | 1 of 1 | 31 pass, 0 fail, 2 skip; every check equal to FORK |
| DOM-3-batch-privacy-fork-10 | pilot (single chunk, own pilot) | bf9f6f7c6 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion (add_exclude_wn11); config 83bc183865e2, bundle c4d2d6fe1d75; cap 3 core-hours | submitted (approved) | 8477953 | COMPLETED 0:0, 4:35, MaxRSS 390 MB, hpa-wn19, end 01:51:48Z | 0.08 | 1 of 1 | Ran 4 tests, OK (253 s) |
| DOM-3-batch-privacy-head-12 | pilot (single chunk, own pilot) | f3d7f782e | batch-privacy-head (same); 8-node exclusion (add_exclude_wn11); config 0fd02e0c1f6a, bundle c01e3d9877e7; cap 3 core-hours | submitted (approved) | 8478630 | COMPLETED 0:0, 4:36, MaxRSS 389 MB, hpa-wn19, end 02:02:44Z | 0.08 | 1 of 1 | Ran 4 tests, OK (256 s); same as FORK |
| DOM-3-units-fork-6 | pilot (c0000 of 34) | bf9f6f7c6 | units-fork (770 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1434 s); 8-node exclusion (add_exclude_wn11); config a2412503bb5e, bundle d4e5128691df; cap 69 core-hours | submitted (approved) | 8479245 | COMPLETED 0:0, 5:00, MaxRSS 136 MB, hpa-wn19, end 02:13:08Z | 0.08 | c0000 | 23 of 23 modules OK, every log with a Ran line and OK |
| DOM-3-units-head-8 | pilot (c0000 of 34) | f3d7f782e | units-head (772 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1436 s); 8-node exclusion (add_exclude_wn11); config 0af9bcd71d95, bundle 59b4e9ccf501; cap 69 core-hours | submitted (approved) | 8479898 | COMPLETED 0:0, 5:02, MaxRSS 139 MB, hpa-wn19, end 02:23:49Z | 0.08 | c0000 | 23 of 23 modules OK, every log with a Ran line and OK |
| DOM-3-state-space-calibration-14 | pilot | f3d7f782e | state-space-calibration (1 CPU, 1000 MB, 1 h); config b56704634960, bundle a7b49e701a50 | rejected 2026-12-16 (approval item 5: a first pilot must run at the S6 pilot resources, 1 CPU, 2000 MB, 1 h; the study's peak memory was never measured and a job over its memory request swaps on this site); superseded by -16 | - | - | - | - | - |
| DOM-3-state-space-calibration-16 | pilot (c0000 of 40; preregistration approved by the orchestrator 2026-12-16, progress Notes 03bfe9212) | f3d7f782e | state-space-calibration (study state_space_calibration, 4000 items, 40 chunks of 100, seeds from the preregistration (202669001, 202669002), 1 CPU, 2000 MB, 1 h (S6 pilot resources), throttle 10); 8-node exclusion (add_exclude_wn11); config 16fa57107cc2, bundle a7b49e701a50; cap 81 core-hours | submitted (approved) | 8468653 | COMPLETED 0:0, 6:49, MaxRSS 36.8 MB, hpa-wn18, end 2026-12-16T23:24:52Z | 0.11 | c0000 (items 0-99) | counts not read before the full run (verdict on the merged 40 chunks only) |
| DOM-3-units-fork-18 | full (c0001-c0033) | bf9f6f7c6 | units-fork (same list, config and bundle as the pilot; 1 CPU, 2000 MB, 1 h, throttle 12); 8-node exclusion (add_exclude_wn11); config a2412503bb5e, bundle d4e5128691df; cap 69 core-hours | submitted (approved) | 8486559 | 33 COMPLETED 0:0, at most 676 s, MaxRSS at most 736 MB | 2.8 | 34 of 34 with c0000, sha256 56c5c078f46d | 769 of 770 modules OK; test_page "NO TESTS RAN" (same at HEAD) |
| DOM-3-units-head-20 | full (c0001-c0033) | f3d7f782e | units-head (same list, config and bundle as the pilot; 1 CPU, 2000 MB, 1 h, throttle 12); 8-node exclusion (add_exclude_wn11); config 0af9bcd71d95, bundle 59b4e9ccf501; cap 69 core-hours | submitted (approved) | 8487480 | 33 COMPLETED 0:0, at most 628 s, MaxRSS at most 388 MB | 3.1 | 34 of 34 with c0000, sha256 d3266c3dd2ed | 771 of 772 modules OK; identical to FORK module by module except the two HEAD-only modules (OK) |
| DOM-3-state-space-calibration-22 | full (c0001-c0039) | f3d7f782e | state-space-calibration (1 CPU, 2000 MB, 30 min, throttle 10); 8-node exclusion (add_exclude_wn11); config 05a1f0ac3253, bundle a7b49e701a50 (the pilot's); cap 41 core-hours | submitted (approved) | 8485253 | 39 COMPLETED 0:0, at most 440 s, MaxRSS at most 40 MB | 4.4 | 40 of 40 with c0000, sha256 a93625f3334d | pass (verdict below) |

- Superseded before submission: the plain block-5 requests DOM-3-static-fork-1, -static-head-3, -units-fork-5,
  -units-head-7, -batch-privacy-fork-9, -batch-privacy-head-11, -state-space-calibration-13 and
  -state-space-calibration-15 (replaced by the exclusion requests).
- Study pilot re-request (2026-12-16, after the rejection of -14 on approval item 5): block 5 rerun at f3d7f782e with
  RES unset (S6 pilot values 1 CPU, 2000 MB, 1 h), then add_exclude_wn11 with KIND=pilot: request -16, new config
  16fa57107cc2, bundle a7b49e701a50e8fc... identical to -14's. The preregistration is unchanged: its "1000 MB" in
  `resources` is a timing note, not a protocol parameter.
- Submitted by the orchestrator (approved): static-fork-2, static-head-4, batch-privacy-fork-10,
  batch-privacy-head-12, units-fork-6, units-head-8.
- Collection (2026-12-17 ~02:50Z): all seven approved requests COMPLETED with exit 0 (sacct above).
  - static FORK vs HEAD, check by check: the same 33 checks with the same status (31 pass, 2 skip:
    claude-plugin-validate, codex-plugin-load), including naming, wiring, reference_inventory, routing_static and
    the 14 registered-profile test checks.
  - batch-privacy: OK at both sides (4 tests).
  - units pilots: c0000 of each side, 23 modules OK each. The chunks hold different modules (the two lists differ by
    the two new modules, so the chunk assignment differs); the module-by-module comparison follows on the full runs.
  - Scans of every record and output: no NUL bytes, every JSON output parses, every module log has its "Ran" line and
    a final OK, no "Failed to find font".
  - Nodes: `sinfo -R` and `sacctmgr show event` (from 2026-12-16T20:00Z) at 02:46Z show no event on hpa-wn18 or
    hpa-wn19 (events only on wn05, wn10 (in the exclusion list) and wn17). The 2-hour windows: study pilot (wn18)
    closed 01:24:52Z, clean; wn19 chunks close at 03:01:18Z (static-fork), 03:31:42Z (static-head), 03:51:48Z and
    04:02:44Z (batch-privacy), 04:13:08Z and 04:23:49Z (units pilots), open at collection and to be rechecked.
- Sizing of the full requests (2026-12-17):
  - units: c0000 is the worst estimated chunk in both lists (1434 s fork, 1436 s head, from the per-module MAX table);
    it ran in 300 s and 302 s, MaxRSS 136-139 MB. Time stays 1 h (worst estimate x 2.1 = 3016 s); memory stays
    2000 MB (other chunks hold other modules).
  - study: 409 s for 100 items (about 4.1 s per item), MaxRSS 36.8 MB from a pilot well over 15 s, so the A9.5
    memory rule is met by the pilot itself (the short-pilot ruling of progress d096d559b is not needed). The chunks
    have equal item counts; time 30 min (409 s x 2.1 = 859 s; 30 min is 4.4x the pilot), memory 2000 MB.
  - Full requests written after the pilots completed, block 5 with RES then add_exclude_wn11 with KIND=full: units-fork
    -18, units-head -20 (configs equal to the pilots'), state-space-calibration -22. Superseded: the plain block-5
    requests -17, -19, -21.
  - Expected use: units about 33 x 0.08 = 2.8 core-hours each side, study about 39 x 0.12 = 4.5 core-hours (caps 69,
    69, 41).
- Collection of the full runs (2026-12-17 ~08:30Z; 105 array tasks, all COMPLETED 0:0, nodes hpa-wn05, -wn19,
  -wn22; merged by the orchestrator, status complete, no problems or provenance warnings):
  - Scans: no NUL bytes, no "Failed to find font", no runner_error, every exit code 0; every module log has its "Ran"
    line; one log has no final OK: `skills.hep-computing.assets.event-display.test_page` ("Ran 0 tests", "NO TESTS
    RAN", the one module counted failed on each side, chunk c0008 at both sides; it predates this package and has no
    edge to its files).
  - units FORK vs HEAD, module by module with c0000 (status and test count): 0 differences in the 770 common modules;
    HEAD-only `test_state_space` (27 tests OK, c0018) and `test_state_space_study` (4 OK, c0032).
    `tests.core.test_intervals_studies`: 11 tests, OK (skipped=1) at FORK (c0010) and HEAD (c0022). No failure of the
    GATE-4 race pair (test_constant_literals, test_g4sim_digi_packaging_scan) or of test_t04 occurred.
    Comparison file `$HUB/.hepstats/DOM-3/units-compare.txt`.
  - Drain: `sinfo -R` and `sacctmgr show event` (from 2026-12-17T02:00Z) at 08:32Z: no drain on wn05, wn19 or wn22
    after the chunks (wn05's earlier drain ended 03:10:59Z, before its chunks; wn06, excluded, drained 07:27-07:36Z).
    2-hour windows (last chunk end + 2 h): hpa-wn19 06:51:06Z, hpa-wn22 07:02:39Z, hpa-wn05 07:07:29Z, all closed
    clean; the pilots' wn19 windows (to 04:23:49Z) were confirmed clean by the orchestrator's 06:00Z recheck.
  - Study verdict (`state_space_calibration.py verdict`, preregistration sha256 a8e0219ad7d3..., unchanged since
    f3d7f782e; 2026-12-14 ruling (a)): **pass**, no inconclusive reason. Judged: C1_68 0.6850 (>= 0.6527), C1_95
    0.95075 (>= 0.935), S1_05 0.051 (|0.051 - 0.05| <= 0.0068; one failed run counted as a rejection), P1 diffuse
    pile-up 0.6535 (> 0.5 + 1.645 x 0.0075). Reported: C2 0.6773/0.9503 (q = 1 estimated), C3 0.6568/0.9268 (q = 0.1
    estimated), S1_10 0.103, P2 fixed-initial pile-up 0.9228 (spec 0.93), P3 AR(1) pile-up 0.5393 (spec 0.59), R1
    chi-bar-square rejection 0.0468 (spec 0.033); inner toy fits failed 111 of 796000. Output
    `$HUB/.hepstats/DOM-3/verdict.json`.
  - Docs after the verdict: VALIDATION.md section HEPSTATS-DOM3 (appended), a CHANGELOG Unreleased bullet (appended),
    the capability-matrix row (tested, with the study figures; no claim for estimated-variance coverage),
    `state-space-models.md` (status and measured figures beside the specification's), reference inventory
    regenerated.
  - Step-10 readers after these docs changes (login node, lrun): test_doc_consistency, test_documented_output_claims,
    test_reference_links, test_shipped_links, test_reference_inventory, test_reference_soft_budget,
    test_check_packaging_size, test_handoffs, test_acts_tracking, test_calo_records, test_photon_likelihood_records,
    docs.dev.cr-propagation.test_workflow_check, test_applicability_contracts, test_capability_map,
    test_scifix_ledger, test_check_wiring, test_routing_tables, test_state_space_study: 343 tests OK (35 skipped),
    352 s (`$HUB/.hepstats/DOM-3/step10-readers.txt`); CHANGELOG.md and VALIDATION.md diffs add lines only.
- HEAD for every HEAD-side campaign is f3d7f782e (code, study, preregistration, docs, inventory, CHANGELOG); the later
  record commit changes only this file. `resume.json`: `$HUB/.hepstats/jobs/DOM-3/resume.json`.
- Nodes: `sinfo -R` 2026-12-16 ~20:35Z shows hpa-wn05, -wn10 and -wn17 drained (ceph_write_problem); wn10 is in the
  exclusion list, wn05 and wn17 are unschedulable.
- Expected use: static about 1 core-hour each, units about 13.5 core-hours each side (48430 s and 48370 s estimated),
  batch-privacy about 0.05 each, study about 8 (17 with the node factor): about 37-46 core-hours in all, within the
  2000 per package (the caps sum to 321).

- Step 10 (2026-12-17, final code commit b5f00c25d; the later record commit changes only this file):
  - Changed files since the reviewed HEAD 09078f004: state_space.py, test_state_space.py, the study script (docstring),
    state-space-models.md, core-stats-commands.md, CHANGELOG.md, VALIDATION.md, reference-inventory.json/.md.
  - Module list (`$HUB/.hepstats/DOM-3/s10/`, modlist2 rule over 09078f004..b5f00c25d, old list UNC-4's
    `valreaders.list`, fixed list): 762 modules (class1 30, class2 676, class3 glob 43, fixed 4, help-runner 9),
    including `tests.skills.test_coupled_backgrounds_m4` (whole-tree JSON scanner; reference-inventory.json changed),
    `tests.contracts.test_reconstruction_old_recipes` and `tests.core.test_intervals_studies`; test_batch_privacy runs
    alone: units-head2 761 modules, 34 chunks of 23, worst estimated chunk 1450 s (3045 s with the 2.1x factor).
  - Login-node readers before the freeze (lrun): the 30 class-1 modules, 777 tests OK (60 skipped), 1429 s
    (`s10/login-readers.txt`); ruff, mypy (222 files) and check_naming pass; tool_contract, skill_scripts,
    insert_interpreter_guard ok; CHANGELOG and VALIDATION diffs add lines only.
  - `sinfo -R` at the freeze: only hp-rtx6kp01 (not in the partition); wn05 and wn17 in service.

| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-3-static-head2-24 | full | b5f00c25d | static-head2 (check, static layout; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config 71fad10e9d29, bundle 7676849992ed; cap 48 core-hours | submitted (approved) | 8496715 | COMPLETED 0:0, 8:02, MaxRSS 1.88 GB, hpa-wn05 | about 1.1 | 31 pass, 2 skip, 0 fail | identical to static-fork check by check (33 checks) |
| DOM-3-batch-privacy-head2-26 | pilot (single chunk, own pilot) | b5f00c25d | batch-privacy-head2 (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config e2297a96a088, bundle 840cffe2d0f9; cap 3 core-hours | submitted (approved) | 8496871 | COMPLETED 0:0, 5:00, MaxRSS 403 MB, hpa-wn19 | about 0.08 | 1 module OK (Ran 4 tests in 266 s) | same as batch-privacy-fork (4 tests OK, 253 s) |
| DOM-3-units-head2-28 | pilot (c0000 of 34) | b5f00c25d | units-head2 (761 modules); config ad25d38ff9ae, bundle a4721aec6022 | rejected 2026-12-17 (approval item 7: the list was built over 09078f004..b5f00c25d with UNC-4's valreaders.list as the old list instead of FORK..HEAD with this package's units-head list; 11 modules missing); superseded by -30 | - | - | - | - | - |
| DOM-3-units-head3-30 | pilot (c0000 of 34) | b5f00c25d | units-head3 (772 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1443 s); 8-node exclusion (add_exclude_wn11); config 0092343ddab5, bundle 7c85cb1f3c00; cap 69 core-hours | submitted (approved) | 8497064 | COMPLETED 0:0, 5:53, MaxRSS 139 MB, hpa-wn05 | about 0.1 | c0000: 23 modules OK, 0 failed, 0 timed out | 22 modules in units-fork: same status and test count; test_state_space_study (new, not in units-fork) 4 tests OK, as in units-head |
| DOM-3-units-head3-32 | full (c0001-c0033 of 34; c0000 not resubmitted) | b5f00c25d | units-head3 (1 CPU, 2000 MB, 1:30:00, throttle 12); 8-node exclusion (add_exclude_wn11); config d980b7fba1d3, bundle 7c85cb1f3c00 (same as the pilot); cap 104 core-hours | submitted (approved) | 8499077 (array 1-33) | 33/33 COMPLETED 0:0, 2:11-6:46 each, max MaxRSS 1.28 GB; wn05, wn18, wn19, wn22 | about 2.3 | merged with c0000 from -30: 34/34 chunks, 772 modules, 771 OK, 1 failed (test_page, NO TESTS RAN), 0 timed out | 770 common modules identical to units-fork (status and test count); HEAD-only: test_state_space 32 OK, test_state_space_study 4 OK |

- Superseded before submission: the plain block-5 requests DOM-3-static-head2-23, -batch-privacy-head2-25,
  -units-head2-27, -units-head3-29 and -units-head3-31.
- Step-10 collection (2026-12-17, sacct after the jobs ended): no NUL bytes, no "Failed to find font", a "Ran" line
  and OK in every module log, runner_error null and exit code 0 in all three meta files. Drain windows (end + 2 h:
  wn05 14:51:20Z, wn19 14:38:23Z): `sinfo -R` and `sacctmgr show event` from 12:00Z list no event for wn05 or wn19
  at 15:18Z, so all three are clean.
- units-head3 full-request sizing (`$HUB/.hepstats/DOM-3/s10b/sizing-full.txt`):
  - Rule: per module, the max of `s10b/tmax.json` and every measured "Ran ... in" time in the units-fork, units-head
    and units-head3 pilot records; test_cli_input_fuzz_scripts_a fixed at 181 s (c0032), _b at 132 s (c0014). Chunks
    are the frozen ones (772 modules in `s10b/units-head.order.23.txt`, 23 per chunk in order; c0000 matches the
    pilot's 23 modules).
  - 35 modules have no tmax entry; their measured times are used (largest: test_host_profile_selection 33.7 s,
    test_latex_reader 21.6 s, test_shape_limit_innerfit 20.0 s, test_four_part_t2f2 19.9 s; the rest under 14 s).
    No module lacks both a tmax entry and a measured time.
  - Chunk sums c0001-c0033: 1298-1674 s; worst c0015 1674.4 s, times 2.1 = 3516 s (0.98 h), within the 1:30:00
    (5400 s) limit. The next largest are c0031 1611.7 s, c0029 1581.5 s and c0025 1580.4 s. c0000 was estimated at
    1387 s and ran in 353 s.
  - Cap: 33 chunks x 1.5 h x 1 CPU, with retries, gives the 104 core-hours that block 5 set.
- Step-10 result, units-head3 (2026-12-17, `$HUB/.hepstats/DOM-3/s10b/compare-full.txt`):
  - `units-head3.merged.json`: complete, 34 of 34 chunks, no problems, no provenance warnings. The 34 meta files have
    exit code 0 and runner_error null. No NUL bytes, no "Failed to find font", and a "Ran" line in all 772 module logs.
  - Against units-fork (770 modules): all 770 common modules have the same status and test count. The only
    non-OK module is `skills.hep-computing.assets.event-display.test_page` (Ran 0 tests, NO TESTS RAN), the same
    on both sides and counted failed on each, so the denominator is unchanged (ruling 2026-12-14 (a)). The only
    modules missing from units-fork are this package's own: test_state_space (32 OK; 27 at 09078f004, plus the 5
    step-9 FailurePaths tests) and test_state_space_study (4 OK). No known item appeared (the test_constant_literals
    / test_g4sim_digi_packaging_scan race, the t04 deadline, the test_g4sim_digi_fuzz seed 3386122464), and no
    failure is unattributable.
  - Drain windows (last chunk end + 2 h): hpa-wn05 17:50:44Z, hpa-wn18 17:50:45Z, hpa-wn19 17:50:20Z, hpa-wn22
    17:51:25Z. At 16:15Z `sinfo -R` lists only hp-rtx6kp01 (not in the partition), and `sacctmgr show event` from
    15:00Z lists nothing for the four nodes. The windows are still open and need a recheck after 17:51:25Z.
- units-head2-28 rejected (approval item 7) and rebuilt (2026-12-17):
  - Cause: the step-10 list was built over the review delta 09078f004..b5f00c25d with UNC-4's `valreaders.list` as the
    old list. Brief rule (4) needs the earlier list of this package, and the delta must be FORK..HEAD: the regenerated
    applicability table and the new contract (ruling 2026-12-08 (a)) and the earlier docs changes are still in the
    package's diff.
  - Rebuild (`$HUB/.hepstats/DOM-3/s10b/`): modlist2 over FORK bf9f6f7c6..b5f00c25d, old list
    `$HUB/.hepstats/DOM-3/units-head.list` (the frozen units-head list), fixed list: 773 modules, byte-identical to
    the approver's `$HUB/.hepstats/tmp/approver-dom3c/ml-fb.tsv`. It adds to the rejected list exactly the 11 modules
    the approver named: test_poisson_bootstrap, test_end_to_end_sample, test_table_escaping, test_yield_table,
    test_hessian_profiling, test_li_ma_significance, test_look_elsewhere, test_pdf_reweighting (applicability closure),
    test_time_series_covariance (reads time-series-inference.md), test_build_covariance (imports it),
    test_guidance_routing_t9 (iterates the skills' READMEs). Without test_batch_privacy (its own campaign) the units
    list is 772 modules, equal to the frozen units-head list; it includes test_coupled_backgrounds_m4,
    test_reconstruction_old_recipes, test_intervals_studies and test_cli_input_fuzz_scripts_a/_b.
  - The 11 added modules ran on the login node before the freeze (lrun): 128 tests OK (6 skipped), 90 s
    (`s10b/login-added11.txt`).
  - Chunks: `order_max.py` with the MAX table plus test_cli_input_fuzz_scripts_a 181 s and _b 132 s (absent from the
    table; `s10b/tmax.json`): 34 chunks of 23, worst estimated chunk 1443 s. The pilot runs at the S6 pilot resources;
    the later full request uses 1:30:00 (coordinator: worst chunk about 1591 s, 3341 s with the 2.1x factor).
  - The approver's modlist2 run rewrote and restored `s10/modlist2.excluded.tsv` and `s10/modlist2.readers.tsv`; the
    s10 files belong to the rejected list only and are not used; the current sidecar files are in `s10b/`.

## Open issues
- A4 #5 (closed): the preregistration `studies/DOM-3/state_space_calibration.prereg.json` was approved by the
  orchestrator on 2026-12-16 (progress Notes 03bfe9212); its pilot request is DOM-3-state-space-calibration-16.
  Design: 4000 items in 40 chunks of 100 (about 12 min each on the login node, about 26 min with the 2.1x
  node factor), seeds 202669001 (outer) and 202669002 (inner toy seeds), T = 100 unit steps with unit errors, point
  t = 50. Judged: smoothed-level coverage with known variances (q = 1) at 68.27% and 95% (CMB-2 pattern, m = 2,
  minimum 925/811, binomial error 0.01 needs 2167); the size of the toy-calibrated test of q = 0 at alpha 0.05 (199
  inner toys, exact under H0, R1 agreement rule with (z + z_0.8) sigma = 0.00965 <= 0.01); the diffuse pile-up of
  the variance estimate above the chi-bar-square mass 1/2 (one-sided, z_0.95). Reported only: plug-in coverage with
  the variance estimated (q = 1, q = 0.1), the size at alpha 0.10, the fixed-initial pile-up (quoted 0.93), the AR(1)
  pile-up (0.59) and its chi-bar-square rejection rate (0.033). Failures follow the 2026-12-14 ruling (a). About 8
  core-hours nominal, 17 with the node factor.
- The capability-matrix row says tested with the study's figures; the plug-in coverage with an estimated variance is
  not claimed (it undercovers at q = 0.1: 0.927 at 95%), as the `hyperparameters-known` warning says.
- The AR(1) pile-up and chi-bar-square tail measured here (0.539, 0.047; zero-mean AR(1), no level, unit errors)
  differ from the figures the specification quotes (0.59, 0.033, setting not stated); both are reported, and the tool
  never uses the chi-bar-square reference.
- Speed (review note 9): the fit now uses three starts (more after a failed boundary check), about 1.5x slower; the
  20000-point validated range is not exercised by any test.
- Deviations recorded at step 9: the study's size rows do not apply the command line's toy-fits-converged rule
  (should-fix 1, accepted); the study script's docstring was corrected after the preregistration (docstring only);
  the preregistration's code_commit was edited before any run (note 6); the study ran the tool before the step-9 fit
  change, whose effect on the outer fits is nil for every previously converged fit (Independent review above).
- Final section number (42) in core-stats-commands.md and the README counts are set at merge.
