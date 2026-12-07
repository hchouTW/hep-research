# Simulator calibration task: re-digitization through `g4sim_digi`, conditions in C++, guarded toy inverse CDFs (task g4sim-digi)

Placeholders: `$AMS_SHARED` is the maintainer's folder in the site's shared Ceph work area (also reached as `~/AMS/<user>`); `$HOME` is the maintainer's home folder on the login node.

## Background

During simcal on the g4sim path Geant4 runs once per batch, but the response is re-digitized at every theta (about 47
`evaluate` calls per toy fit), so the Python response pipeline dominates the wall time: a Python response/transport
ratio of 3.44-3.57 (16.7-18.0 with photon times) against 0.21-0.23 (0.78-0.80) for `g4sim_digi`
(`docs/dev/geant4-architecture/g4sim-performance-budget.md`). `G4simEvaluator._digitize`
(`adapters/geant4/assets/g4sim_simcal_eval.py`) never calls `g4sim_digi`. In the toy chain about 90 % of the bootstrap
V_data (`ToyProblem.reference`) is scipy `ppf`. The author decided D-1 to D-5 and the int bounds (A67) and approved this
task's scope (A68, 2026-12-05). The task specification is revision 36 (2026-12-06), rebased on main f744e72b0.

This is a named task, not a phase of Part B section 17: it has no section 17 row and no section 8.7 threshold. It runs
under Part A of `simcal-task.md` (E2 worktree, E4 loop, E5 card, E6 gate record, E7 stop points, E8 report).

## Objective

#### Goal

Cut the wall time of simcal evaluations on the g4sim path and of the toy bootstrap V_data without changing any result:
at the same seeds, on a host that passes the equivalence self-check, every number that feeds a fit, a gate, a hash, a
record or an export is bit-identical to the current Python code. The one change in results is WP6 (inputs refused with
`map-bin` may now give values); WP3 changes checks, not results. Python stays the default and the normative reference.

## Scope

### In Scope

#### Scope checklist

Work packages in order WP0 -> WP2 -> WP6 -> WP1a -> WP1b -> WP3 -> WP5 -> WP4.

- [x] WP0: A67 and A68 (A67 row approved as drafted, A68); `g4sim-approvals.md` "After S9 (2026-11-24)"; Part B edited in place (Part B lines 3, 38, 866, 1253, 1276, 1374, 1468, 2843, 2903, 2936, 2940, 3024, C11 3769, C12 3770, C24 3782, D31 4115, D83 4167, D84 4168, D87 4171, stub 4177), Appendix E items 732-758; decision sheet; Part A lines 6, 8, 155, 160, 200, 233; `restore_spec.py` EXPECTED; decision index; the author's approval of the written text in a record-only commit; this card registered; `simcal-status.json` entry.
- [x] Baseline (rule 2): `tools/bench/simcal_speed.py` in its own commit with the WP2 base copy and its hash step, run as one Slurm job on that commit (with WP0's end-of-package checks and the node probe).
- [x] WP2: lazy per-evaluator cache of `batch_tables` keyed by the batch object; NumPy view next to `tab`; per-event loops removed bit-exactly (same libraries, IEEE-exact vectorization, `math.fsum` and sum orders kept) (Part B section 7.1).
- [x] WP6: `efficiency_map._row` finds rows by bin value, positional fast path kept, optional strong-reference memo (D-5; g4sim S7); sci-fix S2.
- [x] WP1a: coupling `g4sim` through `g4sim_digi`: interim D83 (9) exit 2 on `conditions` (first commit); build identity (`sources.txt`, source hash, FP-contract declaration, fast-math guard, `--source-sha256`); the canonical job and eligibility as one pure function in `core/`; `--no-times`; the error rule; every "Python raises, C++ must too" case; squares through non-foldable libm `pow`; BTPE `-(kd * kd)`; `PoissonPtrs` candidate as double; int64 range checks; the run-time eligibility check; the differential fuzz test; sci-fixes (three S1, one S2) (Part B D83, section 14.1).
- [x] WP1b: coupling `quantile` through a Python/C++ hybrid (C++ mode 1, the scipy binomial step, C++ mode 2, binary exchange) (Part B section 11.4).
- [x] WP3: condition snapshots in `g4sim_digi` through the marker and the side table; "Python only" lifted in `digitize.job_with_keys`, `design_g4sim`, `chain.py` line 450, docstrings and `muon-detector.md` line 49; reference inventory regenerated (D-1; Part B section 11.4, C24).
- [x] WP5: `evaluator.digitizer`, the findings `design.digi_unknown_digitizer`, `design.digi_implementation_mismatch`, `design.digi_ineligible`; `HEP_G4SIM_DIGI_BIN`; `digi-assess`; the self-check (host part cached, plan part never); build-time checks; `G5_CONFIRMED_SOURCE_SHA256` from `g4sim_digi/g5_confirmed.txt` (new; empty until G5); the `digitizer` output field (D-2, D-3; Part B section 14.1).
- [x] WP4: guarded exact inverse CDFs for `poisson.ppf` and `binom.ppf` in `core/simcal/toy.py` behind a (scipy version, machine) list that starts empty; test hook; `HEP_SIMCAL_PPF_WORKERS` (Part B section 7.3).
- [ ] Records: sci-fix ledger entries and two advisories (A68); `CHANGELOG.md` and `VALIDATION.md` entries; `simcal-performance.md`; gate record `simcal-gates/g4sim-digi.md`; G5 request with its R2 C++ review (rule 8); final review request (rule 12).

### Out of Scope

- Simcal statistics, gates, thresholds and schemas; Part B and records beyond WP0 and WP6; Geant4 transport speed.
- The finite-difference Jacobian of `fit.py`, the MCMC of `interval.py`, the route-3 per-photon loops of `pde_split.py`; `gamma.ppf`, `nbinom.ppf`, Normal and Beta kernels, `closure.py`'s `binom.ppf`; a C++ replica of scipy's binomial quantile; `g4sim_digi`'s output encoding.
- The shared `adapters/geant4/assets/g4sim/` headers, registered or historical cards, `.gitattributes`, `tools/check_packaging.py`, `tests/tools/test_shipped_links.py`; version bumps and release manifests; pushing and pull requests.

## Repository Context

- Evaluator `adapters/geant4/assets/g4sim_simcal_eval.py`; Birks `adapters/geant4/assets/g4sim_simulate.py`; C++ `adapters/geant4/assets/g4sim_digi/`.
- Normative Python `core/simulation/digitize.py`, `rng.py`, `response.py`, `conditions.py`, `efficiency_map.py`, `source_density.py`.
- simcal `core/simcal/design_g4sim.py`, `chain.py`, `evaluator.py`, `pde_split.py`, `toy.py`, `toy_problem.py`, `io.py`; `skills/hep-statistics/scripts/simcal_design.py`; `core/hostcaps.py`.
- Harnesses `tests/core/simcal_phase1_gates.py` to `simcal_phase5_gates.py`, `tests/core/simcal_phase3_cals.py` (their `FILES` hash `efficiency_map.py`, `toy.py`, `toy_problem.py`, `chain.py`, `g4sim_simcal_eval.py`).

## Technical Approach

1. Worktree `$AMS_SHARED/simcal-g4sim-digi/wt`, branch `perf/simcal-g4sim-digi` from main f744e72b0 (E2); uncommitted large outputs under `.simcal-work/` (git-excluded). Parallel work on `wip/*` branches in sibling worktrees, cherry-picked in package order.
2. Commit messages begin `simcal g4sim-digi:`; each sci-fix in its own commit with its regression test and ledger entry.
3. Before each commit, on the login host: the touched module tests, `tools/check_layering.py`, `tools/check_naming.py --base origin/main`. At the end of each package: one approved Slurm job on the committed tree (full `tools/run_all_checks.py`, the slow tier from WP1a through WP5, packaging checks), plus the common checks.
4. Python is normative; C++ follows it draw for draw. Repair limit: 3 iterations per package.
5. G5 and the R2 C++ review are requested once WP3's end-of-package job passes; G5 is written only at the maintainer's direct instruction.

## Deliverables

#### Deliverables

- Code: `g4sim_simcal_eval.py`, `g4sim_digi/` (`g4sim_digi.cc`, `Samplers.hh`, `CMakeLists.txt`, `sources.txt`, `g5_confirmed.txt`), `core/simulation/digitize.py`, `core/simulation/efficiency_map.py`, `core/simcal/design_g4sim.py`, `chain.py`, `toy.py`; `tools/bench/simcal_speed.py`.
- Tests: the WP2 base copy and comparison, WP6, WP1a grid and fuzz, WP1b, WP3, evaluator level, WP5, WP4, packaging scan; `MISSING_FILE_ARGS` entry; `tools/module_timings.json` entry; the three WP3 tests changed by design.
- Records: this card, its registry entries, `simcal-status.json`, `simcal-gates/g4sim-digi.md`, `simcal-performance.md`, `docs/evidence/sci-fixes.json`, two advisories, `CHANGELOG.md`, `VALIDATION.md`, `g4sim-approvals.md` entries.

## Acceptance Criteria

#### Decisions this phase depends on

- D-1 to D-5 and the int bounds (2^26 for an int `resolution_scale`, 2^53 otherwise): A67.
- The task scope, gate items and readings, sci-fix classes (three S1, two S2) and two advisories, the `g4sim-approvals.md` exception, the review arrangements, the S1 sign-off: A68.
- The written Part B text: the author's approval, recorded in A67 (record-only commit) before any judged run.
- Routine engineering (names of private helpers, test layout, the benchmark cases below) is recorded in the execution log.

#### Thresholds and test designs

Fixed before any run; never loosened.

- Bit identity: every equivalence test asserts exact equality (float.hex or integer equality), never a tolerance.
- WP2: HEAD's `G4simEvaluator` equals the f744e72b0 copy (`tests/core/simcal_g4sim_eval_base_f744e72b.py`, new, two marked edits) by float.hex on `evaluate` (two batches), `birks_bound_shift` +/-1, `resample` and `evaluate_from`, over the scenarios of `tests/core/test_simcal_g4sim_eval_base.py` (new; couplings quantile and g4sim; timing on; LY by analytic reweighting; PDE routes 2_1 and 3; moved theta); the SHA-256 of the base outputs from the baseline Slurm job asserted where (Python, NumPy, SciPy, machine, CPU model, SIMD) match. On the site a skip is a failure, except a CPU/SIMD mismatch (no single-model partition feature) when the base comparison ran in the same job.
- WP6, WP1a, WP1b, WP3, WP5, WP4: the Validation lists of the specification, each test fixed before it is run; fuzz slow tier at least 10,000 jobs within 600 s, at least 30 % "both succeed" per half and at least one job per applicable outcome row; WP4 version list empty until an adversarial run is recorded in `simcal-performance.md`.
- T1 `prior_gates_static` (phase-5 item 2), login host: this task changes no protected file; judged against the inherited base as A45 reads it.
- T2 `default_off_identity` (phase-5 item 4), capture environment (conda `ml`, Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1, one BLAS thread): the 32 new-id golden cases byte-identical, the old-id cases as A52 reads them; judged after WP4's version list is final.
- T8 `prior_gates_rerun` (phase-5 item 3), frozen commit, Slurm, each submission approved: every earlier item passes by its own rule with the A49/A53 (phase-4 `generic_layer`) and A59/A61 (phase-3 part E) readings. T8 gives no evidence on the g4sim evaluator or digitizer.
- Speed (indicative, not a gate; Slurm, one CPU): one `evaluate` at 10^4 events, timing off, `g4sim_digi`, warm cache: >= 5x (coupling g4sim), >= 4x (quantile); toy `reference` at exposure 2,000: about 1.8x on one core, 2x or more with workers.
- Benchmark design (rule 2), fixed here: `tools/bench/simcal_speed.py` cases `eval-g4sim-10k`, `eval-quantile-10k` (10^4 events, 4 volumes x 8 bins x 4 channels, 30 dE/dx classes, 12 observables; first call and 3 warm calls at moved theta; python and g4sim_digi), `digitize-2k-off`, `digitize-2k-on` (2,000 events, Python against the binary run only), `toy-reference-500`, `-1000`, `-2000` (B = 500, 3 theta, 12 observables, 5,000 MC events; scipy, fast path with 1 and 4 workers); 3 repetitions; one CPU. Unavailable variants are recorded as "not available" at the baseline. Before/after compared in one job on two detached worktrees.

## Validation

#### Environment

- Login host, `nice`, at most 4 processes, `OMP_NUM_THREADS=1`; never the full unittest suite on the login host.
- Tests and T2: conda env `ml` (`$HOME/software/miniconda3/envs/ml/bin/python`: Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1, glibc 2.34, x86_64). CI pins SciPy 1.17.1.
- Compiler: g++ 11.5.0 (C++17), CMake 3.26.5 on the login host; compute nodes probed by the baseline job.
- Slurm: partition `edr1-al9_short_serial` (4 h limit, QoS up to 24 CPUs per job), account `ams`, nodes hpa-wn[05-24] (Intel Xeon, Cascadelake); the partition offers no CPU-model feature, so no `--constraint`. Job outputs under `<worktree>/.simcal-work/slurm/<wp>/<jobid>/`; each submission approved by the user.
- hep-research 0.75.0 (main f744e72b0); `CORE_VERSION` 2.0.0, geant4 adapter 0.20.0. Geant4 is not run.

#### Risks and stop points

- The author asks for changes to the written Part B text: one further Part B commit, then ask again.
- A Slurm submission is ready: STOP for the user's approval (E7.3).
- A sci-fix outside the approved three S1 and two S2, an S1 entry that cannot reach C3 and D2: STOP.
- G5 pending, the C++ review or the final review not back when everything else is done: end in that state.
- A gate conflict in T1, T2 or T8 outside the approved readings: STOP (E7.4).

#### Execution log

- 2026-12-05 session 1: worktree created at f744e72b0; preflight: `restore_spec.py` e2f4365c... OK, A66 last, Appendix E ends at 731; environment probed on the login host. WP0 Part B commit bf8b6cc52 (A67, A68, `g4sim-approvals.md`, Part B 4177 lines, Appendix E 732-758, EXPECTED 2929a454...; index diff: D83 proposal text only). Two consistency edits untagged as item 725 does (item 752, D83 "raise (1)-(8) and (10)-(23)"; item 757, the stub outside the hash). The author's approval of the written text is pending.
- 2026-12-05: the author approved the Part B text as written (A67 Where applied, ea8fe91bb). Benchmark commit 16599628c. Baseline job 8206273 (WP0 end-of-package; 4 CPUs, 16 GB, 3 h 55 min limit): node hpa-wn10, AMD EPYC 9654, Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1; elapsed 40 min 46 s, MaxRSS 2.08 GB, sacct FAILED. Steps: probe, g++ build, WP2 base hash 8e493ee7... (recorded in `test_simcal_g4sim_eval_base.py`, f5b9b0b63), benchmark (one CPU, `bench.json`) completed; `run_all_checks` failed: naming (the name `tmp` in the benchmark script, fixed in 5a278a4ae with the same name in `run_g4sim_digi`), and four unit tests of the base code: `test_photon_likelihood_time` vertex-edge fit (fails on the Cascadelake login host too, in the same environment), `test_hep_detector_audit` F04 `build_response.py`, `test_simcal_phase5_gates` `test_base_tree_cases` (also under `ams_optional`) and `test_bc_fragmentation` (5.46e-17 != 0); the last three pass on the login host at 16599628c. Packaging and the must-run step did not run (the script stopped). The partition's nodes mix CPU models (login host Cascadelake, hpa-wn10 AMD EPYC 9654) and offer no feature that selects one; benchmark comparisons run base and HEAD in the same job (Benchmarks).
- 2026-12-05, the author's decisions (written to the agent directly): end-of-package jobs may be submitted without asking each time (resubmits, cancels, T1/T2/T8 and other jobs still ask); pass rule for end-of-package jobs: `run_all_checks` at the commit and at the base f744e72b0 on the same node in the same job, passing when the commit has no failure the base lacks, the four base failures above recorded as pre-existing (asked under Stop and ask, a failing test outside WP3); the S1 entries of rule 13 proceed at the evidence obtained, graded honestly with any shortfall in `gaps`.
- 2026-12-05: WP6 sci-fix 26fcf20b0 and records 4b9c89153 (G4SIM-EFFMAP-ROW-BY-BIN, S2, C2 D3: one exhaustive record over every bin list of length 0-5 over 0..4; `g4sim_digi` is the same assistant's port, so its comparison is consistency evidence, not the independent implementation the card proposed; advisory SFA-2026-067). WP1a C++ 4d5698c55..468194108 (conditions refusal, build identity, `--no-times` and grid, rejections, BTPE, int64 checks, squares) and Python b210486e2, d8d2f4f5d (canonical job, eligibility, evaluator call with the error rule); fuzz test 87134e445: fast tier 800 jobs, slow tier 10,000 jobs (seed 681200831, 40 s on the login host), no outcome outside item 9's table; its one finding on a branch without WP6 (a mapped transit with a gap: Python map-bin, C++ rows) is the WP6 case. End-of-package job 8206334 at 5a278a4ae (WP2, WP6 and the WP1a code; 8 CPUs, 24 GB) under the pass rule above.
- 2026-12-05: job 8206334 (hpa-wn10) FAILED in 9 min: compute nodes have no cmake; the job scripts now take CMake 3.31.10 from the PyPI cmake wheel kept with the task's working notes. Job 8206355 at eb7673c1a (hpa-wn10, AMD EPYC 9654, 8 CPUs; WP2, WP6, WP1a and the WP1a records) FAILED (1:23:36): the base failures recur and three failures are new at the commit, all in the task's own tests: `test_g4sim_digi_fuzz`'s conditions-null probe wrote a bin table of five-field rows (the generator's "five fields" mutation) through the bin writer; two subprocess calls without `timeout=` (`test_subprocess_timeouts`); the task's 13 new test modules without a recorded timing (`test_run_all_checks` timing coverage: 76 > 73). The job stopped at the comparison (set -e), so its packaging and must-run steps did not run; the must-run patterns, evaluated afterwards on the job's check JSON, match no skipped g4sim_digi test (the pattern 'squares' also matched two ACTS least-squares tests that skip without the T07 build, so it is narrowed to the test name 'follow_cpython_squares'). Fixed in the addendum below.
- 2026-12-05/06: C++ review (rule 8; the author: "C++ review, allow you run without my approval"), hep-review/1 on materials frozen at f39206124: context `g4sim-digi-cxx-r2`, two fresh-context reviewers (static reading; non-author declared, fresh context observed, no other evaluations seen advisory), achieved R2: O1 draw order and O4 floating-point identity supported, O2 int64 sites supported, O3 refusal classes violated by one minor finding (BTPE gave a count where Python's math.log(v <= 0) raises, N_b of order 2^53 and above). Fixed in 22754e999 (exit 2, `btpe-log-domain`; test-only hook `--test-binomial`) and verified by a third fresh-context reviewer (context `g4sim-digi-cxx-r2-fix1`, R2, supported); records 9028e21c9 (follow-up of G4SIM-DIGI-PYTHON-REFUSALS, advisory SFA-2026-067). Suggested obligations not taken: the `--uniforms` gate entry narrows its decimal arguments to uint32 without a check (gate tool, not the digitization path); the times mode's limit of 64 x 2^15 photons per bin (exit 2, acknowledged in the spec; the evaluator always runs `--no-times`). Records exported with the task's working notes.
- 2026-12-05/06: job 8206412 at f39206124 (hpa-wn23, AMD EPYC 9654, 8 CPUs; WP1b, WP3, WP5, WP4: the WP4 job) FAILED (1:34:30): the WP4 adversarial test, full tier, passed with SciPy 1.16.1 and 1.17.1 (x86_64; every point identical, no wrong candidate accepted), the workers test passed (5 CPUs), the build's source hash a647451f matches the adapter's; `run_all_checks` at the commit and at the base: two failures new at the commit, the timing coverage and the subprocess timeout above (the fuzz test passed with this job's seed); a fifth pre-existing failure on this node (`test_assets_smoke` DDP with two gloo processes, failing at the base too). The job stopped at the comparison, so packaging, must-run and the benchmark did not run. The job steps now run packaging and must-run whatever the comparison gives and print one JOB RESULT.
- 2026-12-06: addendum: test fixes (the conditions-null probe skips a bin table the binary cannot carry; `timeout=` on the two subprocess calls; the 13 modules' timings from job 8206412) and WP4's version list: (`'1.16.1', 'x86_64'`) and (`'1.17.1', 'x86_64'`) added to `PPF_FAST_PAIRS`, recorded in `simcal-performance.md` with the baseline benchmark of job 8206273.
- 2026-12-05/06, the author's later decisions (written to the agent directly): "T1, T2, T8 allow you submit without my approval" (the judged runs need no further asking; resubmits and cancels still ask); "C++ review, allow you run without my approval"; "allow your append to simcal-task-registry.json" (the third registration); "allow g4sim_digi --uniforms" (the review's suggested check on the gate entry's arguments, bcb56914c, verified in context `g4sim-digi-cxx-r2-fix2`, R2, supported; test edges 1b56e1739); "all you push, merge, release" (push, pull request, merge, version bump and release for this task without further asking); "make this task with high parallel".
- 2026-12-06: frozen at 1b56e1739 (the WP4 list final, the C++ review fixes in and verified, the fuzz slow tier passed in job 8206412); source hash 60a8ab25 at the frozen commit; final end-of-package job 8206851 at the frozen commit; branch pushed, draft pull request #459. After the freeze only record-only commits land.
- 2026-12-06: CI on pull request #459 found two failures in the task's code (mypy types in design_g4sim; the hybrid test's wrapper on a non-ASCII path), fixed in 21e8cb4db; frozen again at 21e8cb4db (C++ unchanged since 8b4b251d3, source hash 60a8ab25); T1 and T2 passed on the login host at 8b4b251d3 and again at 21e8cb4db (T1 unchanged from base; T2 28 of 55 cases differing at both, rows identical to base, A52 and A38 tests pass); T8 dispatched at 8b4b251d3 (six submissions 8206911-8206916; the author: "Proceed without" the three missing recorded files, reported not judged); end-of-package jobs 8206859 (8b4b251d3) and 8207162 (21e8cb4db). The author signed off the three S1 entries (4b5c80f73) and decided the release notes G5 as pending ("note that G5"): g5_confirmed.txt stays empty.
- 2026-12-06: job 8206563 (at f6cf66ee5, hpa-wn23): end-of-package steps passed (no failure new at HEAD; packaging; must-run); the job is marked FAILED only by a `tail -3` in the job script after both benchmark runs had written their results (script fixed). Its toy rows showed that the benchmark script never measured the fast path (it looked for a hook object the shipped module leaves None; the HEAD "scipy" row ran the listed fast path), fixed in 5bcd52e49 (scipy forces the plain call, fast-1/fast-4 force the guarded path; V_std bit-identical across the three in a login smoke run). Frozen again at 5bcd52e49 (C++ unchanged, source hash 60a8ab25); T1 and T2 passed on the login host at 5bcd52e49. The author chose "Cancel all stale": jobs 8206851, 8206859, 8207162 and the T8 submissions at 8b4b251d3 (8206911-8206916) were cancelled, not judged; the end-of-package job at 5bcd52e49 is 8207252 and T8 at 5bcd52e49 is 8207262-8207267 (same dispatch edits: guards, misc --mem=64000M, no --constraint, the three recorded files missing).
- 2026-12-06: closing entry (record only). The frozen commit is 5bcd52e49 (5bcd52e4921da20644de85964ce4aae7742285df); the earlier freezes named above (1b56e1739, 8b4b251d3, 21e8cb4db) are superseded. C++ unchanged since 8b4b251d3, source hash 60a8ab25 (fp_contract off, gcc 11.5.0). End-of-package job 8207252 at 5bcd52e49 (hpa-wn20, AMD EPYC 9654, sacct COMPLETED): `run_all_checks` at 5bcd52e49 and at the base f744e72b0 on the same node, no failure new at HEAD (pre-existing at both: the `test_photon_likelihood_time` vertex edge, phase-5 `test_base_tree_cases` (unit and `ams_optional`), `test_bc_fragmentation` committed output, the hep_ml DDP gloo smoke test); packaging (rule 11) OK; must-run OK; the WP4 adversarial test, full tier, passed on the `ml` env and with `NODE_PY`; the workers test (5 CPUs) passed; JOB RESULT PASS. The same job's benchmark (base code 16599628c on one CPU, 5bcd52e49 on five; 3 repetitions; BLAS and OpenMP threads 1) is recorded in `simcal-performance.md` (e0c46cf6a): digitize-2k-off and -on 14.1x and 12.8x with `g4sim_digi`; eval-g4sim-10k warm 9.04 s at the base, 6.51 s Python (WP2, 1.39x), 1.27 s `g4sim_digi` (7.1x; indicative target 5x); eval-quantile-10k warm 13.99 s, 11.47 s Python (1.22x), hybrid 1.78 s (7.9x; target 4x); toy-reference-2000 22.24 s, fast-1 11.38 s (1.95x; about 1.8x expected), fast-4 7.36 s (3.0x; 2x or more expected); toy `V_std` bit-identical across base scipy, scipy, fast-1 and fast-4; scipy at 5bcd52e49 4-7 % slower than the base, not explained; the `g4sim_digi` rows carry "G5 not confirmed". T8 at 5bcd52e49 (Slurm 8207262-8207267 and the `login.sh` merge; `NODE_PY` Python 3.13.18): p0 Appendix C, p0 named, p0 fixtures, p1 gates 1-2 and p2 gates 1-3 pass; p3 part E fails only by the 10 `zdc_fit_g4` tasks (`simcal.legacy_schema_id_removed`, A59/A61); p4 `contrib_negatives` and `g4sim_binding` pass, `generic_layer` fails by its literal commit clause only, its 11 tests passing, through 342c0ded3 (A49/A53), 53f6129bb (on the base before the task) and 1f93d59a2 (this task's WP3 commit); the author approved this as a reading, A69 ("Approve as a reading", record 5683c02f0). T8 passes with the A45, A49/A53, A59/A61 and A69 readings; the three recorded files of p1_gate2, p2_gate2 and p2_gate3 were missing, so differences from recorded evidence are reported, not judged ("Proceed without"); no `--constraint` (no CPU-model feature), T8 recorded as exempt. T8 gives no evidence on the g4sim evaluator or digitizer, and on WP4 only because (1.17.1, x86_64) is listed and job 8206412 ran the adversarial test with `NODE_PY`. CI on pull request #459: all checks pass (33 pass, 3 skipped) after 21e8cb4db. Checklist: WP0 to WP4 ticked; Records left open, because the final review of rule 12 (a lead session the user starts, on 5bcd52e49) has not run and G5 is pending (`g5_confirmed.txt` empty; request prepared at 5bcd52e49, source hash 60a8ab25); the gate record `simcal-gates/g4sim-digi.md`, the per-package `CHANGELOG.md` entries and the `VALIDATION.md` entry for the task's gates were being written alongside this entry and were uncommitted when it was written.

## Open Questions

- The default threshold M of `digi-assess` (10 core-minutes) is a proposal; the final report gives the projections on the site.
- Changing `g4sim_digi`'s below-threshold encoding would let jobs with a threshold below 0 use C++ (left for the author).

## References

- `docs/dev/simulator-calibration/simcal-task.md` Part A (E1-E12); `docs/dev/simulator-calibration/simcal-approvals.md` A45, A49, A52, A53, A58, A59, A61, A64, A66, A67, A68.
- Part B sections 5.1, 6.6, 6.7, 7.1, 11.4, 14, 14.1; C11, C12, C24; D31, D83, D84, D87; Appendix E items 732-758.
- `docs/dev/geant4-architecture/g4sim-approvals.md` (After S9), `g4sim-task.md` E7 item 2 (G5), `g4sim-performance-budget.md`.
- `simcal-tasks/simcal-edges.md`, `simcal-gates/simcal-edges.md` (precedent).
