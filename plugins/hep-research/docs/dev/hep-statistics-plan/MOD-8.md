# MOD-8 Matrix element method

- Spec: Part B §6.4 MOD-8 (A5.2 row 4.1; P3; dependencies R1b, R3a); rules: §4 R1 approximation rule, §3.5-§3.8
  (applicability, ledger), §7.1-§7.4, the 2026-12-14 denominator ruling
- Branch / FORK: hepstats/mod-8 / bf9f6f7c68d79d196e0c4d833dc76b6482bf5e96 (main after 0.81.0 and PR #483)
- Status: DONE_READY_FOR_MERGE (2026-12-18). Steps 2-10 are complete; the step-8 review is dispositioned and the
  step-9 fixes are in 423ef15ca, the final code commit. Study `mem_closure` verdict **pass** (VALIDATION HEPSTATS-MOD8).
  At 423ef15ca:
  - static-head2 equals FORK check by check;
  - batch-privacy-head2 is 1/1 OK;
  - units-head2, all 34 chunks, equals units-fork module by module apart from the two new modules.
  Capability-matrix row `tested`; all 2-h drain windows closed without a drain; nothing open.
- Search commands: `rg -n -i 'matrix.element|transfer.function|\bMEM\b|NSBI|per-event likelihood'` over the plugin
  (docs/dev/hep-statistics-plan excluded); `core/OWNERS.json`; `core/simcal/engine.py` (R3a) for a reusable
  integration design.
- Existing implementations found: none. Mentions only: hep-theory references (matrix elements and event generation,
  physics side), `skills/hep-statistics/references/ml-assisted-inference.md` (NSBI validity), hep-ml
  `sbi-training.md` (NSBI training), hep-detector `response-and-forward-folding.md` (response matrices, no
  per-event transfer functions). The engine's `design.sobol_points` (scrambled Sobol) is reusable for the integrals.
- Differences from the spec's "Current state" (missing): none.

## Scope
- In: `skills/hep-statistics/scripts/matrix_element_likelihood.py` (`fit`, `closure`) over the new core module
  `core/stats/matrix_element.py` (NumPy/SciPy, imported lazily); tool contract `matrix_element_likelihood.json`
  (1.2.0; applicability blocks on both operations; `core/stats/applicability_table.json` regenerated); reference
  `references/matrix-element-method.md` (incl. the relation to NSBI and the handoffs), command-reference section 42,
  skill-scripts line, README (counts and bullet), link appended in `ml-assisted-inference.md`; capability-matrix
  Capabilities row and two applicability rows; capability-map item; CHANGELOG Unreleased entry; registries (new lines
  only: `core/OWNERS.json`, `test_cli_input_fuzz` NO_CLI, `test_core_stats_guide` HELPERS, `test_cli_robustness`
  MISSING_FILE_ARGS, `test_reconstruction_old_recipes` LATER_CONTRACTS); tests; the preregistered study.
- Narrowed generality (recorded, no user question needed: the spec names no families): one parton-level variable;
  closed-form synthetic squared matrix elements (relativistic Breit-Wigner, forward-backward angular, exponential,
  flat), up to 3 processes with observed fractions; a Gaussian transfer function (width s sqrt(a^2 + (b y)^2), mean
  y + delta); a linear parton-level efficiency; a reconstruction window as the selection; shape-only likelihood (no
  extended term). No MadGraph or external matrix-element library (A4 #10 not needed). Real matrix elements are
  hep-theory's, transfer functions hep-detector's, NSBI hep-ml's (reference "Scope and handoffs").
- Out: R3 emulators for expensive integrals (the integrals here are cheap; the engine's Sobol design is used, the
  dependency "R3 (when the integrals are expensive)" is met through that reuse and recorded as not exercised beyond
  it); several parton variables; non-Gaussian transfer functions; SKILL.md (byte budget; routing reaches the script
  through the reference and the command reference); new routing cases; other skills' references (Q4 appends would
  be allowed; links run from hep-statistics to hep-theory, hep-detector and hep-ml only).

## Design
- Likelihood: P(x | theta) = sum_k f_k I_k(x; theta) / sigma_k(theta), I_k = integral |M_k|^2 eps W dy,
  sigma_k = integral |M_k|^2 eps A dy with the acceptance A(y) = Phi((x_hi - y - delta)/s sigma0) -
  Phi((x_lo - y - delta)/s sigma0). `acceptance=False` (normalization by the total integral) exists only for the
  negative tests and the study's control; the CLI has no option to switch the correction off.
- Normalization: composite Gauss-Legendre (16 nodes, 8 panels per segment; segments broken at the window edges
  minus delta and at M +- {0, 0.5, 1, 2, 5, 20} Gamma), checked against doubled panels in units of -ln L
  (`normalization-precision`, N x relative change <= 0.01).
- Per-event integrals: randomized QMC: the engine's scrambled Sobol points (`core.simcal.engine.design.sobol_points`,
  first import of the simcal engine from core/stats, lazy; recorded in OWNERS consumers) with a Cranley-Patterson
  rotation per event and replica; multichannel balance heuristic of a transfer-function-inverted truncated Gaussian
  channel and one truncated Cauchy channel per Breit-Wigner process (a single TF channel gave B = 0.06 on a narrow
  resonance during development; with the BW channel B = 0.001); common random numbers across theta (smooth -ln L).
  Precision B = 1/2 sum (sigma_i / P_i)^2 from the replica spread (default 32 points x 8 replicas; 4 replicas
  underestimated sigma_i through t_3 tails): `integration-precision` fails above 0.05 `[Proposal]` (spec: << 0.5);
  `integration-seed-stability` refits with independent points (seed toy_seed(integration_seed, 1) mod 2^62) and fails
  on a POI shift above 0.1 sigma `[Proposal]`.
- Transfer-function uncertainty: `tf.scale` and `tf.shift` are added automatically, with Gaussian constraints of the
  declared widths (required keys), bounds nominal +- 6 u; u = 0 fixes the part; both 0 warns `tf-exact` unless
  declared; fixing a parameter whose uncertainty is declared is rejected (`tf-nuisances-profiled`).
- Fit: R1b binding (`model_spec.from_callable`, opaque model, `extended: false`, `constants: theta-free-dropped`) and
  INF-1 `intervals.Problem` / `wald_interval`; the profile interval uses its own Brent root search over the same
  conditional fits (definition of `intervals.profile_interval`, fewer conditional fits; xtol 1e-3 sigma): a
  deviation from calling `intervals.profile_interval` for cost (a first smoke fit took 161 s, 9655 -ln L
  evaluations; now about 13 s for 300 events including the seed refit).
- Generator (closure toys): rejection sampling under a 512-cell envelope x 1.25 including the peak; an envelope
  violation raises (never truncates); process k with probability f_k; a draw outside the window is redrawn.
- Closure: `closure` op at a declared truth and `fit --closure-toys N --seed S` at the fitted point (plug-in);
  outcome by the R1 approximation rule (step 9; was a 3-standard-error test): tau = 0.1 toy sd `[Proposal]`, holds
  when |bias| <= tau + 1.96 sigma_comb and (1.96 + 0.84) sigma_comb <= tau, fails beyond, else undecided;
  `acceptance-closure` calibrates (without it `fit` is incomplete, exit 3); in `closure` an undecided outcome is
  incomplete (`closure-decided`) and more than 1% failed toys fail (`closure-toy-failures`). Closure toys keep the
  constraint centers at nominal (global observables not randomized), so the toy spread excludes the
  transfer-function uncertainty and the Wald pull width is below 1 when that uncertainty dominates (documented in the
  preregistration; reported, not judged).
- Caps: 20000 events and 1024 points x replicas (o), 2000 closure toys (partition beyond).

## Verification
### Baseline
- Step 2 static at FORK on the login node: `run_all_checks.py --part static --no-cli --jobs 2` →
  `$HUB/.hepstats/MOD-8/baseline/check-run-2026-12-16T185119Z.json`: 31 pass, 2 skip (claude-plugin-validate,
  codex-plugin-load: `--no-cli`), none failing. The targeted-units baseline is the units-fork campaign (the module
  set is the all-closure list below, too large for lrun).
### Tests
- New: `tests/core/test_matrix_element.py` (13 tests, about 16.8 s): oracles (flat closed form exact; quadrature
  agreement of P and of the normalization for a top-like and an A_FB model; P integrates to 1 over the window; the
  B estimate against the oracle within x3; the shift nuisance adds its width in quadrature; generator KS), the
  acceptance correction (A_FB and mass: corrected |pull| < 3, uncorrected > 8 and > 5 as negative benchmarks),
  negatives (domain, malformed models, envelope violation, closure outcome, seed determinism).
  `tests/skills/hep_statistics/test_matrix_element_likelihood.py` (8 tests, about 18 s): incomplete without closure,
  undecided/calibrated closure, rejections and caps, precision failure, tf-exact warn/declared, closure op, ledger
  through `result_artifact.py` to the publication gate, contract = table and `tool_contract.check`.
  During development I raised one tolerance of my own new test (max relative error 0.03 to 0.05, before any commit).
- Login node (lrun), after the code: the two new modules, `test_cli_input_fuzz`, `test_cli_robustness`,
  `test_skill_scripts`, `test_check_layering`, `test_check_wiring`: 85 tests OK (332 s); readers
  `test_core_stats_guide`, `test_cap_override_s7`, `test_documented_output_claims`, `test_capability_map`,
  `test_routing_tables`, `test_skill_resources`, `test_reference_links`, `test_doc_consistency`,
  `test_reconstruction_old_recipes`, `test_applicability_contracts`, `test_shipped_links`, `test_python_compat`,
  `test_reference_inventory`, `test_reference_soft_budget`, `test_check_ownership`, `test_intervals_studies`,
  `test_applicability_tools`: OK (3 skipped). After the constant renames (41924f2d8) `test_matrix_element` OK.
### Full checks
- `ruff check core contracts` and the study folder: clean. mypy (lintenv): clean after one fix (a list reused as an
  array in `normalizations`). `tool_contract.py matrix_element_likelihood.json`: pass. `build_applicability_table
  --check`: ok. `skill_scripts.py --check`, `insert_interpreter_guard --check`, `reference_inventory --check`,
  `capability_map --check`: ok. `check_wiring --since FORK`: no findings. `check_layering`: ok.
  `check_instruction_text`: no findings. `check_routing_static`: ok. `check_naming --base FORK`: 3 new findings
  (`GL_NODES`, `BW_BREAKS`, a variable `test` in the study script), renamed (41924f2d8 and before the study commit);
  the static campaign at HEAD re-checks it. CHANGELOG diff against FORK: additions only; no VALIDATION or
  pre-existing docs/dev change.
- Targeted modules (brief rule; `$HUB/.hepstats/T2/modlist2.py` copied to `$HUB/.hepstats/MOD-8/`, FORK..7664f04c6,
  fixed list `$HUB/.hepstats/T2/fixed.list`): 771 modules (`modlist2.tsv`: class1 45, class2 677 (incl. the closure
  of `core/stats/applicability.py`, the table being regenerated, and `tests.core.test_intervals_studies`), class3 36,
  fixed 4, help-runner 9). `tests.adapters.test_batch_privacy` runs alone (batch-privacy campaigns): units-head 770,
  units-fork 768 (without the two new modules), chunks of 23 ordered by `order_max.py` with DOM-2's `tmax.json`
  (worst estimated chunk 1435 s). 177 excluded (`modlist2.excluded.tsv`): 68 registered-profile tests (the static
  campaigns' profile-tests check) and 109 "no edge"; every "no edge" module grepped for sys.path.insert,
  import_module, run_path, spec_from_file_location and the changed names (`excluded_dyn.txt`, 78 hits): generic
  plugin-root insertions, `test_calo_scenarios`' own `t08_scenarios`, and the word "applicability" in the docstring
  of `test_robust`; none reaches a changed file.
- Results (full runs, 2026-12-17; `$HUB/.hepstats/MOD-8/compare_units.py`, `compare_units.txt`): units-fork 768
  modules, 767 OK; units-head 770, 769 OK; the same failure on both sides,
  `skills.hep-computing.assets.event-display.test_page` ("NO TESTS RAN", pre-existing as in DOM-2 and MOD-7). Module
  by module, status and test count are equal except the HEAD-only `tests.core.test_matrix_element` (13 OK) and
  `tests.skills.hep_statistics.test_matrix_element_likelihood` (8 OK). `tests.core.test_intervals_studies` 11 OK
  (1 skipped) at FORK (c0015) and HEAD (c0013). Race check: `test_constant_literals` (c0022) and
  `test_g4sim_digi_packaging_scan` (c0026) ran in overlapping chunks on both sides (FORK 03:53-03:56Z on wn05 vs
  03:55-04:05Z on wn22; HEAD 04:23-04:28Z vs 04:27-04:39Z, both wn05), both OK, so the race did not occur.

## Independent review
- Step 8 (fresh-context reviewer, 2026-12-17, range FORK..bb78011da; findings saved by the orchestrator in
  `$HUB/.hepstats/tmp/review-mod8/findings.md`): 1 blocking, 4 should-fix, 10 notes. The reviewer independently
  confirmed the mem_closure verdict, pass: the 48 chunks re-sum exactly to the merged file and a rerun of the verdict
  reproduces it. A probe with 150 toys at seed 777001 showed a conditional pull sd of 0.447 with nominal constraint
  centres, and 1.086 (coverage 0.680) with the transfer-function truth randomized, so the tool's error is correct.
- Step 9 dispositions:
  - **B1 (an undecided closure passed): fixed.** The `closure` operation has a new condition `closure-decided`
    (calibrate). An undecided closure is now result inconclusive and status incomplete (exit 3). `closure-unbiased`
    is not checked then, and fails only on a measured bias (exit 1). `closure-toy-failures` is fail (was warn) in
    both operations: more than 1% failed toys means status failed, per the 2026-12-14 (a) ruling. The contract
    failure_states now name both cases; the applicability table was regenerated. The test
    `test_closure_operation` now expects exit 3 for 3 toys and exit 0 only at tolerance 5. The reviewer's
    `probe_allfail.py` now gives exit 1, failed: closure-toy-failures fail, closure-decided inconclusive.
  - **S1 (closure toys presented as a coverage check): fixed by option (b).**
    - The reference ("Acceptance normalization and closure", new paragraph; "Scope and handoffs"), the command
      reference, the script docstring and help, the `poi-interior` and `asymptotic-events` messages and contract
      reasons, the acceptance-closure reason and the `closure()` docstring now say the same thing. Closure toys keep
      the transfer-function constraint centres nominal, so their pull width and Wald coverage are conditional on
      that. They are no coverage check when the transfer-function uncertainties are comparable to the statistical
      error.
    - Option (a), toys that randomize the constraint centres, was not added. It would change the generator interface
      and needs its own oracle, so a small, well-tested version is not possible in this step. It is recorded as a
      later extension.
  - **S2 (closure_outcome was a 3-standard-error test): fixed.** `closure_outcome` now applies the R1 approximation
    rule for one comparison: tau = tolerance x toy sd, z = 1.96, z_beta = 0.84.
    - holds: |bias| <= tau + z sigma_comb and (z + z_beta) sigma_comb <= tau;
    - fails: |bias| > tau + z sigma_comb;
    - undecided: otherwise.
    - This applies to `acceptance-closure` and `closure-unbiased`. `enough-toys` now warns below 800 toys (was 400),
      because the power condition at tau 0.1 sd needs 784. The default tolerance is unchanged.
    - Tests: `test_closure_outcome_is_the_r1_rule_at_a_forced_bias`, where 0.15 sd at 1000 toys holds although it
      is 4.7 standard errors from 0, 0.17 sd fails, and 100 toys are undecided. The CLI test
      `test_forced_closure_bias` covers a bias inside and outside the tolerance: closure exit 0 or 1, fit exit 3.
    - The study is not affected. `mem_closure.py` does not import `closure_outcome`; it has its own preregistered
      verdict (m = 2, z 2.241), which is unchanged.
  - **S3 (non-pass tests missing): fixed** by the new class `NonPass` in `test_matrix_element_likelihood.py`:
    - fit-converged, with a forced fit failure: exit 1;
    - normalization-precision and integration-seed-stability, by threshold overrides: exit 1;
    - asymptotic-events, by an override: warned;
    - poi-interior, with the POI upper bound below the data: warned;
    - closure-toy-failures, with 2 of 100 toys forced to fail: exit 1 in both operations;
    - closure-unbiased, with a forced bias: see S2;
    - an undecided closure: see B1.
    - Writing the poi-interior test exposed two real defects, both fixed in the script. The check compared the POI
      name with `at_bound`, whose keys are indices, so it never fired. And a valid boundary minimum of the POI
      failed fit-converged, because there is no Wald interval at a bound. Now a valid boundary minimum is converged
      and poi-interior warns.
  - **S4 (no oracle for the Brent profile interval): fixed** with `ProfileInterval.test_brent_interval_equals_the_shared_engine`.
    On an A_FB model with transfer-function nuisances (300 events), both endpoints agree with
    `intervals.profile_interval` on the same Problem and global fit within 2 x xtol sigma.
  - **Notes:**
    - N1 fixed: the docstring exit codes were made per operation, and the closure operation's exit-2 meaning no
      longer names events-in-window.
    - N2 fixed by an appended correction, VALIDATION HEPSTATS-MOD8-REVIEW: Slurm elapsed 82-117 s, meta 79-104 s.
      The earlier section is unchanged.
    - N3 fixed: the reference says the mass benchmark treats the transfer function as exact and fixes the fraction,
      and why.
    - N4 accepted: the power condition is data-independent because tau is proportional to the sd, as preregistered
      and approved.
    - N5 noted: T's mean error of -2.13 sigma_comb is consistent with an O(1/n) MLE bias of 0.06 sd. It is inside
      the preregistered bound, and with S2 the tool's own rule now treats such a bias as tolerated.
    - N6 fixed: a `MatrixElementError` from `generate` in a closure toy is a failed toy (`{ok: False, error}`);
      test `test_closure_counts_a_generation_failure`.
    - N7 accepted as a limitation: the closure operation checks precision on toy 0's events only, with no seed
      repetition. Each toy draws its own integration seed, and a noisy integral shows up as toy spread and bias in
      the closure itself. The reference already states which checks `closure` makes.
    - N8 noted for R3b: R3 use is limited to the engine's Sobol design; revisit the interface after R3b merges.
    - N9 fixed: "exact given the (fixed-order) matrix element".
    - N10: no action (scope rules confirmed).
- Study code path: unchanged. `closure()` changed only in its generation-error branch, which the study never took
  (0 failed); `mem_closure.py` counts any exception as failed either way, and its verdict code is untouched. Neither
  the study nor the FORK-side campaigns rerun. The HEAD side reruns at the final code commit (step 10, Batch runs).

## Test timings and optional modules
- `tests.core.test_matrix_element` about 22 s (16 tests) and `tests.skills.hep_statistics.test_matrix_element_likelihood`
  about 58 s (13 tests) after step 9 (login node, lrun). Both need NumPy and SciPy; no pyhf, ROOT or other optional
  module. Not added to `tools/module_timings.json` or `tools/optional_modules.json` (brief).

## Deferred metamorphic tests
- None (P3 item).

## Study (preregistered, approved 2026-12-16, run 2026-12-17: verdict pass)
- `docs/dev/hep-statistics-plan/studies/MOD-8/mem_closure.prereg.json` and `mem_closure.py` (commit 7664f04c6, code
  41924f2d8): acceptance "unbiased recovery on MC with known parameters (within toy precision)" as the R1
  approximation rule with tau = 0.1 toy sd `[Proposal]`, m = 2 (T: a Breit-Wigner mass with an exponential
  background, 400 events, window [168, 190]; A: A_FB 0.2 with efficiency, 500 events, window [-0.6, 0.9]); the
  negative test "ignoring the acceptance correction" is the rule's negative control on the same toys (control model:
  transfer-function nuisances and fractions fixed at the truth, because with them free the acceptance-ignored fit
  runs to a boundary). 1200 items (power 0.089 sd <= 0.1 sd), 48 chunks of 25 (about 2.6 min each), seed bases
  202668801/202668802 (scan of every hepstats branch and main; the brief's next block 2026662xx is DOM-2's).
  Failures: every run in the denominator; more than 1% failed in a test fails it. Timing micro-benchmark at seed 999
  only; every exploration that informed the choices (the mass window, the control models) is disclosed.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| MOD-8-static-fork-2 | full | bf9f6f7c6 | static-fork (check, static layout; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config a26641e4f700, bundle a529f11cba18; cap 48 core-hours | submitted (approved) | 8467739 | COMPLETED 0:0, 7:29, MaxRSS 2150 MB, hpa-wn18 | 1.00 | - | 33 checks: 31 pass, 2 skip |
| MOD-8-static-head-4 | full | 7664f04c6 | static-head (same); config 31c115dee062, bundle f8f4e2f5cbd5; cap 48 core-hours | submitted (approved) | 8468532 | COMPLETED 0:0, 7:25, MaxRSS 2454 MB, hpa-wn19 | 0.99 | - | equal to FORK check by check |
| MOD-8-batch-privacy-fork-13 | pilot (single chunk, own pilot) | bf9f6f7c6 | batch-privacy-fork (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config 83bc183865e2, bundle f80aef5fec8f; cap 3 core-hours | submitted (approved) | 8469706 | COMPLETED 0:0, 3:11, MaxRSS 379 MB, hpa-wn19 | 0.05 | - | 1/1 module OK |
| MOD-8-batch-privacy-head-14 | pilot (single chunk, own pilot) | 7664f04c6 | batch-privacy-head (same); config 0fd02e0c1f6a, bundle 261fecfa7e5d; cap 3 core-hours | submitted (approved) | 8470259 | COMPLETED 0:0, 3:21, MaxRSS 378 MB, hpa-wn19 | 0.06 | - | 1/1 module OK (equal) |
| MOD-8-units-fork-15 | pilot (c0000 of 34) | bf9f6f7c6 | units-fork (768 modules, 34 chunks of 23, throttle 12; worst estimated chunk 1435 s); 8-node exclusion; config a2412503bb5e, bundle 3afd0eae6a13; cap 69 core-hours | submitted (approved) | 8471179 | COMPLETED 0:0, 5:11, CPU 3:44, MaxRSS 155 MB, hpa-wn19 | 0.09 | - | c0000 23/23 OK |
| MOD-8-units-head-16 | pilot (c0000 of 34) | 7664f04c6 | units-head (770 modules, same layout); 8-node exclusion; config 0af9bcd71d95, bundle 16b248706b90; cap 69 core-hours | submitted (approved) | 8472278 | COMPLETED 0:0, 5:34, CPU 3:40, MaxRSS 131 MB, hpa-wn19 | 0.09 | - | c0000 23/23 OK |
| MOD-8-mem-closure-18 | pilot (c0000 of 48) | 7664f04c6 | mem-closure (study mem_closure, 1200 items, 48 chunks of 25, seed 202668801, 1 CPU, 2000 MB, 1 h, throttle 10); 8-node exclusion; config 061904e83e16, bundle 775e34be408d; cap 97 core-hours | submitted (approved) | 8473442 | COMPLETED 0:0, 1:29, CPU 1:18, MaxRSS 93 MB, hpa-wn19 | 0.02 | - | 25 runs per test and control, 0 failed (outcome not read before the full run) |
| MOD-8-units-fork-20 | full (c0001-c0033) | bf9f6f7c6 | units-fork (as the pilot; 1 CPU, 2000 MB, 1:30:00, throttle 12); 8-node exclusion; config 2e8850d4f268, bundle 3afd0eae6a13 (= pilot); cap 104 core-hours | submitted (approved) | 8485962 | 33 COMPLETED 0:0 (hpa-wn05, wn19, wn22) | about 3 | complete 34/34 | 767/768 OK (test_page NO TESTS RAN, also at HEAD) |
| MOD-8-units-head-22 | full (c0001-c0033) | 7664f04c6 | units-head (as the pilot; 1 CPU, 2000 MB, 1:30:00, throttle 12); 8-node exclusion; config 471323fe0c7e, bundle 16b248706b90 (= pilot); cap 104 core-hours | submitted (approved) | 8486800 | 33 COMPLETED 0:0 (hpa-wn05, wn19) | about 3 | complete 34/34 | 769/770 OK; equal to FORK apart from the 2 new modules |
| MOD-8-mem-closure-24 | full (c0001-c0047) | 7664f04c6 | mem-closure (as the pilot; 1 CPU, 1000 MB, 0:30:00, throttle 10); 8-node exclusion; config 98d65529f308, bundle 775e34be408d (= pilot); cap 49 core-hours | submitted (approved) | 8485326 | 47 COMPLETED 0:0 (hpa-wn05), 89-100 s, max 96 MB | about 1.3 | 48/48, sha256 efa9cb413e77 | pass |

| MOD-8-static-head2-26 | full | 423ef15ca | static-head2 (check, static layout; 8 CPU, 16000 MB, 2 h; S6 check values); 8-node exclusion; config 71fad10e9d29, bundle cecf427055a4; cap 48 core-hours | submitted (approved) | 8495217 | COMPLETED 0:0, 8:23, MaxRSS 2440 MB, hpa-wn05 | 1.12 | - | 33 checks: 31 pass, 2 skip; equal to static-head and static-fork check by check |
| MOD-8-batch-privacy-head2-31 | pilot (single chunk, own pilot) | 423ef15ca | batch-privacy-head2 (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h); 8-node exclusion; config e2297a96a088, bundle b498329c77fc; cap 3 core-hours | submitted (approved) | 8495361 | COMPLETED 0:0, 4:03, MaxRSS 379 MB, hpa-wn05 | 0.07 | - | 1/1 OK (4 tests, 238 s), as batch-privacy-head |
| MOD-8-units-head2-32 | pilot (c0000 of 34) | 423ef15ca | units-head2 (770 modules, 34 chunks of 23, throttle 12; same list as units-head, recomputed FORK..423ef15ca: every reader of the changed files incl. tests.skills.hep_measurement.test_coupled_backgrounds_m4, the applicability and contract readers); 8-node exclusion; config ad25d38ff9ae, bundle 30fa15224832; cap 69 core-hours | submitted (approved) | 8495074 | COMPLETED 0:0, 5:58, MaxRSS 235 MB, hpa-wn18 | 0.10 | - | 23/23 OK (235 tests); equal to units-head c0000 module by module apart from test_matrix_element 13 -> 16 tests (step 9) |
| MOD-8-units-head2-33 | full (c0001-c0033) | 423ef15ca | units-head2 (as the pilot, from its existing freeze; 1 CPU, 2000 MB, 1:00:00, throttle 12); 8-node exclusion; config ad25d38ff9ae, bundle 30fa15224832 (= pilot); cap 69 core-hours | submitted (approved) | 8517283 | 33 x COMPLETED 0:0, hpa-wn05, max 10:20, MaxRSS max 641 MB, last end 2026-12-18T02:36:48Z | 2.93 | - | with c0000: 770 modules, 769 OK, 13639 tests; equal to units-fork apart from the two new modules |
- Superseded (never submitted): the plain block-5 requests MOD-8-static-fork-1, -static-head-3,
  -batch-privacy-fork-5, -batch-privacy-head-7, -units-fork-9, -units-head-11, -mem-closure-17 (replaced by the
  exclusion requests); MOD-8-batch-privacy-fork-6, -batch-privacy-head-8, -units-fork-10, -units-head-12 (the
  exclusion helper wrote kind full because a request for the campaign existed; re-requested as pilots, same config
  hashes). `sinfo -R` at freezing (2026-12-16 ~20:10Z): hpa-wn05, hpa-wn17, hpa-wn10 drained (ceph_write_problem;
  wn10 is in the exclusion list).
- Reserved: 337 core-hours (static 96, batch-privacy 6, units 138, study 97), within the 2000 per-package share.
- Step 10 (2026-12-17): new campaign names (static-head2, batch-privacy-head2, units-head2) because the run
  worktrees of the earlier HEAD campaigns are at 7664f04c6. Superseded, never submitted: MOD-8-static-head2-25,
  -batch-privacy-head2-27, -units-head2-29 (plain block 5), -batch-privacy-head2-28 and -units-head2-30 (the
  exclusion helper wrote kind full; re-requested as pilots -31 and -32 with KIND=pilot, same config hashes). The
  units full request follows the pilot. `sinfo -R` at freezing: only hp-rtx6kp01 (not this partition). Reserved
  after step 10: 337 + 48 + 3 + 69 (pilot cap) core-hours = 457, within the 2000 share. The FORK side and the study
  do not rerun: the study's code path (`closure()` success branch, `mem_closure.py`) is unchanged.
- Step-10 collection (2026-12-18 ~02:10Z, A9.6): -26, -31 and -32 all COMPLETED 0:0, 0 quarantined, 0 duplicates
  (`batch_campaign.py status`; sacct). Records and outputs scanned: no NUL bytes, no bad JSON, no "Failed to find
  font", no empty file other than stderr.log; the only "runner_error" hits are meta keys with value null. Every
  module log has one "Ran N tests" line and ends OK.
  - static-head2 equals static-head and static-fork check by check: 33 checks, 31 pass, the same 2 skips.
  - batch-privacy-head2: 1/1 OK.
  - units-head2 c0000: 23/23 OK. The only change from units-head c0000 is test_matrix_element, 13 -> 16 tests,
    which are the step-9 tests.
- units-head2 full request MOD-8-units-head2-33 (c0001-c0033), sized by the 2026-12-18 ruling:
  - Module times: for all 770 modules, this package's own times (max over units-fork, units-head and the
    units-head2 pilot) replace tmax.json, so tmax.json supplied none. The fuzz floors (181/132 s) apply as minimums.
  - Worst chunk c0017 at 951 s (test_g4sim_digi_scifix_oracles 456 s, the scripts_b floor 132 s); times 2.1 that is
    1997 s, which fits 1:00:00 with a factor of 1.8 to spare (more than 1.2). Memory 2000 MB is 8x the pilot's 235 MB.
  - These are the frozen pilot config's values, so the request was written from the existing freeze through block
    5's request path (`b5_request_part.sh`). The campaign was already submitted, so config/freeze was not rerun.
    The frozen config (check-config sha256 ad25d38ff9ae = the freeze's config_hash) already has the 8-node
    exclusion and throttle 12.
  - Script: `$HUB/.hepstats/MOD-8/size_step10.py`; comparison: `compare_step10.py`.
- Drain windows (2-h rule): wn18 (units-head2 c0000, ended 2026-12-17T09:41:05Z) closed 11:41:05Z; wn05
  (static-head2 09:56:01Z, batch-privacy-head2 10:06:38Z) closed 12:06:38Z. At 2026-12-18T02:10Z, neither `sinfo -R`
  nor `sacctmgr show event` (since 2026-12-17 09:00Z) lists either node; only hp-rtx6kp01 is listed, which is not on
  this partition.
- Collection of MOD-8-units-head2-33 (2026-12-18, A9.6): job 8517283, 33/33 COMPLETED 0:0, 0 quarantined and 0
  duplicates (`batch_campaign.py status` complete).
  - Resource use: all chunks ran on hpa-wn05; the longest took 10:20 (against the 1:00:00 limit); MaxRSS at most
    641 MB; 2.93 core-hours. The last chunk ended 02:36:48Z.
  - Records scan: 838 files. No NUL bytes, bad JSON, "Failed to find font" or empty files apart from stderr.log;
    "runner_error" appears only as meta keys with value null.
  - Module status, read from the line after the last "Ran" line: 769 OK. The only other is
    skills.hep-computing.assets.event-display.test_page "NO TESTS RAN", which is pre-existing and the same on the
    FORK side.
- Final FORK/HEAD comparison (`$HUB/.hepstats/MOD-8/compare_final.txt`): units-head2 (34 chunks, 770 modules, 13639
  tests) against units-fork-20 (768 modules, 13610 tests).
  - Equal module by module in status and test count. The only differences are the two new modules:
    tests.core.test_matrix_element (16 tests OK) and tests.skills.hep_statistics.test_matrix_element_likelihood
    (13 tests OK), 29 tests in all.
  - Against units-head-22 (at 7664f04c6), the only differences are those two modules: 13 -> 16 and 8 -> 13 tests,
    the step-9 tests.
- Drain window of the full run: hpa-wn05 last chunk end 02:36:48Z, window closed 04:36:48Z. The orchestrator's
  recheck at 12:51:40Z was clean: `sinfo -R` listed only hp-rtx6kp01, and there were no hpa events since 12-18 00:00.
- Campaigns for block 7 (the orchestrator closes them). Every campaign below was submitted and is evidence; no
  campaign of this package went unsubmitted.
  - static-fork (-2), static-head (-4), static-head2 (-26);
  - batch-privacy-fork (-13), batch-privacy-head (-14), batch-privacy-head2 (-31);
  - units-fork (-15, -20), units-head (-16, -22), units-head2 (-32, -33);
  - mem-closure (-18, -24; the study evidence).
  - Requests written and never submitted, all superseded: -1, -3, -5, -6, -7, -8, -9, -10, -11, -12, -17, -19, -21,
    -23, -25, -27, -28, -29 and -30.
- HEAD campaigns run 7664f04c6; this record's commit changes only this file.
- Collection of the seven pilots/checks (2026-12-17 ~01:50Z, A9.6): all COMPLETED, exit 0, 0 quarantined
  (`batch_campaign.py status`; sacct). Records and outputs scanned: no NUL bytes, no bad JSON, no "Failed to find
  font", the only empty files the two static `stderr.log`; every units and batch-privacy module log has one "Ran N
  tests" line and ends OK. Nodes hpa-wn18 and hpa-wn19: not in `sinfo -R` at 02:05Z and no `sacctmgr show event`
  since 2026-12-16 20:00Z (drains in that window: wn10 19:21Z, wn17 2026-12-17 00:55Z; no chunk ran there). The
  last 2-hour window (mem-closure c0000, ended 00:37:08Z) closes 02:37:08Z; recheck at the next collection.
- FORK/HEAD: static-fork and static-head equal check by check (33 checks, 31 pass and the same 2 skips:
  claude-plugin-validate, codex-plugin-load), including naming, wiring and layering at HEAD; batch-privacy 1/1 OK on
  both sides. Units c0000 23/23 OK on both sides; the full comparison follows the full runs.
- Resources of the full requests (sized from the pilots, within S6): units 1 CPU, 2000 MB, 1:30:00: the worst chunk
  estimate from the per-module MAX table is 1435 s, times the 2.1 node factor 3014 s; 1:30:00 leaves 1.8x over that
  (the c0000 pilots took 311 s and 334 s against their estimates); memory 2000 MB is 13x the pilots' 155 MB. Study
  1 CPU, 1000 MB, 0:30:00: the pilot chunk took 89 s (well over the 15 s MaxRSS sampling) and 93 MB; 2.1x is 187 s,
  so 0:30:00 leaves 9.6x; memory 10x. Plain block-5 requests MOD-8-units-fork-19, -units-head-21 and
  -mem-closure-23 are superseded by the exclusion requests -20, -22 and -24 (same bundles as the pilots), each the
  last request of its campaign.
- Brief lessons checked: `tests.contracts.test_reconstruction_old_recipes` is in the list (class 1; the new contract
  is in LATER_CONTRACTS); `tests.core.test_constant_literals` and `tests.tools.test_g4sim_digi_packaging_scan` are
  both in the list (a failure of the former next to the latter is checked as a race with a login-node rerun).
- Reserved after the full requests: 594 core-hours (pilots and checks 337, full 257), within the 2000 share.
- Collection of the full runs (2026-12-17 ~06:06Z): 113 of 113 array tasks COMPLETED, exit 0, 0 quarantined, no
  duplicates; meta `runner_error` null everywhere; no NUL bytes, bad JSON or "Failed to find font"; every units module
  log has exactly one "Ran N tests" line ending OK, except test_page above. Merge of mem-closure:
  `batch_campaign.py merge` complete, 48 of 48 chunks, no problems, equal to a direct sum of the chunk outputs;
  verdict `mem_closure.py verdict` in the run worktree (prereg sha256 201cbf15457a..., as approved) →
  `$HUB/.hepstats/jobs/MOD-8/mem-closure.verdict.json`: pass, no inconclusive reason.
- 2-h drain rule, last chunk end per node + 2 h: hpa-wn18 01:09:25Z, hpa-wn19 06:02:24Z, hpa-wn22 06:05:16Z, hpa-wn05
  06:42:30Z (2026-12-17). At 06:09Z neither `sinfo -R` nor `sacctmgr show event` shows a drain of these nodes after
  their chunks. The wn05 drain (ceph_write_problem) ended at 03:10:59Z (back in service, cfd1c5ea8), before its first
  MOD-8 chunk. Recheck at 06:43:01Z, after the last window closed: no `sinfo -R` entry and no `sacctmgr` event since
  03:11Z for hpa-wn05, wn18, wn19 or wn22, so no chunk is suspect.

## Open issues
- Study verdict pass (table in VALIDATION HEPSTATS-MOD8): T mass mean error -0.0189 (toy sd 0.307, bound 0.0506),
  A A_FB 0.0025 (sd 0.058, bound 0.0096); controls rejected with errors 0.943 and 0.282 (requirements 0.062 and
  0.013); 0 failed of 1200 in every test and control. The capability-matrix row is raised to `tested` and VALIDATION
  gets the appended section HEPSTATS-MOD8. Readers of that docs commit: the login-node readers listed under
  Verification; `tests.adapters.test_batch_privacy` (about 506 s) is for the step-10 readers campaign.
- Readers of the VALIDATION/capability-matrix edit, login node (lrun, 2026-12-17 06:2xZ): test_capability_map,
  test_applicability_contracts, test_documented_output_claims, test_shipped_links, test_doc_consistency,
  test_reference_links, test_acts_tracking, test_calo_records, test_photon_likelihood_records, test_handoffs,
  test_check_packaging_size, test_reference_inventory, test_reference_soft_budget: 295 tests OK (35 skipped);
  docs.dev.cr-propagation.test_workflow_check OK; `capability_map --check` ok.
- Reported, not judged: T Wald pull width 0.52 (Wald coverage 0.944), because the nominal constraint centers leave
  the shift uncertainty out of the toy spread; A pulls 1.01 (0.680).
- All 2-h windows closed by 06:42:30Z with no drain (rechecked 06:43:01Z). Step 10: all windows closed with no drain (wn18 11:41:05Z and wn05
  12:06:38Z on 12-17; wn05 04:36:48Z on 12-18, rechecked 12:51:40Z). Nothing is open.
- Not done, by scope: SKILL.md, routing cases, appends in hep-theory/hep-detector/hep-ml references.
