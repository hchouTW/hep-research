# TST-2 Multiple testing

- Spec: Part B §6.3 TST-2 (phase 2, order 2.2; depends on R6b)
- Branch / FORK: hepstats/tst-2 / 9f95ea54925ce21803ba8892405864fdac22b8fd
- Status: done-ready-for-review

## Current state check
- Search commands: `rg -n -il 'bonferroni|sidak|holm|benjamini|hochberg|yekutieli|false.discovery|\bFDR\b|FWER|family.wise'`
  over the plugin (docs/dev excluded); `rg -n -i 'def holm|def .*sidak|def .*bonferroni|intersection.union|cross.round'`;
  `rg -n -i 'multiple.testing|multiple_testing'`.
- Existing implementations found:
  - `core/simcal/closure.py:87` `holm()` (step-down, dict in, dict out keyed in ascending p), used by the G8 decision.
  - `skills/hep-computing/scripts/check_definitions.py:153` `per_bin_alpha` (intersection-union keeps alpha;
    Bonferroni alpha/n; Sidak 1-(1-alpha)^(1/n)) and `rounds_check` cap option (1-(1-alpha)^R for fresh samples,
    min(1, R alpha) otherwise).
  - Bonferroni/Sidak written inline with their own semantics (z quantiles, bands, verdict rules), not a correction of
    a p-value family: `core/simcal/validate.py:242` `bonferroni_levels`, `core/simcal/emulator.py:457` `bonferroni_z`,
    `core/stats/toy_ensemble.py` coverage gate, `split_consistency.py:161` `p_sidak`, `sweighted_fit.py:141`,
    `discrete_profile.py`, `propagation_fit.py:3500`, hep-detector `transition_radiation.py`, `calorimeter_resolution.py`,
    hep-ml `domain_shift_report.py:15`.
  - FDR: only text (`statistical-inference-for-physics.md:110`, hep-authoring `scientific-style.md:121`); no tool.
  - `core-stats-guide.md:39` question table: "N hypotheses, no scan data | Bonferroni or Sidak bound (conservative),
    worked by hand and labeled".
- Differences from the spec's "Current state": none in substance. The inline Bonferroni/Sidak uses listed above are
  not p-value-family corrections (quantiles of tolerance bands, two-slicing tests); they stay as they are (changing
  them would change verdicts of other tools, A4 #8, with no gain). Only `holm()` and the `check_definitions.py`
  formulas are the shared implementations the spec names.

## Scope
As specified. Deliverables: `multiple_testing.py` (Bonferroni, Holm, Sidak, BH, BY) and
`references/multiple-testing.md`. Shared code moves into a new `core/stats` helper used by the script, by
`core/simcal/closure.py` and by `check_definitions.py` (hep-computing; pre-approved coordination Q2). No contract,
schema, vocabulary or version change (a new tool-contract instance only; 1.2.0 schema of R6b).
The Skill scripts line in `core-stats-guide.md` that `test_markers_match_imports` requires was added after the A4
answer (Open issues), as one 39-byte line; no other guide line changed.

## Design
Files:
- `core/stats/multiplicity.py` (new helper, standard library, no CLI): `adjust(p, method)`, `reject(p, method, level)`,
  `holm(dict, alpha)` (the former closure semantics: the same comparisons `p <= alpha/(m-i)`, the same key order),
  `bonferroni_level`, `sidak_level` (`-expm1(log1p(-alpha)/m)`), `intersection_union_level`, `familywise_rate`
  (independent `-expm1(n log1p(-alpha))`, else `min(1, n alpha)`), `by_constant`, `METHODS`, `ERROR_RATE`. The BH
  threshold is written `q / (m / (rank+1))` so that rank 0 and rank m-1 give exactly Holm's `q/m` and `q`
  (the nesting Holm ⊆ BH then also holds in floating point).
- `core/simcal/closure.py`: `holm()` delegates (same decisions and order; tested against the former code verbatim).
- `skills/hep-computing/scripts/check_definitions.py`: `per_bin_alpha` and the cap option of `rounds_check` call the
  helper (same rules; the Sidak level and the independent rate now avoid cancellation, last-digit differences only;
  the existing tests use assertAlmostEqual and pass).
- `skills/hep-statistics/scripts/multiple_testing.py` (new, standard library): subcommands = methods = tool-contract
  operations; `--input` JSON `{pvalues (list or {name: p}), dependence (independent | prds | gaussian | arbitrary,
  default arbitrary), sidedness, correlation (gaussian only; unit diagonal, symmetric, positive semidefinite by a
  stdlib Cholesky that admits zero pivots; never repaired)}`; `--level` optional (without it adjusted p-values only;
  no default level invented); `--applicability`. Exit 0 / 2 / 3.
- `contracts/tool_contracts/multiple_testing.json` (1.2.0, five operations) and the regenerated
  `core/stats/applicability_table.json`.
- `skills/hep-statistics/references/multiple-testing.md` (new; FWER vs FDR vs LEE, choice, dependence rules, the
  intersection-union/cross-round link to hep-computing, links `time-series-inference.md#trials-across-periods-and-energy-bins`),
  reachable through the registered hub `core-stats-commands.md` (new section 13 "Multiple testing", which also
  documents the helper) and from `statistical-inference-for-physics.md`. No SKILL.md change.
- Registries: `HELPERS` (+multiplicity), `NO_CLI` (+multiplicity.py), `MISSING_FILE_ARGS` (+multiple_testing.py),
  `core/OWNERS.json` `modules.stats.files` (+multiplicity), `LATER_CONTRACTS` of
  `test_reconstruction_old_recipes.py` (+multiple_testing.json, as a new line), `docs/capability-matrix.md`
  (capability row; five rows in "Applicability declarations"), README counts and script line, CHANGELOG,
  `tools/skill_scripts.json`, reference inventory.
- `tests/contracts/test_applicability_contracts.py` T14: the matrix rows must now include the R4 first ten (was:
  equal them), still two-way with the declared operations; `FIRST_TEN ⊆ resolved` (was equal). Every later package
  that declares an operation needs this; see Open issues.

Applicability conditions (tool contract; ledger items with these names):
- every operation: `p-values-in-unit-interval` (computed `p_values_in_unit_interval`, op true, `reject`, exit 2).
- `bh`: `bh-dependence` (computed `dependence_supports_bh`, op true, `route` to `by`, `assumption_overridable`):
  holds for `independent`; `prds` with `one-sided`; `gaussian` with `one-sided` and every correlation >= 0 (BY 2001
  case 3.1). Fails for two-sided PRDS/Gaussian (PRDS cannot be assumed directly), negative correlation, `arbitrary`
  or no declaration. Evidence: dependence, sidedness, min_correlation, basis ("declared ... not checked" or "checked
  from the declared correlation matrix").
- `sidak`: `sidak-dependence` (route to `bonferroni`, overridable): `independent`; `gaussian` two-sided (Sidak 1967,
  any correlation) or one-sided with correlations >= 0 (Slepian 1962). `prds` alone does not suffice.
- shared: davies, ensemble-consistency, flip-flopping all `applies: false` with reasons (corrections of given
  p-values; no toys; no interval).
A route keeps status ok (the routed method's status), ledger `result: fail, action: method-switched,
method_switched_to`; `holds: true` override keeps the requested method, `result: fail, action: none` (gate holds it).

Test plan (`tests/skills/hep_statistics/test_multiple_testing.py`, fast tier):
- Oracle: closed forms (Bonferroni, Holm, Sidak, c(5) = 137/60, step-up example); BH and BY adjusted p-values equal
  SciPy 1.17 `false_discovery_control` to 1e-12 over 100 random families (m = 1..200, ties), rejections equal
  `adjusted <= q`; tiny p-values keep precision; familywise rate and levels.
- Coverage (toys; parameters fixed here before the first run, module docstring): m = 20 one-sided Gaussian tests,
  m0 = 16 nulls, 4 alternatives shifted by 2.5, q = 0.10, N = 20000 toys per configuration, seeds 20261207 + k.
  Asserted: FDR_hat <= q + z_{1-0.05/4} sigma (z = 2.2414; m_a = 4 pre-registered comparisons) for independent,
  equicorrelated rho = 0.5, Toeplitz 0.8^|i-j|; independence oracle |FDR_hat - q m0/m| <= z_{1-0.05/8} sigma
  (2.4977). §7.1 count with C = q, delta = min(0.03, 0.3 q) = 0.03: N >= 502, binomial error <= 0.01: N >= 900;
  20000 used. Negative control: uncorrected p <= q exceeds the bound. Reported, not asserted: two-sided p-values of
  equicorrelated rho = 0.5. Tier: fast (login node, the whole module about 4 s), so no Slurm study.
- Negative benchmarks: 15 malformed inputs (exit 2) for two methods, bad `--level`, p > 1 through the declared reject,
  each route of bh (5 inputs) and sidak (3), the non-routes (3 + 2), missing declaration exit 3.
- Ledger: route item reaches `result_artifact.py` output unchanged, artifact validates, gate `ledger_summary` lists
  `bh-dependence`; `holds` override recorded and held; p-range override refused (not overridable); contract equals
  table and passes `tool_contract.check`.
- Shared code: `mt.holm` equals the former closure loop (500 random families, ties); closure calls it;
  `check_definitions` levels equal the helper's.
- Properties (Hypothesis): permutation equivariance of adjusted p and rejections; adjusted in [p, 1]; nesting
  Bonferroni ⊆ Holm ⊆ BH, BY ⊆ BH, Bonferroni ⊆ Sidak; rejected p never above a kept one.

## Verification
- Baseline: campaigns `TST-2-static-fork` (static checks at FORK) and `TST-2-units-fork` (targeted modules at FORK,
  list `$HUB/.hepstats/TST-2/units-fork.txt`); results pending (Batch runs).
- Tests (login node, S3 Python 3.13, NumPy 2.4.6, SciPy 1.17.1, Hypothesis 6.155.7):
  `tests.skills.hep_statistics.test_multiple_testing` 23 tests OK, about 4 s. Measured FDR: independent 0.0804 ±
  0.0011 (oracle 0.080; bound 0.1024), equicorrelated 0.5 0.0703 ± 0.0012 (bound 0.1027), Toeplitz 0.8 0.0683 ±
  0.0012 (bound 0.1028); reported two-sided equicorrelated 0.5: 0.0689 ± 0.0014. `test_check_definitions`,
  `test_simcal_closure`, `test_applicability_contracts`, `test_applicability_tools`,
  `test_reconstruction_old_recipes`: OK after the registry edits. `contracts/tool_contract.py` on the new contract
  with the help check: pass. check_layering, check_wiring `--since FORK`, skill_scripts, insert_interpreter_guard
  `--check`, build_applicability_table: pass.
- Full checks: `TST-2-static-head2` and `TST-2-units-head2` at c36e75425 (the guide-line commit); pending (static-head-2 and
  units-head-4 at af1960b48 withdrawn: that commit lacked the guide line).
- static-head2 vs static-fork (A9.6): FORK 30 pass, 0 fail, 2 skip; HEAD c36e75425 29 pass, 1 fail, 2 skip. The one
  difference is `reference_inventory` ("the committed inventory is stale"): the guide line changed the guide's size,
  which the generated `docs/reference-inventory.*` record, and I did not regenerate it after that commit. Fixed by
  regenerating the inventory (`--check` passes, check_wiring and skill_scripts pass); static-final reruns the static
  checks at the fix commit. The integration-wide failures known at FORK (test_hep_detector_audit, hep-measurement
  test_cli_contract, hep-ml test_audit_cli_contract; fixed on hepstats/fix-statuses) are unit modules, not static
  checks; they are not in this package's module list unless the units campaigns show them, in which case they are
  recorded as pre-existing when identical at FORK and HEAD.
- Units full requests: RES 1 CPU, 2000 MB, 01:00:00 for both. Sizing: the lists are alphabetical, so chunks differ;
  from `tools/module_timings.json` the slowest chunk is c0008 at about 512 s (c0000 predicted 54 s, measured 47 s
  and 44 s), so the one-hour limit leaves about 7x headroom; the pilots peaked at 39 MB and 334 MB RSS.
- static-final (28a3f14bf, job 8222696) vs static-fork: 30 pass, 0 fail, 2 skip at both; no check differs.
- Units FORK vs HEAD per module (units-fork 81 modules, 1801 tests; units-head2 82 modules, 1824 tests): every module
  common to both agrees in test count and status except `tests.tools.test_reference_soft_budget` (4 tests, OK at FORK,
  1 failure at c36e75425: `test_cli_reports_warnings_without_failing`, the reference inventory status `fail` because
  the committed inventory was stale after the guide line). Rerun at 28a3f14bf (the inventory fix; HEAD differs from it
  only in this record) on the login node: 4 tests OK. HEAD-only module `test_multiple_testing`: 23 tests OK.
  `tests.skills.hep_measurement.test_cli_contract` fails identically at FORK and HEAD (12 failures): pre-existing
  (R6b's two new statuses missing from the script STATUSES lists; fixed on hepstats/fix-statuses). The other two known
  failures (test_hep_detector_audit, hep-ml test_audit_cli_contract) are not in this package's module list.
- After the step-8 fixes (12c09eaef): static-final2 (job 8222997) 30 pass, 0 fail, 2 skip, no check differs from
  static-fork. units-final (job 8223007, 82 modules, 1825 tests) vs units-fork (81 modules, 1801 tests): every common
  module agrees in test count and status (the soft-budget module passes again); the only failure is
  `tests.skills.hep_measurement.test_cli_contract` (12 failures, identical at FORK: pre-existing, FIX-STATUSES);
  HEAD-only `test_multiple_testing` 24 tests OK.
- A9.6 evidence (requests in `$HUB/.hepstats/jobs/TST-2/requests.jsonl`; partition edr1-al9_short_serial for all;
  env.lock Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1, Hypothesis 6.155.7):

  | request | commit | submissions | Slurm jobs | nodes | core-hours | config hash | bundle digest |
  |---|---|---|---|---|---|---|---|
  | TST-2-static-fork-1 | 9f95ea549 | s001 | 8222198 | hpa-wn06 | 0.97 | 1ce67ed61cea | caf9b62edd54 |
  | TST-2-units-fork-3, -7 | 9f95ea549 | s001, s002 | 8222206, 8222647 | hpa-wn19, -wn20, -wn21, -wn24 | 0.57 | 63662e49cdcc | ab84f098f1b8 |
  | TST-2-static-head2-5 | c36e75425 | s001 | 8222209 | hpa-wn24 | 0.99 | 4664889cf993 | fa7d415efbf0 |
  | TST-2-units-head2-6, -8 | c36e75425 | s001, s002 | 8222221, 8222670 | hpa-wn16, -wn19, -wn20, -wn21 | 0.75 | 57ab0390d34d | 3b9696e29a51 |
  | TST-2-static-final-9 | 28a3f14bf | s001 | 8222696 | hpa-wn19 | 0.96 | 93ece460def7 | 9041b6657364 |
  | TST-2-static-final2-10 | 12c09eaef | s001 | 8222997 | hpa-wn06 | 0.97 | ee10dc68558c | 972df66a6bd6 |
  | TST-2-units-final-11 | 12c09eaef | s001 | 8223007 | hpa-wn06, -wn23 | 0.56 | 78477b890dde | 5dc5d38b983b |

  Hashes are the first 12 hex digits; static-head-2 and units-head-4 were withdrawn before submission. Total about
  5.8 core-hours. No campaign has queued or running jobs.
- No new failures against the baseline.
- Quick load after the guide line (`tools/measure_entrypoints.py --no-cli`): 21,441 bytes (SKILL.md 11,368 + guide
  10,073), from 21,402; `test_core_stats_guide`, `test_routing_tables`, `test_documented_output_claims` OK.

## Independent review
Step 8 (orchestrator, fresh context, 2026-12-07): ACCEPT WITH FIXES. The reviewer hand-checked the statistics
(including ties and edge values), confirmed that the acceptance is asserted as the spec states it, and verified the
contract, the T14 change, the `check_definitions.py` delegation, the documentation and the FORK-vs-HEAD evidence.
Findings and resolutions (fix commit 12c09eaef; details under Open issues, "Step 8 independent review"):
1. (required) Duplicate names in the `pvalues` object were collapsed by `json.load`: repeated keys now rejected
   (exit 2, `object_pairs_hook`), negative test added.
2. Orientation of the declared correlation matrix stated (docstring, `multiple-testing.md`).
3. BH/BY adjusted p-values computed with the factor of `reject()` and clamped at p (`test_adjusted_never_below_p`).
4. `closure.holm()` behaviour on invalid input recorded in the record and CHANGELOG; test added.
5. Tier reading (A9.6, §7.1) of the full-N toy acceptance recorded.
6. `core-stats-guide.md:39` stale row: deferred (option c), the orchestrator handles it after the siblings integrate.
7. TST-2 added to the items of `fits-and-limits` in `docs/capability-map.json`.
Verification after the fixes: static-final2 equals static-fork; units-final equals units-fork per module (below).

## Step 0 default tools

## Test timings and optional modules
- `tests.skills.hep_statistics.test_multiple_testing`: about 4 s (login node). Needs neither pyhf nor ROOT (NumPy for
  the toys, SciPy for one oracle, Hypothesis for the property tests; each skips cleanly without).

## Deferred metamorphic tests
- For T1: input-order permutation (done here as a property test); appending a test with p = 1 never adds a BH or Holm
  rejection; scaling every p-value by c < 1 never removes a rejection (monotonicity in p).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| TST-2-static-fork-1 | full | 9f95ea549 | static-fork | orchestrator | 8222198 | COMPLETED | 0.97 | c0000 | 30 pass, 0 fail, 2 skip |
| TST-2-static-head-2 | full | af1960b48 | static-head | withdrawn before submission (no guide line; superseded by static-head2) | | | | | |
| TST-2-units-fork-3 | pilot | 9f95ea549 | units-fork (81 modules, 4 per chunk) | orchestrator | 8222206_0 | COMPLETED | | | 4/4 modules ok, 47 s, 39 MB RSS |
| TST-2-units-head-4 | pilot | af1960b48 | units-head | withdrawn before submission (superseded by units-head2) | | | | | |
| TST-2-static-head2-5 | full | c36e75425 | static-head2 | orchestrator | 8222209 | COMPLETED | 0.99 | c0000 | 29 pass, 1 fail (reference_inventory: committed inventory stale), 2 skip |
| TST-2-units-head2-6 | pilot | c36e75425 | units-head2 (82 modules, 4 per chunk) | orchestrator | 8222221_0 | COMPLETED | | | 4/4 modules ok, 44 s, 334 MB RSS |
| TST-2-units-fork-7 | full | 9f95ea549 | units-fork c0001-c0020 (RES 1 CPU, 2000 MB, 01:00:00) | orchestrator | 8222647 | COMPLETED (20/20) | 0.57 (with pilot) | c0000-c0020 | with the pilot: 80/81 modules ok, 1801 tests; hep-measurement test_cli_contract failed (pre-existing) |
| TST-2-units-head2-8 | full | c36e75425 | units-head2 c0001-c0020 (RES 1 CPU, 2000 MB, 01:00:00) | orchestrator | 8222670 | COMPLETED (20/20) | 0.75 (with pilot) | c0000-c0020 | with the pilot: 80/82 modules ok, 1824 tests; test_cli_contract (pre-existing) and test_reference_soft_budget (stale inventory, fixed in 28a3f14bf) failed |
| TST-2-static-final-9 | full | 28a3f14bf | static-final | orchestrator | 8222696 | COMPLETED | 0.96 | c0000 | 30 pass, 0 fail, 2 skip; equals static-fork |
| TST-2-static-final2-10 | full | 12c09eaef | static-final2 (after the step-8 fixes) | orchestrator | 8222997 | COMPLETED | 0.97 | c0000 | 30 pass, 0 fail, 2 skip; equals static-fork |
| TST-2-units-final-11 | full | 12c09eaef | units-final (82 modules, 21 chunks; RES 1 CPU, 2000 MB, 01:00:00 from the units-head2 pilot and module timings) | orchestrator | 8223007 | COMPLETED (21/21) | 0.56 | c0000-c0020 | 81/82 modules ok, 1825 tests; test_cli_contract failed (pre-existing, as at FORK) |

## Open issues
- A4 (load budget, A2.1; orchestrator instruction "ask before adding to SKILL.md or core-stats-guide.md"): every skill
  script must be named in the guide's Skill scripts section (`test_markers_match_imports`). Proposed append (one new
  line, placed before `- Inference scripts elsewhere`), 82 bytes with the newline:
  `- \`multiple_testing.py\`: FWER and FDR corrections ([guide](multiple-testing.md)).`
  Options: (a) append it as is (headroom 98 B: 21,402 of 21,500 → 21,484); (b) the orchestrator makes room first in `$IT`
  (block 3/4), then this package appends; (c) also re-point the question-table row "N hypotheses, no scan data"
  (`core-stats-guide.md:39`, "worked by hand") to `multiple_testing.py`: an edit of an existing line, more bytes,
  only after the siblings are integrated. Recommendation: (a) now, (c) later by the orchestrator. Without (a) the
  HEAD static check fails `test_core_stats_guide`.
- Coordination with siblings: T14 of `test_applicability_contracts.py` (two lines), the capability-matrix sentence on
  the applicability table, the last line of `core/OWNERS.json` `modules.stats.files` and of `HELPERS`/`NO_CLI` are
  lines every phase-2 package that adds a declared tool or helper also touches (INF-2, UNC-1, SEL-1); expect
  identical or adjacent edits at block 3.
- A4 answer (2026-12-07, orchestrator decision under the user's standing instruction): option (a), shorter: exactly
  one line of at most about 45 bytes, the reference link stays in `core-stats-commands.md` section 13. Done: appended
  `` - `multiple_testing.py`: FWER and FDR. `` (39 bytes with the newline) before `- Inference scripts elsewhere`;
  quick load 21,441 of 21,500. Option (c) (re-point the question-table row at guide line 39) stays deferred until the
  siblings are integrated (orchestrator).
- Coordination point T14 (`tests/contracts/test_applicability_contracts.py`): the matrix rows must include the R4
  first ten (`assertLessEqual(set(R4_FIRST_TEN), set(names))`, no duplicate rows) and still resolve two-way to exactly
  the declared operations of the table; `assertLessEqual(set(FIRST_TEN), resolved)`. Siblings make the identical edit
  (orchestrator informs them).
- GUIDE-SPLIT (orchestrator, 2026-12-07) moves the guide's Skill scripts list into `references/skill-scripts.md` and
  integrates before TST-2; the `multiple_testing.py` bullet moves there at integration (no action here).
- Step 8 independent review (orchestrator, 2026-12-07): ACCEPT WITH FIXES. Handled:
  1. Duplicate names in the `pvalues` object were collapsed by `json.load` (m too small): the input is now read with an
     `object_pairs_hook` that rejects any repeated key (exit 2); case added to `Negative.test_rejected_inputs` and a
     bonferroni check of the message.
  2. Input docstring and `multiple-testing.md`: the declared correlation matrix is that of statistics oriented so that
     large values reject (a test rejecting for small values enters with its sign flipped).
  3. BH/BY adjusted p-values use `p * (c * (m / (rank+1)))`, the factor of `reject()`, clamped with `max(p, .)`, so an
     adjusted p is never one ulp below p (new test `test_adjusted_never_below_p`, 2000 random families).
  4. `core/simcal/closure.py` `holm()`: same decisions for finite p in [0, 1]; it now raises ValueError on NaN,
     out-of-range or non-numeric p (the former loop accepted them silently); its callers pass floats
     (`float(stats.t.sf(...))`, `float(stats.binom.cdf(...))`). In CHANGELOG; test added in `SharedCode`.
  5. Tier reading (A9.6, §7.1): the full pre-registered toy acceptance (N = 20000 per configuration, at least the §7.1
     count of 502 and the 900 for a binomial error <= 0.01) fits the fast tier (whole module about 4 s), so it is a
     committed fast-tier test at the full count, not a study; the toy count was not reduced to fit the tier. The A9.6
     sentence "these tests never claim the acceptance criterion" is read as applying to small-N study-script tests.
  6. `core-stats-guide.md:39` (question-table row "N hypotheses, no scan data ... Bonferroni or Sidak ... by hand") is
     stale now that the tool exists: kept deferred (option c); the orchestrator updates it after the siblings integrate.
  7. `docs/capability-map.json`: TST-2 added to the items of `fits-and-limits` (whose capability names significance
     and look-elsewhere effects; multiple testing has no row of its own and ids are not added for it);
     `capability_map.py --write` regenerated `docs/capability-map.md`; `--check` ok.
