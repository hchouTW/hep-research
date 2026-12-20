# FUP4-DOM8 Coverage of the resonance limits (FC and CLs, toy-built)

- Spec: Part B §6.8 DOM-8 (acceptance "the limits agree with toys"), §7.1 item 2 (coverage, CMB-2 pattern), §3.7
  (expected-yield positivity), A9.6 (preregistration); user 2026-12-19 "fix Open items recorded at gate 4"; progress
  row "DOM-8 FC/CLs coverage of the resonance limits (toy-built): preregistered coverage study"; brief-common
  "Post-phase-4 follow-ups"
- Branch / FORK: hepstats/fup4-dom8 / cb5eef14f (main 0.82.0)
- Status: WAITING_APPROVAL (study full request FUP4-DOM8-limit-coverage-3, c0001-c0351)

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

## Independent review

## Test timings and optional modules
- `tests.skills.hep_statistics.test_resonance_limit_coverage_study`: 2.5 s (login node). Needs NumPy and SciPy (skips
  without); no pyhf or ROOT.

## Deferred metamorphic tests
- None (no executable plugin behaviour changes).

## Batch runs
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

## Open issues
