# Simulator calibration gate record: re-digitization through `g4sim_digi`, conditions in C++, guarded toy inverse CDFs (task g4sim-digi)

Placeholders: `$AMS_SHARED` is the maintainer's folder in the site's shared Ceph work area (also reached as `~/AMS/<user>`).

**State: gates recorded, the final review of rule 12 done (record findings corrected, A70); G5 confirmed by the
maintainer after 0.76.0 (G4SIM-DIGI-G5).** T1 and T2 pass at the frozen commit
5bcd52e49 (login host): unchanged from the f744e72b0 base under the A45 reading, the old-id cases as A52 reads them. T8
(item 3, Slurm 8207262-8207267 and the `login.sh` merge, at 5bcd52e49) passes with the A45, A49/A53, A59/A61 and A69
readings. The end-of-package job 8207252 at 5bcd52e49 passes under the author's pass rule of 2026-12-05 (no failure the
base lacks). The C++ review of rule 8 achieved R2, its one finding fixed and verified. The maintainer signed off the
three S1 entries. G5 was pending at 0.76.0 and the maintainer confirmed it afterwards (G5 section below). The final
review by fresh-context reviewers (rule 12) ran on 2026-12-06 (Review, below).

- **Bit identity is the gate; speed is reported, not gated.** Every equivalence test asserts float.hex or integer
  equality. Job 8207252 ran `run_all_checks` at 5bcd52e49 and at f744e72b0 on the same node: no failure new at
  5bcd52e49; packaging (rule 11) and the must-run tests passed.
- **T8 gives no evidence on the g4sim evaluator or digitizer.** Under A59/A61 the phase-3 Geant4 tasks are refused
  with `simcal.legacy_schema_id_removed` before any evaluator runs; this task's own evaluator-level and equivalence
  tests on synthetic inputs are the evidence. On WP4, T8 is evidence only because the node interpreter's pair
  (1.17.1, x86_64) is listed and job 8206412 ran the adversarial test with that interpreter (passed). T8's verdicts are
  statistical: evidence that WP4 changes no gate verdict, not a bit-identity check (WP4's tests and T2 are).
- **T8 passes with a new reading, A69.** Phase-4 `generic_layer` fails by its literal commit clause only, its 11 tests
  passing: the commits named are 342c0ded3 (A49/A53), 53f6129bb (on the base before the task) and 1f93d59a2 (this
  task's WP3 commit, a hep-detector `muon-detector.md` edit committed with core changes). The author approved this as a
  reading on 2026-12-06 (A69: "Approve as a reading").
- **Sci-fixes.** Three S1 and two S2 entries, as A68 approves, with advisories SFA-2026-067 and SFA-2026-068, all
  graded C2 D3 (the S1 target was C3 D2; the author's decision of 2026-12-05 lets them proceed at the evidence obtained,
  shortfall in `gaps`). The S1 entries are signed off (4b5c80f73); no S1 entry of the ledger is unsigned.

Passing checks show software consistency, not physical validity.

| Field | Value |
| --- | --- |
| Task | task card `simcal-tasks/g4sim-digi.md` (a named task under Part A, not a section 17 phase; A67, A68) |
| Worktree | `$AMS_SHARED/simcal-g4sim-digi/wt` (separate worktree; T8 on a detached worktree `.simcal-work/t8-5bcd52e4921da20644de85964ce4aae7742285df` created for the dispatch) |
| Branch | `perf/simcal-g4sim-digi`, from `main` f744e72b0 (release 0.75.0); WP0 records bf8b6cc52; A67 Where applied (the author's approval of the Part B text) ea8fe91bb; pull request #459 |
| Frozen commit | **5bcd52e49** (5bcd52e4921da20644de85964ce4aae7742285df). Earlier freezes, superseded: 1b56e1739, 8b4b251d3, 21e8cb4db (21e8cb4db: CI fixes, mypy annotations in `core/simcal/design_g4sim.py` and the hybrid test's wrapper script quoting the path and writing UTF-8, found by the hostile-paths CI job; 5bcd52e49: `tools/bench/simcal_speed.py` measures the toy's scipy, fast-1 and fast-4 variants, where it had looked for a hook object the shipped module leaves None). C++ unchanged since 8b4b251d3 |
| Gate commits | baseline (benchmark script, rule 2) 16599628c, base-output hash f5b9b0b63; WP2 13c818e5a; WP6 sci-fix 26fcf20b0, records 4b9c89153; WP1a C++ 4d5698c55..468194108, Python b210486e2, d8d2f4f5d, fuzz 87134e445, records eb7673c1a; WP1b 65316ae38; WP3 1f93d59a2; WP5 d633c228f, c4c145411, d9245edc0; WP4 f39206124 (materials of the C++ review); review fix 22754e999, records 9028e21c9; test fixes 54c2580f1; WP4 version list ce748a7c3; `--uniforms` bcb56914c, its test edges 1b56e1739; packaging scan test 8540cfd81; geant4 adapter 0.21.0 8b4b251d3; CI fixes 21e8cb4db; benchmark fix and freeze 5bcd52e49. Record-only commits after the 21e8cb4db freeze: 4b5c80f73 (S1 sign-off), e44424ef8 (card log); after 5bcd52e49: facf364e6 (card log), e0c46cf6a (performance record), 5683c02f0 (approval A69) |
| Task-card SHA-256 (as registered before any judged run) | `e5f493129b0c0c8e8a445a014b45b5ca93713bebdd3cfc7838481f7ca7848a6a` (`card_commit` 5a7bf5513, registry 4e3cc42f5). Later registrations, execution log only: `44c4244ce9e5077fc84de3e20f6f90c32143c833107c942aa153aabbeba9ca51` (645cadaa9), `490fa9bb0b4b4d769bdaa34363dbb9efcecde4f2780913a3788fcdd7dc680745` (f6cf66ee5, registry 7908316db), `089421c9426b99f6234ec94208b7469b613bb0fc5fded132a15ad732b8ffdf2b` (df6fdd460; execution log and checklist; registered in the same commit as this record), `65dc0804a01dc3f29f093be974273d98b3051f7b9984e59268adee675c229533` (fix/private-paths, PR #469: placeholder edit of private paths, content unchanged (maintainer, 2026-12-06)) |
| Environment | Login host, `nice`, at most 4 processes, one BLAS thread: conda `ml` (Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1, glibc 2.34, x86_64), the capture environment; g++ 11.5.0, CMake 3.26.5. Slurm: the serial partition and account named in the card; nodes of mixed CPU models with no selecting feature (the task's jobs ran on AMD EPYC 9654 nodes, the login host is Intel Cascadelake); CMake 3.31.10 from the PyPI `cmake` wheel on compute nodes. T8 node interpreter (`NODE_PY`): Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1; the `login.sh` part (phase-4 gate and merge) ran under Python 3.13.18 (`p4/gate.json` provenance) |
| Versions | hep-research 0.75.0 plus this branch; `CORE_VERSION` 2.0.0 unchanged; geant4 adapter 0.20.0 -> 0.21.0 (8b4b251d3: `g4sim_digi` and `g4sim_simcal_eval.py` assets changed); contracts unchanged; Geant4 not run. Version numbers are proposals assigned at merge |
| G5 source hash | `60a8ab2532dd1536c8afabf904dd360a64acd789b776e15ac6399ba9006c292a` (gcc 11.5.0, `fp_contract` off), unchanged since 8b4b251d3; built and printed in job 8207252 at 5bcd52e49 |
| Approvals | A67 (D-1 to D-5, int bounds), A68 (scope, gate items and readings, sci-fix classes, advisories, review arrangements, S1 sign-off); A67 Where applied (Part B text, ea8fe91bb); A69 (2026-12-06, T8 reading of phase-4 `generic_layer`: "Approve as a reading"). The author's decisions written to the agent: "allow S1 evidence"; "Compare with base"; "End-of-package Slurm jobs, allow you submit without my approval"; "T1, T2, T8 allow you submit without my approval" (2026-12-05/06; the T1, T2 and T8 runs below were submitted under it); "C++ review, allow you run without my approval"; "allow your append to simcal-task-registry.json"; "all you push, merge, release"; "allow g4sim_digi --uniforms" (bcb56914c); "make this task with high parallel"; "Proceed without" (the three missing T8 recorded files); "note that G5"; "Cancel all stale"; the S1 sign-off script run by the author |
| Evidence folder | `<worktree>/.simcal-work/slurm/` (`baseline/8206273/`, `eop/8206334/`, `eop/8206355/`, `wp4/8206412/`, `wp4/8206563/`, `wp4/8207252/`, `t1/login-t1-20261206T022445/`, `t2/login-t2-20261206T022445/`); T8 `<worktree>/.simcal-work/t8-5bcd52e4921da20644de85964ce4aae7742285df/.simcal-work/t8-dispatch/`; C++ review records exported with the task's working notes (outside the repository) |
| Date | 2026-12-06 |

## Gates and thresholds (card "Thresholds and test designs")

| # | Threshold as registered | Observed | Verdict | Evidence |
| --- | --- | --- | --- | --- |
| BI | Bit identity: every equivalence test asserts exact equality (float.hex or integer equality), never a tolerance | test design as registered; the equivalence modules below assert float.hex or integer equality. Whether any equivalence test uses a tolerance is for the final review (rule 12) to confirm | pass by design; final review pending | the task's test modules (This task's tests) |
| WP2 | HEAD's `G4simEvaluator` equals the f744e72b0 copy (`tests/core/simcal_g4sim_eval_base_f744e72b.py`, two marked edits) by float.hex over the scenarios of `tests/core/test_simcal_g4sim_eval_base.py`; SHA-256 of the base outputs asserted where the environment matches; on the site a skip is a failure except a CPU/SIMD mismatch with the base comparison in the same job | base-output hash `8e493ee7…` computed at 16599628c in baseline job 8206273 (AMD EPYC 9654; Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1), committed in f5b9b0b63. Job 8207252 at 5bcd52e49: no failure new at HEAD; the must-run pattern `test_simcal_g4sim_eval_base` passed (must-run OK) | pass | `test_simcal_g4sim_eval_base.py`; `baseline/8206273/`; `wp4/8207252/checks-head/`, `8207252.log` (must-run) |
| WP6 | Validation "WP6": gaps, errors, memo, complete maps through the fast path; the 13 modules of WP6 item 3 unchanged | sci-fix 26fcf20b0 (G4SIM-EFFMAP-ROW-BY-BIN, S2, C2 D3): one exhaustive record over every bin list of length 0-5 over 0..4; the `g4sim_digi` comparison is consistency evidence only (same author's port). Job 8207252 at 5bcd52e49: no failure new at HEAD | pass | `docs/evidence/sci-fixes.json` G4SIM-EFFMAP-ROW-BY-BIN; `VALIDATION.md` G4SIM-EFFMAP-ROW-BY-BIN; `wp4/8207252/checks-head/` |
| WP1a | Validation "WP1a": the physics/options grid, run order and errors, every "Python raises, C++ rejects" case, the canonical job, eligibility, squares (skip on the site is a failure), build identity | C++ 4d5698c55..468194108, Python b210486e2, d8d2f4f5d; BTPE log-domain fix 22754e999 (C++ review O3 F1); `--uniforms` exact decimal parsing bcb56914c (its new test fails on the parent). Job 8207252 at 5bcd52e49: built as shipped (source hash `60a8ab25…`), no failure new at HEAD, must-run patterns `test_g4sim_digi` and `follow_cpython_squares` passed | pass | `tests/adapters/test_g4sim_digi_equiv.py`, `test_g4sim_digi.py`, `test_g4sim_digi_canonical.py`, `test_g4sim_digi_build.py`; `wp4/8207252/` |
| FZ | Fuzz slow tier at least 10,000 jobs within 600 s; at least 30 % "both succeed" per half; at least one job per applicable outcome row; seeded and logged | login host at 87134e445 (before WP1b/WP3): fast tier 800 jobs, slow tier 10,000 jobs, seed 681200831, 40 s, no outcome outside item 9's table. Job 8206412 (Slurm slow tier, at f39206124): the fuzz test passed with that job's seed. Job 8206355: the conditions-null probe failed (a five-field bin table), fixed in 54c2580f1. Job 8207252 at 5bcd52e49 (HEP_SLOW_TESTS=1): the fuzz test passed, slow tier, 0 skipped, 70.6 s; no failure new at HEAD | pass | `tests/adapters/test_g4sim_digi_fuzz.py`; `wp4/8206412/`; `wp4/8207252/checks-head/` |
| WP1b | Validation "WP1b": hybrid against `coupled_digitize`, monotonicity in θ, exchanged uniforms bit for bit, truncated exchange file, per-channel wrap → `digitizer_divergence` | 65316ae38; job 8207252 at 5bcd52e49: no failure new at HEAD | pass | `tests/adapters/test_g4sim_digi_hybrid.py`; `wp4/8207252/checks-head/` |
| WP3 | Validation "WP3": conditions through the marker and side table, `no-iov`, missing event time, stale/missing keys, marker failures exit 2, dead channels, int gain cases | 1f93d59a2; "Python only" lifted; the three WP3 tests changed by design. Job 8207252 at 5bcd52e49: no failure new at HEAD | pass | `tests/adapters/test_g4sim_digi_conditions.py`; `wp4/8207252/checks-head/` |
| EV | Evaluator level: `python` against `g4sim_digi` through `evaluate`, `resample`, `evaluate_from` at the listed θ moves, identical outputs; ineligible call `evaluator.digitizer_ineligible`; route 1 never `g4sim_digi` | job 8207252 at 5bcd52e49: no failure new at HEAD | pass | `tests/adapters/test_g4sim_digi_evaluator.py`, `tests/core/test_simcal_design_g4sim_digitizer.py`; `wp4/8207252/checks-head/` |
| WP5 | Validation "WP5": recommendations, input handling, slice errors, `--apply`, the three findings, build errors, the self-check cache | d633c228f, c4c145411, d9245edc0. `g5_confirmed.txt` ships empty, so `g4sim_digi` plans cannot build until G5. Job 8207252 at 5bcd52e49: no failure new at HEAD | pass | `tests/adapters/test_g4sim_digi_assess.py`; `wp4/8207252/checks-head/` |
| WP4 | Version list empty until an adversarial run is recorded in `simcal-performance.md`; guarded path identical to scipy `ppf`; a wrong candidate always caught; band points recomputed, at least one point just outside accepted; 1 and 4 workers identical, 16 capped at the allocation | job 8206412 (f39206124, AMD EPYC 9654), full tier, SciPy 1.16.1 and 1.17.1: Poisson 4,442,273 and binomial 4,608,004 points all identical, 0 wrong candidates accepted, all in-band points recomputed, Poisson 1,876 of 3,896 and binomial 1,987 of 4,037 out-of-band points accepted; workers test (5 CPUs) passed. Pairs (`1.16.1`, `x86_64`) and (`1.17.1`, `x86_64`) added to `PPF_FAST_PAIRS` in ce748a7c3. Job 8207252 at 5bcd52e49: the adversarial test (full) passed on the `ml` env and on `NODE_PY` (3.13.18, NumPy 2.4.6, SciPy 1.17.1), the workers test (5 CPUs) passed | pass | `simcal-performance.md` "WP4 adversarial runs"; `wp4/8206412/`; `wp4/8207252/adv-ml.json`, `adv-node-py.json`, `8207252.log` |
| T1 | `prior_gates_static` (phase-5 item 2), login host: this task changes no protected file; judged against the inherited base as A45 reads it | at 5bcd52e49: no protected file changed by this task; the 5 rename-era protected harness files flagged at the head are flagged at f744e72b0 too; registry phase-0..4 entries base/head 70/70, none differing; the A38 Static test passes | fail by rule as at base; **unchanged from base (A45 reading): pass** | `t1/login-t1-20261206T022445/item2.json`, `a38-static.log`, `commit` (5bcd52e49) |
| T2 | `default_off_identity` (phase-5 item 4), capture environment (conda `ml`, Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1, one BLAS thread): the 32 new-id golden cases byte-identical, the old-id cases as A52 reads them; judged after WP4's version list is final | WP4's list final at ce748a7c3 (contains the capture pair, so the toy cases took the fast path). At 5bcd52e49: 55 cases, 28 differing at both HEAD and base (the 23 old-id cases and the 5 inherited `p5base_*` cases), none differing at only one; the rows identical to the base's, the other fields of the item equal; A52 (`GoldenAttestation`, 2 tests) OK; A38 Identity (7 tests) OK | fail by rule (5 new-id cases not byte-identical, at the base too); **unchanged from base (A70, the author's reading after the final review; A45; old-id cases as A52): pass** | `t2/login-t2-20261206T022445/item4-head.json`, `item4-base.json`, `a52.log`, `a38-identity.log`, `commit` (5bcd52e49) |
| T8 | `prior_gates_rerun` (phase-5 item 3), frozen commit, Slurm, each submission approved: every earlier item passes by its own rule with A49/A53 (phase-4 `generic_layer`) and A59/A61 (phase-3 part E). T8 gives no evidence on the g4sim evaluator or digitizer | at 5bcd52e49 (detached worktree created fresh for the dispatch; every merged item records `dirty` false), Slurm 8207262-8207267 and the `login.sh` merge under `NODE_PY` Python 3.13.18. p0 Appendix C, p0 named, p0 fixtures, p1 gates 1-2, p2 gates 1-3 pass. Phase-3 part E fails only by the 10 `zdc_fit_g4` tasks (`simcal.legacy_schema_id_removed`; A59/A61 reading). Phase 4: `contrib_negatives` and `g4sim_binding` pass; `generic_layer` fails by its literal commit clause only, its 11 tests passing, through 342c0ded3 (A49/A53), 53f6129bb (on the base before the task) and 1f93d59a2 (this task's WP3 commit, a `muon-detector.md` doc edit committed with core changes to `core/simcal/chain.py`, `core/simcal/design_g4sim.py` and `core/simulation/digitize.py`): **reading A69** (the author, 2026-12-06: "Approve as a reading"). The three recorded files for p1_gate2, p2_gate2 and p2_gate3 were missing: differences from recorded evidence reported, not judged (the author: "Proceed without"). No `--constraint`: the partition offers no CPU-model feature, so T8 is recorded as exempt (rule 2). WP4: `NODE_PY`'s pair (1.17.1, x86_64) is listed and job 8206412 ran the adversarial test with `NODE_PY` (passed), so T8's toy-chain gates ran on the fast path. Earlier T8 submissions at 8b4b251d3 (8206911-8206916) were cancelled by the author's decision ("Cancel all stale"), not judged | **pass with the A45, A49/A53, A59/A61 and A69 readings** | `t8-dispatch/rerun-merged.json` (SHA-256 `32a4bbb44e5614832533efda0fd0fb2048d5e2fba3f13a9dd882e3687a36a121`), `t8-dispatch/p4/gate.json` (SHA-256 `5532fcdbc97496a1001942ff12c83d902788271c0f96a883a0d246f3518ca1d8`), `t8-dispatch/login.log`, `submitted.txt`, `dispatch.json`, `submit.sh`, `p3/` |
| EOP | End-of-package job at the frozen commit (rule 3), the author's pass rule of 2026-12-05: `run_all_checks` at the commit and at f744e72b0 on the same node in the same job, passing when the commit has no failure the base lacks | job 8207252 (hpa-wn20, AMD EPYC 9654, COMPLETED) at 5bcd52e49 and at the base: no failure new at HEAD; pre-existing at both: `test_photon_likelihood_time` vertex edge, phase-5 `test_base_tree_cases` (unit and `ams_optional`), `test_bc_fragmentation` committed output, hep_ml DDP gloo smoke; packaging (rule 11) OK; must-run OK; adversarial test full on `ml` and `NODE_PY` passed; workers test (5 CPUs) passed. JOB RESULT PASS | pass | `wp4/8207252.log`, `wp4/8207252/checks-head/`, `checks-base/`, `packaging.json`, `head.log`, `base.log` |
| CI | CI on pull request #459 | all checks pass (33 pass, 3 skipped) after 21e8cb4db | pass | pull request #459 |
| SP | Speed (indicative, not a gate; Slurm, one CPU): `evaluate` at 10^4 events, timing off, `g4sim_digi`, warm cache: ≥ 5x (coupling g4sim), ≥ 4x (quantile); toy `reference` at exposure 2,000: about 1.8x on one core, 2x or more with workers | job 8207252 (base code 16599628c on 1 CPU, 5bcd52e49 on 5 CPUs; 3 reps; threads 1): eval-g4sim-10k warm 9.04 s -> `g4sim_digi` 1.27 s (7.1x; Python 6.51 s, 1.39x, WP2); eval-quantile-10k warm 13.99 s -> hybrid 1.78 s (7.9x; Python 11.47 s, 1.22x); digitize-2k-off 0.682 -> 0.0483 ms/event (14.1x), -on 0.666 -> 0.0520 ms/event (12.8x); toy-reference-2000 22.24 s -> fast-1 11.38 s (~1.95x), fast-4 7.36 s (~3.0x). Toy `V_std` bit-identical across base scipy, scipy, fast-1, fast-4. scipy at 5bcd52e49 is 4-7 % slower than base, not explained. The `g4sim_digi` rows carry "G5 not confirmed" | reported (not a gate) | `simcal-performance.md` "After"; `wp4/8207252/bench-base.json`, `bench-head.json` |
| BM | Benchmark design (rule 2), fixed in the card: cases, sizes, 3 repetitions, one CPU, before/after in one job on two detached worktrees; unavailable variants recorded as "not available" at the baseline | baseline job 8206273 at 16599628c ran every case, `g4sim_digi` and the fast path recorded as not available at the base; job 8207252 ran the base code and 5bcd52e49 one after the other on the same node (fast-4 with 5 CPUs). Job 8206563 (f6cf66ee5) showed the benchmark never measured the toy fast path; fixed in 5bcd52e49. Deviation (final review): the 5bcd52e49 half ran on five CPUs, not one; its other variants are single-threaded | pass, deviation recorded in `simcal-performance.md` | `simcal-performance.md`; `baseline/8206273/bench.json`; `wp4/8207252/` |

## Acceptance criteria of the specification (common checks, records, packaging, ledger)

| # | Criterion | Observed | Verdict | Evidence |
| --- | --- | --- | --- | --- |
| A-T | Every existing test passes unchanged except the three WP3 tests and the additive edits; the tests that build `g4sim_digi` run on the site; the author's pass rule (2026-12-05) | job 8207252 at 5bcd52e49: no failure new at HEAD (pre-existing failures as in the EOP row); the WP3 tests changed by design: `test_simulation_conditions.py`, `test_simcal_g4sim_binding.py`, `test_simcal_design_g4sim.py`. Earlier jobs 8206334 (no cmake on compute nodes), 8206355 (three task-test failures, fixed in 54c2580f1), 8206412 (timing coverage and subprocess timeout, fixed in 54c2580f1) failed; 8206851, 8206859, 8207162 cancelled ("Cancel all stale"), not judged | pass | `eop/8206334/`, `eop/8206355/`, `wp4/8206412/`, `wp4/8207252/` |
| A-P | Packaging (rule 11): `tools/check_packaging.py`, `tests/tools/test_shipped_links.py` and the packaging scan test pass | job 8207252: packaging step OK (5 tests), scan 5,635 files, no finding | pass | `wp4/8207252/packaging.json`, `8207252.log`; `tests/tools/test_g4sim_digi_packaging_scan.py` |
| A-S | Sci-fix ledger: each entry meets its severity's minimum or records why not in `gaps`; classes as A68 (three S1, two S2, two advisories); S1 sign-off | G4SIM-EFFMAP-ROW-BY-BIN (S2), G4SIM-DIGI-PYTHON-REFUSALS (S2, follow-ups ff22ee412 and 22754e999), advisory SFA-2026-067; G4SIM-DIGI-BTPE-K-SQUARED, G4SIM-DIGI-INT64-RANGE, G4SIM-DIGI-SQUARES-LIBM-POW (S1), advisory SFA-2026-068; all C2 D3, shortfall in `gaps`. **S1 sign-off:** the maintainer signed the three S1 entries on 2026-12-06 (4b5c80f73); no S1 entry in the ledger is unsigned | pass | `docs/evidence/sci-fixes.json`; `VALIDATION.md` G4SIM-EFFMAP-ROW-BY-BIN, G4SIM-DIGI-WP1A-SCIFIXES, G4SIM-DIGI-BTPE-LOG-DOMAIN |
| A-N | Named task (rule 12): card registered before any judged run; gate record, status entry and `VALIDATION.md` entry written | card registered at 5a7bf5513 (2026-12-05T20:48:19Z) before the baseline job and any T1/T2/T8 run; this record and the `simcal-status.json` entry; the `VALIDATION.md` entry for the task's gates (G4SIM-DIGI-GATES) is written separately | recorded | `simcal-task-registry.json`; `simcal-status.json` |

## This task's tests

New test modules (count of `def test_` methods); each passed in job 8207252 at 5bcd52e49 (no failure new at HEAD) and,
where a must-run pattern names it, was not skipped.

| Test | Kind | Result |
| --- | --- | --- |
| `tests/core/test_simcal_g4sim_eval_base.py` (3) | WP2 base comparison by float.hex, base-output hash | pass (must-run) |
| `tests/core/test_simcal_g4sim_eval_cache.py` (12) | WP2 cache | pass |
| `tests/core/test_simulation_efficiency_map_rows.py` (7) | WP6 gaps and errors (negative: `map-bin` on the parent of 26fcf20b0) | caught; pass |
| `tests/adapters/test_g4sim_digi_equiv.py` (34, with bcb56914c) | WP1a grid and rejections; the `--uniforms` test of bcb56914c (fails on the parent: KEY0 = 2^32 gave the uniforms of key 0) | caught; pass (must-run `test_g4sim_digi`, `follow_cpython_squares`) |
| `tests/adapters/test_g4sim_digi_scifix_oracles.py` (5) | WP1a sci-fix oracles; the regression tests of the fixes 4d5698c55, c436c03c2, 51a22c719, 468194108, ff22ee412 and 22754e999 have their parent records in `docs/evidence/sci-fixes.json` | caught at the parents (ledger); pass |
| `tests/adapters/test_g4sim_digi_canonical.py` (10), `test_g4sim_digi_build.py` (6) | canonical job, eligibility, build identity | pass |
| `tests/adapters/test_g4sim_digi_fuzz.py` (1 driver) | fuzz, fast and slow tiers | pass (slow tier at 5bcd52e49 in job 8207252, HEP_SLOW_TESTS=1: 1 test, 0 skipped, 70.6 s; earlier in job 8206412) |
| `tests/adapters/test_g4sim_digi_hybrid.py` (16) | WP1b | pass |
| `tests/adapters/test_g4sim_digi_conditions.py` (11) | WP3 | pass |
| `tests/adapters/test_g4sim_digi_evaluator.py` (11), `tests/core/test_simcal_design_g4sim_digitizer.py` (11) | evaluator level, `evaluator.digitizer` | pass |
| `tests/adapters/test_g4sim_digi_assess.py` (27) | WP5 `digi-assess`, self-check, G5 gate | pass |
| `tests/core/test_simcal_toy_ppf.py` (21) | WP4 adversarial (wrong candidate always caught; points just outside the band accepted as positive control), workers | caught; pass (full tier on `ml` and `NODE_PY` in job 8207252) |
| `tests/tools/test_g4sim_digi_packaging_scan.py` (3) | packaging scan over the task's shipped code | pass |

## Decisions recorded in this task (routine engineering, card "Decisions")

- The compute nodes have no `cmake`; the job scripts take CMake 3.31.10 from the PyPI `cmake` wheel kept with the task's
  working notes (job 8206334).
- The must-run pattern `squares` is narrowed to the test name `follow_cpython_squares` (it also matched two ACTS
  least-squares tests that skip without their build).
- Job steps run packaging and must-run whatever the comparison gives and print one JOB RESULT (after job 8206412).
- Benchmark comparisons run the base and HEAD in the same job, since the partition mixes CPU models with no feature to
  select one; for the same reason T8 has no `--constraint` (recorded as exempt).
- The benchmark script forces the plain call for the scipy variant and the guarded path for fast-1 and fast-4
  (5bcd52e49), after job 8206563 showed the toy fast path had not been measured.

## Observations

- `g4sim_digi` is the same assistant's port, so the WP6 comparison with it is consistency evidence, not the
  independent implementation the card proposed (recorded in the ledger `gaps`).
- C++ review suggested obligations: the `--uniforms` narrowing was taken (bcb56914c, at the author's word); the times
  mode's limit of 64 x 2^15 photons per bin was not (exit 2, acknowledged in the spec; the evaluator always runs
  `--no-times`).
- The default threshold M of `digi-assess` (10 core-minutes) is a proposal, and the below-threshold encoding of
  `g4sim_digi` is left for the author (card, Open Questions).
- The toy scipy variant at 5bcd52e49 is 4-7 % slower than the base; not explained.

## G5 and the C++ review (rule 8)

- C++ review, hep-review/1, context `g4sim-digi-cxx-r2`, materials frozen at f39206124, two fresh-context reviewers,
  achieved R2: O1 draw order, O2 int64 sites and O4 floating-point identity supported; O3 refusal classes violated by
  F1 (BTPE took the log of v <= 0 where Python's `math.log` raises), fixed in 22754e999. Checkpoint seq=7
  digest=`9c80a398b0567de16bdf525e169bec317818748df0d2cb5fa0965e897ed92ed1`.
- Context `g4sim-digi-cxx-r2-fix1`: verification of 22754e999 by a third fresh-context reviewer, R2, supported.
  Checkpoint seq=5 digest=`9dea898ffb70e34ee924caf582df70e1c9828fa16fcab6a3bcc0d2012df0d8c2`.
- Context `g4sim-digi-cxx-r2-fix2`: the `--uniforms` check of bcb56914c, R2, supported (test edges 1b56e1739).
  Checkpoint seq=5 digest=`e5f5e00765757ccdccc009e2733a68f8aa712bff196ea4aef011dc8917e88ca8`.
- No C++ change since 8b4b251d3; source hash at 5bcd52e49
  `60a8ab2532dd1536c8afabf904dd360a64acd789b776e15ac6399ba9006c292a` (gcc 11.5.0, `fp_contract` off).
- **G5: confirmed** by the maintainer on 2026-12-06 for the source hash above, after 0.76.0 (VALIDATION G4SIM-DIGI-G5,
  `g4sim-approvals.md` row "G5 of the g4sim-digi C++"): the scan of `g4sim_digi.cc` and `Samplers.hh` at 5bcd52e49
  against the Geant4 11.4.3 examples tree found 0 shared runs of 3 and of 4 lines (control 863 and 880); the
  maintainer chose "Confirm, after 0.76.0 (Recommended)" on the task agent's recommendation. `g5_confirmed.txt`
  holds the hash; three tests that took the empty file for granted now set the hook to "" themselves.
  0.76.0 shipped with the file empty ("note that G5").

## Review (rule 12, E4.10)

**Done, 2026-12-06.** hep-review/1 context `g4sim-digi-final-r12`, materials at 7d988a991 (code diffs to 5bcd52e49,
records, evidence, rules), six fresh-context reviewers dispatched by the task agent under the author's words "allow you
auto do rule-12 final review", two per obligation pair, achieved R2 on each obligation; export `run/review-final` of the
task notes. Checkpoint seq=15 digest=`f6dd78fd6cbcf5587a9c4fcfbd4a99b8de43f6ed385caa62a113cbf506c8f004`.
- O3 bit-identity carriers, O4 shipped text and post-freeze files: supported, no finding.
- O1 gates: T2's 5 `p5base_*` new-id cases had no approval naming them (both reviewers, major) -> the author's reading
  A70; T1 and T8 (A69) judged correctly; A69 is recorded in `simcal-approvals.md`, where the simcal readings live.
- O2 records: the S1 sign-off 4b5c80f73 and e44424ef8 precede the freeze (VALIDATION corrected); the benchmark's head
  half had five CPUs (`simcal-performance.md` corrected, BM row above); the card's "Intel Xeon, Cascadelake" for the nodes
  is wrong, every job ran on AMD EPYC 9654 (the card is registered and is not edited; corrected here); the gate record
  was committed in 7d988a991, not df6fdd460.
- O5 ledger: SFA-2026-067 now names the BTPE log fix and tells how to recognize g4sim_digi rows of a job with conditions
  (Python does not raise there); the BTPE log-domain parent record is `error` (the parent lacks `--test-binomial`,
  maintenance rule), the computed grades unchanged. Left as signed: the three S1 entries' gaps still carry the
  pre-sign-off sentences ("no review record", "no review of this entry yet", "the user to the lead"; the author wrote
  to the task agent) and the INT64-RANGE sign-off scope mentions follow-ups the entry does not record; the maintainer's
  sign-off covers that text, so it changes only at the maintainer's word (open item).
- O6 deliverables: not reported in a record: WP4's worker threshold with its break-even, the accepted/recomputed share
  and the self-check cost per evaluator build, the `digi-assess` output with the projections for M, the provenance
  hashes that change, the zip entry count and the fuzz slow tier's outcome histogram (open items).
No fix touches code, a file a phase gate hashes or the C++: T1, T2, T8 and the end-of-package job are not rerun; the
ledger and advisory tests (73) pass on the corrected records.

## Follow-up: Linux x86_64 only (2026-12-06, PR #462)

The nightly macOS run at c13704dd1 found `g4sim_digi` differing from macOS Python in a large-mean PTRS draw: CPython
there computes `math.lgamma` with fused multiply-adds (diagnosis run 47659112457; notes `run/macos-diag/` of the task
notes). Fix 448852dca (no C++ change): `build()` refuses `g4sim_digi` off Linux x86_64
(`evaluator.digitizer_platform`); `digi-assess` finds such a host ineligible; test portability fixes. Gates at
448852dca, all as at 5bcd52e49: T1 (A45), T2 (A70), T8 8211755-8211760 (A59/A61, A69; the same `generic_layer`
commit list, 11/11 tests), end-of-package job 8211750 against main (no new failure); macOS `platforms` on the branch
passed. VALIDATION G4SIM-DIGI-PLATFORM. A separate task, approved by the author on 2026-12-06, migrates the phase-3
Geant4 products so that the 10 `zdc_fit_g4` tasks pass again.

## Follow-up: phase-3 Geant4 products migrated (2026-12-06, A71)

The 10 `zdc_fit_g4` T8 tasks read a copy of the phase-3 products whose 71 state files the phase-3 tool regenerated under
the current schema id (Slurm 8212774, 8212781; tell.json `40aae312`, equal to the recorded `cefc811d` except
provenance). T8 at 0a2fbe38b (8212823-8212828): phase-3 part E passes; phase 4 as A69. T1 (A45), T2 (A70), end-of-package
job 8212829: as before. VALIDATION SIMCAL-P3-PRODUCTS. The A59/A61 readings no longer apply from this commit on.

## Open items

- The S1 entries' pre-sign-off gap sentences and the INT64-RANGE scope wording (Review, O5): the maintainer's word.
- The O6 items not yet reported (Review, above).
- Proposed version bumps (geant4 adapter 0.21.0 is on the branch; `CORE_VERSION` 2.0.0 unchanged); version numbers are
  assigned at merge.
