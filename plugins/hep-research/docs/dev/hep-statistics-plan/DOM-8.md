# DOM-8 Resonance searches

- Spec: Part B §6.8 DOM-8 (phase 4), with §3.5 (Davies problem), §3.7 (expected-yield positivity), R1 (approximation
  and agreement rules), R2 (negative controls); depends on INF-1 (intervals), TST-5 (Euler characteristic), MOD-2
  (morphing), MOD-3 (model-spec cards)
- Branch / FORK: hepstats/dom-8 / 1a2e365e2be95591768395e29ae125285a10d19e (integration after the DOM-4 merge)
- Status: code, tests and two preregistrations committed; preregistrations returned for approval (A4 #5); static
  and pilot campaigns prepared (WAITING_JOBS); no study run on its seeds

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
- Full checks: pending (Batch runs).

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

## Batch runs
Module-list rule (approver item 7): the diff regenerates `core/stats/applicability_table.json` (every module whose
closure reaches `core/stats/applicability.py`, about 270, class 1), adds a tool contract (folder loaders, LATER_CONTRACTS
scanner), and changes `docs/capability-map.json` (routing tests), CHANGELOG, two references, the README and generated
inventories (whole-tree scanners). `modlist2.py` at FORK..HEAD gives 772 modules (`$HUB/.hepstats/DOM-8/modlist2.tsv`);
as DOM-4 and R3a, the list is ALL test modules: `$HUB/.hepstats/DOM-8/units-all.txt`, 874 modules (every
`tests/**/test_*.py` incl. the new `test_resonance_search`, absent at FORK; plus `docs:dev:cr-propagation:
test_workflow_check`; built by `$HUB/.hepstats/tmp/DOM-8/mklist.py`, a copy of DOM-4's), a superset of the modlist2
list except: `tests.adapters.test_batch_privacy` (own single-chunk campaigns, brief), the registered EIC profile's
five test modules (covered by the static campaigns' `profile-tests:<id>` checks, user ruling 2026-12-07) and
`skills/hep-computing/assets/event-display/test_page.py` (a page helper with no test cases; reads no changed file).
`tests.core.test_intervals_studies` is in the list. Same list at FORK and HEAD; chunks of 32 balanced by
`tools/module_timings.json` (missing timings 10 s): 28 chunks, worst chunk about 603 s (x 2.1 = 1266 s, under
1:00:00), total about 14,672 s. Resources: S6 pilot (1 CPU, 2000 MB, 01:00:00); throttle 12 (units), 10 (studies);
exclude list by `add_exclude_wn11.sh`; `sinfo -R` at freezing (04:46Z): no drained CPU node. Reserved core-hours
(max): static 48 + 48, units 57 + 57, batch-privacy 3 + 3, studies 21 + 21 = 258 (share 2000).

The study pilots must not be submitted before the preregistrations are approved.

| campaign | kind | commit | request | state |
|---|---|---|---|---|
| static-fork | full (check) | 1a2e365e2 | DOM-8-static-fork-2 | prepared |
| units-fork | pilot (c0000) | 1a2e365e2 | DOM-8-units-fork-6 | prepared |
| batch-privacy-fork | single chunk (own pilot) | 1a2e365e2 | DOM-8-batch-privacy-fork-10 | prepared |
| static-head2 | full (check) | 0e0259d6d | DOM-8-static-head2-18 | prepared |
| units-head2 | pilot (c0000) | 0e0259d6d | DOM-8-units-head2-20 | prepared |
| batch-privacy-head2 | single chunk (own pilot) | 0e0259d6d | DOM-8-batch-privacy-head2-22 | prepared |
| null-interference | pilot (c0000) | ba3d5e19e | DOM-8-null-interference-14 | prepared, submit after prereg approval |
| bump-global | pilot (c0000) | ba3d5e19e | DOM-8-bump-global-16 | prepared, submit after prereg approval |

Config hashes and bundles: `$HUB/.hepstats/jobs/DOM-8/requests.jsonl` and `resume.json`. Superseded: the plain block-5
requests (odd numbers 1-15, replaced by the add_exclude_wn11.sh freeze), and static-head-4, units-head-8,
batch-privacy-head-12 (frozen at ba3d5e19e before the check_naming rename; their campaigns are closed unused). The
study campaigns stay at ba3d5e19e: the study script, preregistrations and tool are identical at 0e0259d6d.

## Independent review

## Open issues
1. Merge collisions: command-reference section number 42 and the README counts (twenty-five references,
   sixty-seven helpers) are set at merge.
2. Preregistrations `null_interference` and `bump_global` await approval (A4 #5); the study pilots wait for it.
3. "Limits agree with toys": interpreted as above (the limits are toy-based; the asymptotic null is studied). A
   coverage study of `interference-interval` (FC and CLs, both signs, constant and non-constant r) could be added as a
   later preregistration if wanted.
4. kappa <= 0.05 for interference dominance and the morphing closure L1 <= 0.05 are `[Proposal]` thresholds.
5. No SKILL.md task-to-tool row was added (SKILL.md size budget); the tool is reachable from the README script list,
   `skill-scripts.md` and the command-reference hub.
6. Record updates after the HEAD campaigns' commit touch only this file under docs/dev.
