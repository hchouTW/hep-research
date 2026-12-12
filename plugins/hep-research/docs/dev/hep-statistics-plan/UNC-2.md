# UNC-2 Statistical correlation of overlapping data

- Spec: Part B §6.5 UNC-2 (A5.2 row of UNC-2, depends on INF-2); SEL-3 ownership split (§6.6 SEL-3: SEL-3 owns one
  analysis with event flags, UNC-2 every other case); rules: §4 R2 (R1 agreement rule), §3.5-§3.8 (applicability,
  ledger), §7.1-§7.4
- Branch / FORK: hepstats/unc-2 / 3bb3e9403c071abc9083961d746c1cfc97897401 (hepstats/integration)
- Status: done, ready for integration (step 8 r3 ACCEPT, C1 and C2 done in 85d298930; study verdict pass; targeted
  modules, static checks and readers at the final docs commit 85d298930 equal to FORK; see Batch runs)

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
- Event-key reading: the spec asks for "at least run, luminosity block or event number"; the tool requires run and
  event for data and makes the block optional (declared where the experiment has one), since (run, event) is unique
  in the large collider experiments and the block refines it only where the event number restarts per block.
- Out: the within-one-analysis case with event-level pass flags (SEL-3, `cutflow_stats.py`); refitting other
  analyses' chains (the `covariance` operation takes their replica values; propagating weights through each chain is
  the caller's duty, declared and warned).

## Design
- Weights: scheme `blake2b64-splitmix64-poisson1/1`. Key bytes = compact JSON (UTF-8) of [namespace, scope, (seed,
  single-analysis only), values in role order sample, run, block, event, stream]; h = 8-byte BLAKE2b digest read
  little-endian; key values are made canonical first (review r1 B3: a canonical decimal string is the integer it
  spells, so integer and text readings of one event number give the same weights; non-canonical integer-like strings
  and control characters are rejected; one role holds one type within an input); replica r uses SplitMix64 output
  r + 1 seeded by h; u = z >> 11; the weight is the number of 53-bit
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
  recorded in the prereg. Also before the prereg (11:19Z), one `correlate` CLI smoke input
  (`$HUB/.hepstats/tmp/UNC-2/smoke.json`: default namespace, run 1, channels A/all/pass) checked the CLI output
  shape; it used neither the study's process, seeds, namespace nor configurations (review r1 N8).
- T5 (bin-content control) is drawn with the toy's generator, not through the tool; its expected Delta is about
  -0.5 against sigma about 0.003, so it shows only that the verdict machinery rejects a gross error, not the tool's
  power (review r1 N3). The study recomputes means and ratios itself; `replica_statistics` and `summarize` are
  covered by the fast-tier oracles.
- Expected outcome (review r1 N4, reviewer computation without study seeds): Delta about -0.0006 for sums and ratios
  and about -0.002 for averages (plug-in bias -0.0016 of the linearized limit plus the finite-R bias), against bounds
  of about 0.0045-0.0075; T3 carries the largest known bias (about 0.27 of its bound); to be noted with the verdict.
- Review r1 fixes: B3 canonicalization leaves the study's own key bytes unchanged (its keys are the integers
  run = toy index, event = position, and its namespaces are non-numeric strings), so its weights are the same as
  at fae72c83e; the prereg is unchanged and the study runs at the new code.
- Review r1 (ACCEPT-CONDITIONAL) fixes in 8560613a4: tests 27 + 28 + 2 OK; with test_intervals_studies and the other
  readers of the changed files 224 OK (3 skipped) plus test_shipped_links OK; fuzz of the module OK. Module list
  rebuilt at 8560613a4: unchanged (695; `modlist2.r1.tsv`), so units-fork/units-head lists stay.
- Full checks: static-head4, units-head4 and batch-privacy-head4 at the record commit after d070652cb (test-only
  naming rename after static-head3 failed check_naming) against the FORK campaigns; static-head3 and units-head3
  (pilot c0000 28/28 OK) are closed as superseded; the -head (b38311655) and -head2 (5007395ce) campaigns are superseded. The study
  pilot overlap-correlation2 runs at 5007395ce, whose study weights equal those of 47c0f3f90 (hash above).

## Independent review
- Round 1 (fresh-context step-8 reviewer, 2026-12-10, `$HUB/.hepstats/tmp/review-UNC-2/review-r1.md`):
  ACCEPT-CONDITIONAL. Handling, all in 8560613a4 (code) and 5007395ce (record):
  - B1 capability-matrix row claimed `tested` and cited a missing VALIDATION entry: regraded
    demonstrated-on-synthetic-data; VALIDATION HEPSTATS-UNC2 and the final grade follow the study verdict (Open issues).
  - B2 `covariance` skipped bootstrap-counts-sufficient when any measurement lacked counts: now checked on the
    measurements that give counts, the others listed (`measurements_without_counts`); CLI test.
  - B3 the JSON type of a key changed the weights: key values made canonical (a canonical decimal string is its
    integer), ambiguous integer-like text, control characters, lone surrogates and mixed types per role rejected; API,
    two-process and cross-analysis covariance tests.
  - N1 OverflowError in effective_events: computed scaled; an overflowing covariance is rejected (exit 2).
  - N2 resampling.md Hartlap advice: reworded (corrections only for a data vector independent of the replicas).
  - N3 T5 is a machinery check: stated in Verification. N4 expected outcome and the T3 bias: recorded in Verification.
  - N5 R = 2000 marked `[Proposal]`. N6 A7.1 status and the run/event reading: fixed in the header and Scope.
  - N7 hash collisions and the exact string encoding: docstring. N8 the 11:19Z smoke input: disclosed in Verification.
- Round 2 (`review-r2.md`): ACCEPT; the study's weights bit-identical across b38311655, 8560613a4 and the worktree
  (reviewer hash f9e9770d0a2acebde08669e191c469fcf201a483330ae46ea025e4ee3c3a9f3d). Non-blocking findings, fixed
  in 47c0f3f90 before the HEAD module runs (orchestrator decision):
  - R2-1 a canonical decimal key over 4300 digits crashed: rejected (event-keys-declared, exit 2 with JSON); integer
    keys beyond 4300 digits likewise; CLI and API tests.
  - R2-2 the canonical form is now fully specified in the docstring (the exact regular expressions, ASCII digits
    only, the whitespace set of str.isspace, no Unicode normalization); API test on U+00A0, U+FEFF, Arabic-Indic
    digits and NFC/NFD.
  - R2-3 `key_bytes` and `event_hash` canonicalize themselves (integers unchanged; a value without a canonical form
    raises BootstrapError), so MOD-1 and SEL-5 calling them directly get the same weights; API test.
  - R2-4 contributions of 1e307 are now reported as an overflow (not a zero denominator), and a replica value 1e400
    is rejected as not finite (exit 2) instead of counted as undefined; CLI test.
  - R2-5 this section.
  - Study weights after the R2 fixes: the reviewer's `studyw.py` rerun on the new code gives the same hash
    f9e9770d0a2acebde08669e191c469fcf201a483330ae46ea025e4ee3c3a9f3d, so the study pilot frozen at 5007395ce and
    later chunks compute the same weights.
- Focused re-review note after step 8's ACCEPT (orchestrator condition, 2026-12-10): static-head3 failed the naming
  check (three naming.common.forbidden findings in the new tests). Fixed in d070652cb as a test-only rename:
  `git diff fc6027aa2 d070652cb` touches only tests/core/test_poisson_bootstrap.py and
  tests/core/test_poisson_bootstrap_cli.py (DATA -> DATA_SCHEME, decorator argument test -> case; 26 lines each way,
  no other edit). core/stats/poisson_bootstrap.py, the contract, the docs, the study script and the prereg are
  unchanged, so the tool and the study weights (hash f9e9770d...) are unchanged. check_naming: no new findings; both
  test modules OK.
- Round 3 (focused, `$HUB/.hepstats/tmp/review-UNC-2-r3/review-r3.md`, 2026-12-11): ACCEPT on
  `git diff 8560613a4..051554b8a` (47c0f3f90, d070652cb, 051554b8a). R2-1..R2-5 verified by probes; d070652cb a pure
  rename; the study still valid (script and prereg unchanged since fae72c83e; the study weights hash f9e9770d... on
  `git archive 5007395ce`, `git archive 051554b8a` and the worktree); grade `tested` justified; CHANGELOG and
  VALIDATION append-only against FORK; 65 tests OK (28 + 30 + 7 test_check_naming). No blocking findings.
  Bookkeeping conditions before DONE:
  - C1 A9.6 evidence missing from VALIDATION and this record (config hash 7564499b3c7c..., bundle digest
    f9030c9196e8..., Slurm job ids and partition edr1-al9_short_serial, batch NumPy and SciPy versions, prereg path);
    the Batch runs row overlap-correlation2-30 still reads "requested". Done in the final docs commit: VALIDATION
    HEPSTATS-UNC2 addendum and the Batch runs rows.
  - C2 VALIDATION says the units-head4 comparison "is in the record"; units-head4 never fully ran (rejected chunking,
    replaced in the end by units-head6), and the static-head4 row still reads "requested". Done in the final docs
    commit: the addendum names units-head6 and gives its module-by-module result against units-fork; rows filled.
  - Non-blocking N1-N3 (pre-existing overflow or interpreter-limit tracebacks, ratio overflow message) left as open
    issues, no code change per orchestrator; N4 (docs mention of the 4300-digit key limit and that event_hash and
    key_bytes canonicalize) and N5 (achieved power T2 0.75, T3 0.68, T4 0.77 at the 0.02 tolerance) to be handled as
    VALIDATION or record text only; N6 cosmetic.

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
| UNC-2-static-fork-2 | full | 3bb3e9403 | static-fork (check, static layout) | submitted | 8342188 | COMPLETED hpa-wn13 (457 s, 2.1 GB), scan clean, 2-h window clear | | | 30 pass, 0 fail, 2 skip (baseline); complete |
| UNC-2-units-fork-4 | pilot | 3bb3e9403 | units-fork (691 modules, 25 chunks of 28, throttle 12) | submitted | 8342885 | c0000 COMPLETED hpa-wn17 (141 s, 288 MB), scan clean | | | c0000 28/28 OK |
| UNC-2-batch-privacy-fork-6 | pilot | 3bb3e9403 | batch-privacy-fork (tests.adapters.test_batch_privacy alone, 1 chunk) | submitted | 8342274 | COMPLETED hpa-wn13 (211 s), scan clean | | | 1/1 OK; complete (whole campaign) |
| UNC-2-static-head-8 | full | b38311655 | static-head (check, static layout) | requested | | | | | |
| UNC-2-units-head-10 | pilot | b38311655 | units-head (694 modules: the FORK list plus the 3 new modules; 25 chunks of 28, throttle 12) | requested | | | | | |
| UNC-2-batch-privacy-head-12 | pilot | b38311655 | batch-privacy-head (the same, 1 chunk) | requested | | | | | |
| UNC-2-overlap-correlation-14 | pilot | b38311655 | overlap-correlation (study, 256000 items, 32 chunks of 8000, throttle 10; pilot = c0000) | requested | | | | | |
| UNC-2-static-head2-16 | full | 5007395ce | static-head2 (check, static layout) | requested | | | | | |
| UNC-2-units-head2-18 | pilot | 5007395ce | units-head2 (same 694-module list, 25 chunks of 28, throttle 12) | requested | | | | | |
| UNC-2-batch-privacy-head2-20 | pilot | 5007395ce | batch-privacy-head2 (1 chunk) | requested | | | | | |
| UNC-2-overlap-correlation2-22 | pilot | 5007395ce | overlap-correlation2 (study, 256000 items, 32 chunks of 8000, throttle 10; pilot = c0000) | submitted | 8342484 | c0000 COMPLETED hpa-wn13 (51 s, 46 MB), scan clean | | | c0000: 8000 toys, 0 failed (counts only read) | | | | | |
| UNC-2-static-head2-15, -units-head2-17, -batch-privacy-head2-19, -overlap-correlation2-21 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| UNC-2-static-head3-24 | full | 20c8fa44e | static-head3 (check, static layout) | submitted | 8342624 | COMPLETED hpa-wn17, scan clean, 2-h window clear | | | 29 pass, 1 fail (naming: 3 new findings in the UNC-2 tests), 2 skip; closed, superseded by static-head4 |
| UNC-2-units-head3-26 | pilot | 20c8fa44e | units-head3 (same 694-module list, 25 chunks of 28, throttle 12) | submitted | 8343182 | c0000 COMPLETED hpa-wn13 (184 s, 132 MB), scan clean | | | c0000 28/28 OK; closed, superseded by units-head4 (code change d070652cb) |
| UNC-2-batch-privacy-head3-28 | pilot | 20c8fa44e | batch-privacy-head3 (1 chunk) | submitted | 8342867 | COMPLETED hpa-wn13 (233 s), scan clean | | | 1/1 OK; superseded by batch-privacy-head4 |
| UNC-2-static-head3-23, -units-head3-25, -batch-privacy-head3-27 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| UNC-2-overlap-correlation2-30 | full | 5007395ce | overlap-correlation2 c0001-c0031 (pilot resources 1 CPU, 2000 MB, 1 h: pilot 51 s, 46 MB sampled; throttle 10; config 7564499b3c7c..., bundle f9030c9196e8...) | submitted | 8347380_0-30 (edr1-al9_short_serial) | 31 COMPLETED (hpa-wn11 28, hpa-wn20 3), scan clean, 2-h windows clear | 0.53 (with the pilot) | complete, 32/32 | study verdict pass (T1-T4 pass, T5 rejects); power met for T1 only |
| UNC-2-units-fork-32 | full | 3bb3e9403 | units-fork c0001-c0024 (throttle 12) | submitted | 8347891_0-23 | 24 COMPLETED (hpa-wn19 18, hpa-wn20 6), scan clean (re-scanned 2026-12-11 11:52Z), 2-h windows clear | 2.54 (with the pilot) | complete, 25/25 | 690 OK, 1 failed (event-display test_page, NO TESTS RAN); baseline |
| UNC-2-static-head4-34 | full | 0198b55bc | static-head4 (check, static layout) | submitted | 8348306 | COMPLETED hpa-wn14, scan clean, 2-h window clear | 0.13 | complete | 30 pass, 0 fail, 2 skip = static-fork |
| UNC-2-units-head4-36 | pilot | 0198b55bc | units-head4 (same 694-module list, 25 chunks of 28, throttle 12) | submitted | 8348768 | c0000 COMPLETED hpa-wn14 (169 s, 149 MB) | 0.05 | | c0000 28/28 OK; full request -40 rejected (chunking: more than one module over 300 s per chunk); closed, superseded by units-head5 |
| UNC-2-batch-privacy-head4-38 | pilot | 0198b55bc | batch-privacy-head4 (1 chunk) | submitted | 8348949 | COMPLETED hpa-wn14, scan clean | 0.06 | complete | 1/1 OK = batch-privacy-fork |
| UNC-2-units-head4-40, -static-final-42, -valreaders-final-44 | full / full / pilot | 0198b55bc / 051554b8a / 051554b8a | units-head4 c0001-c0024; static-final; valreaders-final (71 modules, 1 chunk) | -42 approved but held; -40 and -44 rejected (slow-module packing) | | | | | superseded: -40 by units-head5, -44 by valreaders-final1..4 and -bp; -42 and those by the refreeze at the final docs commit |
| UNC-2-units-head5-46 | pilot | 0198b55bc | units-head5 (694 modules, 32 chunks of 22 ordered by plan_chunks.py: at most one module over 300 s per chunk; throttle 12) | submitted | 8357967 | c0000 COMPLETED hpa-wn12 (377 s, 242 MB), scan clean, but hpa-wn12 drained (ceph_write_problem) 07:33:19Z, within 2 h of the end 07:05:34Z: suspect | 0.10 | | 22/22 OK, not used; full -58 rejected; closed (A4 #14), redone as units-head6 |
| UNC-2-valreaders-final1-48, -2-50, -3-52, -4-54, -bp-56 | pilot | 051554b8a | single-chunk reader campaigns (17, 17, 18, 18 modules; test_batch_privacy alone) | not submitted | | | | | superseded by the refreeze at the final docs commit |
| UNC-2-units-head6-60 | pilot | 0198b55bc | units-head6 (same list, order and 32 x 22 chunking as units-head5; config 1bef2edf21d5..., bundle 15d0e425a6bf...) | submitted | 8360138 | c0000 COMPLETED hpa-wn11 (510 s, 252 MB), 11:20:22Z-11:28:49Z, scan clean | (below) | | 22/22 OK |
| UNC-2-units-head6-62 | full | 0198b55bc | units-head6 c0001-c0031 (throttle 12) | submitted | 8360666_0-30 | 31 COMPLETED (hpa-wn18 19, hpa-wn11 8, hpa-wn14 4), 12:23:30Z-12:37:34Z, scan clean, no overlap with 07:20-07:50Z | 2.46 (with the pilot) | complete, 32/32 | 693 OK, 1 failed (event-display test_page, as at FORK); module by module equal to units-fork |
| UNC-2-static-final2-64 | full | 85d298930 | static-final2 (check, static layout, 8 CPU, 16000 MB, 2 h) | submitted | 8360850 | COMPLETED hpa-wn14 13:20:38Z-13:28:12Z (457 s, 2.2 GB), scan clean, no 07:20-07:50Z overlap | 0.13 (wall) | complete | 30 pass, 0 fail, 2 skip (claude-plugin-validate, codex-plugin-load); check by check equal to static-fork |
| UNC-2-valreaders-fin2-1-66, -2-68, -3-70, -4-72 | pilot (single chunk) | 85d298930 | valreaders-fin2-1..4 (17, 17, 18, 18 reader modules of VALIDATION.md, capability-matrix.md and the plan) | submitted | 8360856, 8360858, 8360866, 8360870 | 4 COMPLETED hpa-wn11 13:25:33Z-13:35:55Z, scan clean | 0.27 | complete | 17/17, 17/17, 18/18, 18/18 OK |
| UNC-2-valreaders-fin2-bp-74 | pilot (single chunk) | 85d298930 | valreaders-fin2-bp (tests.adapters.test_batch_privacy alone) | submitted | 8360924 | COMPLETED hpa-wn11 13:35:33Z-13:39:07Z (217 s), scan clean | 0.06 | complete | 1/1 OK; the 71 reader modules (1447 tests) match units-fork and batch-privacy-fork module by module in outcome and test count; the one module new since FORK, test_poisson_bootstrap_study, passes (2) |
| UNC-2-static-final2-63, -valreaders-fin2-1-65, -2-67, -3-69, -4-71, -bp-73 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| UNC-2-units-head4-39, -static-final-41, -valreaders-final-43, -units-head5-45, -57, -valreaders-final1-47, -2-49, -3-51, -4-53, -bp-55, -units-head6-59, -61 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| UNC-2-overlap-correlation2-29, -units-fork-31, -static-head4-33, -units-head4-35, -batch-privacy-head4-37 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests | | | | | |
| UNC-2-static-head2-16, -units-head2-18, -batch-privacy-head2-20 | | | | not submitted; superseded after review r2 (code change 47c0f3f90) by the head3 requests | | | | | |
| UNC-2-static-head-8, -units-head-10, -batch-privacy-head-12, -overlap-correlation-14 | | | | superseded after review r1 (code change 8560613a4) | | | | | |
| UNC-2-static-fork-1, -units-fork-3, -batch-privacy-fork-5, -static-head-7, -units-head-9, -batch-privacy-head-11, -overlap-correlation-13 | | | (plain block-5 requests) | superseded by the 8-node exclusion requests above | | | | | |

## Open issues
- Merge notes: `core/OWNERS.json` stats files, `core-stats-commands.md` Contents (appends 24), capability-matrix
  rows, capability-map item list of covariance-and-combinations, `core/stats/applicability_table.json` (regenerate
  after merging siblings), reference inventory and skill_scripts.json may meet sibling edits.
- `[Proposal]` values: bootstrap-counts-sufficient 10 events, replicas-converged SE <= 0.03, default R 2000 (marked
  in the docstring and `core-stats-commands.md`, review r1 N5).
- Capability-matrix grade: demonstrated-on-synthetic-data until the study verdict (review r1 B1). Done 2026-12-11:
  verdict pass, VALIDATION HEPSTATS-UNC2 written and the row set to tested.
- Study verdict (overlap-correlation2, 32/32 chunks, 256000 toys, 0 failed; `$HUB/.hepstats/jobs/UNC-2/overlap-correlation2.verdict.json`):
  T1-T4 pass (Delta -0.00256, -0.00052, +0.00340, -0.00415 against bounds 0.00472, 0.00785, 0.00833, 0.00778), T5
  rejects (Delta -0.50001). The power requirement held for T1 only: measured sigma_comb 0.0031-0.0033 for T2-T4
  against the 0.0030 the toy count assumed, so they resolve 0.021-0.023 relative instead of 0.02. As the reviewer
  expected (r1 N4), T3 carries the largest Delta; it is within its bound (1.02 sigma_comb).
- units-fork: one module fails at FORK, `skills.hep-computing.assets.event-display.test_page` (a browser script with no
  unittest case: "NO TESTS RAN", exit 5). units-head6 at 0198b55bc (code equal to the final HEAD): the same module
  fails the same way; the 691 shared modules have identical outcomes and test counts (12220 tests, 574 skipped) and
  the 3 new modules pass (28 + 30 + 2). Not a regression.
- Review r3 N1-N3 (pre-existing overflow or interpreter-limit tracebacks in `covariance` and `weights`, the ratio
  overflow reported as a zero denominator) are left for a later package; no code change after r3.
- MOD-1 and SEL-5: import `core.stats.poisson_bootstrap` (`normalize_scheme`, `event_weights`, `bootstrap_sums`,
  `summarize`); the CLI interface and output schema are in `core-stats-commands.md` section 24.
