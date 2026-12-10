# UNC-2 Statistical correlation of overlapping data

- Spec: Part B §6.5 UNC-2 (A5.2 row of UNC-2, depends on INF-2); SEL-3 ownership split (§6.6 SEL-3: SEL-3 owns one
  analysis with event flags, UNC-2 every other case); rules: §4 R2 (R1 agreement rule), §3.5-§3.8 (applicability,
  ledger), §7.1-§7.4
- Branch / FORK: hepstats/unc-2 / 3bb3e9403c071abc9083961d746c1cfc97897401 (hepstats/integration)
- Status: WAITING_JOBS: static and targeted-module campaigns at FORK and HEAD, the single-chunk test_batch_privacy
  pair, pilot of the study overlap_correlation

## Current state check
- Search commands: `rg -n -i 'poisson bootstrap|poisson\(1\)|bootstrap.*overlap|overlapping (samples|events)|event key|event id'`
  over the plugin (docs/dev/hep-statistics-plan excluded); `rg -n 'multinomial|bootstrap' core/simcal core/stats`;
  `core/OWNERS.json`.
- Existing implementations found:
  - `skills/hep-measurement/references/systematics.md` ("Is a variation's shift significant?"): paired bootstrap
    replicas for overlapping samples, prose only;
  - `core/simcal/contrib.py`: shared multinomial bootstrap replicas within one simcal run (index-based, not keyed);
  - `core/simcal/emulator.py`: covariances from bootstrap replicas;
  - `skills/hep-statistics/scripts/efficiency.py`: a weighted bootstrap with Poisson weights inside one run (seeded
    generator, not event-keyed);
  - `global_significance.py`: overlapping selections kept correlated by binomial thinning;
  - INF-2 `core/stats/resample.py`: the bootstrap and jackknife engine of one analysis (no event keys).
  No tool derives weights from declared event keys, so no tool can give two analyses the same replicas.
- Differences from the spec's "Current state": none in substance.

## Scope
- In: `core/stats/poisson_bootstrap.py` (CLI and importable API: `weights`, `correlate`, `covariance`), tool contract
  `contracts/tool_contracts/poisson_bootstrap.json` (1.2.0, applicability on all three operations), the
  `resampling.md` section, `core-stats-commands.md` section 24, guide exit-code row, `applicability.md` paragraph,
  tests, the study overlap_correlation.
- Placed in core/stats (like INF-2's resample.py) so MOD-1 (Poisson-bootstrap option) and SEL-5 import it; core
  imports nothing from skills.
- Out: the within-one-analysis case with event-level pass flags (SEL-3, `cutflow_stats.py`); refitting other
  analyses' chains (the `covariance` operation takes their replica values; propagating weights through each chain is
  the caller's duty, declared and warned).

## Design
- Weights: scheme `blake2b64-splitmix64-poisson1/1`. Key bytes = compact JSON (UTF-8) of [namespace, scope, (seed,
  single-analysis only), values in role order sample, run, block, event, stream]; h = 8-byte BLAKE2b digest read
  little-endian; replica r uses SplitMix64 output r + 1 seeded by h; u = z >> 11; the weight is the number of 53-bit
  Poisson(1) CDF thresholds T_0..T_16 at or below u (17 integers in `POISSON1_THRESHOLDS`, recomputed with Decimal in
  the tests). Integer arithmetic only, so every platform and language gives the same weights; `weights` runs on the
  standard library, NumPy vectorizes the rest (imported lazily; `correlate` without NumPy is missing-dependency, 3).
- Scopes: cross-analysis (data: run and event required, block optional, stream_policy physical-event or per-stream;
  simulation: sample and event) and single-analysis (declared seed plus the index or list position). The scheme
  digest (sha256 over hash, namespace, scope, kind, roles, stream policy, seed) is printed so analyses can check they
  used the same scheme.
- `correlate`: measurements are sums, weighted means or ratios of event channels; outputs covariance, correlation,
  SE(rho) = (1 - rho^2)/sqrt(R), `replicas_needed` = ceil((max(1 - rho^2)/tol)^2), the exact bootstrap covariance of
  sums (sum a b), effective event counts; optional `--emit-replicas` for the `covariance` operation of others.
- `covariance`: replica values from several analyses paired by replica index after a scheme-digest check; a null
  replica value is read as undefined.
- Applicability (contract): event-keys-declared, event-keys-unique (reject); bootstrap-counts-sufficient (warn,
  threshold 10 events [Proposal], overridable: plug-in covariances in sparse bins); replicas-defined (fail);
  covariance-positive-definite (refuse; Cholesky with relative tolerance 1e-10); replicas-converged (calibrate,
  max SE <= 0.03 [Proposal], overridable; calibration input replicas); for `covariance` also same-weight-scheme and
  scheme-scope (reject) and weights-through-chain (declared, warn). Davies, ensemble-consistency and flip-flopping
  do not apply (stated per operation). Exit codes 0 ok, 1 failed/refused, 2 rejected, 3 incomplete or missing
  dependency. Ledger reaches `result_artifact.py` and the publication gate (CLI test).
- Registries: `core/OWNERS.json` stats files, `test_core_stats_guide` SUBCOMMAND_MODULES,
  `test_reconstruction_old_recipes` LATER_CONTRACTS; `core/stats/applicability_table.json`, reference inventory and
  `tools/skill_scripts.json` regenerated; capability-matrix row plus three applicability rows; capability-map item
  UNC-2 (covariance-and-combinations). No R6 row exemption added.

## Verification
- Baseline: campaigns static-fork and units-fork (see Batch runs).
- Targeted modules: rule of the brief (class 1 named readers of changed files, class 2 import closure incl. readers
  of changed data files, class 3 whole-tree scanners and the fixed brief lists plus `tests.core.test_intervals_studies`
  (the modlist2 importlib gap)), built by `$HUB/.hepstats/T2/modlist2.py` (FORK..bcee81516, no extra or earlier
  list): 695 modules (`$HUB/.hepstats/UNC-2/modlist2.tsv`; class1 32, class2 613, class3 50); the regenerated
  `applicability_table.json` makes most of class 2. `units-head.list` 694 (without `tests.adapters.test_batch_privacy`,
  run alone as a single-chunk pair, as in MOD-5 and INF-4), `units-fork.list` 691 (also without the three new test
  modules, absent at FORK), ordered by `$HUB/.hepstats/T2/order.py` (25 chunks of 28; estimated max chunk about 510 s).
- Exclusions (188 test modules not listed, `$HUB/.hepstats/UNC-2/excluded.txt`): none names a changed file (grep of
  every excluded module for applicability, poisson_bootstrap, tool_contracts, capability-m, OWNERS, resampling.md,
  core-stats, CHANGELOG, reference-inventory, skill_scripts: no hit). 124 use sys.path insertion or importlib; their
  dynamic targets were read by hand (skill script folders, adapter assets, fixture tools; none a changed file), and
  the 62 outside profiles were imported one by one on the login node: none loads `core.stats.applicability` or
  `poisson_bootstrap` (`excl_trace.txt`). The 62 profile test modules are under hyphenated profile folders: those
  in profiles/registry.json are covered by the static campaigns' profile-tests checks (user ruling 2026-12-07);
  the rest (cr-positron-phenomenology) have no closure edge to a changed file.
- Tests (login node, lrun, single-thread BLAS): `tests.core.test_poisson_bootstrap` 26 OK (3.6 s),
  `tests.core.test_poisson_bootstrap_cli` 23 OK (about 19 s), `tests.core.test_poisson_bootstrap_study` 2 OK
  (0.5 s); the fuzz cases of `test_cli_input_fuzz` on the new module 3 OK; test_core_stats_guide,
  test_applicability_contracts, test_capability_map, test_reconstruction_old_recipes, test_routing_tables,
  test_doc_consistency, test_reference_links, test_shipped_links, test_documented_output_claims,
  test_applicability_tools 124 OK (99 s); the other 21 class-1 modules (test_acts_tracking, test_adapter_declarations,
  test_calo_records, test_calo_stated_text, test_photon_likelihood_records, test_photon_likelihood_stated_text,
  test_partition, test_cap_override_s7, test_step0_decision_tree, test_check_instruction_text, test_check_layering,
  test_check_ownership, test_check_retired_names, test_check_wiring, test_ci_plan, test_pyproject,
  test_python_compat, test_reference_overlap_error, test_reference_soft_budget, test_scifix_ledger,
  test_skill_scripts) 373 OK, 37 skipped (860 s); `tools/check_naming.py` (one finding
  in the new CLI test, fixed in bcee81516); `contracts/tool_contract.py` check pass.
- Oracles: SplitMix64 reference outputs (seed 0), Decimal recomputation of the thresholds, a golden key (run 1,
  event 42: hash 0x58786386C1DBF7D2, weights 1,0,1,0,0,0,1,1,1,1,0,0), Poisson(1) frequencies (chi2), no correlation
  between replicas or neighbouring events; known-overlap oracles (R = 4000): nested, partial, small, disjoint,
  signed weights, linearized means and ratios against sum a b and the delta method; two subprocesses give identical
  weights (acceptance, second clause); negative benchmark: the bin-content bootstrap misses the overlap correlation.
- Study (acceptance, first clause, population level): `studies/UNC-2/overlap_correlation.prereg.json`, committed in
  fae72c83e before any run on the study seeds; R1 agreement rule, m = 4, alpha 0.05, power tolerance 0.02 relative,
  64000 toys per configuration, seeds 202641000-202641003 (verdict bootstrap 202641900), disjoint from every
  studies/** file on main and all hepstats/* branches (scan 2026-12-10). Disclosure: one login-node micro-benchmark
  (seed 1, namespace "benchmark", 40 toys per configuration; timing and failure counts only) before the prereg,
  recorded in the prereg.
- Full checks: static-head, units-head and batch-privacy-head at b38311655 (record commit; code and lists as at
  bcee81516) against the FORK campaigns.

## Independent review

## Test timings and optional modules
- `tests.core.test_poisson_bootstrap` 3.6 s, `tests.core.test_poisson_bootstrap_cli` about 19 s,
  `tests.core.test_poisson_bootstrap_study` 0.5 s on the login node. The weight-scheme tests and the no-NumPy CLI
  cases run on the standard library; the rest need NumPy (skip without it). No SciPy, pyhf or ROOT. Not added to
  tools/module_timings.json or tools/optional_modules.json (brief).

## Deferred metamorphic tests
- None deferred: event-order invariance, extra events leaving other events' weights unchanged, measurement-order
  permutation, a common scale (covariance times c^2), replica partition and merge, and the namespace and seed
  changing the weights are in the API tests.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| UNC-2-static-fork-2 | full | 3bb3e9403 | static-fork (check, static layout) | requested | | | | | |
| UNC-2-units-fork-4 | pilot | 3bb3e9403 | units-fork (691 modules, 25 chunks of 28, throttle 12) | requested | | | | | |
| UNC-2-batch-privacy-fork-6 | pilot | 3bb3e9403 | batch-privacy-fork (tests.adapters.test_batch_privacy alone, 1 chunk) | requested | | | | | |
| UNC-2-static-head-8 | full | b38311655 | static-head (check, static layout) | requested | | | | | |
| UNC-2-units-head-10 | pilot | b38311655 | units-head (694 modules: the FORK list plus the 3 new modules; 25 chunks of 28, throttle 12) | requested | | | | | |
| UNC-2-batch-privacy-head-12 | pilot | b38311655 | batch-privacy-head (the same, 1 chunk) | requested | | | | | |
| UNC-2-overlap-correlation-14 | pilot | b38311655 | overlap-correlation (study, 256000 items, 32 chunks of 8000, throttle 10; pilot = c0000) | requested | | | | | |
| UNC-2-static-fork-1, -units-fork-3, -batch-privacy-fork-5, -static-head-7, -units-head-9, -batch-privacy-head-11, -overlap-correlation-13 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests above | | | | | |

## Open issues
- Merge notes: `core/OWNERS.json` stats files, `core-stats-commands.md` Contents (appends 24), capability-matrix
  rows, capability-map item list of covariance-and-combinations, `core/stats/applicability_table.json` (regenerate
  after merging siblings), reference inventory and skill_scripts.json may meet sibling edits.
- `[Proposal]` values: bootstrap-counts-sufficient 10 events, replicas-converged SE <= 0.03, default R 2000.
- MOD-1 and SEL-5: import `core.stats.poisson_bootstrap` (`normalize_scheme`, `event_weights`, `bootstrap_sums`,
  `summarize`); the CLI interface and output schema are in `core-stats-commands.md` section 24.
