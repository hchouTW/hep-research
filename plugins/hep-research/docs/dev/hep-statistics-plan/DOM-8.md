# DOM-8 Resonance searches

- Spec: Part B §6.8 DOM-8 (phase 4), with §3.5 (Davies problem), §3.7 (expected-yield positivity), R1 (approximation
  and agreement rules), R2 (negative controls); depends on INF-1 (intervals), TST-5 (Euler characteristic), MOD-2
  (morphing), MOD-3 (model-spec cards)
- Branch / FORK: hepstats/dom-8 / 1a2e365e2be95591768395e29ae125285a10d19e (integration after the DOM-4 merge)
- Status: DONE_READY_FOR_MERGE (2026-12-18, 23:46Z). Steps 8 and 9 of both reviews are done, and B1 was decided by
  the user (option (a)). The step-10 HEAD campaigns at code commit 7208f3d24 match FORK: static-head5 equals
  static-fork, and units-head4 equals units-fork except for test_resonance_search, which is new. See "Step 10 of the
  second review"

## Current state check
- Search commands (plugin root, docs/dev excluded unless named): `grep -rn -i 'bumphunter\|bump hunt' --include=*.py
  --include=*.md .`; `grep -rn -i 'interference' skills/hep-statistics core/stats`; `grep -rn 'q0_scan\|upcrossings'
  skills/hep-statistics/scripts core/stats`; `grep -rn 'morph_pair' skills/hep-statistics/scripts`; `grep -n
  'resonance' docs/capability-map.json docs/capability-matrix.md`.
- Existing implementations found:
  - `skills/hep-statistics/scripts/look_elsewhere.py` (S05): 1D q0 scan of one template family over a known binned
    background (`q0_scan`), brute-force toys and the Gross-Vitells expansion (`upcrossings`, `gross_vitells`).
  - `skills/hep-statistics/scripts/look_elsewhere_2d.py` and `core/stats/euler_characteristic.py` (TST-5): the
    Euler-characteristic expansion from given toy fields (no field generation).
  - `skills/hep-statistics/scripts/global_significance.py`: global p over analysis variants.
  - `skills/hep-statistics/scripts/syst_templates.py` `morph_pair` (MOD-2): vertical, horizontal, moment morphing.
  - `core/stats/intervals.py` (INF-1): `Problem`, `neyman_grid` (Feldman-Cousins ordering), `cls_scan`; its global fit
    stops at the first converged start (not a multistart).
  - `core/stats/model_spec.py` (MOD-3): built-in card; two `poi` modifiers on a sample give g^2, negative yields
    allowed, -ln L = +inf where nu < 0.
  - No BumpHunter, no mass x width template scan with field generation, no interference model, no test with both
    signs of a coupling anywhere in the plugin.
- Differences from the spec's "Current state": none in substance.

## Scope
- New skill script `skills/hep-statistics/scripts/resonance_search.py` (L5; NumPy and SciPy imported when used):
  `bumphunter`, `scan`, `interference-test`, `interference-interval`.
- Tool contract `contracts/tool_contracts/resonance_search.json` (1.2.0, applicability for all four operations;
  davies `applies: false` with reasons: the tool never uses a local asymptotic law for a global p), regenerated
  `core/stats/applicability_table.json`.
- Tests `tests/skills/hep_statistics/test_resonance_search.py` (four-part set).
- Docs (own skill, append-only): new reference `skills/hep-statistics/references/resonance-searches.md`; command
  reference section 42 "Resonance searches" with its Contents entry (several phase-4 packages add a section 42: the
  final number is set at merge); README counts (references twenty-four to twenty-five, helpers sixty-six to
  sixty-seven: set at merge) and script list; `skill-scripts.md` line with the "NumPy and SciPy imported when used"
  marker.
- Registries: LATER_CONTRACTS entry (`tests/contracts/test_reconstruction_old_recipes.py`), MISSING_FILE_ARGS entry
  (`tests/skills/test_cli_robustness.py`); capability-matrix rows (Capabilities and Applicability declarations);
  capability-map item `DOM-8` under `fits-and-limits`; regenerated `tools/skill_scripts.json`, `docs/capability-map.md`
  and `docs/reference-inventory.*`; CHANGELOG Unreleased entry.
- Studies (development record): `docs/dev/hep-statistics-plan/studies/DOM-8/resonance_studies.py`,
  `null_interference.prereg.json`, `bump_global.prereg.json`.
- No in-place change to another skill's file; no new dependency; no version bump.

## Design
- Layering: L5 script importing L1 (`model_spec`, `toy_ensemble`), L2 (`intervals`), L3 (`look_elsewhere.q0_scan`,
  `upcrossings`), TST-5 `euler_characteristic`, MOD-2 `syst_templates.morph_pair`, `tail_estimation` (Clopper-Pearson)
  and `applicability`. `check_layering.py` passes.
- Davies problem: every global p over a scan comes from background-only toys of the whole scan (field maxima). In
  `scan`, the Gross-Vitells (one width) or Euler-characteristic (several widths, two fitting levels) expansion is
  fitted from the same toys and checked against them with `euler_characteristic.toy_check`; it is the headline only
  when the toy check holds, the neighbour correlation of the grid is at least 0.8 and the global p is at most 0.1,
  otherwise the toy p is. BumpHunter has no expansion: the toy p is the result (with its Clopper-Pearson bound).
- Interference: nu = b + g^2 S + g I on a model-spec card (background sample with optional normalization nuisances,
  signal sample with two `poi` modifiers, interference sample with one; signal nuisances scale S and I together).
  `signed_problem` subclasses `intervals.Problem` so that the global fit runs every start (0, +-sigma_g, +-3 sigma_g,
  -r/2) and keeps the lowest -ln L: the INF-1 fit stops at the first converged start, which can sit in the wrong sign's
  minimum (tested with a two-minimum data set against a grid scan). The regime is computed from the profiled Fisher
  information at g = 0 (finite differences of the card's expectation): sigma_g, sigma_h, r if constant (relative
  1e-9), d = h_min / sigma_h, kappa = 3 sigma_g^2 / sigma_h. Closed forms only for constant r (bounded Gaussian in h)
  or kappa <= 0.05 `[Proposal]` (chi2_1); otherwise `closed-form-regime` is warned and the asymptotic request without
  toys ends incomplete (exit 3, calibrate route to `toys`).
- Positivity: the excluded g intervals of b + g^2 S + g I < 0 are found analytically per bin (roots of the quadratic)
  and listed in the ledger (`expected-yield-positive`, warn: a declared bound); a declared physical region that
  intersects them is refused (`physical-region-positive`, exit 1).
- Symmetry: with constant r and nuisances that scale S and I together, nu(g) = nu(-g - r): the output names the mirror
  value, the interval is reported as disjoint branches, and `two-branch-symmetry` warns that an exclusion covers the
  pair.
- Intervals: `fc` by `intervals.neyman_grid` (Feldman-Cousins ordering, two-sided profile ratio); `cls` by
  `intervals.cls_scan` run separately on g > 0 (ascending) and g < 0 (descending), g = 0 accepted; branches from the
  accepted grid values, `grid-edge` warned when a branch touches the grid edge. The plug-in ensemble generates at the
  nominal nuisances.
- Contract decisions: tool_contract.py refuses route targets that are not operations of the same contract and
  self-routes, so the conditions that would route to toys are `warn` or `calibrate` (calibration_input `toys`); the
  shared davies condition is `applies: false` with the reason above.
- Caps: 1e6 toys, 2000 bins, 20000 templates, 50 interference points, 401 grid values, 2e6 toy fits per interval.
- Spec interpretation (acceptance, first sentence "limits agree with toys"): the tool's limits on g are themselves
  toy-calibrated (Neyman/FC or CLs from toys), so their agreement with toys holds by construction; the testable part
  is the asymptotic null distribution where the tool offers it, which the null_interference study compares with
  brute-force toys by the R1 approximation rule. A coverage study of the interval is listed under Open issues.

## Verification
- Baseline: the step-2 static check and the targeted modules run as Slurm campaigns at FORK (static-fork, units-fork,
  batch-privacy-fork), prepared together with the HEAD campaigns (see Batch runs); results compared there.
- Tests: `tests.skills.hep_statistics.test_resonance_search` 19 OK, 18-23 s (lrun, login node):
  - oracles: the closed form against direct quadrature of the bounded Gaussian (2e-5) and its limits (d = 0, d =
    None, u <= d^2, continuity at u = d^2); d, sigma_g, sigma_h against hand formulas (with a profiled background
    nuisance); excluded g intervals against a dense evaluation; q at g = 0 against an 80001-point grid scan on a data
    set with two minima; exact symmetry nu(g) = nu(-g - r); BumpHunter against a scalar window loop (three sides);
    Gaussian templates against closed-form bin integrals; the scan field against `look_elsewhere.q0_scan` (1e-12);
    moment-morphing closure;
  - coverage (small): 300 null toys in the interference-dominated regime (mean q against chi2_1); the CLI toy p
    against the chi2_1 asymptotic p; the acceptance itself is in the preregistered studies;
  - negative benchmarks: a physical region with negative expectations refused (exit 1); asymptotic outside the closed
    forms and a global p over points without toys incomplete (exit 3); a morphing that does not close failed (exit 1);
    ten malformed inputs rejected (exit 2);
  - labels and ledger: `[General method]`, ledger names are declared conditions, the contract equals the generated
    table for every operation, the ledger reaches `result_artifact.py` and the publication gate unchanged; seeded
    BumpHunter reproducible.
- Login-node checks (exit 0): `check_wiring.py --since FORK`, `check_layering.py`, `check_instruction_text.py`,
  `check_routing_static.py`, `build_applicability_table.py --check`, `capability_map.py --check`,
  `tool_contract.py resonance_search.json`, `skill_scripts.py --check`, `insert_interpreter_guard.py --check`,
  `reference_inventory.py` (regenerated; the >24 KB warning for core-stats-commands.md predates the package);
  `check_naming.py --base BASE_COMMIT` first found two names in the new test (`ND`, `tmp`), renamed; lintenv
  `ruff check core contracts` (and on the three new Python files) and mypy clean. A3.1 append-only (CHANGELOG,
  VALIDATION), signed-off sci-fix (none) and path-join checks pass. No sci-fix: no wrong output was fixed.
- Readers on the login node before the HEAD campaigns (lrun, working tree of the record commit): 27 modules
  (test_trials_method_euler, test_applicability_tools, test_intervals_studies, test_routing_static,
  test_cli_input_fuzz and _scripts_a/_b, test_core_stats_guide, test_look_elsewhere, test_look_elsewhere_2d,
  test_step0_decision_tree, test_syst_templates, test_cli_contract, test_cli_robustness, test_doc_consistency,
  test_documented_output_claims, test_reference_links, test_capability_map, test_check_layering, test_python_compat,
  test_reference_inventory, test_reference_soft_budget, test_shipped_links, test_skill_scripts,
  test_reconstruction_old_recipes, test_applicability_contracts, test_resonance_search): 314 tests OK (2 skipped),
  1116 s (`$HUB/.hepstats/DOM-8/readers-login.txt`).
- Full checks (Slurm; collected 2026-12-17, every record scanned: no NUL byte, no "Failed to find font", every module
  log has its "Ran" line, runner_error null, exit 0; nodes hpa-wn05 and hpa-wn18 show no drain or event after 04:00Z):
  - static-fork-2 (1a2e365e2) against static-head2-18 (0e0259d6d): 33 checks each, 31 pass and the same 2 skipped
    (claude-plugin-validate, codex-plugin-load) on both sides; identical check by check.
  - batch-privacy-fork-10 against batch-privacy-head2-22: `tests.adapters.test_batch_privacy` 4 tests OK on both
    (251 s, 220 s).
  - units pilots c0000 (units-fork-6 against units-head2-20): 32 of 32 modules OK on both sides, the same test count
    per module; no difference, so none of the known items (test_constant_literals / test_g4sim_digi_packaging_scan
    race, the t04 deadline recurrence, test_g4sim_digi_fuzz seed failures) occurred in c0000.
  - Units full (units-fork-32 against units-head2-34, merged with their c0000 pilots; 28 chunks each, all COMPLETED
    at the first attempt, exit 0, runner_error null; 874 module logs per side, every one with its "Ran" line, no NUL
    byte, no "Failed to find font"): 874 modules on each side, the same set; HEAD 874 OK; FORK 873 OK and
    `tests.skills.hep_statistics.test_resonance_search` failed (1 import error: the module and the tool do not exist
    at FORK; HEAD 19 OK). Every other module has the same status and test count at both commits. None of the known
    items (constant_literals / packaging_scan race, t04 deadline, g4sim_digi_fuzz seed 3386122464) occurred.
    Comparison output `$HUB/.hepstats/DOM-8/units-compare.txt`. Chunk times 4-720 s, under the 02:00:00 limit.
  - Drain windows (2026-12-09 ruling): last full-chunk end per node hpa-wn19 18:42:49Z, wn05 18:44:42Z, wn18 18:47:17Z,
    wn22 18:47:29Z; the 2-h windows closed by 20:47:29Z. At 22:57Z `sinfo -R` listed no hpa node and `sacctmgr show
    event` since 12:00Z had no hpa node event, so no chunk is suspect.
  - After the verdicts, VALIDATION.md and the capability-matrix row changed (HEAD differs from the campaign commit
    0e0259d6d in VALIDATION.md, docs/capability-matrix.md and this record): login-node readers
    test_validation_volumes, test_applicability_contracts, test_capability_map, test_doc_consistency OK, and the
    UNC-4 VALIDATION reader list (50 modules without test_batch_privacy, `$HUB/.hepstats/DOM-8/valreaders-login.txt`):
    1108 tests, 1 failure, 71 skipped. The failure is `test_g4sim_digi_assess.WithBinary.
    test_recommends_g4sim_digi_and_apply_writes_a_plan_digi_jobs_passes` (projected saving -0.34 core-minutes, a
    timing measurement on the loaded login node); it fails the same way at FORK 1a2e365e2 on the login node and passes
    at both commits on the batch nodes (29 OK in units-fork and units-head2), and DOM-8 has no edge to g4sim_digi:
    not attributable. Step 10 reruns the readers.

## Test timings and optional modules
- `test_resonance_search`: 18-23 s on the login node (the FC interval test about 10 s, the 2D scan with 400 toys
  about 3 s). No slow-tier module; NumPy and SciPy are required (the module imports NumPy at top level, as
  `test_look_elsewhere_2d`).

## Studies
Both preregistrations are committed (ba3d5e19e, before any run on their seeds) and returned for approval (A4 #5).
Seeds 202670801 and 202670802: disjoint from every `studies/**/*.prereg.json` on every local and origin hepstats/* ref
and from the uncommitted study folders of the phase-4 worktrees (scan 2026-12-17; the only 20267xxxx numbers are
202670000, 202670138 and 202670830 inside DOM-5's disclosure text). Disclosure in each prereg: smoke and fast-tier
seeds, timing benchmarks at seeds 991/992 on prereg copies with outputs deleted unread, and the bump_global placement
run (2000 toys at seed 990802, outside every stream).

| study | items | chunks | seed | tested | control | estimate |
|---|---|---|---|---|---|---|
| null_interference | 250000 per setting (d = 0.3, 1.5) | 10 x 25000 | 202670801 | closed-form P(q >= u) at u = 1, 4, 9 vs toys, R1 approximation rule, m = 6, z = 2.638, tau 0.15-0.20 by `approximation_tolerance` | chi2_1 at d = 0.3, u = 4 (expected relative error +1.0), must be rejected | about 0.7 core-hours |
| bump_global | 300000 | 10 x 30000 | 202670802 | EC global p (N1, N2 fitted from the merged toys at levels 1, 2) vs the toy fraction of field maxima at u = 16.16, 11.45, 8.15 (p about 1e-3, 1e-2, 5e-2), m = 3, z = 2.394 | local p (half chi2_1) at the 1e-2 level, TF >= 3 required, must be rejected | about 0.3 core-hours |

Failed fits or non-finite fields count as exceedances (2026-12-14 denominator ruling (a)); a verdict also fails if
they exceed 1% of the items. Toy-count derivations are in the preregs ((z + z_beta) sigma <= tau at the smallest p).
Timing (login node, benchmark seeds): null_interference about 10-15 ms per item (both settings), peak RSS 36 MB;
bump_global about 4-5 ms per item, peak RSS 167 MB; pilot chunks run well over 15 s, so Slurm's MaxRSS applies.

Results (2026-12-17; merges complete, items 0 to N contiguous, first attempts only; preregistration sha256 in the run
worktrees equal to the committed files 412d0639e99791aa / 830feb919c40a9b0 (prefixes); verdict run with the frozen
`resonance_studies.py verdict` from the run worktrees on the merged counts, `$HUB/.hepstats/DOM-8/*.counts.json` and
`*.verdict.json`):
- null_interference **PASS**: all six comparisons hold (relative differences -0.021 to +0.085 against tau + z sigma
  0.158 to 0.362); chi2_1 control rejected (+0.965 against 0.250, requirement 0.329 met); 0 failed fits of 500000.
- bump_global **PASS**: N1 = 2.041, N2 = 0.326; the three levels hold (+0.092, -0.016, +0.029 against 0.354, 0.244,
  0.188); local-p control rejected (-0.967, trials factor 30.2, requirement 0.203 met); 0 non-finite fields.
- Gate-4 item "limits agree with toys": the studies show that the asymptotic p-values the tool offers (constant-ratio
  closed form; Euler-characteristic look-elsewhere) agree with brute-force toys by the R1 approximation rule, and that
  the shortcuts (chi2_1, uncorrected local p) are rejected. The limits on g are toy constructions (FC, CLs), so they
  agree with toys by construction; their coverage was not measured. If the gate needs a measured coverage of the
  limits, that is a new preregistration (Open issues).

## Batch runs
Module-list rule (approver item 7): the diff regenerates `core/stats/applicability_table.json` (every module whose
closure reaches `core/stats/applicability.py`, about 270, class 1), adds a tool contract (folder loaders, LATER_CONTRACTS
scanner), and changes `docs/capability-map.json` (routing tests), CHANGELOG, two references, the README and generated
inventories (whole-tree scanners). `modlist2.py` at FORK..HEAD gives 772 modules (`$HUB/.hepstats/DOM-8/modlist2.tsv`);
as DOM-4 and R3a, the list is ALL test modules: `$HUB/.hepstats/DOM-8/units-all.txt`, 874 modules (every
`tests/**/test_*.py` incl. the new `test_resonance_search`, absent at FORK; plus `docs:dev:cr-propagation:
test_workflow_check`; built by `$HUB/.hepstats/tmp/DOM-8/mklist.py`, a copy of DOM-4's), a superset of the modlist2
list except: `tests.adapters.test_batch_privacy` (own single-chunk campaigns, brief), the test modules of every
profile registered in `profiles/registry.json` (all profiles with tests are registered; modlist2 named the EIC
profile's five, the others are left out for the same reason: covered by the static campaigns' `profile-tests:<id>`
checks, user ruling 2026-12-07) and
`skills/hep-computing/assets/event-display/test_page.py` (a page helper with no test cases; reads no changed file).
`tests.core.test_intervals_studies` is in the list. Same list at FORK and HEAD; chunks of 32 balanced by
`tools/module_timings.json` (missing timings 10 s): 28 chunks, worst chunk about 603 s (x 2.1 = 1266 s, under
1:00:00), total about 14,672 s. Resources: S6 pilot (1 CPU, 2000 MB, 01:00:00); throttle 12 (units), 10 (studies);
exclude list by `add_exclude_wn11.sh`; `sinfo -R` at freezing (04:46Z): no drained CPU node. Reserved core-hours
(max): static 48 + 48, units 57 + 57, batch-privacy 3 + 3, studies 21 + 21 = 258 (share 2000).

Pilots (all COMPLETED, exit 0): static-fork 7 min 39 s and static-head2 6 min 59 s on hpa-wn05; batch-privacy 4 min
20 s and 4 min 13 s; units-fork c0000 64 s (hpa-wn18) and units-head2 c0000 34 s (hpa-wn05); null-interference c0000
166 s for 25000 items (6.6 ms per item, both settings) and bump-global c0000 56 s for 30000 items (1.9 ms per item),
both on hpa-wn05.

Full requests, sized from the pilots (phase-4 sizing rule):
- Units (fork and head2, c0001-c0027, same list, config and bundle as the pilots apart from the time limit), by the
  phase-4 sizing rule as clarified in brief-common on 2026-12-17 ("measured" = this package's own units runs): per
  module time = max(`$HUB/.hepstats/DOM-3/s10b/tmax.json`, the "Ran ... in" times of this package's units-fork and
  units-head2 c0000 pilots, `$HUB/.hepstats/DOM-8/ranlines.own.txt`, 32 modules); test_cli_input_fuzz_scripts_a and _b
  at least 181 s and 132 s; 30 s for the 36 modules with neither (none of them has an own measurement; the largest
  login-node time among them that is known, test_propagation_fit_dom4 at 58 s in DOM-4's record, is in chunk c0019,
  whose sum stays far from the worst); summed over the frozen 32-module slices (script
  `$HUB/.hepstats/DOM-8/size_units.py`, result `units-full.sizing2.json`). Worst chunk c0012, 2776 s
  (test_momentum_scale_fit 610 s, test_calibration_solver 600 s, test_design_search 331 s, test_nuisance_interpolation
  301 s, all from tmax.json); x 2.1 = 5830 s, above 5400 s, so the time limit is 02:00:00 (1.23 x the requirement).
  The next chunks: 2483, 2387, 2294 s; total 50,556 s. Memory stays 2000 MB; throttle 12; reserved max 114
  core-hours per side. The first full requests (units-fork-28, units-head2-30 at 02:30:00) were sized with the
  task-wide maxima of all `.hepstats/jobs` records (worst c0003 3458 s, driven by SEL-3's slow-node times for
  test_cli_input_fuzz and test_t12_runtime); they are superseded unsubmitted.
- Studies (c0001-c0009 each, the preregistered N: 10 chunks of 25000 and 10 of 30000 items with c0000): per chunk
  166 x 2.1 = 349 s and 56 x 2.1 = 118 s, so 01:00:00 is kept; 2000 MB (login-node peak RSS 36 MB and 167 MB);
  throttle 10; 21 core-hours each.
- Reserved core-hours now (max): static 48 + 48, units 114 + 114, batch-privacy 3 + 3, studies 21 + 21 = 372 (share
  2000).

| campaign | kind | commit | request | state |
|---|---|---|---|---|
| static-fork | full (check) | 1a2e365e2 | DOM-8-static-fork-2 | COMPLETED, compared, closed |
| units-fork | pilot (c0000) | 1a2e365e2 | DOM-8-units-fork-6 | COMPLETED, 32/32 OK |
| batch-privacy-fork | single chunk (own pilot) | 1a2e365e2 | DOM-8-batch-privacy-fork-10 | COMPLETED, OK, closed |
| static-head2 | full (check) | 0e0259d6d | DOM-8-static-head2-18 | COMPLETED, equal to FORK, closed |
| units-head2 | pilot (c0000) | 0e0259d6d | DOM-8-units-head2-20 | COMPLETED, 32/32 OK, equal to FORK |
| batch-privacy-head2 | single chunk (own pilot) | 0e0259d6d | DOM-8-batch-privacy-head2-22 | COMPLETED, OK, closed |
| null-interference | pilot (c0000) | ba3d5e19e | DOM-8-null-interference-14 | COMPLETED (counts not read) |
| bump-global | pilot (c0000) | ba3d5e19e | DOM-8-bump-global-16 | COMPLETED (counts not read) |
| units-fork | full (c0001-c0027), 02:00:00 | 1a2e365e2 | DOM-8-units-fork-32 (job 8512374) | COMPLETED 27/27, compared, closed (-28 superseded unsubmitted) |
| units-head2 | full (c0001-c0027), 02:00:00 | 0e0259d6d | DOM-8-units-head2-34 (job 8512699) | COMPLETED 27/27, equal to FORK except the new module (-30 superseded unsubmitted) |
| null-interference | full (c0001-c0009), 01:00:00 | ba3d5e19e | DOM-8-null-interference-24 (job 8511937) | COMPLETED 9/9 (159-196 s per chunk), verdict PASS |
| bump-global | full (c0001-c0009), 01:00:00 | ba3d5e19e | DOM-8-bump-global-26 (job 8512269) | COMPLETED 9/9 (56-74 s per chunk), verdict PASS |

Config hashes and bundles: `$HUB/.hepstats/jobs/DOM-8/requests.jsonl` and `resume.json`. Superseded: the plain block-5
requests (odd numbers 1-33, replaced by the add_exclude_wn11.sh freeze), units-fork-28 and units-head2-30 (resized,
unsubmitted), and static-head-4, units-head-8,
batch-privacy-head-12 (frozen at ba3d5e19e before the check_naming rename; their campaigns are closed unused). The
study campaigns stay at ba3d5e19e: the study script, preregistrations and tool are identical at 0e0259d6d.

## Step 9 and step 10 (2026-12-18)
Step-8 review (orchestrator's fresh-context reviewer, findings in `$HUB/.hepstats/tmp/review-dom8/findings.md`: 5
blocking, 8 should-fix, 8 notes; both verdicts recomputed PASS). Code commit 24f1c5c44; dispositions:
- B1 (limits agree with toys): user decision A4 #5 of 2026-12-18 (relayed by the orchestrator): a new preregistered
  study, `studies/DOM-8/interval_studies.prereg.json` (below), committed at 78dfd8ed0, before any run on its seeds.
- B2 (grade): the Capabilities row is split. `bumphunter`, `scan`, `interference-test` stay
  tested-in-declared-environment; `interference-interval` is demonstrated-on-synthetic-data until the B1 study passes.
- B3 (branch hull): `_branches` splits at every excluded g interval between neighbouring accepted grid values (and at
  unresolved values); unit test plus the reviewer's probe (hull2 input, FC). The probe now gives
  [[-0.5, 0.5], [4.0, 4.5]] around the excluded (0.586, 3.414).
- B4 (morph closure): `closure-point-available` (calibrate, exit 3) as in `syst_templates.py morph`; contract, table,
  matrix applicability row; test with two references (the reviewer's morph2 probe now exits 3).
- B5 (tests): 10 new tests, 29 in all, about 60 s on the login node.
  - FC oracle: nu linear in g at large counts. The inner end is at most 1.96 sigma_g + 0.3, the outer end at least
    1.96 sigma_g - 0.3, and the half step is exact.
  - CLs oracle: 2.24 sigma_g on both signs.
  - Unresolved CLs: incomplete.
  - Non-pass ledger items: grid-edge; fit-converged on the positivity bound (observed [0, 100, 100], exit 1, also
    interference-test); asymptotic-counts (interference-test and scan); grid-resolution; lee-domain; lee-toy-check
    (euler_characteristic.toy_check mocked to "fails"); toys-reach-observed (evidence checked).
  - kappa across 0.05: 0.040 and 0.064, against the hand formula.
- SF1: unresolved CLs rows have accepted None, are listed in `unresolved_g` and give incomplete (`cls-unresolved`). Both
  half-scans include g = 0, so the crossing is interpolated from g = 0.
- SF2: `--theta-gen` (plug-in only, required there, rejected otherwise). The generation point is reported (`generation`
  in interference-interval, `toys.generation` in interference-test). Conditional kinds generate at the conditional fit
  (model_spec generator).
- SF3: the CHANGELOG line was corrected in place (own unmerged line). It now gives the study results and the pending
  interval study.
- SF4: documented (docstring, command reference, guidance, contract exit 1 text) and tested. A minimum on the positivity
  bound is not handled as a boundary minimum.
- SF5: the asymptotic route is restricted to constant I/S. kappa and `interference_dominated` are reported only;
  non-constant shapes need toys (exit 3 without).
- SF6: `toys-given` is recorded not-checked with its reason on the constant-ratio asymptotic path.
- SF7, SF8: VALIDATION corrections appended (campaign commit wording; the sigma_rel formula of the null study, script
  versus prereg: 0.362/0.350, 0.249/0.216, 0.329/0.257; verdict unchanged; the open interval study).
- Notes: R_TOL marked [Proposal] (1); half-step outer bounds `allowed_branches_outer` (2); per-operation failure_states,
  exit 3 lists "applicability declaration missing" (3); resonance-searches.md headline conditions (k < 10,
  grid-resolution), closure statement replaced (4). Notes 5-8 need no action.
- mypy: three pre-existing annotation errors in the script fixed (dict annotations, r in h_min). The script is now
  mypy-clean.
- Studies (step 9 item 7): the code paths used by the first two studies (`q_at_zero`, `closed_form_p`, `scan_fields`,
  `_bind`, `regime` keys the starts use) are unchanged. Study script counts on prereg copies at non-study seeds (995:
  400 items null_interference; 996: 3000 items bump_global) before (34a74a5d6) and after the fixes are
  byte-identical.

Checks at 24f1c5c44 (login node, lrun where heavy):
- test_resonance_search 29 OK.
- Readers OK: test_applicability_contracts, test_capability_map, test_cli_robustness,
  test_reconstruction_old_recipes, test_reference_inventory, test_intervals_studies, test_validation_volumes,
  test_documented_output_claims, test_doc_consistency.
- Lint: ruff clean on core, contracts and the new files; mypy clean on the script.
- Generators and checkers: build_applicability_table --check, capability_map --check, tool_contract, skill_scripts
  --check, insert_interpreter_guard --check, check_layering, check_instruction_text, check_routing_static,
  check_wiring --since FORK, check_naming --base BASE: all pass. Reference inventory regenerated (then --check pass).

B1 study `interference_intervals` (prereg sha256 8db3b412997d8f6afa137cb2215e013c38e0647169a755b3fcd93c2c2cb510b3,
script sha256 96991dbd514e382d..., tool sha256 743d2c9053192038... = 24f1c5c44):
- FC coverage at g_true (CMB-2 pattern), 13 configurations, 95% CL, C_hat >= 0.935, N = 1500 each (z_{1-0.05/13} =
  2.665; binomial error <= 0.01 needs 476). Configurations: A (constant r = -0.6) and B (non-constant negative I), each
  with g_true = +-1 and theta_true in {-2, 0, +2} sigma (nuisance width 0.1, auxiliary value drawn); C (I = -5 S, no
  nuisance) at g_true = 1.35, 2.7 sigma_g below the positivity bound 1.518 (smallest expected count 6.8). Inner toys:
  1000, conditional-fluctuated-aux.
- Toy CLs of the tool against an independent brute-force CLs (own profile, own toys) at 8 points (A -0.6, 1.1, 1.3;
  B -0.7, 1.1, 1.3; C +-0.12), R1 agreement rule, z_{1-0.05/16} = 2.734, power to 10% of CLs: 64000 toys per ensemble
  and implementation (128 blocks of 500).
- Denominator ruling (a): failed fits, failed inner toys, positivity exclusion of g_true do not cover; a comparison
  with any failed toy does not agree. Seeds 202675201-202680156, disjoint (scan in the prereg). Disclosure: the
  reviewer's probes, step-9 smoke runs, timing at seeds 991100-991400 (timing and failure counters only), and the
  sizing pilot of the tool's CLs at seeds 997/998 on the study's observed data.
- Items 21548 in 270 chunks of 80. Estimate about 100 core-hours (login timing: FC 18.5 s per item for A and B, 5.5 s
  for C; CLs about 6 core-hours), under the 300 core-hour stop.

Disclosure, 2026-12-18 at about 13:00Z (item 7 of the approval file of DOM-8-interference-intervals-47): an approver
printed about 600 characters of `DOM-8/interference-intervals/chunks/c0000.json` while looking for the command line.
This exposed the pilot coverage counts of configuration A_gm1_tm2 (items 0-79). The approver did not use them. The
package agent has not read them; it read only sacct timing and memory of c0000. The full run (c0001-c0269) was
approved and submitted at about 13:20Z.

Script revision (open issue 8, option (a)): `interval_studies.py` renames `ND` to `NORMAL` and `new` to `updated`
(names only). The new sha256 is 1908de3610efe243...; it replaces 96991dbd514e382d.... The prereg gets a disclosed
`script_revision` field with the evidence:
- Both versions were run on a design copy at seeds 994100-994400 (25 items). Their run, derive and verdict outputs are
  byte-identical; only cmp was read.
- The study runs (-45, -47) and their verdict use the frozen script of 78dfd8ed0.
- On the login node at the revision: check_naming passes with no new findings, and test_coupled_backgrounds_m4 runs 5
  tests OK. static-head4 (full check, S6 check resources: 8 CPU, 16000 MB, 02:00:00) was frozen at the revision commit
  023846afa by block 5 and then add_exclude_wn11.sh: request DOM-8-static-head4-49 (the plain request -48 is
  superseded). units-head3-46 and interference-intervals-47 were approved and submitted at about 13:20Z.

Step-10 requests and the study pilot, frozen at 78dfd8ed0 (code identical to 24f1c5c44; study files added), each by
block 5 and then `add_exclude_wn11.sh`:

| campaign | kind | request | notes |
|---|---|---|---|
| static-head3 | full (check), S6 check resources (8 CPU, 16000 MB, 02:00:00) | DOM-8-static-head3-36 (approved) | -35 superseded |
| units-head3 | pilot c0000 (1 CPU, 2000 MB, 01:00:00, throttle 12) | DOM-8-units-head3-44 (-39 rejected, 1st, item 6: throttle 28; superseded) | same 874-module list and order as units-head2. -37 is superseded (plain). -38 is superseded too: written as kind full by mistake, never to be approved |
| batch-privacy-head3 | single chunk (own pilot) | DOM-8-batch-privacy-head3-43 (approved) | the whole-tree scanner outside the units list; -42 superseded |
| interference-intervals | study pilot c0000 (items 0-79, 1 CPU, 2000 MB, 01:00:00, throttle 10) | DOM-8-interference-intervals-45 (-41 rejected, 1st, item 6: throttle 50; superseded) | waits for the prereg approval; -40 superseded |

The units list:
- modlist2 (DOM-1's script) over FORK..HEAD at 78dfd8ed0 gives 768 modules (`$HUB/.hepstats/DOM-8/modlist2.head3.tsv`).
  All of them are in the 874-module list except the same exclusions as before: the five EIC profile tests, the
  event-display test_page and test_batch_privacy (own campaign).
- The list includes test_pyproject and test_coupled_backgrounds_m4 (JSON changed), the applicability.py importers, the
  whole-tree scanners and `docs.dev.cr-propagation.test_workflow_check`.
- Approver ruling 2026-12-18: -39 and -41 were rejected (the first rejection of each campaign) on item 6, because
  the throttle was left at the block-5 default. The configs were set to throttle 12 (units) and 10 (study) through
  add_exclude_wn11.sh with THROTTLE, checked by check-config and re-frozen with the bundles unchanged, as -44 and -45.
  The study pilot keeps 01:00:00 (c0000 is A_gm1_tm2: 80 x 18.5 s x 2.1 = 3108 s). If it times out, the route is a
  KIND=resubmit at 01:30:00. Every later full config of these campaigns needs the same throttle edit after block 5.
- The full units request is sized after the pilot by the 2026-12-18 ruling (own times replace tmax). The study full
  request is sized from the pilot's c0000 time.

Collection (2026-12-18 02:43Z). sacct: all COMPLETED, exit 0. NUL scans of records and outputs are clean.

| Request | Job | Node | Elapsed | MaxRSS | Result |
|---|---|---|---|---|---|
| static-head3-36 | 8516053 | hpa-wn12 | 7:47 | 1.9 GB | 30 pass, 2 skip, 1 fail. static-head2 had 31 pass, 2 skip. |
| batch-privacy-head3-43 | 8516642 | hpa-wn05 | 4:54 | 0.4 GB | test_batch_privacy 4 OK, equal to head2 |
| units-head3-44 (c0000) | 8517177 | hpa-wn05 | 0:41 | 76 MB | 32/32 OK; test counts equal to units-head2 c0000 module by module |
| interference-intervals-45 (c0000) | 8517270 | hpa-wn05 | 16:26 (986 s for 80 items) | 48 MB | outcomes not read |

The failing static check is `naming`, with two new findings in `studies/DOM-8/interval_studies.py`:
- `ND` at line 47 is not in the vocabulary.
- `new` at line 204 is a forbidden name.

The script was written after the step-9 check_naming run, so that run did not see it. This is an open question to the
orchestrator (Open issues 8).

Drain windows close at 03:47:25Z for hpa-wn12 (static-head3 ended 01:47:25Z) and at 04:22:39Z for hpa-wn05 (last end
02:22:39Z). At 02:43Z `sinfo -R` showed no CPU-node drain and `sacctmgr show event` showed no event for either node.

Full requests were written by the request helper from the existing freezes. No config or freeze step was re-run, and
the throttle stays 12 and 10.
- DOM-8-units-head3-46: c0001-c0027, 01:00:00. Sized by the 2026-12-18 ruling (`$HUB/.hepstats/DOM-8/size_units2.py`,
  `units-full3.sizing.json`):
  - Own times from units-fork, units-head2 and units-head3 (1780 "Ran" lines, all 874 modules) replace tmax.
  - The fuzz floors 181 s and 132 s apply.
  - test_resonance_search counts 60 s: the new 29-test file takes 59.4 s on the login node.
  - The worst chunk is c0004 at 733 s; x 2.1 gives 1540 s, under 3600 s.
- DOM-8-interference-intervals-47: c0001-c0269, 01:00:00, 541 max core-hours. c0000 (80 FC items of A_gm1_tm2) took
  986 s; x 2.1 gives 2071 s, under 3600 s.
  - FC chunks have the same per-item cost as c0000.
  - CLs chunks are estimated at about 750 s: 80 tool blocks at the batch/login ratio 0.67 times 14 s.

## Step 10 results (2026-12-18)

Requests -46, -47 and -49 COMPLETED (orchestrator 2026-12-18). sacct: 297 array tasks, 594 steps, all COMPLETED 0:0;
hpa-wn05 and hpa-wn19 only. Collection: units-head3 28 chunks, interference-intervals 270 chunks, static-head4 1
chunk; no retries, no NUL bytes, every result JSON parses, no font warnings in the logs.

| Campaign | Job | Nodes | Core-hours | Longest task | Max RSS | Result |
|---|---|---|---|---|---|---|
| units-head3-46 (c0001-c0027) | 8529265 | hpa-wn05 | 2.4 | 669 s (sized 733 s) | 0.6 GB | with c0000: 874/874 modules OK |
| interference-intervals-47 (c0001-c0269) | 8529929 | hpa-wn05 (261), hpa-wn19 (8) | 54.0 | 982 s | 47 MB | merged below |
| static-head4-49 | 8531211 | hpa-wn05 | 1.0 | 454 s | 2.5 GB | 31 pass, 2 skip, 0 fail |

- units-head3 against units-fork, module by module ("Ran N" and the last OK/FAILED line of each of 874 logs): the only
  difference is `tests.skills.hep_statistics.test_resonance_search` (FORK: 1 test, FAILED (errors=1), the import
  error of a module that does not exist at FORK; HEAD: 29 tests, OK). No module shows NO TESTS RAN in either campaign,
  so the known test_page entry does not occur here. Totals: FORK 873 OK, 1 failed; HEAD 874 OK.
- static-head4 against static-fork: 33 checks each, every check's status equal (31 pass, 2 skip). The `naming`
  failure of static-head3 is gone.
- interference_intervals study: 270 chunks, items 0-21548 contiguous, merged by summing the chunk results
  (`$HUB/.hepstats/DOM-8/interference-intervals.counts.json`). The verdict was computed by the frozen script of the
  run worktree (prereg sha256 8db3b412..., script sha256 96991dbd..., both checked before the run); the revised script
  (script_revision 1908de36...) gives a byte-identical verdict file
  (`$HUB/.hepstats/DOM-8/interference-intervals.verdict.json`).
  - Verdict by the preregistered rule: **insufficient-power**. All 13 coverage tests pass and all 8 comparisons agree,
    but the power bound of A_p130 is not met (power bound 0.00754 against 10 % of the mean CLs, 0.00716). No
    post-hoc change was made.
  - Disclosure (approval -47 item 7): the approver printed about 600 characters of c0000.json at about 13:00Z on
    2026-12-18, which exposed the pilot counts of A_gm1_tm2 (80 of its 1500 items). Those counts were not used for any
    decision; the rule and N were fixed before.
  - Grade: `interference-interval` stays demonstrated-on-synthetic-data; the capability-matrix row states the result.
    The gate-4 item "limits agree with toys" stays open (Open issues 3).

Drain windows: hpa-wn05 and hpa-wn19 close at 21:04:20Z (last end 19:04:20Z); static-head4 ended 14:47:15Z on
hpa-wn05, inside the same window. Not yet checked at the time of this entry (19:10Z).

Campaigns to close: static-fork, units-fork, batch-privacy-fork, static-head2, units-head2, batch-privacy-head2,
static-head3, batch-privacy-head3, units-head3, interference-intervals, static-head4 (null-interference and
bump-global are closed). Requests never submitted or superseded: -35, -37, -38, -40, -42, -48; rejected: -39, -41.

## Second step-8 review and step 9 (2026-12-18, evening)

Step-8 review of FORK..4f1167ae7 (orchestrator's fresh-context reviewer, `$HUB/.hepstats/tmp/review-dom8/findings.md`):
2 blocking, 8 should-fix, 12 notes. The reviewer recomputed the verdict exactly (N1). Dispositions:

- B1 (acceptance "limits agree with toys" not met, verdict insufficient-power): a USER decision (A6.1(1)); the
  orchestrator is asking the user. Both options are drafted so the decision can be applied at once:
  - (a) Accept the adjusted criterion: the coverage part (13 of 13 pass) and no detected CLs disagreement (8 of 8)
    stand, with the A_p130 power shortfall stated. `interference-interval` stays demonstrated-on-synthetic-data
    (the capability row already says so); the gate-4 item is closed as "accepted by the user with this grade".
    Edits needed: the record (Open issue 3) and one VALIDATION line appended; no code, no run.
  - (b) A new preregistration for A_p130 only, drafted (not committed, not approved) at
    `$HUB/.hepstats/DOM-8/interval_studies2.prereg.draft.json`:
    - 154 blocks of 500 toys per implementation (77000, 1.2 x 64000 rounded up to whole blocks). N needed at the
      observed p_sb and CLb is 70979, so the margin on N is 8 %. The expected power bound is 0.00688 against 0.00716.
    - Seeds 202682501-202683308, disjoint from every DOM-8 seed and from the other preregistrations on the hepstats
      refs.
    - Reference with the tool's code-4 nuisance response (S1), in a new script `interval_studies2.py`; the frozen
      `interval_studies.py` is not edited.
    - Same R1 rule (m = 8 kept, z = 2.734) and verdict rule for one comparison.
    - The disclosure states that the comparison was chosen after the outcome was known.
    - About 1 core-hour (4 chunks).
    - Before approval it needs: the script, its sha256 in the prereg, the code-4 reference timing, and a check on
      non-study seeds that the step-9 tool gives the same CLs counts as 24f1c5c44.
  - Status meanwhile: step 9 in progress; B1 awaiting user decision.
- B2 (prereg edited after approval, A9.6; orchestrator ruling: the earlier option (a) was wrong there):
  - `interval_studies.prereg.json` is restored to its 78dfd8ed0 bytes (sha256 8db3b412..., checked).
  - The revision record (the rename, the new script sha256 1908de36..., the byte-identical-output evidence) moved to
    the new file `studies/DOM-8/interval_studies.script_revision.json`.
  - Both study runs (-45, -47) and the verdict used the frozen files of 78dfd8ed0: the run-worktree prereg and script
    sha256 (8db3b412..., 96991dbd...) were checked before the verdict.
- S1 (code-4 nuisance response): the tool's normalization nuisances use HistFactory code 4 (`model_spec.py`); the
  study's toys and reference use 1 + 0.1 theta. The two agree at theta = 0 and +-1, are within 8e-4 between, and
  differ beyond (0.81 against 0.80 at theta = -2). The observed t_g therefore differ (A_p130 4.4008 against 4.4110).
  - Documented in the docstring, the command reference section 42 and `resonance-searches.md`.
  - VALIDATION correction appended. The verdict is unaffected.
  - The option-(b) draft uses the code-4 reference.
- S2 (CLs limits with non-monotonic CLs): new condition `cls-single-crossing` (warn). When a side of g = 0 has an
  accepted value beyond its first resolved exclusion, its single-crossing limit is set to null and listed in
  `cls_limits.not_reported`, with a note pointing to `allowed_branches`. The test uses the exact-symmetry case
  r = -2 on observed = b: branches {0} and {2}; upper_g is null, and lower_g is kept.
- S3: the CHANGELOG line (the package's own, unmerged) was corrected in place. It now states the study ran with
  verdict insufficient-power, plus the S2, N7 and code-4 points.
- S4: the capability-matrix row now reads "no disagreement ... detected at the preregistered bound (power not met
  for A_p130; the reference uses a linear nuisance response, the tool code 4)". The VALIDATION wording is corrected
  by an appended entry.
- S5: the A9.6 items were appended to VALIDATION for both DOM-8 sections:
  - INTERVALS: run commit 78dfd8ed0, config hash bcb022f5e420, bundle 159080053cd8, jobs 8517270 and 8529929.
  - RESONANCE: run commit ba3d5e19e, config hash and bundle per study.
  - Both: partition edr1-al9_short_serial, account ams, 1 CPU, 2000 MB, 01:00:00, throttle 10.
- S6 (7 surviving mutants): new test class `ExactCounts` (seeded exact counts, ties on purpose).
  - BumpHunter: exceedances recomputed from the same toys (65 of 300, 35 ties).
  - Scan: global count recomputed from `scan_fields` on the same toys, and local p = Phi_bar(sqrt q0) exactly.
  - Interference test: one discrete bin, where toys with n = 5 tie. The q is checked against the closed form; local
    counts are 70 and [160, 70]; global is 114 from the largest q (point b, not the first).
  - CLs threshold: alpha brackets CLs = 1/46 at relative 1e-6.
  - Near-constant ratio: relative 1e-8 is not constant, 1e-10 is constant.
  - The -r/2 start is present.
  - All 7 mutants were applied one at a time and each was killed: global-first, bh-gt, scan-2p, cls-shift (x 1.0001),
    rtol (1e-7), no-r2, it-gt.
- S7: the contract `asymptotic` text now reads "(constant r only)".
- S8:
  - Yields above MAX_YIELD = 1e12 (background, observed, and b + g^2 S + |g I| over g_range) are rejected with exit
    2. Before, 1e308 raised an uncaught ValueError (exit 1).
  - `log_poisson_tail` computes the BumpHunter window tails in log space where SciPy underflows. For [1, 500, 1] on
    b = 1, t = 2612.33 against a series oracle, with `ln_local_p` and a note that local_p underflows; the trials
    factor is computed in log space. Oracle against SciPy where finite: 1e-9.
- Also found while fixing S6: `_binomial` labelled a 68.27 % Clopper-Pearson interval `interval_95` (the default CL of
  `tail_estimation.clopper_pearson`). It is now 95 %, and tested. No study read this field. Recorded in the
  VALIDATION entry.
- N7 (cheap, done): each resolved CLs row carries `cls_mc_interval` (95 % Clopper-Pearson ends of CLs+b over those of
  CLb) and `mc_straddles_alpha`. The new condition `cls-mc-resolved` (warn) lists the g values where the range
  contains alpha. Contract, table and matrix applicability row are updated. With 100 toys, k_sb = 0 and CLb about
  0.47, the upper end is 0.044, so such a row is no longer an unflagged borderline exclusion.
- N8: the units-head3 comparison was saved:
  - `$HUB/.hepstats/DOM-8/units-compare3.txt` (the diff),
  - `units-fork.modules.txt` and `units-head3.modules.txt` (module, Ran N and last status line for all 874 modules).
- N9: the open issues are renumbered in order, and the "Independent review" section now holds both reviews.
- Checks on the login node, working tree of the step-9 code commit:
  - test_resonance_search: 36 OK in 82 s.
  - Generators and checkers pass: build_applicability_table --check, capability_map --check, tool_contract,
    skill_scripts --check, insert_interpreter_guard --check, check_layering, check_instruction_text,
    check_routing_static, check_wiring --since FORK, check_naming --base FORK. The reference inventory was
    regenerated, then --check passed.
  - ruff is clean on core, contracts and the two changed files. mypy reports no error in resonance_search.py; the 14
    it reports are in imported modules and are the same at 4f1167ae7.
  - Reader set (lrun, 25 modules, `$HUB/.hepstats/tmp/DOM-8/readers9b.list`): 379 tests OK (1 skipped), 639 s.
    Modules: test_resonance_search, test_applicability_contracts, test_capability_map, test_cli_robustness,
    test_cli_contract, test_reconstruction_old_recipes, test_reference_inventory, test_intervals_studies,
    test_validation_volumes, test_documented_output_claims, test_doc_consistency, test_tool_contract,
    test_reference_links, test_shipped_links, test_skill_scripts, test_coupled_backgrounds_m4, the three naming
    modules, test_python_compat, test_applicability_tools, test_core_stats_guide, test_reference_soft_budget,
    test_check_layering, test_routing_static.
- HEAD campaigns at the step-9 code commit 7208f3d24, each frozen by block 5 and then `add_exclude_wn11.sh` with
  THROTTLE=12. That helper also runs check-config and re-freezes. The plain block-5 requests -50 and -52 are
  superseded. units-fork stays the FORK side.

  | Campaign | Kind | Request | Config | Bundle | Resources | Notes |
  |---|---|---|---|---|---|---|
  | static-head5 | full | DOM-8-static-head5-51 | 22847ee7b060 | 4f596fdc1e74 | 8 CPU, 16000 MB, 02:00:00 | as static-head4; throttle 1 (one chunk) |
  | units-head4 | pilot (c0000) | DOM-8-units-head4-53 | 7543f0e3de0d | c098822a81e6 | 1 CPU, 2000 MB, 01:00:00 | see the list notes below |

  Both run on edr1-al9_short_serial and exclude hpa-wn06-09, wn23, wn24, wn10 and wn11.

  units-head4 list notes:
  - It holds all 874 test modules, the same set as units-all.txt and units-fork. test_batch_privacy runs on its own.
    No test module is new: the new tests are in test_resonance_search.
  - The race trio (test_g4sim_digi_packaging_scan, test_check_layering, test_constant_literals) is items 0-2, so it
    runs in c0000, the pilot chunk.
  - The list is `$HUB/.hepstats/DOM-8/units-all4.txt`, chunks of 32, throttle 12.
  - Sizing (`size_units4.py`, `units-head4.sizing.json`):
    - Own times from units-fork, units-head2 and units-head3 (2619 "Ran" lines, 873 modules) replace tmax.json, and
      tmax.json covers the rest.
    - The fuzz floors 181 s and 132 s apply.
    - test_resonance_search counts 90 s: 36 tests took 82 s on the login node.
    - c0000 sums to 69 s, x 2.1 = 145 s. The full run's worst chunk is c0004 at 753 s, x 2.1 = 1581 s, under
      01:00:00.
- N2-N6, N10-N12: no action (N2: no seed sharing found, recorded; N3: C_near_bound probes the bound weakly, stated
  in Open issues).

## Step 10 of the second review (2026-12-18/19)

- B1, user decision (2026-12-18, about 20:50Z, progress Notes): option (a). The adjusted criterion is accepted: "no
  disagreement detected at the preregistered bound; power short at A_p130". `interference-interval` stays
  demonstrated-on-synthetic-data, and no new study is run.
  - VALIDATION: one line was appended.
  - The draft `$HUB/.hepstats/DOM-8/interval_studies2.prereg.draft.json` is marked NOT PURSUED. It stays uncommitted
    and off the repository.
- Requests -51 and -53 were approved and COMPLETED (orchestrator):

  | Campaign | Job | Node | Elapsed | Max RSS | Result |
  |---|---|---|---|---|---|
  | static-head5-51 | 8545176 | hpa-wn20 | 10:47, end 23:02:33Z | 2.2 GB | 31 pass, 2 skip, 0 fail |
  | units-head4-53 (c0000) | 8545469 | hpa-wn05 | 4:25, end 23:08:48Z | 0.25 GB | 32/32 OK |

  - Scan: one chunk each, no retries, no NUL byte, no font warning, every JSON parses, sacct COMPLETED 0:0.
- static-head5 against static-fork: 33 checks each, every status equal.
- units-head4 c0000 against units-fork, module by module (Ran N and status): 32 modules, no difference
  (`$HUB/.hepstats/DOM-8/units-compare4-c0000.txt`, `units-head4-c0000.modules.txt`).
  - The race trio ran together in c0000, all OK: test_check_layering 28 tests, test_g4sim_digi_packaging_scan 3,
    test_constant_literals 3.
  - test_check_layering took 196 s here, against 6-7 s in the earlier own campaigns. It is now that module's own
    time.
- Drain windows: hpa-wn20 closes 01:02:33Z and hpa-wn05 closes 01:08:48Z on 2026-12-19. Both were still open at
  this entry (23:15Z), so they are not checked yet.
- Full request: DOM-8-units-head4-54, c0001-c0027. Written by `b5_request_part.sh` with KIND=full from the existing
  freeze: config 7543f0e3de0d, bundle c098822a81e6, 1 CPU, 2000 MB, 01:00:00, throttle 12, max 57 core-hours.
  Block 5's config and freeze steps were not re-run.
  - Sizing: `size_units4.py`, `units-head4.full.sizing.json`, 2651 "Ran" lines including c0000.
    - Own times (now including c0000's) replace tmax.json, and the fuzz floors apply.
    - The worst chunk is c0004 at 753 s; x 2.1 gives 1581 s. The frozen 01:00:00 holds.
    - c0000 itself would now sum to 260 s.

- units-head4 full: DOM-8-units-head4-54 was approved and COMPLETED (orchestrator).
  - Job 8546071: 27/27 COMPLETED 0:0 on hpa-wn05 (16 chunks), wn16 (3), wn18 (4), wn20 (2) and wn22 (2). The last
    end was 23:42:59Z and the longest chunk took 1012 s (sized at 1581 s).
  - Scan of all 28 chunks (with c0000): no retries, no NUL byte, no font warning, every JSON parses, and every one of
    the 874 module logs has its "Ran" line.
  - units-head4 against units-fork, module by module (Ran N and last status line, all 874 modules): the only
    difference is `tests.skills.hep_statistics.test_resonance_search`. At FORK it has 1 test, FAILED (errors=1), the
    import error of a module that does not exist there; at HEAD it has 36 tests, OK.
  - No module shows NO TESTS RAN on either side. The race trio passed in c0000.
  - Totals: HEAD 874 OK; FORK 873 OK and 1 failed.
  - Output: `$HUB/.hepstats/DOM-8/units-compare4.txt` and `units-head4.modules.txt`.
- Drain windows: hpa-wn20 closes 01:02:33Z (static-head5) and hpa-wn05 01:08:48Z (c0000) on 2026-12-19. The full
  run's windows close at 01:42:59Z (wn05, wn16, wn18, wn20, wn22).
  - At 23:45Z, `sinfo -R` listed no hpa node, and `sacctmgr show event` since 2026-12-18 12:00Z for wn05, wn16, wn18,
    wn19, wn20 and wn22 showed no event. That covers the approver's condition on wn05 for c0000 so far.
  - The windows were still open at that time; the orchestrator rechecks at merge time.
- Campaigns to close:
  - static-fork, units-fork, batch-privacy-fork;
  - static-head2, units-head2, batch-privacy-head2;
  - static-head3, batch-privacy-head3, units-head3, static-head4, static-head5, units-head4;
  - interference-intervals (null-interference and bump-global are closed).
  - Run worktrees: run-DOM-8-* of those campaigns.
  - Requests superseded, rejected or never submitted: -35, -37, -38, -39 (rejected), -40, -41 (rejected), -42, -48,
    -50, -52.

## Independent review
1. First step-8 review (2026-12-18, of FORK..34a74a5d6; orchestrator's fresh-context reviewer): 5 blocking, 8
   should-fix, 8 notes; both first study verdicts recomputed PASS. Dispositions are in "Step 9 and step 10".
2. Second step-8 review (2026-12-18, of FORK..4f1167ae7): 2 blocking, 8 should-fix, 12 notes; the interference_intervals
   verdict recomputed exactly. Dispositions are in "Second step-8 review and step 9". B1 is a user decision.

## Open issues
1. Merge collisions: command-reference section number 42 and the README counts (twenty-five references,
   sixty-seven helpers) are set at merge.
2. Both first preregistered studies ran and PASS. The CHANGELOG line was corrected in place at step 9 (SF3) and again
   at the second step 9 (S3).
3. "Limits agree with toys" (gate-4 item): user decision A4 #5 of 2026-12-18. The interference_intervals study
   (preregistered at 78dfd8ed0) ran in full and its preregistered verdict is insufficient-power: coverage passes in all
   13 configurations and no CLs disagreement is detected in 8 comparisons, but the A_p130 power bound (0.00754)
   exceeds 10 % of its mean CLs (0.00716). `interference-interval` stays demonstrated-on-synthetic-data. Second
   review B1, decided by the user on 2026-12-18 at about 20:50Z (progress Notes): option (a). The adjusted criterion
   "no disagreement detected at the preregistered bound; power short at A_p130" is accepted with this grade, and no
   new study is run. The option-(b) draft is marked not pursued; it was never committed.
4. The morphing closure L1 <= 0.05 and R_TOL are `[Proposal]` thresholds. kappa <= 0.05 is now a reported flag only
   (no p-value is read from it).
5. Not studied (stated in the prereg reading): CLs exclusion coverage, plug-in ensemble coverage, and a nuisance
   shift that moves the positivity bound (declared at nominal nuisances) across g_true.
   C_near_bound lies 2.7 sigma_g below the positivity bound, so it probes the bound weakly (review N3).
6. No SKILL.md task-to-tool row was added (SKILL.md size budget); the tool is reachable from the README script list,
   `skill-scripts.md` and the command-reference hub.
7. Record updates after the HEAD campaigns' commit touch only this file under docs/dev.
8. (Resolved.) static-head3 `naming` failed on two names in the study script `interval_studies.py`. The orchestrator
   chose option (a): the runs stay at 78dfd8ed0 and the names were fixed in 023846afa. The second review (B2) found
   that recording the revision inside the prereg broke A9.6; the prereg is restored to its approved bytes, and the
   revision record is `interval_studies.script_revision.json`.
