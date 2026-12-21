# FUP4-DOM8 Coverage of the resonance limits (FC and CLs, toy-built)

- Spec: Part B §6.8 DOM-8 (acceptance "the limits agree with toys"), §7.1 item 2 (coverage, CMB-2 pattern), §3.7
  (expected-yield positivity), A9.6 (preregistration); user 2026-12-19 "fix Open items recorded at gate 4"; progress
  row "DOM-8 FC/CLs coverage of the resonance limits (toy-built): preregistered coverage study"; brief-common
  "Post-phase-4 follow-ups"
- Branch / FORK: hepstats/fup4-dom8 / cb5eef14f (main 0.82.0)
- Status: DONE, ready for integration (2026-12-21). The step-8 r1 conditions are met:
  - F1-F4 are applied at 6d6f5713c, with no change to the verdict, the frozen rule or the grade.
  - The readers-final2 campaign (FUP4-DOM8-readers-final2-12) passed all 74 modules.
  - The approval's condition 1 is met: test_run_all_checks and test_reconcile_check_runs gave 49 OK on the login node.
  - One item is pending: the 2-h drain window of hpa-wn05 closes at 11:56:54Z on 2026-12-21.
  The verdict FAIL-coverage stays recorded under the orchestrator's option-(a) ruling of 2026-12-21. Option (b) is
  open for the user (Open issues 2).

## Current state check
- Gate-4 item (`$HUB/.hepstats/tmp/gate4-eval/gate4-eval-9a53e877a.md` line 116): "DOM-8: the reading of 'limits
  agree with toys' is tested through the asymptotic null. FC/CLs coverage is unstudied."
- `skills/hep-statistics/scripts/resonance_search.py` (unchanged since DOM-8, sha256 d1086296...):
  `interference_interval` (lines 956-1061) builds fc with `intervals.neyman_grid(prob, "feldman-cousins", cl, inside,
  toys, seed, ensemble)` and cls with `intervals.cls_scan(prob, _TwoSided(), cl, half_grid, toys, seed, ensemble)` on
  g >= 0 and g <= 0 with the same seed; `--cl` default 0.95; `--ensemble` required. Both intervals functions seed
  every grid value alike (`core/stats/intervals.py` 578-620 and 865-950), so the row at g_true does not depend on the
  rest of the grid. cls_scan generates the b-only toys at g = 0 (POI lower bound below 0).
- DOM-8 record (`docs/dev/hep-statistics-plan/DOM-8.md` lines 84-88, Open issues 3 and 5):
  - the spec-interpretation note: the limits are toy constructions, "agree with toys by construction"; coverage was
    listed as open;
  - the interference_intervals study (studies/DOM-8, 78dfd8ed0) measured FC coverage only: 13 configurations, all
    pass (A and B, r = -0.6 with a nuisance, g_true = +-1, theta_true -2/0/+2; C, r = -5, g_true = 1.35, 2.7 sigma_g
    below the positivity bound); CLs was compared with an independent toy CLs at 8 points (agreement, power short at
    A_p130; user accepted option (a) on 2026-12-18);
  - Open issue 5: "Not studied: CLs exclusion coverage, plug-in ensemble coverage, and a nuisance shift that moves
    the positivity bound".
- Not covered by any study: CLs coverage; g = 0; small |g| in the interference-dominated regime; a signal-dominated
  case; points closer than 2.7 sigma_g to the positivity bound; non-constant shapes in the interference-dominated
  regime.
- Differences from the progress row: none.

## Scope
- A new preregistered coverage study (development record only): `studies/FUP4-DOM8/limit_coverage.py` and
  `limit_coverage.prereg.json`; its fast tier `tests/skills/hep_statistics/test_resonance_limit_coverage_study.py`.
- No tool change. If the study shows a coverage defect (verdict FAIL-coverage), the package stops and reports (a fix
  is a sci-fix decision, A4 #8).
- After the verdict: the record, a VALIDATION section (appended), the DOM-8 `interference-interval` capability row
  (result stated), a CHANGELOG Unreleased line.
- Not in scope (stated in the prereg): grid interpolation of the reported ends, the plug-in ensemble, nuisance pulls
  at the truth, the expected bands.

## Design
- Study `FUP4-DOM8-limit-coverage` (prereg is the authority; summary):
  - 4 cases on the DOM-8 shapes (10 bins, b = 100, Gaussian S peak 20): I (I = -5 S, constant ratio,
    interference-dominated, kappa 0.037), J (I = -5 S tilted, non-constant, kappa 0.036), S (I = -0.1 S tilted,
    signal-dominated, kappa 90), A (I = -0.6 S with a background nuisance of width 0.1).
  - 16 truths: I and J at g = 0, +-2 sigma_g, 3 sigma_g and 1 sigma_g below the positivity bound (expected counts
    of the peak bin 7.5 / 2.35 for I, 9.9 / 3.2 for J); S at 0, +-0.5, +-1.0; A at 0. Every theta_true = 0.
  - Both constructions at CL 0.95 (the tool's default), 1000 inner toys, conditional-fluctuated-aux.
  - Tests (m = 32, Bonferroni, family alpha 0.05): FC two-sided |C_hat - 0.95| <= 0.015; CLs one-sided C_hat >=
    0.935 only (CLs over-covers by construction; expected coverage about [0.95, 1], about 1 at g = 0; stated in the
    prereg before any run).
  - N = 2112 per configuration (FC: z_(1-0.05/64)^2 x 0.95 x 0.05 / 0.015^2 = 2112; CLs 1844; binomial error at
    nominal 0.0047 <= 0.01), 33792 items, chunks of 96 (6 pseudo-experiments of every configuration), 352 chunks.
  - Failure policy: denominator ruling (a); no rate-controlled refusal, so no conditioning. An under-coverage is
    classed "incompleteness" (complete runs cover) or "coverage"; verdict FAIL-coverage > FAIL-incomplete >
    PASS-FC-over-covers > PASS; inconclusive if short.
  - Expected in advance (prereg `boundary_incompleteness_expected`): I_nb1 and J_nb1 fail the all-run test by
    incompleteness (documented: toys whose minimum lies on the positivity bound fail, the run is incomplete).
  - Seeds: bases 202691101-202691116 (outer), 202691201-202691216 (FC inner), 202691301-202691316 (CLs inner).
    The brief's next free block 202666201 is taken (FUP4-DOM9). Scan 2026-12-20 (`$HUB/.hepstats/tmp/FUP4-DOM8/
    seedscan2.py`, output `seedscan2.txt`): studies/** at 96 hepstats refs and 201 run-worktree HEADs, the
    studies folders of 85 package worktrees on disk, 4723 job JSON/JSONL files and the ledger, the progress file;
    in 202691000-202691999 only this prereg's own numbers. A first scan that read every run worktree from disk was
    stopped (too slow on ceph) and replaced by the git-grep form.
- Timing micro-benchmark (login node, lrun, design copies, seeds 993100-993600, one process per item, at most 60 s
  each): per item I/J 13-19 s, near-bound 18-24 s, S 4.1-4.5 s, A 60 s; read: wall time and failure counters only
  (full disclosure in the prereg). A cycle of the 16 configurations is about 237 s, a chunk about 1424 s (x 2.1 =
  2991 s, under 01:00:00).
- Design choices made from the micro-benchmark's failure counters (disclosed): a first draft had one near-bound
  truth per case at 1 sigma_g; every such item ended incomplete (failed inner toy fits on the positivity bound,
  the documented tool behaviour). The near-bound truths are now 1 sigma_g (inside the region where the tool is
  mostly incomplete) and 3 sigma_g, the expected incompleteness is stated before any run, and the verdict separates
  incompleteness from a coverage defect.
- Cost: about 139 core-hours at login-node speed (DOM-8 studies ran at about 0.67 of that on the batch nodes);
  reserved at most (352 x 2 + 1) x 1 h = 705 core-hours; within wp_core_hours 2000 with the step-7 static campaign.
- Campaign: block 5 `MODE=study`, `K=limit-coverage`, `ITEMS=33792`, `CHUNK=96`, `SEED=202691101`; S6 pilot
  resources (1 CPU, 2000 MB, 01:00:00); throttle 10 (study, 2026-12-10 ruling), `add_exclude_wn11.sh`. Pilot
  c0000; full c0001-c0351 after the pilot, sized from its elapsed time.
- Step-7 plan: FORK static baseline reused from `FUP4-LAYER-static-fork-2` (cb5eef14f); after the verdict and the
  documentation commit, one static-head campaign and the reader modules (list and rule in Verification).

## Verification
- Baseline: FORK static `FUP4-LAYER-static-fork-2` (same commit cb5eef14f), reused per the task message.
- Tests: `tests.skills.hep_statistics.test_resonance_limit_coverage_study` 16 OK in 2.5 s (lrun, login node):
  partition independence and key names; toy-major order; the test at g_true alone equals the grid row (neyman_grid
  and cls_scan, a grid with other values); positivity exclusion counted, not covering; theta_true = 0 enforced;
  verdict on synthetic counts (PASS, CLs over-coverage untested, under-coverage of either method, inclusive
  threshold, FC over-coverage reported, incompleteness against coverage classes, short merge inconclusive); the
  committed prereg's sizing, truth rules, regimes, signs and seed bases.
- Before the prereg commit (lrun, login node): test_pyproject, test_subprocess_timeouts,
  test_coupled_backgrounds_m4 (new JSON file), test_no_bytecode, test_constant_literals: 24 tests OK, 369 s
  (`$HUB/.hepstats/FUP4-DOM8/pre-commit-readers.txt`); `check_naming.py --base BASE_COMMIT`: no new finding;
  lintenv ruff clean on the two new Python files.
- Step 7 (2026-12-21, login node, lrun, the S3 py313 interpreter
  /ceph/work/AMS/hsinyichou/hep-detector-reco/env/py313/bin/python3, working tree equal to the documentation commit):
  - `run_all_checks.py --part static --no-cli --jobs 2 --out $HUB/.hepstats/FUP4-DOM8/after`: 31 pass, 2 skip,
    identical check by check to the FORK baseline FUP4-LAYER-static-fork-2 (cb5eef14f; 31 pass, 2 skip). This
    includes naming, packaging, wiring, layering and instruction-text.
  - Readers of VALIDATION.md, the capability matrix, CHANGELOG and the new files (18 modules,
    `$HUB/.hepstats/FUP4-DOM8/after-readers.list`, incl. test_validation_volumes, test_capability_map,
    test_doc_consistency, test_applicability_contracts, test_documented_output_claims, test_shipped_links,
    test_reference_links, the four VALIDATION path readers, test_handoffs, test_check_packaging_size,
    test_reference_inventory, test_reference_soft_budget, test_scifix_ledger, test_outputs_keep_their_version,
    test_resonance_limit_coverage_study): 354 tests OK (35 skipped), 310 s (`after-readers.txt`).
  - A3.1: append-only CHANGELOG/VALIDATION ok; signed-off sci-fix entries unchanged (none); no path join into
    left-out folders; `reference_inventory.py --check` pass.
  - Not run: `tests.adapters.test_batch_privacy` (about 506 s, a single-chunk campaign by the brief; this package
    may not submit). It is a whole-tree scanner and the new VALIDATION text names nodes and job ids as earlier
    sections do; left to the orchestrator.
  - No code under core/ or contracts/ changed, so ruff and mypy are unchanged from FORK.

## Study result (2026-12-21)
Collection (sacct, chunk scan; no count read before this point):
- Inputs: the 9 clean limit-coverage chunks (c0000 job 8616292 on hpa-wn05; c0003-c0010 job 8625442 indices 2-9 on
  hpa-wn12, ended 07:34:26-07:35:30Z) plus the 343 limit-coverage2 chunks of request -8 (job 8638310: hpa-wn24
  315, wn05 23, wn06 4, wn15 1). limit-coverage2 c0000 (pilot -7, job 8637475) is the reproduction check only:
  result-block hashes identical, d7e00df9a180f564... (approver of -8). The 100 suspect wn12 chunks of limit-coverage
  (c0011-c0110) are not used; wn12 drain times 09:45:28Z (sinfo -R) and 09:49:32Z (sacctmgr), rule from the earlier
  one: chunks ending after 07:45:28Z are suspect; the 8 old wn12 chunks used ended by 07:35:30Z.
- Content scan (`$HUB/.hepstats/tmp/FUP4-DOM8/assemble.py`): every chunk exactly one successful attempt (exit 0,
  runner_error null), attempt id equal to its submission map, chunk id, start/stop and manifest hash equal to the
  manifest, no NUL byte in outputs, meta files or logs, every JSON parses, every log empty (no font warning, no
  traceback), all values non-negative integers; items 0-33791 each exactly once; the toys sum to 33792. Combined
  counts `$HUB/.hepstats/FUP4-DOM8/limit-coverage.combined.json`, chunk table `limit-coverage.chunks.json`.
- sacct: 344 counted tasks COMPLETED 0:0 (with old c0000), elapsed 696-831 s per chunk (no node-speed signal against
  the 1745 s estimate or the 738 s pilot), MaxRSS at most 116 MB, 70.3 core-hours.
- Drain windows (2-h rule, earlier of sinfo -R and sacctmgr): sacctmgr since 2026-12-20 shows no event for hpa-wn05,
  wn06 or wn24; wn15 was drained 2026-12-19 07:34Z until 2026-12-21 02:10:00Z and its one chunk ran 02:18:59-02:30:48Z
  after the drain ended, no later event. Windows: wn15 closed 04:30:48Z, wn06 closed 06:52:19Z (clean); wn05
  closed 08:43:30Z and wn24 08:44:51Z: rechecked at 08:45:16Z, `sinfo -R` lists neither node and `sacctmgr show
  event` since 2026-12-20 00:00Z has no event for either: no chunk is suspect. Timing: the chunks were merged at
  about 07:20Z and the verdict computed at 07:29Z (limit-coverage.verdict.json 07:29:44Z), before the wn05 and wn24
  windows closed; the 08:45:16Z recheck was clean, so the combined counts and the verdict stand unchanged.
- Verdict: frozen `limit_coverage.py verdict` from run-FUP4-DOM8-limit-coverage2 (HEAD 1ff38ea36; script sha256
  94fa3efc..., prereg f68b4f64..., equal to the approved files), output `$HUB/.hepstats/FUP4-DOM8/
  limit-coverage.verdict.json`.

**Preregistered verdict: FAIL-coverage.** Under-coverage classed "coverage": I_nb1/cls, J_nb1/fc, J_nb1/cls; classed
"incompleteness": I_nb1/fc, J_nb3/fc, J_nb3/cls; no FC over-coverage. Thresholds: under < 0.935, FC over > 0.965.

| configuration | g_true | FC coverage | FC no estimate | CLs coverage | CLs no estimate (unresolved) | observed fit failed | FC / CLs result |
|---|---|---|---|---|---|---|---|
| I_g0 | +0.0000 | 0.9474 | 0 | 0.9972 | 5 (5) | 0 | FC pass, CLs pass |
| I_gp2 | +0.1227 | 0.9427 | 0 | 0.9825 | 0 (0) | 0 | FC pass, CLs pass |
| I_gm2 | -0.1227 | 0.9517 | 0 | 0.9844 | 0 (0) | 0 | FC pass, CLs pass |
| I_nb3 | +1.3340 | 0.9446 | 0 | 0.9432 | 1 (0) | 0 | FC pass, CLs pass |
| I_nb1 | +1.4567 | 0.0005 | 2111 | 0.0000 | 2112 (0) | 27 | FC under (incompleteness), CLs under (coverage) |
| J_g0 | +0.0000 | 0.9517 | 0 | 0.9991 | 1 (1) | 0 | FC pass, CLs pass |
| J_gp2 | +0.1214 | 0.9522 | 0 | 0.9839 | 0 (0) | 0 | FC pass, CLs pass |
| J_gm2 | -0.1214 | 0.9508 | 0 | 0.9834 | 0 (0) | 0 | FC pass, CLs pass |
| J_nb3 | +1.1334 | 0.9190 | 82 | 0.9134 | 93 (0) | 0 | FC under (incompleteness), CLs under (incompleteness) |
| J_nb1 | +1.2548 | 0.0000 | 2112 | 0.0000 | 2112 (0) | 92 | FC under (coverage), CLs under (coverage) |
| S_g0 | +0.0000 | 0.9446 | 1 | 0.9972 | 6 (2) | 0 | FC pass, CLs pass |
| S_gp05 | +0.5000 | 0.9437 | 0 | 0.9896 | 22 (19) | 0 | FC pass, CLs pass |
| S_gm05 | -0.5000 | 0.9527 | 2 | 0.9910 | 19 (15) | 0 | FC pass, CLs pass |
| S_gp10 | +1.0000 | 0.9432 | 0 | 0.9583 | 1 (0) | 0 | FC pass, CLs pass |
| S_gm10 | -1.0000 | 0.9550 | 0 | 0.9607 | 0 (0) | 0 | FC pass, CLs pass |
| A_g0 | +0.0000 | 0.9531 | 0 | 0.9986 | 1 (1) | 0 | FC pass, CLs pass |

Reading (approval conditions (1)-(5)):
- (4) Every under-coverage lies in the predicted rows I_nb1, J_nb1 (all-run failure predicted) and J_nb3 (prereg:
  "may lose a few per cent the same way"). The three "coverage"-class results come from rows where NO run gave an
  estimate (I_nb1 CLs 2112 of 2112, J_nb1 FC and CLs 2112 of 2112): the complete-run coverage is undefined there,
  and the frozen rule classes an undefined complete-run coverage as "coverage". No configuration has a complete-run
  coverage below 0.935 (smallest: I_gp2 FC 0.9427, all runs complete; then I_nb3 CLs 0.9436; J_nb3 FC 0.9562 and
  CLs 0.9554; I_nb1 FC 1 of 1). The 13
  configurations at g = 0, +-2 sigma_g, 3 sigma_g from the I bound and all of S and A pass both tests; I_nb3 passes
  both. The incompleteness class conditions on complete runs and does not clear a configuration.
- (1) The coverage is that of the accepted set at g_true (membership in allowed_branches when g_true is a grid value),
  not the end-to-end run status. The no-estimate shares (I_nb1 0.9995 FC / 1.0 CLs, J_nb1 1.0 / 1.0, J_nb3 0.039 /
  0.044) are measured at g_true only and are lower bounds of the run-level incomplete rate, which also depends on
  --points and g_range (any grid value within about 2.5 sigma_g of the bound gave failed toys in the benchmark).
  Step-8 probe (reviewer, rechecked here with another seed): with the default 41-point grid over case I's g_range
  [-2, 5], g = 1.5 lies 0.30 sigma_g below the bound and 46 (reviewer, seed 12345) and 55 (seed 54321) of 200 toys
  at that grid value fail on background-only data, so a default run on case-I-like inputs can be incomplete
  whatever the data and the true g; for case J the nearest default grid values (0.975, 1.15; 2.7 sigma_g away) give
  0 of 200.
- (2) CLs results refer to the pointwise accepted set; cls_limits equal it only when cls-single-crossing holds.
- (3) A_g0 encodes the auxiliary value by rescaling the background and width; the tool's code-4 response makes this
  an approximation for |a| > 1 (relative 8e-4 within +-1 sigma); A_g0 passes both tests.
- (5) `observed_fit_failed` counts both a failed global fit and a FitFailed of the data's conditional fit in
  neyman_grid (the script does not separate them); it is 27 (I_nb1) and 92 (J_nb1), 0 elsewhere; each skips the CLs
  evaluation and counts as not covering for both methods.
- CLs over-coverage as stated in advance: 0.9972-0.9991 at g = 0, 0.983-0.991 at small |g|, 0.958-0.961 for S at +-1,
  0.943 / 0.913 near the bounds (where CLb is about 1). Unresolved CLs (no b toy reached t_obs) occurred at g = 0 and
  S +-0.5 (up to 19 of 2112), counted not covering.
- Report only: Wilks (chi2_1) acceptance 0.930 (I_nb1, J_nb1) and 0.942-0.976 elsewhere; CLs+b acceptance equals the FC coverage within toy error.

## Independent review

## Test timings and optional modules
- `tests.skills.hep_statistics.test_resonance_limit_coverage_study`: 2.5 s (login node). Needs NumPy and SciPy (skips
  without); no pyhf or ROOT.

## Deferred metamorphic tests
- None (no executable plugin behaviour changes).

## Batch runs
The later history (limit-coverage-3 stopped, the redo campaign limit-coverage2 with pilot -7 and full -8, the
chunk combination) is in resume.json and "Study result"; the table below is the first campaign only.

Study campaign `limit-coverage` at the prereg commit 1ff38ea36, by block 5 (MODE=study, ITEMS 33792, CHUNK 96,
SEED 202691101, KIND=pilot) and then `add_exclude_wn11.sh` with THROTTLE=10 (check-config and re-freeze; bundle
unchanged). `sinfo -R` at freezing (03:11Z): hpa-wn01 and wn13-wn22 drained (ceph_write_problem, 2026-12-19); the
exclude list removes wn06-09, wn10, wn11, wn23, wn24, so hpa-wn05 and hpa-wn12 remain.

| request | kind | commit | campaign | config | bundle | resources | state |
|---|---|---|---|---|---|---|---|
| FUP4-DOM8-limit-coverage-1 | pilot (plain block 5) | 1ff38ea36 | limit-coverage | 40fc450b91f7 | 463ee2404318 | 1 CPU, 2000 MB, 01:00:00 | superseded (no exclude list, throttle default) |
| FUP4-DOM8-limit-coverage-2 | pilot c0000 (items 0-95) | 1ff38ea36 | limit-coverage | e14062bf8246 | 463ee2404318 | 1 CPU, 2000 MB, 01:00:00, throttle 10, edr1-al9_short_serial, max 705 core-hours | approved; job 8616292, COMPLETED 0:0 on hpa-wn05 (outcomes not read) |
| FUP4-DOM8-limit-coverage-3 | full c0001-c0351 | 1ff38ea36 | limit-coverage | e14062bf8246 | 463ee2404318 | same freeze (b5_request_part.sh, no re-freeze) | waiting for approval |

The full request (c0001-c0351) is written only after c0000 has completed (phase-4 lesson), from the existing freeze
with `b5_request_part.sh`, sized from c0000's sacct elapsed time (x 2.1 against 01:00:00). Only sacct timing and
memory of c0000 are read before the verdict.

Pilot c0000 (sacct only, 2026-12-20): elapsed 00:13:51 (831 s for 96 items, 8.7 s per item; TotalCPU 12:56),
MaxRSS 44 MB, hpa-wn05. Batch speed is 0.58 of the login-node estimate (1424 s). Sizing: 831 s x 2.1 = 1745 s,
under 01:00:00 (factor 2.1 against 3600 s leaves 2.06x more headroom). The slowest configurations (A at 60 s,
near-bound at 18-24 s per item on the login node) do not change this: the item map is toy-major, so every chunk
holds the same 6 pseudo-experiments of each of the 16 configurations, the same mix as c0000; the only chunk-to-chunk
variation is how many near-bound runs end early or late (a few seconds per item). Memory stays 2000 MB (44 MB peak;
the run is longer than 15 s, so Slurm's sampling applies). Expected use about 352 x 831 s = 81 core-hours.

### readers-final (2026-12-21, step 10)
- Single-chunk readers campaign at the final content commit 6d6f5713c (F1-F4), by block 5 (MODE=modules, ITEMS =
  CHUNK = 73, KIND=full) and then `add_exclude_v3.sh` (exclude hpa-wn07, hpa-wn23; throttle 1 for one chunk).
  Request FUP4-DOM8-readers-final-10 (config 9310907e4501, bundle 06aedd50241a), 1 CPU, 2000 MB, 01:30:00,
  edr1-al9_short_serial, max 5 core-hours (expected about 0.5). The plain block-5 request -9 is superseded.
- List (73 modules, `$HUB/.hepstats/FUP4-DOM8/readers-final.list`, reasons in `readers-final.sizing.txt`): the full
  UNC-4 valreaders.list (51, none excluded, includes test_batch_privacy), every git-grep reader of VALIDATION.md,
  capability-matrix.md and CHANGELOG.md that is a unittest module, this package's step-7 readers and study test,
  the whole-tree scanners test_constant_literals, test_no_bytecode, test_subprocess_timeouts, test_pyproject,
  test_anisotropy_ledger and test_coupled_backgrounds_m4 (JSON glob; the branch adds a prereg JSON), and the
  plugin-root copier test_validate_skill_bundle. The race trio (test_constant_literals, test_check_layering,
  test_g4sim_digi_packaging_scan) is kept together. Compared with FUP4-DOM1 readers-final2 (accepted reader set):
  68 modules in common; not taken are its 50 F5 modules (importers and runners of core/stats/intervals.py and its
  strict closure; this branch changes nothing under core/, skills/ or contracts/) and test_skill_scripts (no skill
  script changed). Excluded from the grep: 10 fixture scripts under tests/adapters/fixtures/cr_propagation, which
  name VALIDATION.md sections only as rule labels and are not unittest modules.
- Sizing: measured per-module times (FUP4-DOM1 readers-final2 batch own times, test_batch_privacy floored at 506 s;
  R5b tmax only for test_coupled_backgrounds_m4 and test_capability_map) sum to 1349 s; this package's own
  login-node totals for the 23 modules it ran exceed their per-module sum by 363 s, added: 1712 s x 2.1 = 3595 s,
  with the 1.2x margin 4314 s > 3600 s, so the 01:30:00 step.
- Login-node check at 6d6f5713c before freezing: the 18 step-7 readers 351 tests OK (35 skipped), 277 s;
  append-only against FORK cb5eef14f: CHANGELOG 12/0, VALIDATION 63/0 (numstat).

### readers-final2 (2026-12-21, step 10, A9.8 after the rejection of readers-final-10)
- The approver rejected FUP4-DOM8-readers-final-10 on item 5
  (`$HUB/.hepstats/jobs/FUP4-DOM8/approvals/FUP4-DOM8-readers-final-10.json`), for two reasons:
  - (a) Sizing. This package has no per-module batch times of its own, so FUP4-DOM1's batch times, the 506 s figure
    and the login-excess add-on may not replace tmax. Sized from tmax, the run needs 04:00:00.
  - (b) A missing module. tests.core.test_four_part_t2f5 globs every studies/**/*.prereg.json, so it reads
    limit_coverage.prereg.json.
- readers-final is never submitted, reset or re-frozen. The new campaign readers-final2 is frozen at 6d6f5713c by
  block 5 (MODE=modules, ITEMS = CHUNK = 74, KIND=full) and then `add_exclude_v3.sh`.
  - Request FUP4-DOM8-readers-final2-12: config dee64124e6ef, bundle c4734739b050.
  - Resources: 1 CPU, 2000 MB, 04:00:00, edr1-al9_short_serial, exclude hpa-wn07 and hpa-wn23.
  - Limits: throttle 1, max_attempts 2, max_total_jobs 3, max_core_hours 12, max_resets_per_chunk 0. These equal
    the approver's required_resources. The plain request -11 is superseded.
- List rule (74 modules in `$HUB/.hepstats/FUP4-DOM8/readers-final2.list`; the reason for each module is in
  `readers-final2.sizing.txt`):
  1. the full UNC-4 valreaders.list (51, none excluded);
  2. every unittest module that reads VALIDATION.md, capability-matrix.md or CHANGELOG.md;
  3. every module that globs or walks a folder holding an added or changed file: test_four_part_t2f5, the
     whole-tree scanners, test_coupled_backgrounds_m4 and test_validate_skill_bundle;
  4. this package's step-7 readers and its study test.
  - The race trio stays together in the one chunk.
  - Excluded: 11 cr_propagation fixture scripts, which mention VALIDATION.md in text only. They are the earlier 10
    plus e2.emulator_campaign.
  - Not taken from FUP4-DOM1 readers-final2: its 50 modules tied to core/stats/intervals.py, and test_skill_scripts.
  - Completeness recheck: I searched every glob, rglob, walk, listdir and scandir call in the tests, and every
    module constant that points under docs/. Only test_four_part_t2f5 globs the whole studies folder.
- Sizing by tmax:
  - Sources: T2-F5/tmax.json first; then tools/module_timings.json; then R5b tmax; measured or own times only for
    the three modules with no tmax entry.
  - 5666 s x 2.1 = 11899 s; with the 1.2x margin 14279 s <= 14400 s, so 04:00:00.
  - max_core_hours 12.

Result of readers-final2 (collected 2026-12-21):
- Job 8660046_0 ran on hpa-wn05 from 09:42:28 to 09:56:54Z (sacct): elapsed 866 s, COMPLETED 0:0, MaxRSS 662 MB.
  This is 0.15 of the 5666 s tmax estimate; one attempt.
- The chunk reports 74 modules: 74 OK, 0 failed, 0 timed out; 1354 tests in all.
  - Per-module results: `$HUB/.hepstats/FUP4-DOM8/readers-final2.results.txt`.
  - test_batch_privacy: 4 OK in 279 s. test_four_part_t2f5: 7 OK. The study test: 16 OK.
  - Race trio: test_constant_literals 3 OK, test_check_layering 28 OK, test_g4sim_digi_packaging_scan 3 OK. No
    race, so no login rerun was needed.
- Content scan: 83 files with no NUL byte; every JSON parses; 74 module logs, each ending OK. The only warning text
  is the existing ResourceWarning of geant4_benchmarks.py in test_geant4_b2_benchmarks. FUP4-DOM1's readers-final2
  log has the same warning (8 lines); this branch does not touch that file.
- Comparison with the last results:
  - The 17 step-7 modules give 351 tests, equal to the login run at 6d6f5713c (351 OK, 35 skipped).
  - 69 of the 70 modules shared with FUP4-DOM1 readers-final2 match its batch counts and status.
  - test_check_layering has 28 tests here against 47 there. FORK cb5eef14f and 6d6f5713c have 28 test methods (the
    same file); FUP4-DOM1's branch adds 19. So this is expected and not a regression.
  - No failure to reproduce.
- 2-h drain rule (end 09:56:54Z): at 10:18Z `sinfo -R` does not list hpa-wn05, and `sacctmgr show event` since
  2026-12-21 00:00Z has no event for it. The window closes at 11:56:54Z and is pending.
- Approval condition 1: tests.tools.test_run_all_checks and tests.tools.test_reconcile_check_runs on the login node
  (lrun, py313): 49 tests OK in 8.2 s (`$HUB/.hepstats/FUP4-DOM8/cond1-run-all-checks.txt`). This ran in the package
  worktree, which differs from 6d6f5713c only in this record. The approver had 49 OK.
- Closing readers-final and readers-final2 in the ledger is the orchestrator's (block 7).

## Open issues
1. (2026-12-21) Preregistered verdict FAIL-coverage; the package stopped and reported (A4 #8). Orchestrator ruling
   2026-12-21 under the standing auto-continue: option (a) now. The verdict is recorded exactly as the frozen rule
   produced it (the "undefined complete-run coverage counts as coverage" classification is not reinterpreted),
   with the facts beside it: every under-coverage lies in I_nb1, J_nb1, J_nb3; in three of those results no run gave
   an estimate (documented exit-3 behaviour on the positivity bound); where the tool gives an estimate the coverage
   is at least 0.942 (I_gp2 FC 0.9427); the other 13 configurations pass and CLs over-covers as stated in advance. Written:
   VALIDATION HEPSTATS-FUP4-DOM8-COVERAGE (appended), the `interference-interval` capability-matrix row (result and
   near-bound limitation appended; grade unchanged, demonstrated-on-synthetic-data), a CHANGELOG Unreleased line.
2. USER DECISION (not started): option (b), a sci-fix so that a fit whose minimum lies on the positivity bound is
   handled as a boundary minimum (not a failed fit), followed by a new preregistered coverage study (a new file;
   limit_coverage.prereg.json is not edited). Recommended as a later follow-up. The fix has to remove the grid
   dependence: today one grid value within about 2.5 sigma_g of the bound makes the whole run incomplete (exit 3),
   and the default 41-point grid over a range like case I's [-2, 5] contains such a value (g = 1.5, 0.30 sigma_g),
   so default runs can be incomplete for any data and any true g.
