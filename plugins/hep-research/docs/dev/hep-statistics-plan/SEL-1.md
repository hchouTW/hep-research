# SEL-1 Efficiencies and ratios

- Spec: Part B §6.6 SEL-1 (A5.2 row 2.2, P1; owning reference hep-measurement `histograms-efficiencies.md`)
- Branch / FORK: hepstats/sel-1 / 9f95ea549 (hepstats/integration after R6b)
- Status: done-ready-for-review (step-8 fixes verified by static-final and units-final)

## Current state check
- Search commands: `rg -n -i 'def wilson|def newcombe|wilson\(' --type py`; `rg -n 'def efficiency_with_uncertainty|def scurve_fit|kish|def exact_proportion|def rate_ratio_interval|poisson-ratio' -i --type py`;
  `rg -il 'efficiency.corrected|sum 1/eps|1/epsilon' skills core docs/*.md`; `grep -n pcl_efficiency_ratio` in SKILL.md and references.
- Existing implementations found (all as the spec says):
  - `skills/hep-statistics/scripts/pcl_efficiency_ratio.py`: `clopper_pearson`, `beta_credible` (Jeffreys/uniform),
    `efficiency_coverage` (library only), `fieller` (bounded/complement/unbounded set with rho).
  - `core/stats/batch_means.py:76` `rate_ratio_interval` (conditional binomial, Clopper-Pearson); `:65` `exact_proportion`.
  - `skills/hep-detector/scripts/transition_radiation.py:1078` private `wilson`, `:1087` `newcombe` (unmodified).
  - `skills/hep-detector/scripts/frontend_response.py:1341` `scurve_fit` (binomial ML erf, Fisher covariance, deviance).
  - `skills/hep-ml/assets/hep_metrics.py:86` `efficiency_with_uncertainty` (signed-weight variance formula).
  - `skills/hep-detector/scripts/tag_and_probe_efficiency.py:100` `kish_interval` (positive sampling weights only).
  - `skills/hep-measurement/scripts/particle_ratio_with_uncertainty.py` `--method poisson-ratio`.
  - No variance of efficiency-corrected yields anywhere (confirmed missing). No Wilson with the Brown-Cai-DasGupta
    modification anywhere.
- Differences from the spec's "Current state": none found. Note: SKILL.md Step 0 routes "efficiency, k of n pass" to
  `pcl_efficiency_ratio.py efficiency` (Clopper-Pearson + Beta credible, no Wilson); left unchanged (SKILL.md is
  append-only and the quick-load budget is full).

## Scope
As specified, with two placement decisions:
- The new tool is a skill script `skills/hep-statistics/scripts/efficiency.py` (not a `core/stats` subcommand module:
  that would need an Exit-codes row in `core-stats-guide.md`; and `core/` cannot import the skill script
  `pcl_efficiency_ratio.py` it builds on). It imports `pcl_efficiency_ratio.py` (sibling, by file path) and
  `core.stats.batch_means`; hep-detector/hep-ml helpers are used only as test oracles (no cross-skill import, no move).
- Documentation: the topic text goes into hep-measurement `histograms-efficiencies.md` (owning reference; appended
  paragraphs, pre-approved Q4); hep-statistics adds only a command-reference section and links
  (`core-stats-commands.md` Contents 13, `applicability.md`). No new hep-statistics reference page.
- Guide: one Skill scripts line `- \`efficiency.py\` (needs NumPy and SciPy).` (43 bytes with newline; quick load
  21,445 of 21,500 B), per the coordinator's note (at most ~45 B, detail in `core-stats-commands.md`). SKILL.md untouched.
- Why a new script rather than extending `pcl_efficiency_ratio.py` (coordinator: prefer extending when the design
  allows): the spec names `efficiency.py` as the integrated tool; `pcl_efficiency_ratio.py` is EXPERIMENTAL with
  outputs pinned by its tests (`efficiency` returns CP + Beta credible), and the nine operations need their own tool
  contract and applicability blocks; the new script reuses its functions unchanged instead of duplicating them.

## Design
Files: `skills/hep-statistics/scripts/efficiency.py`; `contracts/tool_contracts/efficiency.json` (tool contract 1.2.0,
no schema/vocab/version change: CONTRACTS_VERSION untouched); generated `core/stats/applicability_table.json`;
`tests/skills/hep_statistics/test_efficiency.py`; registries (`test_cli_robustness.py` MISSING_FILE_ARGS;
`test_reconstruction_old_recipes.py` LATER_CONTRACTS; `test_applicability_contracts.py` T14 now requires the R4 ten
as a subset and the matrix rows to resolve to exactly the declared table); `docs/capability-matrix.md` (capability
row + nine Applicability-declaration rows; table intro sentence adjusted); README count 46 → 47 and a list line;
`tools/skill_scripts.json`, `docs/reference-inventory.*` regenerated; CHANGELOG, VALIDATION (HEPSTATS-SEL1-EFFICIENCY).

Operations (route targets must be operations of the same contract, so the bootstrap and the binomial fit are
operations):

| Operation | Method id | Conditions (on_fail) | Shared that apply |
|---|---|---|---|
| interval | binomial-interval | wald-requested (warn), boundary-modification (warn) | flip-flopping |
| coverage | exact-binomial-coverage | summation-size (reject, static n in [1, 1e5]) | none |
| weighted | weighted-efficiency-ess | normal-approximation-requested (warn), event-weights-positive (route → weighted-bootstrap), effective-sample-size >= 10 [Proposal] (route → weighted-bootstrap) | none |
| weighted-bootstrap | weighted-efficiency-bootstrap | bootstrap-replicates >= 1000 [Proposal] (warn), interval-inside-unit (warn) | none |
| turn-on | turn-on-binomial-likelihood | scan-crosses-midpoint (reject), fit-converged (fail), deviance-gof-asymptotic min expected >= 5 [Proposal] (warn; p withheld) | none |
| turn-on-chi2 | turn-on-neyman-chi2 | chi2-large-counts min(k, n-k) >= 10 [Proposal] (route → turn-on), scan-crosses-midpoint (reject), fit-converged (fail) | none |
| corrected-yield | efficiency-corrected-yield | efficiency-positive (reject), efficiency-relative-precision <= 0.1 [Proposal] (warn), efficiency-variance-positive (warn), efficiency-sample-independent (declared; warn) | none |
| ratio | fieller-ratio | correlation-stated (refuse: overlap shared/subset with rho = 0), fieller-bounded (warn) | flip-flopping |
| poisson-ratio | conditional-binomial-rate-ratio | independent-poisson-counts (declared; warn), counts-present >= 1 (warn, not overridable) | none |

Declared rules (spec asks to declare them):
- Wilson modification overlap (n <= 2x*): both replacements apply, each to its own bound, as DescTools `BinomCI`
  (`x %in% c(1:x*)` lower, `x %in% c(n-1, ..., n-x*)` upper, so at n = 1, 2 the upper rule also hits x = 0).
- Jeffreys modification overlap (n <= 2): the x = 0 and x = n rules take precedence over x = 1 and x = n-1
  (n = 1: [0, 1-alpha/2] and [alpha/2, 1]; n = 2, x = 1: [0, 1]).
- One-sided bound at k = 0 / n: 1 - (1-cl)^(1/n) / (1-cl)^(1/n), output `one_sided`, never replaces the interval.
- Weighted n_eff: variance-matching eps(1-eps)/Var (Var the hep-ml formula); Kish (sum w)^2/sum w^2 when eps is 0 or 1.
- Corrected yield: Var = sum var(n_b)/eps_b^2 + g^T V_eps g, g_b = -n_b/eps_b^2; count model Poisson (n_b/eps_b^2) or
  binomial (n_b(1-eps_b)/eps_b^2); events of a bin aggregated before propagation.
- Argparse errors print JSON and exit 2 (fuzz harness).

Ledger items: every condition above is recorded per run; routed runs carry the origin's method-switched item first.

## Verification
- Baseline: campaigns SEL-1-static-fork-1 (static checks at FORK) and SEL-1-units-fork-2 (54 targeted modules,
  chunks of 4, longest first; pilot) prepared; results pending. Targeted module set: `grep -rlE` over the touched
  paths plus the A3 step-2 minimum list (54 modules, recorded times about 1550 s, hence a modules campaign).
- Pre-registration: `docs/dev/hep-statistics-plan/studies/SEL-1/exact-coverage.prereg.json`, committed at fda68489b
  before any acceptance number (exact computation, no toys, fast tier).
- Tests: `tests.skills.hep_statistics.test_efficiency` 44 tests OK (about 35 s, login node, OMP threads 1).
  Acceptance results (also VALIDATION HEPSTATS-SEL1-EFFICIENCY): mean criterion met for modified Wilson, modified
  Jeffreys and Clopper-Pearson at every pre-registered n and CL; CP pointwise >= cl; Wald fails (negative control,
  as pre-registered); 95% CL minima: modified Wilson 0.9164, unmodified 0.8281; modified Jeffreys 0.8996.
  `tests.contracts.test_applicability_contracts`, `tests.contracts.test_reconstruction_old_recipes` OK after the
  registry edits. `contracts/tool_contract.py contracts/tool_contracts/efficiency.json` (with the help check): pass.
  `tools/build_applicability_table.py --check`, `check_layering`: pass.
  Login-node targeted run (15 modules: test_core_stats_guide, test_cli_robustness, test_cli_input_fuzz,
  test_skill_scripts, test_check_wiring, test_reference_links, test_doc_consistency, test_capability_map,
  test_check_ownership, test_reference_soft_budget, test_python_compat, test_routing_tables, test_skill_resources,
  test_shipped_links, test_documented_output_claims): only `DependencyMarkers.test_markers_match_imports
  [efficiency.py]` fails (the pending guide line, Open issues); a `test_python_compat` error was a read race with a
  concurrent `skill_scripts.py` rewrite and passes on rerun. check_naming (`--base BASE_COMMIT`: no new findings),
  check_instruction_text, check_packaging, check_wiring `--since FORK`, check_routing_static,
  insert_interpreter_guard `--check`, reference_inventory `--check`, skill_scripts `--check`: pass.
- Full checks: static-head equals static-fork check by check (30 pass, 0 fail, 2 skip). units-head vs units-fork:
  every common module agrees in test count and status; the only failing module at both commits is
  `tests.skills.hep_measurement.test_cli_contract` (12 identical failures; R6b labels missing from a STATUSES list,
  pre-existing, fixed by hepstats/fix-statuses); test_efficiency 44 OK. No new failures (VALIDATION
  HEPSTATS-SEL1-CAMPAIGNS). Login node after the guide line: test_core_stats_guide (markers now pass), test_routing_tables,
  test_applicability_contracts, test_reconstruction_old_recipes, test_documented_output_claims, test_cap_override_s7,
  test_reference_soft_budget, test_shipped_links, test_reference_links OK; measure_entrypoints no warnings.

## Independent review
Step 8 (orchestrator, 2026-12-07): ACCEPT WITH FIXES. Verified: statistics, contract, registries, docs, evidence
(endpoints equal closed forms to 1e-12 at four CLs incl. edges; pre-registration order and assertions; campaigns show
no new failures). Fixes:
- R1 (required): below about 85% CL the literal Brown-Cai-DasGupta Wilson rule narrows Wilson for x = 2, 3 (1947
  (n, x) cases at 0.6827, 950 at 0.80, 0 at >= 0.85 for n <= 1000), lowering coverage (n = 200: minimum 0.366 vs 0.552
  unmodified). Done: lo = min(Wilson, chi2 bound), hi = max(Wilson, mirrored bound). This is a deviation from the
  spec's literal rule, decided at step 8 (orchestrator, under the user's standing instruction): the rule was derived
  for 95% and is meant to widen the boundary intervals; at every CL >= 0.85 it changes nothing
  (`test_guard_changes_nothing_at_cl_0_85_and_above`: exact equality with the literal rule at 0.90, 0.95, 0.99 for
  n <= 1000, x <= x*), so all 95% acceptance numbers are unchanged. Regression test
  `test_modified_wilson_never_inside_plain_wilson_at_68`. Jeffreys: checked, every replacement widens (l(1) = 0,
  u(n-1) = 1, Clopper-Pearson ends at x = 0, n), no case narrows at CL 0.5-0.99 (`test_jeffreys_modification_never_narrows`):
  no guard added. The pre-registered grid and criterion are unchanged and the acceptance test reruns as is (met; at
  68.27% modified Wilson now has smallest mean 0.6869, smallest minimum 0.3681). VALIDATION: dated "Correction
  (step 8)" paragraph appended to HEPSTATS-SEL1-EFFICIENCY; the contract's boundary-modification reason and the
  run-time warning text are CL-aware (>= 0.85 vs below); command reference and CHANGELOG entry updated.
- O2: dead `_fisher` removed.
- O4: bootstrap replicates with total weight <= 0 are counted (`nonpositive_total_weight`, fraction) and left out;
  new warn condition `bootstrap-total-weight-positive` (threshold 0, not a proposal, overridable); test added.
- O5: direct tests of turn-on-chi2's own conditions (`test_chi2_own_conditions`: scan-crosses-midpoint reject with
  large counts; fit-converged fail through `run_turn_on` with the fit forced unconverged, chi2-large-counts passing).
- O3, O6: record-only notes, no code change.
- O1: stays a follow-up (SKILL.md Step 0 row).
- After the fixes (login node): test_efficiency 49 tests OK (about 48 s); test_applicability_contracts,
  test_reconstruction_old_recipes, test_core_stats_guide, test_reference_soft_budget, test_reference_links,
  test_shipped_links, test_skill_scripts, test_python_compat, test_capability_map, test_check_ownership,
  test_doc_consistency, test_documented_output_claims: 107 tests OK; contract checker (help check), check_layering,
  check_instruction_text, check_wiring --since FORK, build_applicability_table --check, append-only: pass. Inventories
  regenerated. Campaigns static-final and units-final at the fix commit (Batch runs).

## Test timings and optional modules
- `tests.skills.hep_statistics.test_efficiency`: about 35 s (login node). No pyhf or ROOT.

## Deferred metamorphic tests
None: the module has its own metamorphic tests (mirror symmetry; weight scaling and permutation; turn-on shift
equivariance; splitting a bin with fully correlated efficiency).

## Batch runs
All on partition `edr1-al9_short_serial`, site Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1 (env.lock); submitted by the
orchestrator (approvals in `$HUB/.hepstats/jobs/SEL-1/approvals/<request>.json`); config hash / bundle digest
prefixes from `requests.jsonl`; core-hours = allocated CPUs x elapsed from the campaign state (sacct).

| request | kind | commit | campaign | config / bundle | Slurm job ids | nodes | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| SEL-1-static-fork-1 | full | 9f95ea549 | static-fork | 1ce67ed61cea / fb813769107d | 8222322 | hpa-wn19 | COMPLETED | 0.99 (8 CPU) | c0000 | 32 checks: 30 pass, 0 fail, 2 skip |
| SEL-1-units-fork-2 | pilot | 9f95ea549 | units-fork | c49fa8c3e5cc / d2064f53b634 | 8222323 | hpa-wn16 | COMPLETED | 0.22 | c0000 | 4/4 modules ok, 779 s, 138 MB RSS |
| SEL-1-static-head-3 | full | 311e476ee | static-head | e59964e1bb46 / d6ff29d0ac0b | 8222371 | hpa-wn23 | COMPLETED | 0.93 (8 CPU) | c0000 | 30 pass, 0 fail, 2 skip; equal to static-fork (pre-review commit) |
| SEL-1-units-head-4 | pilot | 311e476ee | units-head | 98f4be5696dc / 0a10a745bb26 | 8222374 | hpa-wn21 | COMPLETED | 0.20 | c0000 | 4/4 modules ok, 734 s, 136 MB RSS |
| SEL-1-units-fork-5 | full | 9f95ea549 | units-fork | c49fa8c3e5cc / d2064f53b634 | 8222588 | hpa-wn19, -wn20, -wn21 | COMPLETED (13/13) | 0.24 | c0000-c0013 | with the pilot: 53/54 modules OK, 1029 tests; hep-measurement test_cli_contract fails (pre-existing) |
| SEL-1-units-head-6 | full | 311e476ee | units-head | 98f4be5696dc / 0a10a745bb26 | 8222615 | hpa-wn19, -wn20, -wn21, -wn24 | COMPLETED (13/13) | 0.24 | c0000-c0013 | 54/55 OK, 1073 tests; same pre-existing failure (pre-review commit) |
| SEL-1-static-final-7 | full | d7daf023a | static-final | 93ece460def7 / 45d88ee95aba | 8223074 | hpa-wn06 | COMPLETED | 1.05 (8 CPU) | c0000 | 30 pass, 0 fail, 2 skip; no check differs from static-fork |
| SEL-1-units-final-8 | full | d7daf023a | units-final | daa5468478be / b3c6a8ab2f6f | 8223080 (14 tasks) | hpa-wn23 | COMPLETED (14/14) | 0.34 | c0000-c0013 | 54/55 OK, 1078 tests; per module equal to units-fork except the added test_efficiency (49 OK); same pre-existing failure |

## Open issues
- Final comparison (A9.6), 2026-12-07: static-final (d7daf023a, job 8223074) equals static-fork check by check
  (30 pass, 0 fail, 2 skip). units-final (job 8223080) vs units-fork: 55 vs 54 modules, every common module equal in
  test count and status; added test_efficiency 49 tests OK; the only failure, hep-measurement test_cli_contract (12
  identical failures), is pre-existing at FORK (fixed on integration by FIX-STATUSES). No new failures.
- Units comparison (A9.6), 2026-12-07: units-fork (8222323, 8222588) 53/54 OK, 1029 tests; units-head (8222374,
  8222615) 54/55 OK, 1073 tests; per-module counts and statuses equal except the added test_efficiency; the shared
  failure is pre-existing (above). Integration has moved to 87ccb5b97 (R1b, FIX-STATUSES, GUIDE-SPLIT); not taken
  into this branch (the orchestrator merges with the GUIDE-SPLIT recipe).
- Static comparison (A9.6), 2026-12-07: static-fork (FORK 9f95ea549, job 8222322) and static-head (311e476ee, job
  8222371) agree check by check: 32 checks, 30 pass, 0 fail, 2 skip in both (skipped `claude-plugin-validate`,
  `codex-plugin-load`, hosts not installed on the batch nodes). No static regression from SEL-1.
- Units pilots: c0000 (the four longest modules) 4/4 ok at FORK and HEAD; full requests SEL-1-units-fork-5 and
  SEL-1-units-head-6 (c0001-c0013) keep 1 CPU, 2000 MB, 1 h. Orchestrator note: test_hep_detector_audit,
  hep-measurement test_cli_contract and hep-ml test_audit_cli_contract fail integration-wide at FORK (R6b statuses
  missing from script STATUSES lists; fix on hepstats/fix-statuses); if identical at FORK and HEAD they are recorded
  as pre-existing.
- Orchestrator decisions (2026-12-07, under the user's standing instruction): Q1 new `efficiency.py` accepted; Q2
  SKILL.md Step 0 row left as is (follow-up: re-point "efficiency, k of n" to `efficiency.py interval`); Q3 the 68.27%
  Wilson modification accepted as implemented per spec, VALIDATION note kept, step 8 looks at it; Q4 the coverage
  grid instantiates spec rules, not A4 #5; Q5 the LATER_CONTRACTS conflict is resolved at integration. GUIDE-SPLIT
  integrates first; the guide bullet moves to `references/skill-scripts.md` at integration.
- Resolved (coordinator note, 2026-12-07): the guide line was added as one terse 43-byte line (option (a) of the
  earlier draft, shortened); T14 uses TST-2's exact wording; LATER_CONTRACTS is extended on its own line
  (`LATER_CONTRACTS = LATER_CONTRACTS | {"efficiency.json"}`), next to TST-2's line of the same form.
- Optional, not requested: re-point the SKILL.md Step 0 row "efficiency, k of n pass" from `pcl_efficiency_ratio.py
  efficiency` to `efficiency.py interval` (edits an existing SKILL.md line; R4/T2 frozen list), so the default
  interval becomes Wilson. Recommendation: leave for the orchestrator/T2.
- 68.27% CL observation: with or without the Brown-Cai-DasGupta modification, Wilson's pointwise minimum near
  eps ~ 1e-3 is about 0.37; at alpha = 0.317 the chi2 lower bound for x = 2, 3 is above Wilson's own (the
  modification was derived for 95%). The spec's rule is implemented as written; the mean criterion is met. Recorded
  in VALIDATION.
- Pre-registration note: the exact-coverage grid/n/CL/delta file was committed (fda68489b) before any acceptance
  number; the rule and delta are the spec's own (no new decision rule, so not treated as A4 #5); flag if the
  orchestrator reads it otherwise.
