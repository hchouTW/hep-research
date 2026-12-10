# TST-5 2D look-elsewhere effect

- Spec: Part B §6.3 TST-5 (phase 3, order 3.1; depends on R2, and R6b under A5.1; P2; layer L3; goals G, C;
  coordination: contract change `trials_method`, pre-approved as outlined, coordination Q1 of 2026-12-07); §4 R2 (the
  R1 approximation rule and the default control "TST-5: the s = 1 Euler-characteristic form on an s = 2 field, in the
  setting given in TST-5"); §7.1; Appendix C ("A new tool for the Vitells–Gross 2D Euler characteristic;
  `global_significance.py` (toy-based) upgraded from EXPERIMENTAL after validation against an independent brute-force
  oracle (a simple stationary Gaussian field with analytically known N₁ and N₂)"); Appendix D (rows "1D
  look-elsewhere: Present, TST-5 (add 2D)" and "Global significance ... including 2D: Present (experimental)"); A9.6
  tier 3 (about 4×10⁵ or more brute-force scans)
- Branch / FORK: hepstats/tst-5 / 3bb3e9403c071abc9083961d746c1cfc97897401 (integration after FIX-PHASE2-ROWS, on
  INTEGRATION 42a3692ec of gate 2)
- Status: in progress (steps 3-6 done; study preregistered; steps 2/7 and the study pilot frozen as campaigns,
  waiting for jobs)

## Current state check

- Search commands (worktree `plugins/hep-research`):
  - `grep -rn 'trials_method' --include=*.py --include=*.json --include=*.md . | grep -v '^./docs/dev'`
  - `grep -rn -i 'euler\|vitells\|gross.vitells\|upcrossing\|excursion\|look.elsewhere\|look_elsewhere\|global_significance' --include=*.py core skills contracts tools examples`
  - `grep -rn -i 'look.elsewhere\|global_signif' skills/hep-statistics/SKILL.md skills/hep-statistics/references/*.md docs/capability-matrix.md docs/evidence/statistics/capabilities.json`
- Existing implementations found (at FORK):
  - `skills/hep-statistics/scripts/look_elsewhere.py` (318 lines): 1D scans only, binned known background, one-sided
    q0 (half chi2_1, so s = 1 one-sided); `brute` (toy maxima) and `gross-vitells` (`p_local + <N(c0)> e^-(c-c0)/2`,
    upcrossings counted at c0 in toys; `upcrossings()` line 207, `gv_curve()`); no 2D, no other s. Answers the spec's
    "check which s the existing `look_elsewhere.py` supports": q0 only.
  - `skills/hep-statistics/scripts/global_significance.py` (237 lines, EXPERIMENTAL): toys of the whole procedure,
    1D or 2D (positions x widths) grid, background fixed/free/constrained, selection variants (subset thinning);
    the 1D Gross-Vitells check is flagged `validated_here: false` for 2D scans and variant choices (line 197).
  - `contracts/schemas/ext_statistical_result.json:14`: `significance.trials_method` enum `none-needed, toys,
    gross-vitells, analytic-bound`; `contracts/validate.py:2351-2361, 3056` (toys without `global_n_toys`, a scan
    global p without `trials_method`: unresolved). `gross-vitells` appears in the valid fixture
    `statres_scan_global.json` (1D scan).
  - `docs/capability-matrix.md:132` "Global significance of 1D scans ... one-dimensional scans only";
    `docs/evidence/statistics/capabilities.json` id `global-significance` (experimental, "Gross-Vitells only as a
    flagged check"); `tests/tools/test_statistics_evidence.py` requires `global_significance.py` to keep the word
    EXPERIMENTAL while that capability is experimental.
  - No Euler-characteristic code anywhere (no "euler" outside unrelated geometry); no 2D LEE expansion.
  - SKILL.md Step 0 row "Scan look-elsewhere" (line 40): `look_elsewhere.py brute`, `gross-vitells` | fallback
    `global_significance.py run`.
- Differences from the spec's "Current state": none that change the scope. Note: `global_significance.py` is
  EXPERIMENTAL as a whole and its 2D toys exist; the 1D LEE capability row says "tested (E1)".
- Environment: S3 Python 3.13, NumPy 2.4.6, SciPy 1.17.1 (`env.lock`). No new dependency (NumPy only; SciPy used only
  in an optional oracle test).

## Scope

(a) Implement as specified, with these choices:
- New tool `skills/hep-statistics/scripts/look_elsewhere_2d.py` (operations `euler`, `brute`) over a new helper
  `core/stats/euler_characteristic.py`; input = background-only toy fields of the user's 2D scan (JSON or `.npy`), so
  any 2D scan procedure can use it. `look_elsewhere.py` stays 1D and unchanged.
- `trials_method`: **a new value `euler-characteristic`**, not a dimension field on `gross-vitells`. Reason: the 2D
  expansion is a different estimator (Euler characteristic of excursion sets at fitting levels, coefficients N1, N2)
  from the 1D upcrossing count; a reader that knows `gross-vitells` as the 1D form would otherwise accept a 2D result
  under it, while a new value is rejected by an older reader (schema.enum) instead of misread; the scan dimension is
  already stated by `significance.scan.parameters`, so a dimension field would duplicate it. Contracts 3.35.0 (R10b,
  in parallel, takes 3.34.0; block 3 renumbers if needed).
- `global_significance.py`: its 2D scan with one selection variant is upgraded from EXPERIMENTAL (label
  `LABEL_2D`) and reports the expansion for its q0 field as an additive `euler_characteristic` block beside the toys
  (never replacing them). 1D scans and choices among variants keep the EXPERIMENTAL label and output (outside the
  spec's "2D part"). The label upgrade and the capability-matrix row's "no longer EXPERIMENTAL" are conditional on
  the ec_2d verdict (r1 N4): both ship in this branch ahead of the campaign evidence, and if the verdict is fail or
  inconclusive, both are reverted before step 10 (Open issues). What ec_2d validates is the expansion (against brute
  force on fields with known N1, N2); global_significance.py's own 2D toys are validated here only by the
  150-toy equality with a vectorized `look_elsewhere.q0_scan` oracle (`TwoDimensionalScan`), not by the study.
- Acceptance by the preregistered study `ec_2d` (A9.6 tier 3; R1 approximation rule with preregistered tau_approx;
  the negative control in the spec's setting). No new decision rule (no A4 #5): the existing R1 approximation rule
  with the spec's example tau values; the p = 0.1 bias for s = 2 and q0 is measured and recorded; a raised tau would
  need a new prereg file (A9.6), not a post-hoc change.

## Design

Files and interfaces:
- `core/stats/euler_characteristic.py` (helper, no CLI; NumPy imported when used): `local_null()` (chi2 with dof s,
  q0, one-sided-chi2 with dof s), `covered()`, `chi2_sf()` (closed forms, standard library), `euler_terms(u, null)` =
  (rho0, c1, c2) with E[phi] = rho0 + N1 c1 + N2 c2 (spec formulas; q0: half rho0 of chi2_1 and the s = 1 c1, c2),
  `euler_characteristic(mask)` = V - E + F on the grid's cubical complex (4-neighbour edges, unit squares; full
  rectangle with boundary), `euler_samples`, `fit_coefficients` (2 levels solved, more by GLS with the sample covariance;
  covariance of N1, N2 and the linear map), `global_p(u)` with its error, `neighbour_correlation`,
  `marginal_tail_deviation`, `approximation_tolerance(p)` (0.20 at p <= 1e-2, 0.15 at 0.1, log-linear), `toy_check`.
- `skills/hep-statistics/scripts/look_elsewhere_2d.py`: `euler` and `brute` (module docstring); JSON output with
  `trials_method` (`euler-characteristic` or `toys`), `global_p`, `global_p_error`, `coefficients`, `brute` (always),
  `checks`, ledger. Exit 0 ok, 1 failed, 2 rejected, 3 incomplete.
- Contract `contracts/tool_contracts/look_elsewhere_2d.json` (1.2.0; every operation has an applicability block);
  `core/stats/applicability_table.json` regenerated; `LATER_CONTRACTS` entry.
- `global_significance.py`: `LABEL_2D`, `euler_block()` (q0 field, levels 1 and 2), toy fields kept for 2D
  single-variant scans (the toy data and the toy global p are unchanged).
- Contracts 3.35.0: schema enum, `CONTRACTS_VERSION`, history comment, `contracts/vocab/core.json`, the 143 current
  fixtures (by `tests/contracts/make_fixtures.py`; version strings only, checked), the four shipped templates, the EIC
  fixture, the six profile `make_artifacts.py` constants, three tests pinning the version.

Applicability conditions (method `euler-characteristic-2d` for `euler`, `toy-maximum` for `brute`):

| Operation | Condition | Check | on_fail |
|---|---|---|---|
| both | `toys-under-null` | declared: toy fields are background-only repetitions of the whole scan | warn |
| euler | `local-null-covered` | chi2 (any s) or q0; one-sided s >= 2 (chi-bar-square) not | route to brute |
| euler | `grid-resolution` | lag-1 correlation of q along each axis >= 0.8 [Proposal] | route to brute |
| euler | `local-null-marginal` | pooled fraction above each fitting level within 10% of the null tail [Proposal] (low counts) | route to brute |
| euler | `coefficients-identified` | design not singular, N2 > 0 | fail |
| euler | `global-p-range` | expansion global p <= 0.1 [Proposal] | route to brute |
| euler | `expansion-toy-check` | R1 approximation rule at the observed maximum when >= 10 toys reach it, else at the highest level with 10 toy exceedances (r1 N1; z 1.96, tau(p); sigma conservative, r1 N2); < 100 toys undecided | calibrate (fails: method-switched to brute) |
| brute | `observed-within-toy-reach` | at least one toy maximum reaches the observed | warn |

Shared conditions: davies, ensemble-consistency, flip-flopping do not apply (reasons in the contract: the operation
is the look-elsewhere correction itself; the toy generation is the declared condition).

Ledger: every condition above as an item (R6 Context); the expansion's use is recorded by `expansion-toy-check`
(action calibrated or method-switched).

Test plan (§7.1):
- Oracle: `tests/core/test_stats_euler_characteristic.py` (EC of hand-built sets; chi2 tails vs closed forms and
  SciPy; s = 1 equals the Vitells-Gross form, q0 halves rho0; N1, N2 recovered exactly; error propagation; a
  stationary Gaussian field with analytic N1, N2 from the Lipschitz-Killing curvatures within 15%); global
  significance's 2D toys equal an independent vectorized scan (`look_elsewhere.q0_scan`).
- Coverage/acceptance: study `ec_2d` (below).
- Negative benchmarks: chi-bar-square field, coarse grid, low-count field, large global p route to brute; < 100 toys
  incomplete; failing toy check switches to toys; the s = 1 form on a chi2_2 field underestimates (fast demo);
  malformed inputs rejected (exit 2); contracts: unknown trials_method still schema.enum.
- Label and ledger: ledger items and actions per route; `toys-under-null` declared vs warned; `trials_method`
  reported and accepted by the contract validator (`tests/contracts/test_trials_method_euler.py`).
- P2: no property/metamorphic test required (P1 only).

Study `ec_2d`, preregistered in `studies/TST-5/ec_2d2.prereg.json` (seed base 202636201), which supersedes
`ec_2d.prereg.json` (seed base 202636001; never submitted; review r1 B1/B2: items 0-299 of its stream were run and
their per-row verdict read before its commit, its text was edited afterwards, and its pilots were disclosed
incompletely). The design is unchanged; only the seed base and the disclosure differ (the full list of earlier runs
is in the new file's `disclosure`). Tier from the login-node timing: about 2.2 ms per toy, so 5×10⁵ toys are about
18 CPU minutes in total; a study by A9.6 (spec names TST-5 as a study), run as 20 chunks of 25,000 toys (r1 N5):
- Fields (stationary Gaussian, unit variance, kernel width 3 grid units, lattice second spectral moment
  lam = 2 (1 - e^(-1/36))): on a 50 x 50 rectangle chi2_1 = X1², chi2_2 = X1² + X2², q0 = max(X1, 0)²; on a 96 x 96
  torus (periodic EC: N1 = 0, N2 82.6 fitted, 80.4 analytic, >= 50) the chi2_2 control field.
- Fitting levels (1, 2) for every form (the control's at most (1, 2) as the spec requires).
- Comparisons: 5 levels per tested field (expansion p = 1e-3, 3e-3, 1e-2, 3e-2, 0.1), m = 15, alpha 0.05,
  z_{1-alpha/(2m)} = 2.935; tau_approx 0.20, 0.20, 0.20, 0.176, 0.15 (spec example, log-linear in p);
  sigma_comb from the merged additive counts by the delta method with the exact covariance between the fitted
  expansion and the brute-force fraction (the same toys), so it includes the error of N1 and N2.
- Negative control: the s = 1 form fitted at (1, 2) to the torus chi2_2 field at the level where p = 1e-2; expected
  error about -0.59 (computed from the analytic curve); requirement tau + (z + 3.1) sigma_comb ≈ 0.29 at this toy
  count; it must be rejected.
- Toy count 500,000: at p = 1e-3, sigma_rel ≈ 0.045 brute force only, (z + z_0.8) sigma_rel ≈ 0.17 <= 0.20.
- Levels: unchanged from the superseded file, placed from N1, N2 fitted to 4000 toys at seed 1 (not a study seed;
  r1 N6: kept rather than re-placed from the analytic values, which reproduce the target p within about 0.6%).
- Seed base 202636201: no toy of its stream has been run; disjoint from every 2026xxxxx number in `studies/**` and
  the plan records on main and all 46 `hepstats/*` branches, and 2026362xx appears nowhere in `plugins/` on them
  (details in the prereg's `seed_disjointness`).
- Grid-resolution threshold 0.8 (r1 N7, [Proposal]): a coarse screen. For a chi2_1 field the statistic's lag-1
  correlation is about rho² of the Gaussian field, so 0.8 needs rho >= 0.89 (Gaussian kernel width about 1.5 grid
  units or more), not "much finer than the correlation length"; grids that pass but are still too coarse are caught
  by `expansion-toy-check`, which routes to the toys. For the study's fields (width 3) the analytic lag-1 correlation
  is exp(-1/36) = 0.973 for X, so about 0.946 for chi2_1.

## Verification

- Baseline: as Slurm campaigns at FORK (Batch runs; brief-common Parallelism): `static-fork`, `units-fork`.
- Tests: written (see Design). Local `lrun` runs at 2277f1e64, all OK: the 3 new modules (35 tests; euler about 4 s,
  look_elsewhere_2d about 7 s, contracts about 1 s), test_global_significance (10, 22 s), test_statistical_semantics
  (23 s), test_statistical_result_v11, test_reconstruction_old_recipes, test_applicability_contracts (12 s),
  test_numerical_guards, test_cli_robustness (209 s), test_core_stats_guide (34 s), test_identity_and_versions (18 s),
  test_measurement_contract, test_statistics_evidence, test_python_compat, test_routing_tables, test_capability_map,
  test_gate_verdict_snapshot, test_cli_input_fuzz (385 s); check_layering, instruction text, wiring,
  capability_map/skill_scripts/reference_inventory/applicability table `--check`, measure_entrypoints,
  check_routing_static OK; check_naming new_findings empty (pre-existing violations unchanged).
- Correction (r1 B1): an earlier version of this item said the smoke run was made "after the prereg was fixed and
  without changing it" and that `verdict` returned "inconclusive" as designed. That was wrong. On 2026-12-10 at
  08:41Z, `ec_2d.py run` was run on items 0-299 of the then-preregistered stream (seed base 202636001), and
  `ec_2d.py verdict` printed every row's exceedances and relative difference, which were read. The run was repeated
  at 09:10Z. At 09:21Z, after this, the prereg's negative_control text was edited (the number used by the verdict was
  unchanged), and it was committed at 09:22Z. The pilot runs bench.py and levels.py (twice) were also not fully
  disclosed (r1 B2). That prereg is superseded by `ec_2d2.prereg.json`: same design, new seed base 202636201, and
  every earlier run with what was printed is listed in its `disclosure`. No smoke run was made for the new file:
  the study script is unchanged, and the campaign pilot is the first run on its stream. From now on, login-node runs
  record timing and failure counts only.
- r1 fixes in code: `toy_check` compares at the observed statistic when 10 or more toys reach it, otherwise at the
  highest level with 10 exceedances (N1). The contract states that the run-time sigma is conservative (N2).
  `euler_block` decides `applies` from the boolean checks only (N3). Each fix has a test.
- Full checks: `static-head`, `units-head` at the code commit, compared with FORK after collection.

## Independent review

## Step 0 default tools

## Test timings and optional modules

- New test modules (local `lrun` seconds to be filled after the campaigns): `tests.core.test_stats_euler_characteristic`,
  `tests.skills.hep_statistics.test_look_elsewhere_2d`, `tests.contracts.test_trials_method_euler`. None needs pyhf or
  ROOT.

## Deferred metamorphic tests

None (P2).

## Batch runs

FORK 3bb3e9403. Code commits: 2277f1e64 (first freeze), then ef0cc938b (review r1 fixes and `ec_2d2.prereg.json`).
Every campaign was frozen by block 5 and refrozen by `add_exclude_wn10.sh` (8-node exclusion). The plain block 5
request of each pair is withdrawn. This package never submits.

| Request | Campaign | Commit | Kind | Content | Resources | Status |
|---|---|---|---|---|---|---|
| TST-5-static-fork-2 | static-fork | FORK | full (check) | `--layout static --shards 1 --jobs 2` | 8 CPU, 16000 MB, 02:00:00 | approved, being submitted (valid) |
| TST-5-privacy-fork-6 | privacy-fork | FORK | single chunk | tests.adapters.test_batch_privacy | 1 CPU, 2000 MB, 01:00:00 | approved, being submitted (valid) |
| TST-5-static-head-4 | static-head | 2277f1e64 | full (check) | as static-fork | as static-fork | superseded by -16 (code changed) |
| TST-5-privacy-head-8 | privacy-head | 2277f1e64 | single chunk | as privacy-fork | as privacy-fork | superseded by -18 |
| TST-5-ec2d-10 | ec2d | 2277f1e64 | pilot | `ec_2d.prereg.json` (seed 202636001) | 1 CPU, 2000 MB, 01:00:00 | withdrawn (prereg superseded, r1 B1/B2) |
| TST-5-units-fork-12 | units-fork | FORK | pilot | 713-module list v1 | 1 CPU, 2000 MB, 01:00:00 | rejected (list missed tests.core.test_intervals_studies); replaced by -22 |
| TST-5-units-head-14 | units-head | 2277f1e64 | pilot | 713-module list v1 | same | superseded by -24 (same list defect; code changed) |
| TST-5-static-head2-16 | static-head2 | ef0cc938b | full (check) | as static-fork | 8 CPU, 16000 MB, 02:00:00 | requested |
| TST-5-privacy-head2-18 | privacy-head2 | ef0cc938b | single chunk | tests.adapters.test_batch_privacy | 1 CPU, 2000 MB, 01:00:00 | requested |
| TST-5-ec2d2-20 | ec2d2 | ef0cc938b | pilot (c0000 of 20) | ec_2d.py with `ec_2d2.prereg.json`, 500000 toys, chunks of 25000, seed 202636201; throttle 10 | 1 CPU, 2000 MB, 01:00:00 (S6 pilot) | requested |
| TST-5-units-fork2-22 | units-fork2 | FORK | pilot (c0000 of 25) | units.list v2, 714 modules, chunks of 29; throttle 12 | 1 CPU, 2000 MB, 01:00:00 | requested |
| TST-5-units-head2-24 | units-head2 | ef0cc938b | pilot (c0000 of 25) | the same list v2 | same | requested |

Withdrawn plain block 5 requests: -1, -3, -5, -7, -9, -11, -13, -15, -17, -19, -21, -23.

Collection 1 (2026-12-10, collected by the orchestrator). Every chunk is content-scanned: no NUL bytes, every JSON
parses, no "Failed to find font", and every module log ends with its unittest summary. The nodes are hpa-wn11 and
hpa-wn14, and `sacctmgr show event` shows no drain or `sinfo -R` entry for either since 09:00Z. At 14:49Z the 2-h
window was closed for ec2d2 c0000, static-fork and privacy-fork; it was still open for the later chunks, which must be
rechecked after 16:14Z.

| Request | Node | Elapsed | Result |
|---|---|---|---|
| static-fork-2 (FORK) | wn14 | 526 s | 30 pass, 0 fail, 2 skip |
| static-head2-16 (ef0cc938b) | wn14 | 544 s | 29 pass, 1 fail (`reference_inventory`: committed inventory stale), 2 skip |
| privacy-fork-6 (FORK) | wn11 | 230 s | 1 module OK |
| privacy-head2-18 (ef0cc938b) | wn11 | 261 s | 1 module OK |
| units-fork2-22 c0000 (FORK) | wn11 | 378 s | 28 OK, 1 failed: `tests.contracts.test_trials_method_euler`, ModuleNotFoundError (new module, absent at FORK by construction) |
| units-head2-24 c0000 (ef0cc938b) | wn11 | 347 s, max RSS 134 MB | 29 OK |
| ec2d2-20 c0000 (ef0cc938b) | wn14 | 41 s, max RSS 38 MB | 25,000 toys, 69 count keys (structure only; no outcome read before the merge) |

FORK vs HEAD:
- privacy: no difference.
- static: one new failure at HEAD, `reference_inventory`. The review r1 edits to `core-stats-commands.md` and
  `inference-recipes.md` changed their digests, and the inventory was not regenerated. `tools/skill_scripts.json` line
  references were stale in the same way; the static set did not report that, but `skill_scripts.py --check` failed
  locally.
- Both were regenerated at baeaabe55. With lrun, all of the following pass: reference_inventory, skill_scripts,
  capability_map and applicability table `--check`; naming (no new findings), layering, instruction text, wiring,
  entrypoints and routing static.
- The FORK..HEAD changed-file set is unchanged, so module list v2 stands.
- Superseded by this fix: static-head2-16, privacy-head2-18 and units-head2-24 (ef0cc938b). Their outputs are kept
  as information only.

Requests after collection 1 (all with the 8-node exclusion):

| Request | Campaign | Commit | Kind | Chunks | Resources | Throttle |
|---|---|---|---|---|---|---|
| TST-5-static-head3-26 | static-head3 | baeaabe55 | full (check) | 1 | 8 CPU, 16000 MB, 02:00:00 | 1 |
| TST-5-privacy-head3-28 | privacy-head3 | baeaabe55 | single chunk (S6 pilot resources) | 1 | 1 CPU, 2000 MB, 01:00:00 | 1 |
| TST-5-units-fork2-30 | units-fork2 | FORK | full | c0001-c0024 | 1 CPU, 2000 MB, 01:00:00 | 12 |
| TST-5-units-head3-32 | units-head3 | baeaabe55 | full | c0000-c0024 | 1 CPU, 2000 MB, 01:00:00 | 12 |
| TST-5-ec2d2-34 | ec2d2 | ef0cc938b | full | c0001-c0019 | 1 CPU, 2000 MB, 00:15:00 | 10 |

Notes on these requests:
- units-head3 is a new campaign at the new commit. It takes the units-head2 pilot (same list, same resources) as its
  pilot, so it requests all 25 chunks.
- ec2d2 stays at ef0cc938b. The study script, prereg, euler module, toy_ensemble and job entry are byte-identical at
  baeaabe55.
- Resources come from the pilots. The units estimate is at most 1246 s per chunk; the c0000 chunks took 347-378 s.
  The ec2d2 chunks take about 41 s.
- Withdrawn plain block 5 requests: -25, -27, -29, -31, -33.


Module list v2 is `$HUB/.hepstats/TST-5/units.list`; v1 files are kept beside it as `*.v1.*`. It comes from R10b's
modlist2.py (FORK..ef0cc938b diff, fixed brief list), with two changes:
- the folder-loader rule now applies to every changed `contracts/tool_contracts/*.json`. It used to name only
  `model_comparison.json` (approver note); the change added no module.
- `tests.core.test_intervals_studies` is on the fixed list. It loads the INF-1 study scripts with
  `importlib.import_module("<name>")`, a name without a dot that the dotted-string rule misses, and those scripts
  reach `core/stats/applicability.py`. That makes it class 1 under ruling 2026-12-08 (a). INF-5 and UNC-3 list it
  too.

The list has 715 modules, minus test_batch_privacy (its own campaign), giving 714. They are ordered by order.py with
timing.summ (estimated maximum chunk 1246 s). Excluded with a reason: `tests.examples.test_end_to_end_sample`. The
script prints "no edge", but the real reason is that it skips without pyhf. The three new test modules do not exist
at FORK, so they fail there by construction. Full requests for units and ec2d2 follow the pilots. The new targeted-
modules and study campaigns use throttle 12 and 10 (ruling 2026-12-10, S7).

## Open issues

- Contracts version 3.35.0 assumes R10b keeps 3.34.0 (R10b runs in parallel); block 3 renumbers if needed (the
  fixture move is mechanical: version strings only).
- The `global_significance.py` 2D label upgrade (`LABEL_2D`) and the capability row's "no longer EXPERIMENTAL"
  depend on the ec_2d verdict (r1 N4). If the verdict is fail or inconclusive, revert both before step 10 and keep the
  row at demonstrated.
- `ec_2d.prereg.json` is superseded and kept unchanged; reason above (Verification, r1 B1/B2). Its request
  TST-5-ec2d-10 is withdrawn.
