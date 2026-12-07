# INF-2 Resampling

- Spec: Part B §6.2 INF-2 (phase 2, order 2.2; depends on R6b)
- Branch / FORK: hepstats/inf-2 / 9f95ea54925ce21803ba8892405864fdac22b8fd
- Status: done-ready-for-review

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
| bootstrap | sample-varies (reject), smooth-statistic (route parametric-bootstrap), small-sample-mean n >= 10 (route jackknife), small-sample n >= 10 (warn, other statistics), serial-correlation lag-1 p >= 0.05 [Proposal] (route block-bootstrap; sequential only), independent-draws (declared; warn), interior-parameter >= 3 SE from a declared bound [Proposal] (route m-out-of-n), enough-resamples B >= 1000 [Proposal] (warn), validated-sample-size n >= 100 (warn), moderate-skewness abs(g1) <= 2 [Proposal] (warn), nondegenerate-distribution (fail, percentile), bca-defined (fail, BCa) |
| block-bootstrap | sample-varies (reject), smooth-statistic (refuse), blocks-per-sample >= 5 [Proposal] (warn), stationary-series (declared; warn), validated-dependence r1 <= 0.3 (warn), validated-sample-size n >= 2000 (warn), enough-resamples (warn) |
| m-out-of-n | sample-varies (reject), m-fraction m/n <= 0.5 [Proposal] (warn), root-n-rate (declared; warn), independent-draws (declared; warn), enough-resamples (warn) |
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

## Test timings and optional modules
- `tests.core.test_stats_resample`: about 0.5 s; `tests.core.test_resample_applicability`: about 3 s (login node).
  Neither needs pyhf or ROOT (the SciPy oracles skip without NumPy and SciPy).

## Deferred metamorphic tests
None: the package adds its own metamorphic tests (affine equivariance of percentile and BCa intervals; sign reversal
of the permutation statistic when the samples are swapped).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| INF-2-static-fork-1 | full | 9f95ea549 | static-fork | | 8222424 | COMPLETED | | complete (1/1) | 30 pass, 0 fail, 2 skip |
| INF-2-static-head-2 | full | b9f44c53d | static-head | | | withdrawn (superseded by static-final after the guide-row commit) | | | |
| INF-2-units-fork-3 | pilot | 9f95ea549 | units-fork (33 modules, 9 chunks of 4) | | 8222426 | COMPLETED (c0000, 5.5 min) | | | c0000: 4/4 modules OK |
| INF-2-units-head-4 | pilot | b9f44c53d | units-head (35 modules, 9 chunks of 4) | | 8222427 | COMPLETED (c0000, 5.1 min) | | | c0000: 4/4 modules OK; sizes units-final |
| INF-2-bca-coverage-5 | pilot | b9f44c53d | bca-coverage (36000 toys, 12 chunks of 3000) | | 8222437 | COMPLETED (c0000, 48 s) | | | pilot only (no verdict from one chunk) |
| INF-2-block-coverage-6 | pilot | b9f44c53d | block-coverage (74000 toys, 74 chunks of 1000) | | 8222448 | COMPLETED (c0000, 2.4 min) | | | pilot only |
| INF-2-static-final-7 | full | 1e3e86d8d | static-final | | 8222643 | COMPLETED | | complete (1/1) | 29 pass, 1 fail (reference_inventory: stale), 2 skip |
| INF-2-units-fork-8 | full | 9f95ea549 | units-fork, chunks c0001-c0008 | | | COMPLETED | | complete (9/9) | 33/33 modules OK |
| INF-2-units-final-9 | full | 1e3e86d8d | units-final (35 modules, all 9 chunks; sized by units-head-4) | | | COMPLETED | | complete (9/9) | 34/35 OK; test_reference_soft_budget 1 failure (stale inventory, fixed in 32ad8b823) |
| INF-2-bca-coverage-10 | full | b9f44c53d | bca-coverage, chunks c0001-c0011 | | | COMPLETED | | complete (12/12) | pass (4/4) |
| INF-2-block-coverage-11 | full | b9f44c53d | block-coverage, chunks c0001-c0073 (R03 chunks about 7 min) | | | COMPLETED | | complete (74/74) | pass (8/8) |
| INF-2-static-final2-12 | full | 32ad8b823 | static-final2 (after the inventory regeneration) | | 8222873 | COMPLETED | | complete (1/1) | 30 pass, 0 fail, 2 skip; every check as at FORK |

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
