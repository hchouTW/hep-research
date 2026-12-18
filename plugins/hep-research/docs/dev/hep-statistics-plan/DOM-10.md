# DOM-10 Attribution and causality (reference only)

- Spec: Part B §6.8 DOM-10 (Appendix B row `references/attribution-in-correlations.md`; §6.1 row: L5, C, P3)
- Branch / FORK: hepstats/dom-10 / dd06eaab2 (integration with DOM-4, DOM-11 and DOM-2)
- Status: done, ready for merge (step 10 passed at 3381602b1; record-only commits follow)

## Current state check
- Search commands (worktree at FORK): `grep -rniE 'attribution|granger|confound|causal' --include=*.md --include=*.py
  --include=*.json -l .`; `grep -rniE 'granger|confound|causal|correlation alone|surrogate' skills/ --include=*.md`;
  `grep -rniE 'regress out|detrend|housekeeping|covariate|partial correlation|residuali' skills/*/references
  skills/*/scripts core/stats`; `grep -rniE 'caus|correlat' skills/hep-authoring/scripts/*.py`;
  `grep -rniE 'theiler|granger|pearl|frisch|waugh|lovell|schreiber' --include=*.md --include=*.json .`.
- Existing guidance found:
  - `skills/hep-citations/references/claim-evidence-mapping.md:60-61` ("A mechanism or causal claim needs evidence
    that separates plausible competing explanations; correlation alone supports an association").
  - `skills/hep-authoring/references/logical-consistency-and-argument-uniformity.md:46-49` (defers
    correlation-vs-causation to claim-evidence-mapping when it is about evidence strength; flags only a causal premise
    in the argument's logic, "not when it's a phrasing issue").
  - hep-authoring causal DAGs: `diagrams-statistics.md` §5 and "Identification claims on causal DAGs",
    `diagram-captions.md`, `examples/statistics/03-causal-dag.md`, `academic-diagrams-guide.md`.
  - Not named by the spec: `skills/hep-statistics/references/statistical-inference-for-physics.md:190-210`
    "Statistical claim calibration" already has the row "Correlated" | "One causes the other".
  - `skills/hep-statistics/scripts/time_structure.py` `lag` (lines 200-280): Pearson r(l) over l = -L..L, statistic
    max |r(l)|, phase-randomized surrogates of b only, global p (1 + k)/(1 + N) with the look-elsewhere effect over the
    2L + 1 lags; even grid, stationarity assumed, per-point errors not used.
  - `resampling.md` (block bootstrap, Poisson bootstrap for overlapping samples), `multiple-testing.md`.
- Differences from the spec's "Current state":
  - Confirmed: no automated wording check for causal phrasing (`check_manuscript.py`, `audit_claims.py` have none);
    no inference tool for attribution or Granger tests.
  - `time_structure.py lag` is a cross-correlation test, not a Granger-type test: the spec's "Granger-type tests with
    surrogate p-values (connected to `time_structure.py lag`)" is met as guidance (the regression is the user's code;
    the surrogate scheme of `lag` is one of the two nulls the reference names). No script required by §6.8 DOM-10.
  - No regression tool for housekeeping variables exists in hep-statistics; the reference says so.
  - No literature source for Granger, surrogate data, Frisch-Waugh-Lovell, Yule or Pearl exists in the repository.
  - No capability id for DOM-10 in `docs/capability-map.json` (reference only: no map or matrix row added).

## Scope
(a) as specified, reference only: the new reference, its wiring and routing cases; no script, no tool or output
change. The optional automated wording rule in hep-authoring is not done (spec: optional, needs coordination). The
rule is stated in the new reference; a text bullet in hep-authoring was asked as Q-DOM10-1 (hep-authoring is not in
the Q4 pre-approval list) and appended after the user's answer of 2026-12-17 (Open issues).

## Design
- New `skills/hep-statistics/references/attribution-in-correlations.md` (12.3 KB): scope and the three neighbours
  (hep-citations claim-evidence mapping, hep-authoring logical consistency and statistical diagrams; the claim
  calibration table); question ladder (association, residual association, Granger-type, causal effect); step 1
  regress out declared housekeeping and detector-state variables (common causes only, never mediators or colliders;
  same Z for X and Y, weighted or GLS; residual-regression identity; identifiability R^2; n - p); step 2 residuals
  tested with `time_structure.py lag` (its conditions; direction not from the best lag; multiple testing;
  overlapping events -> Poisson bootstrap); Granger-type tests with two named surrogate nulls (phase surrogates of X:
  independence; restricted-model simulation of Y with X fixed: no incremental prediction) and their limits;
  confounder checklist (9 rows); wording rule "a correlation must not be written as a cause" with a write / do-not-write
  table; Sources, every entry marked [Unverified] (bibliographic details from memory).
- Wiring: one appended row in the "Choosing a tool" table of `core-stats-guide.md` (entry reference, routing part:
  check_wiring R1); README `references/` row twenty-four -> twenty-five plus its topic (count collides with other
  packages: the final value is set at merge); CHANGELOG Unreleased entry; added line in hep-citations'
  `claim-evidence-mapping.md` linking back (Q4 append/link, no existing line changed).
- Routing: 5 cases `dom10-attr-1..5` (set DOM-10) in `tests/routing/make_cases.py`, `cases.json` regenerated:
  two hep-statistics (own data; one `neighboring` not hep-citations), one zh-Hant natural hep-statistics case, one
  hep-citations (a paper's causal claim; not hep-authoring), one hep-authoring (revising causal wording).
- No applicability conditions, ledger items or labels (no executable behaviour). VALIDATION.md: no evidence section
  (no behaviour or measured figure to record). `docs/reference-inventory.*` regenerated.
- The residual-regression identity (slope of residual on residual = coefficient in the joint regression) was checked
  numerically on the login node (n = 200, 3 Z terms, seed 7): difference 2.2e-16. The shipped page states it as
  standard linear algebra, without this figure.

## Verification
- Baseline: the static check at FORK and the targeted modules at FORK run as campaigns (Batch runs).
- Step-7 checks on the login node at e165721d3: `check_routing_static.py` ok (565 cases, 26 natural, no failures);
  `reference_inventory.py --check` pass, no overlap pair involving the new page (soft-budget warnings unchanged in
  kind, the new page is 12.3 KB < 24 KB); `check_wiring.py --since FORK` pass (no findings); `check_layering.py` ok;
  `check_instruction_text.py` 0 findings.
- Targeted modules on the login node (lrun, worktree at e165721d3, `$HUB/.hepstats/DOM-10/after/units-login.txt`):
  test_routing_static, test_reference_inventory, test_core_stats_guide, test_routing_tables, test_reference_links,
  tools.test_shipped_links, test_doc_consistency, test_documented_output_claims, test_check_wiring,
  test_reference_soft_budget, test_skill_resources, test_one_owner_per_topic_x2, test_capability_map,
  test_theory_routing, test_ml_inference_routing, test_cap_override_s7, test_check_ownership,
  test_reference_overlap_error, hep_citations.test_build_lit_matrix: 172 tests OK, 2 skips (394 s). Append-only
  CHANGELOG/VALIDATION check ok; `ruff check core contracts tests/routing/make_cases.py` clean (no core or contracts
  Python changed; mypy not rerun for the same reason); sci-fixes.json untouched; no shipped Python changed (path-join
  check not applicable).
- Tests: no new test module (reference only).
- After the hep-authoring append (login node, lrun, at 9409a2e5d, `after/units-login-2.txt`): test_routing_static,
  test_theory_routing, test_reference_inventory, test_check_wiring, tools.test_shipped_links, test_reference_links,
  test_check_instruction_text, test_check_layering, test_doc_consistency, test_documented_output_claims,
  test_reference_soft_budget, test_one_owner_per_topic_x2, test_reference_overlap_error and hep_authoring
  test_guidance_routing_t9, test_manuscript_review_route, test_terminology, test_communication_audit: 168 tests OK;
  the one error is a mistyped name in the command (`tests.skills.test_shipped_links` does not exist; the real module
  `tests.tools.test_shipped_links` ran and passed). check_wiring --since FORK pass, check_instruction_text 0
  findings, check_layering ok.
- Full checks (campaigns, Batch runs): static FORK vs HEAD identical (33 checks: 31 pass, 2 skip, 0 fail). Targeted
  modules units-fork2 vs units-head3 (352 modules, 22 chunks each, merged with the c0000 pilots): every module has
  the same final status line (including skip counts) and the same test count at both sides; 352 ok, 0 failed, 0
  timed out, 7,054 tests at each side. No module is HEAD-only (no test module added), so no difference was expected
  and none was found. None of the known items appeared (constant_literals/packaging_scan race, t04 deadline,
  g4sim_digi_fuzz seed failure, test_g4sim_digi_assess timing; test_g4sim_digi_fuzz and test_g4sim_digi_assess are
  not in the list). Content scan of all records and outputs: no NUL bytes, no "Failed to find font", every module log
  has a "Ran" line, every meta file has `runner_error` null and exit 0. Per-module comparison file:
  `$HUB/.hepstats/tmp/DOM-10/units-compare.json`.
- Drain windows (2 h after the last chunk end per node, over all DOM-10 campaigns): hpa-wn05 20:26:56Z, hpa-wn18
  20:32:17Z, hpa-wn19 20:29:05Z, hpa-wn22 20:30:03Z (2026-12-17). Checked at 2026-12-18 00:09Z: `sinfo -R` lists
  only hp-rtx6kp01 (Kill task failed, 12-14); `sacctmgr show event` since 2026-12-17 06:00Z has no event for these
  nodes and no ceph_write_problem. All windows closed without a drain: no chunk is suspect.
- Module list rule (brief "Module lists", class rules of 2026-12-07/08/10/16): `modlist2.py` (copy of DOM-11's,
  `$HUB/.hepstats/tmp/DOM-10/`) over `git diff --name-only FORK 121c12397`: class 1 names of a changed file (path,
  name, joined-path forms; CHANGELOG.md, core-stats-guide.md, claim-evidence-mapping.md, cases.json,
  reference-inventory.json), class 2 static import closures reaching a reader of a changed data file (e.g.
  extract_names.py, design_fixtures.py), class 3 whole-tree scanners, globs and folder loaders, plus the fixed list
  (`fixed.list`: the brief's class-3 list, the step-10 doc readers test_handoffs, test_reference_inventory,
  test_pyproject, test_documented_output_claims, test_doc_consistency, test_reference_links, test_routing_static,
  test_check_wiring, and test_g4sim_digi_packaging_scan). Result: 351 modules, the same list and order at FORK and
  HEAD (no test module added or removed). VALIDATION.md and sci-fixes.json are unchanged, so the VALIDATION path
  readers and test_run_required_backends are not added beyond what the rule finds. Exclusions
  (`modlist2.excluded.tsv`, 600): 68 registered hyphenated-profile test modules (covered by the static campaigns'
  profile-tests checks, ruling 2026-12-07) and 532 "no edge". Every "no edge" module was grepped for the changed
  names, `README.md` reads and reference-folder globs: 13 hits, all reading other files (study folders under
  docs/dev/hep-statistics-plan/studies, core/blinding/README.md, hep-computing and hep-theory README.md, docstrings).
- Chunking (brief sizing rule): per-module time = max of module_timings.json, every `*/tmax.json` under
  `$HUB/.hepstats` and every "Ran ... in" time in the DOM-* and T2* units records (`tmax.json` here; sum 28,438 s,
  conservative: several 600 s values are earlier timeouts), test_cli_input_fuzz_scripts_a/_b at 181/132 s. Greedy
  packing into 22 chunks of 16 modules (last 15): worst chunk 1,297 s x 2.1 = 2,724 s < 3,000 s (1.2x margin of
  01:00:00), so the S6 pilot resources hold for the full request too. test_constant_literals (core and tools),
  test_g4sim_digi_packaging_scan and test_check_layering share chunk c0000 (known races in a shared run worktree).

## Independent review
Fresh-context reviewer, 2026-12-18 (findings saved by the orchestrator in
`$HUB/.hepstats/tmp/review-dom10/findings.md`): 1 blocking, 4 should-fix, 12 notes. Dispositions (step 9):
- B1 fixed: the measurement-noise limit of Granger-type tests now reads noise on Y or on Z (weakening Y's own-past or
  Z terms; with feedback the apparent direction can reverse), marked [Unverified] (the reviewer's simulation, seed 7,
  300 reps, T 500, q 2: rejection 1.00 with noise on Y, 0.03 with noise on X, 0.043 clean; no source checked).
- SF1 fixed: step 3 requires the same weights or covariance in both stages (or whitening by the Cholesky factor
  first); the lag bullet says `lag`'s r is unweighted (pass whitened residuals or state it). Note 2 fixed with it:
  Z contains a constant.
- SF2 fixed: live time, dead time, trigger rate, prescale and pile-up go into Z only when neither X nor Y drives
  them; when Y is a rate, Y is normalized by the exposure instead (step 1 and the checklist row).
- SF3 fixed: mediator = a variable X changes and that changes Y; a variable Y changes is a consequence of the
  outcome; "creates" -> "can create (or change)".
- SF4 fixed: the hep-authoring bullet replaced by the reviewer's wording (a drafting and revising rule, not a logic
  finding; does not widen the fallacy bullet; a phrasing-only instance is a wording suggestion, a named-fallacy
  finding only when a later step uses the causation as a premise). "explains" dropped (note 8). The FORK..HEAD diff
  of that file stays a pure addition (10 added lines, 0 removed). Reachability from the drafting guidance would need
  a new link and approval: not done.
- Note 1: unsourced body claims marked [Unverified: no source checked] (drifting series correlate; the Granger limits).
  Count wording: the Sources list has 5 bullets covering 6 works (Frisch-Waugh and Lovell share one bullet); the
  earlier "six records" (Q-DOM10-2) means the 6 works.
- Note 3: Clopper-Pearson interval on k of N. Note 4: F = [(RSS_r - RSS_u)/q] / [RSS_u/(n - k)] written out.
  Note 5: the delay is chosen from Z-X and Z-Y, never X-Y, declared first. Note 6: report without the flag, with it
  only as a sensitivity check. Note 7: core-stats-guide row reads "Does a correlation between two series survive
  known common drivers (housekeeping, detector state), and what may be claimed about it?".
- Note 9: the 3 lines in hep-citations' claim-evidence-mapping.md (continuation lines inside the causal-claim bullet,
  no existing line changed) are covered by Q4 (appends and links pre-approved), not by the Q-DOM10-1 decision.
- Note 10: a new CHANGELOG bullet names the claim-evidence-mapping.md lines and the bullet revision; the earlier
  CHANGELOG lines are unchanged (pure addition against FORK).
- Note 11: dom10-attr-2's neighbour is now hep-computing (its "Not for" names hep-statistics); dom10-attr-5 carries
  `not: hep-statistics`; cases.json regenerated. The hep-statistics description has no attribution or correlation
  term (open issue, needs approval to edit a SKILL.md description).
- Notes 8 (done with SF4), 12 and the passing checks: no action.
- Checks after the fixes (login node, 2026-12-18): check_routing_static ok (565 cases); check_wiring --since FORK
  pass; reference_inventory --check pass (regenerated); check_packaging ok (6,325 files, no findings);
  check_instruction_text 0 findings; check_layering ok; unittest tests.routing.test_routing_static,
  test_theory_routing, test_ml_inference_routing, test_routing_tables, test_reference_links, test_doc_consistency,
  hep_measurement.test_coupled_backgrounds_m4, test_reference_inventory, tools.test_shipped_links,
  test_documented_output_claims, test_core_stats_guide, test_check_wiring, hep_authoring.test_guidance_routing_t9:
  101 tests OK (`$HUB/.hepstats/DOM-10/after/units-login-3.txt`).


## Step 0 default tools

## Test timings and optional modules
No new test module.

## Deferred metamorphic tests
None (no executable behaviour).

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| DOM-10-static-fork-2 | full (check, 8 CPU, 16000 MB, 02:00:00) | dd06eaab2 | static-fork | approved, submitted | 8492416_0 (hpa-wn05, 07:56-08:03Z) | COMPLETED | <= 0.96 | complete, 1/1 | 31 pass, 0 fail, 2 skip |
| DOM-10-static-head-4 | full | 121c12397 | static-head | superseded (never submitted): HEAD moved to 9409a2e5d | | | | | |
| DOM-10-units-fork-6 | pilot | dd06eaab2 | units-fork | rejected by the approver (first rejection; test_coupled_backgrounds_m4 wrongly excluded), superseded, never submitted | | | | | |
| DOM-10-units-head-8 | pilot | 121c12397 | units-head | superseded (never submitted): HEAD moved to 9409a2e5d | | | | | |
| DOM-10-static-head2-10 | full (check, 8 CPU, 16000 MB, 02:00:00) | 9409a2e5d | static-head2 | approved, submitted | 8492742_0 (hpa-wn19, 08:09-08:17Z) | COMPLETED | <= 1.1 | complete, 1/1 | 31 pass, 0 fail, 2 skip; identical to FORK |
| DOM-10-units-head2-12 | pilot | 9409a2e5d | units-head2 | rejected by the approver (first rejection; same reason), superseded, never submitted | | | | | |
| DOM-10-units-fork2-14 | pilot (c0000; 1 CPU, 2000 MB, 01:00:00; throttle 12; 352 modules) | dd06eaab2 | units-fork2 | approved, submitted | 8492905_0 (hpa-wn05, 08:16-08:22Z) | COMPLETED | 0.11 | c0000 collected | 16/16 modules ok |
| DOM-10-units-fork2-18 | full (c0001-c0021, same config and bundle) | dd06eaab2 | units-fork2 | approved, submitted | 8512316 (hpa-wn05, wn18, wn19, wn22; last end 18:13:12Z) | 21 COMPLETED | <= 0.97 | complete with c0000: 22/22 chunks, 352 modules | 352 ok, 0 failed, 0 timed out; 7,054 tests |
| DOM-10-units-head3-16 | pilot (c0000; same list and order) | 9409a2e5d | units-head3 | approved, submitted | 8493138_0 (hpa-wn05, 08:32-08:38Z) | COMPLETED | 0.10 | c0000 collected | 16/16 modules ok; identical to FORK |
| DOM-10-units-head3-20 | full (c0001-c0021, same config and bundle) | 9409a2e5d | units-head3 | approved, submitted | 8512589 (hpa-wn05, wn18, wn19, wn22; last end 18:32:17Z) | 21 COMPLETED | <= 0.97 | complete with c0000: 22/22 chunks, 352 modules | 352 ok, 0 failed, 0 timed out; 7,054 tests; identical to FORK |
| DOM-10-static-head3-22 | full (step 10; check, 8 CPU, 16000 MB, 02:00:00) | 3381602b1 | static-head3 | approved, submitted | 8515738 (hpa-wn12, 00:59-01:07Z) | COMPLETED | <= 1.1 | complete, 1/1 | 31 pass, 0 fail, 2 skip; identical to static-head2 and static-fork |
| DOM-10-units-head4-24 | pilot (step 10; c0000; 1 CPU, 2000 MB, 01:00:00; 354 modules, 5 chunks of 72, throttle 5) | 3381602b1 | units-head4 | approved, submitted | 8515847 (hpa-wn05, 01:13-01:28Z) | COMPLETED | 0.25 | c0000 collected | 72/72 modules ok, each identical to units-fork2 and units-head3 |
| DOM-10-units-head4-26 | full (c0001-c0004, same config and bundle as the pilot) | 3381602b1 | units-head4 | approved, submitted | 8517279 (hpa-wn05; last end 02:31:55Z) | 4 COMPLETED | <= 4 | complete with c0000: 5/5 chunks, 354 modules | 353 ok, 1 known (event-display test_page NO TESTS RAN); 352 identical to units-fork2 |

Requests 1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23 and 25 are superseded by the requests written after `add_exclude_wn11.sh` (same bundles). The units
full requests (c0001-c0021) are written only after the pilots complete (lesson 2026-12-17). `resume.json` in
`$HUB/.hepstats/jobs/DOM-10/`. The HEAD campaign commit is 9409a2e5d (after the hep-authoring append); a record-only commit follows. Re-running
modlist2.py at 9409a2e5d (with the earlier list as class 4) gives the same 351 modules: no module names the
hep-authoring file; its readers are the whole-tree reference scanners and globs already listed (test_reference_links,
tools.test_shipped_links, test_reference_inventory, test_check_instruction_text, test_check_wiring, routing tests,
hep_authoring globbing modules). The FORK list was unchanged by the hep-authoring append.

Approver rejection of units-fork-6 and units-head2-12 (2026-12-17, first rejection of each campaign):
tests.skills.hep_measurement.test_coupled_backgrounds_m4 was excluded as "no edge", but its
test_existing_specs_unchanged globs `ROOT/**/*.json`, which covers the changed tests/routing/cases.json and
docs/reference-inventory.json (its artifact_type filter is not an exclusion reason). Fix: the module is added
(352 modules; appended to the last chunk, c0021, now 16 modules, 1,357 s x 2.1 = 2,850 s < 3,000 s; its time 71 s is
the max of the tmax.json files and units logs; c0000 unchanged), and the 532 "no edge" exclusions were re-checked:
(1) each module file grepped for `glob(`, `rglob(`, `os.walk`, `"**"`, `iterdir`, `listdir`: 38 files hit, and
every other hit globs a temporary folder, a fixture or asset folder, or one skill's own references (hep-detector,
hep-measurement), or is a `**bold**` string or a `model.glob(...)` fit call; (2) the helper modules and tools that
walk a tree (release_manifest, check_host_neutral, protected/identity, partition/bundle, contracts/validate,
registry, design, blinding, revocation and others) were matched against the excluded modules: those that call them
pass temporary or fixture roots (e.g. tests/tools/test_release_manifest.py builds a synthetic plugin tree), none the
plugin root. New campaigns units-fork2 (FORK) and units-head3 (9409a2e5d), same list and order on both sides
(`$HUB/.hepstats/tmp/DOM-10/units2.order`).

## Open issues
- Q-DOM10-1 (A4 #2, hep-authoring not in Q4; optional per spec). The spec says the wording rule is "enforced by
  hep-authoring". hep-authoring has no prose rule for causal wording (logical-consistency excludes phrasing issues).
  Options: (A) no hep-authoring change: the rule lives in the hep-statistics reference, hep-citations links it, and the
  claim-calibration table already lists it; (B) append one bullet to
  `skills/hep-authoring/references/logical-consistency-and-argument-uniformity.md` after the fallacy bullet, draft:
  "- **Causal wording of a correlation**: a sentence that states a correlation as a cause (drives, is due to,
  explains) without an intervention or stated causal assumptions is revised to the wording the test supports
  (`../../hep-statistics/references/attribution-in-correlations.md`, Wording)."; (C) an automated wording check in
  `audit_claims.py` (new behaviour in another skill's tool, tests and CHANGELOG; out of a reference-only package).
  Recommendation: (B), a pure append that keeps every existing line. Until answered: (A).
- Q-DOM10-2 (A4 #10, network): the five sources are marked [Unverified]. Verifying them needs fetching records
  (INSPIRE-HEP or Crossref/DOI pages): Granger 1969 Econometrica 37, 424; Theiler et al. 1992 Physica D 58, 77;
  Frisch and Waugh 1933 Econometrica 1, 387; Lovell 1963 JASA 58, 993; Yule 1926 J. R. Stat. Soc. 89, 1; Pearl,
  Causality, 2nd ed. 2009. Options: (A) keep [Unverified] (the page makes no claim that depends on a bibliographic
  detail); (B) allow the fetch of these six records and replace the markers with read dates; (C) drop the Sources
  list. Recommendation: (A) for this package, (B) as a later hep-citations pass.
- 2026-12-17, user answers (progress commit 0f4e62fee):
  - Q-DOM10-1: "Append one bullet (Recommended)", option (B). Done: one bullet "Causal wording of a correlation"
    appended at the end of the "What to check for" list of
    `skills/hep-authoring/references/logical-consistency-and-argument-uniformity.md` (6 added lines, no existing
    line changed), with the rule "a correlation must not be written as a cause" and a link to
    `../../hep-statistics/references/attribution-in-correlations.md` (Wording). The orchestrator re-froze the HEAD
    campaigns at the new commit (Batch runs).
  - Q-DOM10-2: "Keep [Unverified] now (Recommended)", option (A): the 5 Sources entries stay [Unverified]; no
    network used. Open: checked later in a hep-citations pass.

Collection of the static runs and the units pilots (2026-12-17):
- Content scan of every record and output file: no NUL bytes, no "Failed to find font", every module log has a
  "Ran" line, all JSON parses, `runner_error` null and exit 0 in every meta file. `sinfo -R` and `sacctmgr show event`
  from 07:00Z show no ceph_write_problem drain (hpa-wn05, hpa-wn19 included).
- Static FORK vs HEAD, check by check (33 checks): identical status and counts; 31 pass, 2 skip
  (claude-plugin-validate, codex-plugin-load: tools absent on the nodes), 0 fail, at both sides.
- Units pilot c0000, module by module (16 modules): the same result at both sides, all OK (skips identical: e.g.
  test_simcal_toy_ppf 5, test_domain_shift_report 2). The race pair test_constant_literals and
  test_g4sim_digi_packaging_scan, with test_check_layering, ran in the one chunk and passed at both sides.
  test_t04_evaluation_tasks (the 6b540b2de deadline) is in chunk c0016 and is compared in the full run;
  test_g4sim_digi_fuzz (pre-existing seed 3386122464 failure) is not in DOM-10's list (excluded "no edge").
- Full requests (sizing rule, coordinator's clarification of 2026-12-17): per module, the max of every
  `$HUB/.hepstats/*/tmax.json` and the "Ran ... in" times of DOM-10's own units campaigns and pilots; floors
  test_cli_input_fuzz_scripts_a 181 s and _b 132 s; for 7 modules without an entry, their measured times in other
  packages' units records (test_multi_era_fit 29.9 s, test_dom11_engines 25.0 s, test_multi_era_fit_study 15.4 s,
  four under 1 s). Table `$HUB/.hepstats/tmp/DOM-10/tmax-full.json`. Worst full chunk c0021: 1,340 s x 2.1 =
  2,814 s, 0.78 of 3,600 s (not within 1.2x of 1 h), so 01:00:00 is kept: requests units-fork2-18 and units-head3-20
  for c0001-c0021 in the existing campaigns, unchanged config (hash equals the approved pilot's) and bundle. The
  pilot c0000 took 381 s (FORK) and 348 s (HEAD) against an estimate of 1,310 s, so the estimates are conservative.
- Open (note 11 of the review, 2026-12-18): the hep-statistics SKILL.md description names no attribution, correlation
  or causality term, so attribution questions reach hep-statistics only through "significance" and "look-elsewhere".
  Adding a term means editing the description (1,024-character cap, the routing contract): needs the user's approval;
  not done.

Step 10 (2026-12-18), after the step-9 commit 3381602b1 (reference text, make_cases.py and the regenerated
cases.json and reference inventory only):
- Module list: modlist2.py over FORK..3381602b1 under lrun, with the earlier 352-module list as class 4 and the fixed
  list plus test_coupled_backgrounds_m4: the same 352 modules (no addition, no removal); test_pyproject,
  test_batch_privacy and test_handoffs are in it. Added the two test modules outside tests/ that were "no edge":
  docs.dev.cr-propagation.test_workflow_check and skills.hep-computing.assets.event-display.test_page (its "NO TESTS
  RAN" is known and not attributable). Registered hyphenated-profile tests stay covered by the static profile-tests
  checks. 354 modules, `$HUB/.hepstats/tmp/DOM-10/s10/units-final.order`.
- Sizing (ruling 2026-12-18): own times from units-fork2 and units-head3 replace tmax.json (max over the own
  campaigns); tmax.json only for the two added modules (27 s, 121 s); fuzz floors 181 s and 132 s. Sum 6,593 s;
  packed into 5 chunks of 72 (last 66) with the race trio in c0000: each about 1,319 s, x 2.1 = 2,769 s < 3,000 s,
  so 01:00:00 (`s10/sizing.json`).
- Campaigns: static-head3-22 full at the S6 check values; units-head4-24 pilot c0000 (new campaign). Compared with
  static-fork and units-fork2 (FORK) by module name.
- Collection (2026-12-18): static-head3 and units-head4 c0000 content scans clean (no NUL, no font error, every log has
  a "Ran" line, `runner_error` null, exit 0). static-head3 equals static-head2 and static-fork check by check. The 72
  modules of units-head4 c0000 have the same status line and test count as in units-fork2 and units-head3 (the two
  out-of-tree modules are in later chunks). Full request units-head4-26 for c0001-c0004: own times (now including
  units-head4 c0000) replace tmax.json, fuzz floors kept; chunk sums 1,319 s each, x 2.1 = 2,769 s < 3,000 s, so
  01:00:00; throttle 5 set by add_exclude_wn11.sh after block 5, check-config ok; config hash equals the pilot's.
  Drain windows: hpa-wn12 closes 03:07:10Z, hpa-wn05 03:28:11Z (2026-12-18); at 01:50Z `sinfo -R` and
  `sacctmgr show event` show no ceph_write_problem drain.
- Step-10 result (2026-12-18): units-head4 (5 chunks, 354 modules, merged by the orchestrator) content scan clean.
  The 352 modules shared with units-fork2 have the same status line and test count at both sides. The two modules
  outside tests/ (no FORK counterpart): docs.dev.cr-propagation.test_workflow_check OK (3 tests);
  skills.hep-computing.assets.event-display.test_page "NO TESTS RAN" (known, not attributable; counted as the one
  `modules_failed` in units-head4.merged.json). Tests: 7,057 (7,054 + 3). Static at the step-10 commit identical to
  FORK. Drain recheck by the orchestrator at 12:51:40Z clean; windows hpa-wn12 03:07:10Z and hpa-wn05 04:31:55Z
  closed without a drain. No new failure: step 10 passes.
- Campaigns to close in the ledger (block 7, orchestrator): static-fork, static-head2, static-head3, units-fork2,
  units-head3, units-head4 (evidence compared); never submitted and closable: static-head, units-fork, units-head,
  units-head2. Run worktrees `$HUB/run-DOM-10-*` can be removed afterwards.

