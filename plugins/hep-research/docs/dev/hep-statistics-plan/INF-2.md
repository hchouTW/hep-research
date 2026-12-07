# INF-2 Resampling

- Spec: Part B §6.2 INF-2 (phase 2, order 2.2; depends on R6b)
- Branch / FORK: hepstats/inf-2 / 9f95ea54925ce21803ba8892405864fdac22b8fd
- Status: done-ready-for-review (step-8 fixes done; focused re-review pending)

## Current state check
- Search commands: `rg -il 'bootstrap' --type py skills/hep-statistics core/stats`; `rg -il
  'jackknife|block.bootstrap|moving.block|stationary bootstrap|\bBCa\b' .`; `find . -iname '*resampl*' -o -iname
  '*bootstrap*' -o -iname '*jackknife*'`; `rg -n 'permutation|surrogate' skills/hep-ml/scripts/compare_model_runs.py
  skills/hep-statistics/scripts/time_structure.py skills/hep-statistics/scripts/periodicity_scan.py`.
- Existing implementations found:
  - bootstrap inside single tools only: `core/stats/unfolding_diagnostics.py`, `periodicity_scan.py` (double
    parametric bootstrap of the surrogate null), `sensitivity_and_gof.py`, `simcal_contrib.py`, `simcal_design.py`,
    `simcal_likelihood.py`, `sweighted_fit.py` (bootstrap of an sWeighted fit); no general tool.
  - hep-ml `compare_model_runs.py`: `bootstrap_interval` (percentile, mean), `permutation_p_value` (exact, k/N with
    the identity included), Student-t below `SMALL_SAMPLE = 10` seeds, `student_t_quantile` (bisection).
  - `time_structure.py` `_phase_surrogate` (phase-randomized surrogates), `periodicity_scan.py` `_surrogate`,
    `_surrogates_many` (AR(1), OU surrogates).
  - jackknife only in a test fixture (`tests/adapters/fixtures/cr_propagation/e1/active_addition.py`, an emulator error
    estimate); no block bootstrap, no BCa anywhere.
  - `core/stats/batch_means.py`: independent events (as the spec says), not a basis.
- Differences from the spec's "Current state": none material (the spec counts 13 files; the search finds 8 Python
  files in hep-statistics and `core/stats` that mention bootstrap, plus references; the conclusion "no general tool,
  block bootstrap and jackknife missing" holds).
- Reuse constraint: `tools/check_layering.py` forbids a skill script or `core/` from importing another skill's script,
  and moving functions out of hep-ml's `compare_model_runs.py` is beyond the Q4 pre-approval (appends and links only).
  So the permutation and small-sample machinery is re-implemented in `core/stats/resample.py` and pinned to hep-ml's by
  agreement tests (exact permutation p-values equal `permutation_p_value`; the jackknife t interval of the mean equals
  `compare` with fewer than 10 seeds); the surrogate generators stay in `time_structure.py` and `periodicity_scan.py`,
  to which `permutation` refuses and `resampling.md` routes serially correlated series.

## Scope
(a) As specified, narrowed as above for the reuse (agreement tests and routing instead of shared imports). The
`validated_range` wording of the acceptance (measured coverage "recorded in validated_range") is met without a schema
change: the R6b `validated_range` holds caps only, so the measured coverage goes into the applicability `note` of the
declaration (an existing schema field), the warn conditions `validated-sample-size`, `moderate-skewness`,
`validated-dependence` (whose reasons state the measured values), `resampling.md` and `VALIDATION.md`. No contract or
schema change; no `CONTRACTS_VERSION` bump; no fixture moved.

## Design
Files:
- `core/stats/resample.py` (new, standard library; subcommand module): `bootstrap`, `block-bootstrap`, `m-out-of-n`,
  `parametric-bootstrap`, `jackknife`, `permutation`; importable engines (`bootstrap_replicates`, `block_replicates`,
  `moving_block_resample`, `stationary_resample`, `percentile_interval`, `bca_interval`, `bca_z0`,
  `bca_acceleration`, `jackknife_values`, `lag1`, `t_quantile`, `permutation_test`, `quantile7`).
  BCa as SciPy: type-7 quantiles, z0 = Φ⁻¹(mean of fractions < and <=), a = Σd³/(6(Σd²)^{3/2}) from the jackknife.
  Permutation: exact enumeration up to 200000 arrangements (k/N), else (1 + k)/(B + 1).
- `contracts/tool_contracts/resample.json` (new instance of tool contract 1.2.0; no schema change) and the regenerated
  `core/stats/applicability_table.json`.
- `skills/hep-statistics/references/resampling.md` (new), reachable from the hub `core-stats-commands.md` (R6b D8
  pattern; the SKILL.md Resources table is not touched); `core-stats-commands.md` section `resample.py`, Contents 13,
  caps row; `applicability.md` (appended paragraph); README reference count; `core/OWNERS.json`
  `modules.stats.files`; capability matrix (capability row; six rows in the applicability table); capability map
  (`INF-2` in `fits-and-limits` items); generated reference inventory and `tools/skill_scripts.json`; CHANGELOG.
- Tests: `tests/core/test_stats_resample.py`, `tests/core/test_resample_applicability.py`; registries
  `SUBCOMMAND_MODULES` (test_core_stats_guide), `FILL` (test_cli_input_fuzz: `--statistic`, `--scheme`, `--family`),
  `LATER_CONTRACTS` (test_reconstruction_old_recipes, appended line); T14 of `test_applicability_contracts.py` now
  requires the R4 first ten among the matrix rows (TST-2's edit verbatim; the rows still resolve to exactly the
  declared operations).

Applicability conditions (contract `resample.json`; on_fail):

| Operation | Conditions |
|---|---|
| bootstrap | sample-varies (reject), smooth-statistic (route parametric-bootstrap), small-sample-mean n >= 10 (route jackknife), small-sample n >= 10 (warn, other statistics), serial-correlation lag-1 p >= 0.05 [Proposal] (route block-bootstrap; sequential only), independent-draws (declared; warn), interior-parameter >= 3 SE from a declared bound [Proposal] (warn; was route m-out-of-n until step 8), enough-resamples B >= 1000 [Proposal] (warn), validated-sample-size n >= 100 (warn), moderate-skewness abs(g1) <= 2 [Proposal] (warn), nondegenerate-distribution (fail, percentile), bca-defined (fail, BCa) |
| block-bootstrap | sample-varies (reject), smooth-statistic (refuse), blocks-per-sample >= 5 [Proposal] (warn), stationary-series (declared; warn), validated-dependence r1 <= 0.3 (warn), validated-sample-size n >= 2000 (warn), enough-resamples (warn) |
| m-out-of-n | sample-varies (reject), m-fraction m/n <= 0.5 [Proposal] (warn), boundary-coverage >= 3 SE from a declared bound [Proposal] (warn; step 8), root-n-rate (declared; warn), independent-draws (declared; warn), enough-resamples (warn) |
| parametric-bootstrap | sample-varies (reject), independent-draws (declared; warn), enough-resamples (warn) |
| jackknife | sample-varies (reject), smooth-statistic (refuse: median, quantile, max, min), serial-correlation (warn), independent-draws (declared; warn) |
| permutation | sample-varies (reject), serial-correlation (refuse; outcome overridable with a justification), exchangeable-under-null (declared; warn), enough-resamples (warn, Monte Carlo only); flip-flopping (shared) applies to a one-sided alternative |

Shared conditions: davies and ensemble-consistency do not apply to any operation (reasons in the contract); flip-flopping
applies to `permutation` only (evaluated for `--alternative greater|less`). Caps: `resamples` <= 100000 (partitioning,
not overridable) and `<op> draws` = B x n <= 5e7 (overridable, `outside-validated-range`). Routes are executed
in-process; the output carries `method_switched_from` and the ledgers of both operations (routing one first); the
status is the worst of both; an `--applicability` override reaches the operation that declares the condition, and an
override naming no condition of the operations run is rejected.

Ledger items: one per condition that applied (R6b `Context`); no new ledger action or vocabulary value.

Tiers (A9.6, login-node micro-benchmark under lrun, 2026-12-07): BCa study 0.03 s per toy (n = 100 and 200, B =
2000), 36000 toys, about 18 CPU-minutes; block study 0.13 s per toy (n = 2000, B = 1000) and 0.35 s with the i.i.d.
control, 74000 toys, about 3.4 CPU-hours. Both acceptance criteria are studies (A9.6 names INF-2 as a study); the fast
tier tests oracles, conditions and ledger only and never claims the coverage criterion.

## Verification
- Baseline: `static-fork` at FORK `9f95ea549` (job 8222424): 32 checks, 30 pass, 0 fail, 2 skip (merged,
  `$HUB/.hepstats/jobs/INF-2/static-fork.merged.json`). `units-fork` (33 targeted modules,
  `$HUB/.hepstats/INF-2/modules-fork.txt`; recorded timings sum to 509 s > 300 s, so a modules campaign): pilot chunk
  OK, full request for the remaining chunks prepared. The integration-wide failures known at FORK
  (`test_hep_detector_audit`, hep-measurement `test_cli_contract`, hep-ml `test_audit_cli_contract`; fixed on
  hepstats/fix-statuses) are not in INF-2's targeted module set; the static campaigns do not run them.
- Tests (login node, 2026-12-07): `tests.core.test_stats_resample` 17 OK (0.5 s); `tests.core.test_resample_applicability`
  24 OK (3 s); with `test_applicability_contracts`, `test_applicability_tools`, `test_reconstruction_old_recipes`,
  `test_core_stats_guide`, `test_capability_map`, `test_check_ownership`, `test_tool_contract`: 175 tests, one error,
  `test_exit_codes_match_module_docstrings` (no Exit-codes row for `resample.py` in the guide: A4 2.1 below).
  check_layering, check_instruction_text, check_routing_static, check_wiring --since FORK, capability_map --check,
  reference_inventory --check, insert_interpreter_guard --check, build_applicability_table --check,
  tool_contract.py resample.json (with the help check): pass. check_naming --base BASE_COMMIT: the six new findings
  in the new files were fixed (renames); rerun pending in the static campaign.
- Studies (pre-registered, committed before the first request): `studies/INF-2/bca_coverage.prereg.json` (4 tests:
  Gaussian n = 100 and exponential n = 200 at 68% and 95% CL, |C − C₀| <= 0.02, 9000 toys each, B = 2000; lognormal
  n = 100 and Gaussian n = 20 recorded) and `studies/INF-2/block_coverage.prereg.json` (m = 8: moving-block at ρ =
  0.05, 0.1, 0.2 (68%) and 0.05, 0.1, 0.2, 0.3 (95%), Ĉ >= C − 0.03, plus the negative test i.i.d. at ρ = 0.3, 95%,
  Ĉ < 0.92; 14000 toys per configuration from z_{1−α/m} σ <= 0.01; ρ = 0.3 (68%), 0.5 and n = 500 recorded). Two
  partial runs merge to the one-run counts (checked on the login node).
- Static checks, static-final vs static-fork: static-final at `1e3e86d8d` (job 8222643) differs from static-fork in
  one check, `reference_inventory` (pass at FORK, fail at HEAD: "the committed inventory is stale"), because the
  inventory was generated before the guide's Exit-codes row (core-stats-guide.md 10.0 -> 10.1 kB) and the INF-2
  commits. Regenerated in `32ad8b823` (`--check` passes on the login node; no reference content changed);
  static-final2 at `32ad8b823` (INF-2-static-final2-12) is the closing static run. The other 31 checks have the same
  status as at FORK (29 pass, 2 skip: `claude-plugin-validate`, `codex-plugin-load`, `--no-cli`). The regeneration
  touches only `docs/reference-inventory.*`; its committed-current test (`tests.tools.test_reference_inventory`) is
  run by the static campaign. Correction (after units-final): `tests.tools.test_reference_soft_budget`, one of the
  35 targeted modules, also runs `reference_inventory.py --check` and failed at `1e3e86d8d` for the same reason; it
  passes on the login node at the closing commit (below).
- Studies (verdicts by the pre-registered `verdict` subcommands on the merged counts; the merge file nests the counts
  under `merged`, which the verdict reads after extraction to `$HUB/.hepstats/jobs/INF-2/<study>.counts.json`; verdicts
  in `<study>.verdict.json`): `bca_coverage` **pass** (4/4; Gaussian n = 100 0.6777 / 0.9456, exponential n = 200
  0.6722 / 0.9468 at 68% / 95%; no undefined interval); `block_coverage` **pass** (8/8; moving block 0.6639-0.6712 at
  68% for rho <= 0.2 and 0.9415-0.9436 at 95% for rho <= 0.3; negative test i.i.d. 0.8531 < 0.92). Recorded values
  and the full tables: VALIDATION HEPSTATS-INF2-STUDIES. The studies ran at `b9f44c53d`; later commits change only
  documentation, the guide row, the inventory and the contract notes, not `resample.py`, so they stay valid.
- Units, FORK vs HEAD: units-fork 33/33 OK; units-final 34/35 OK; per module the test counts and status agree except
  the two new modules (17 and 24 tests, OK, HEAD only) and `test_reference_soft_budget` (stale inventory, fixed).
- static-final2 at `32ad8b823` (job 8222873): 30 pass, 0 fail, 2 skip; every one of the 32 checks has the same status
  as static-fork. After it, `d836dfbe9` (study results: contract notes, resampling.md table, VALIDATION, CHANGELOG,
  capability-matrix row, regenerated applicability table) and `925691677` (inventory regenerated) changed only
  documentation and contract notes; at `925691677` on the login node: `reference_inventory --check`,
  `build_applicability_table --check`, `tool_contract.py resample.json`, `check_wiring --since FORK` pass, and
  `test_reference_soft_budget`, `test_reference_inventory`, `test_resample_applicability`,
  `test_applicability_contracts`, `test_core_stats_guide`: 62 tests OK.
- Full checks: static-head and units-head prepared at `b9f44c53d` (requests INF-2-static-head-2, INF-2-units-head-4);
  static-head is withdrawn; static-final runs at the guide-row commit `1e3e86d8d` (INF-2-static-final-7). The guide row is documentation only, so the
  study pilots and units-head at `b9f44c53d` stay valid; units-head-4 (the same 35 modules as the final set) is the
  pilot that sizes units-final (A9.5). The guide row is documentation, but it changes the outcome of
  `test_core_stats_guide` (one error at `b9f44c53d`, OK at `1e3e86d8d`), so the final module run is a separate
  `units-final` campaign at `1e3e86d8d` (same 35 modules, full, sized by the units-head pilot); units-head is not
  extended beyond its pilot. Pilot sizing for the full requests (default 1 CPU, 2000 MB, 1 h): module chunks 5-6 min
  (the first chunk holds the slowest modules); BCa chunks 48 s for G100 (about twice for E200); block chunks 2.4 min
  without the i.i.d. control and about 7 min for the R03 chunks with it (0.35/0.13 s per toy on the login node), all
  well inside 1 h. check_naming --base BASE_COMMIT rerun on the login node: pass, 0 new findings.

## Independent review
Step 8 (orchestrator's independent reviewer, 2026-12-07): **accept with fixes**. Verified: BCa vs
`scipy.stats.bootstrap` to 1e-10 on 4 datasets x 3 statistics x 2 CLs (ties too); block, jackknife, permutation and
routing triggers; both studies follow A9.6 and their verdicts reproduce exactly from the merged counts; recorded-only
limitations reported honestly; contract, registries, docs and append-only rules; FORK-vs-HEAD evidence.

Fixes decided at step 8 (orchestrator, under the user's standing instruction) and done:
1. (required, statistics) The automatic route `bootstrap` -> `m-out-of-n` near a declared bound undercovered where
   it fired (reviewer: mean of 400 Gaussian values, bound theta >= 0, 95% CL; true value 0.5/1/2/3 SE: m-out-of-n
   0.56/0.53/0.70/0.77 vs clipped percentile 0.96/0.92/0.95/0.95; 0.54 at 1 SE through `main()`); equal-tailed
   m-out-of-n is not uniformly valid near a boundary (Andrews-Guggenberger 2009). Now `interior-parameter` warns
   (status not better than the bootstrap's) and names the Neyman/FC construction; `m-out-of-n` runs only on request
   and warns through the new condition `boundary-coverage` with the measured coverage; `bootstrap --m` removed (it
   served only the route; the tool is unreleased). Regression test `tests/core/test_resample_boundary_coverage.py`
   (slow tier; criterion in its header, fixed before the first run: CMB-2 pattern of spec section 6, clipped
   percentile >= 0.95 - 0.015 at 1, 2, 3 SE with 1000 toys per point (>= 956); m-out-of-n recorded, not asserted);
   run as campaign `boundary-cov` (below). Numbers in resampling.md, the contract notes (`bootstrap`, `m-out-of-n`)
   and VALIDATION HEPSTATS-INF2-REVIEW-FIXES.
2. (required, A9.6 evidence) Batch runs table and VALIDATION filled with job ids, submissions, core-hours, partition,
   nodes, config hashes, bundle digests and versions.
3. Prose uses the measured values (lognormal −0.036 at both CLs; Gaussian n = 20 −0.023; i.i.d. 0.853 at rho 0.3;
   n = 500, rho 0.5: −0.050 / −0.026 in the validated-range table).
4. Finding, value kept: `moderate-skewness` |g1| <= 2 ([Proposal]) warns on about 32% of exponential samples of n = 200
   (inside the validated range) and is silent on about 15% of lognormal samples of n = 100 (outside it); a better
   calibrated rule (for example on n and the skewness of the bootstrap distribution) is left for a later package.
5. `validated-dependence` reason: 68% CL is validated only to lag-1 autocorrelation 0.2 (0.3 at 95%).
6. The study `verdict` subcommands accept the merge file directly (its `merged` key); verdicts on the merge files
   are byte-identical to the recorded ones.
7. Operations that ignore declared `parameter_bounds` (a route to `block-bootstrap`, and `parametric-bootstrap`,
   `jackknife`, `block-bootstrap` run directly) say so in a warning.
8. static-final2 is in VALIDATION.

Results of the step-8 campaigns at `0a92be4c1`: boundary-cov passes its header criterion (clipped percentile 0.946 to
0.949 at 1-3 SE, >= 0.935; m-out-of-n 0.519 to 0.763 recorded); the reviewer's 0.92 at 1 SE is not reproduced, so
`resampling.md` and the contract notes now carry the test's numbers (VALIDATION HEPSTATS-INF2-BOUNDARY). units-final2
35/35, per module as units-fork. static-final3: one check differs from FORK, `naming` (the constant `SE` in the new
test); renamed to `STANDARD_ERROR` (header and behaviour unchanged). The rename and the number updates (docs,
contract notes, regenerated table and inventory) need a further static run, static-final4; no code of `resample.py`
changed after units-final2.
static-final4 at `ac8e0c769` (job 8224551): 30 pass, 0 fail, 2 skip, every one of the 32 checks as at FORK
(VALIDATION HEPSTATS-INF2-STATIC-FINAL4).

Focused re-review of the step-8 fixes (orchestrator's reviewer, 2026-12-07): **accept with fixes**. Verified through
the CLI that no route to m-out-of-n is left anywhere; the slow test exercises `rs.main` and was committed before its
run; the boundary-cov numbers match the module log; the verdict subcommands are byte-identical; append-only rules
kept; units and static runs as at FORK. Orchestrator decisions:
- A (done, record-only): the units-head pilot (INF-2-units-head-4, job 8222427) added to the A9.6 evidence (Batch
  runs row; VALIDATION HEPSTATS-INF2-EVIDENCE-UNITS-HEAD); it has no `.run.json`, so the values come from
  `units-head.batch.json`, `units-head.freeze.json` and sacct.
- B (known wording follow-up, not changed now): the `boundary-coverage` message in `resample.py` and the reason in
  the contract and table say "about 0.53 to 0.77"; the measured range is 0.519 to 0.763. Left as is to avoid a further
  code and contract change and static run.
- Nit (follow-up, not changed now): with `bootstrap --m` removed, argparse prefix matching reads `bootstrap --m 5`
  as `--method 5`, which is refused with a confusing message (still exit 2); fix with `allow_abbrev=False`.

## Test timings and optional modules
- `tests.core.test_stats_resample`: about 0.5 s; `tests.core.test_resample_applicability`: about 3 s (login node).
  Neither needs pyhf or ROOT (the SciPy oracles skip without NumPy and SciPy).

## Deferred metamorphic tests
None: the package adds its own metamorphic tests (affine equivariance of percentile and BCa intervals; sign reversal
of the permutation statistic when the samples are swapped).

## Batch runs
All on partition `edr1-al9_short_serial`, 1 CPU, 2000 MB, 1 h per chunk, every attempt COMPLETED, none retried;
worker Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1 (`env.lock`), Slurm 24.05.1. Config hashes and bundle digests per
campaign: VALIDATION HEPSTATS-INF2-REVIEW-FIXES and `$HUB/.hepstats/jobs/INF-2/<campaign>.run.json`.
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-2-static-fork-1 | full | 9f95ea549 | static-fork | s001 | 8222424 | COMPLETED | 0.96 (hpa-wn23) | complete (1/1) | 30 pass, 0 fail, 2 skip |
| INF-2-static-head-2 | full | b9f44c53d | static-head | | | withdrawn (superseded by static-final after the guide-row commit) | | | |
| INF-2-units-fork-3 | pilot | 9f95ea549 | units-fork (33 modules, 9 chunks of 4) | s001 | 8222426 | COMPLETED (c0000, 5.5 min) | | | c0000: 4/4 modules OK |
| INF-2-units-head-4 | pilot | b9f44c53d | units-head (35 modules, 9 chunks of 4) | s001 | 8222427 | COMPLETED (c0000, 5.1 min) | 0.085 (306 CPU-s; hpa-wn20; config d16f12c74081..., bundle 588ab6843f08...; from units-head.batch.json, .freeze.json, sacct) | | c0000: 4/4 modules OK; sizes units-final |
| INF-2-bca-coverage-5 | pilot | b9f44c53d | bca-coverage (36000 toys, 12 chunks of 3000) | s001 | 8222437 | COMPLETED (c0000, 48 s) | | | pilot only (no verdict from one chunk) |
| INF-2-block-coverage-6 | pilot | b9f44c53d | block-coverage (74000 toys, 74 chunks of 1000) | s001 | 8222448 | COMPLETED (c0000, 2.4 min) | | | pilot only |
| INF-2-static-final-7 | full | 1e3e86d8d | static-final | s001 | 8222643 | COMPLETED | 0.90 (hpa-wn19) | complete (1/1) | 29 pass, 1 fail (reference_inventory: stale), 2 skip |
| INF-2-units-fork-8 | full | 9f95ea549 | units-fork, chunks c0001-c0008 | s002 | 8222697 | COMPLETED | 0.17 campaign total (hpa-wn20) | complete (9/9) | 33/33 modules OK |
| INF-2-units-final-9 | full | 1e3e86d8d | units-final (35 modules, all 9 chunks; sized by units-head-4) | s001 | 8222707 | COMPLETED | 0.21 (hpa-wn20) | complete (9/9) | 34/35 OK; test_reference_soft_budget 1 failure (stale inventory, fixed in 32ad8b823) |
| INF-2-bca-coverage-10 | full | b9f44c53d | bca-coverage, chunks c0001-c0011 | s002 | 8222717 | COMPLETED | 0.20 campaign total (hpa-wn20, -wn21) | complete (12/12) | pass (4/4) |
| INF-2-block-coverage-11 | full | b9f44c53d | block-coverage, chunks c0001-c0073 (R03 chunks about 7 min) | s002 | 8222732 | COMPLETED | 2.52 campaign total (hpa-wn19, -wn20, -wn21) | complete (74/74) | pass (8/8) |
| INF-2-static-final2-12 | full | 32ad8b823 | static-final2 (after the inventory regeneration) | s001 | 8222873 | COMPLETED | 0.99 (hpa-wn19) | complete (1/1) | 30 pass, 0 fail, 2 skip; every check as at FORK |
| INF-2-static-final3-13 | full | 0a92be4c1 | static-final3 (after the step-8 fixes) | s001 | 8223147 | COMPLETED | 1.08 (hpa-wn23) | complete (1/1) | 29 pass, 1 fail (naming: `SE` in the new slow test), 2 skip |
| INF-2-units-final2-14 | full | 0a92be4c1 | units-final2 (same 35 modules; sized by units-head-4) | s001 | 8223148 | COMPLETED | 0.21 (hpa-wn06, -wn23) | complete (9/9) | 35/35 modules OK; per module as units-fork |
| INF-2-boundary-cov-15 | pilot | 0a92be4c1 | boundary-cov (slow test_resample_boundary_coverage, 1 chunk, --slow; the pilot is the whole run) | s001 | 8223186 | COMPLETED (295 s) | 0.08 (hpa-wn06) | complete (1/1) | pass: clipped percentile 0.949/0.946/0.948/0.949; m-out-of-n 0.519/0.586/0.673/0.763 (recorded) |
| INF-2-static-final4-16 | full | ac8e0c769 | static-final4 (after the naming rename and the near-bound numbers) | s001 | 8224551 | COMPLETED (432 s) | 0.96 (hpa-wn21) | complete (1/1) | 30 pass, 0 fail, 2 skip; every check as at FORK |

## Open issues
- A4 2.1 resolved (orchestrator decision 2026-12-07, option b): the 52-byte row
  ``| `resample.py` | ok | refused/failed | bad input |`` appended after the `template_fit.py` row of the guide's
  Exit-codes table; no other guide or SKILL.md change. Quick load measured by `tools/measure_entrypoints.py`: 21,454 B
  (limit 21,500 B; was 21,402 B), no overshoot. `test_core_stats_guide` 14 OK. INF-2 adds no skill script, so the
  GUIDE-SPLIT Skill-scripts rule does not apply.
- Sibling edits on the same lines (A4 #9 risk at integration; for the orchestrator): TST-2, UNC-1, SEL-1 and later
  packages that declare operations touch the same places. Following the coordination note of 2026-12-07, T14 and the
  capability-matrix paragraph use TST-2's wording verbatim (identical edits), `LATER_CONTRACTS` gets its own appended
  line as in TST-2; the remaining same-line edits are the comma on the last entry of `modules.stats.files` in
  `core/OWNERS.json` (JSON), the README reference count ("seventeen", TST-2 may also count) and the Contents number 13
  of `core-stats-commands.md`.
