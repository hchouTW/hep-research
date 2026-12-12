# SEL-5 Systematic uncertainties from cut variations

- Spec: Part B §6.6 SEL-5 (`cutflow_stats.py variation`); A5.2 row 3.2, P1, goals C; dependencies R10b, TST-2, UNC-2
  (merged); coordination hep-measurement (`systematics.md`)
- Branch / FORK: hepstats/sel-5 / aa2455991ea60a27bce8a5ca19b59a936102668f (hepstats/integration)
- Status: done, ready for integration (step 10 complete; reviews r1-r5 handled)

## Current state check
- Search commands (worktree at FORK): `git grep -n -i 'barlow\|subset test\|sigma_sub\|cut variation'` (minus
  release manifests and records); `grep -n 'Barlow\|subset\|sigma_diff' skills/hep-measurement/references/systematics.md`;
  read `skills/hep-measurement/scripts/check_systematic_variations.py`, `skills/hep-statistics/scripts/cutflow_stats.py`
  (SEL-2), `contracts/tool_contracts/cutflow_stats.json`, `core/stats/poisson_bootstrap.py` (UNC-2),
  `docs/dev/hep-statistics-plan/R10a-design.md` §7 (SEL-5 row) and the SEL-2, SEL-6, UNC-2 records.
- Existing implementations found:
  - `skills/hep-measurement/references/systematics.md:37-51` "Is a variation's shift significant?": Barlow's
    subset/superset approximation written `sigma_diff^2 ~ |sigma_var^2 - sigma_nom^2|` (with the absolute value), the
    paired bootstrap for the simulation, Barlow's rule that a shift within statistics is not added, Var = N_removed for
    raw nested yields. As the spec says.
  - `check_systematic_variations.py`: per-histogram normalization pull and shape chi2 of Up/Down variations with
    given difference variances (`up_diff_sumw2`) or `--independent`; no subset structure, no preconditions, no scan
    trend. As the spec says.
  - `cutflow_stats.py` (SEL-2): `efficiency`, `efficiency-toys`, `efficiency-bootstrap` only; `SampleModel.product`
    gives the cross-step products C_ab (nested: sumw2 of the later step; event table; declared disjoint children).
  - `core/stats/poisson_bootstrap.py` (UNC-2): importable `normalize_scheme`, `event_hash`, `bootstrap_sums`,
    `scheme_digest`; the exact bootstrap covariance of sums is sum_e a_e b_e.
  - `likelihood_limits.py`, `datacard_card.py`: Barlow-Beeston (MC statistics), unrelated.
- Differences from the spec's "Current state": none.

## Scope
As specified, as two subcommands of `cutflow_stats.py`:
- `variation`: Barlow's subset test (data part, and the simulation part when the correction changes with the cut),
  ordinary difference error for disjoint selections, the UNC-2 correlation for overlaps, one trend test over a scan,
  the listing decision with reasons in the ledger, the preconditions with their route.
- `variation-bootstrap`: the route target, from Poisson-bootstrap replicas (given, UNC-2 weights) or computed from the
  `cutflow/1` event tables with the UNC-2 weights.
- Two input forms: a results document (any estimator's results with errors; the general case) and a `cutflow/1`
  document (efficiency-corrected yields W_k / E_k of a data sample with an mc sample's cumulative efficiency; the
  R10a §7 consumer row "nested variants (subset relation), per-variant yields; partial overlaps need events"). Raw
  yields of nested selections are not one quantity: `--cutflow` without `--mc-sample` is rejected.
- hep-measurement handoff: `systematics.md` gets an appended link paragraph (pre-approved Q4). Changing its existing
  formula line (absolute value) is not an append: asked under Open issues (A4 #2), not done.
- Not in scope: which sources enter the budget and the variation ranges (hep-measurement); binned per-bin variations
  from `cutflow/1` (rejected; give per-bin results as a results document).

## Design
Files: `skills/hep-statistics/scripts/cutflow_stats.py` (new section "cut variations (SEL-5)", two runners and
parsers; `_check` tolerates parsers without `--cl`; docstring paragraphs appended; the first docstring paragraph, the
existing parsers and runners unchanged); `contracts/tool_contracts/cutflow_stats.json` (two operations appended; no
schema, vocabulary or version change); `core/stats/applicability_table.json` (regenerated, 220 lines added, none
removed); `tests/skills/hep_statistics/test_cutflow_variation.py` (new); study
`docs/dev/hep-statistics-plan/studies/SEL-5/variation_null.{prereg.json,py}` (new). Appends: CHANGELOG,
`cutflow-statistics.md` (Contents item 9, section "Cut variations"), `core-stats-commands.md` (Contents 37, section at
the end), `docs/capability-matrix.md` (one row after SEL-6's, two applicability rows at the end),
`docs/capability-map.json` (`SEL-5` after `SEL-3` in `measurement-design`; fits-and-limits is where MOD-* append),
hep-measurement `systematics.md` (one paragraph, Q4). Generated: `docs/capability-map.md`, `docs/reference-inventory.*`,
`tools/skill_scripts.json`. No new script (README counts and test registries unchanged; `test_cli_robustness`
already covers `cutflow_stats.py`), no SKILL.md or guide change (no ROUTES entry needed).

Interfaces:
- Results document: `estimator {kind: maximum-likelihood|least-squares|counting|other, efficient}`, `mc_correction`
  (`none`, `fixed`, `changes-with-cut`; required, no default), `complement_independent` (required), optional `nested`
  with `tighter` (`higher`|`lower`) for a one-sided cut scan (relations from the cut values; a contradicting declared
  relation is rejected), `nominal`, `variations [{name, cut, value, sigma, mc_sigma, events, relation, correlation,
  mc_correlation, physics_reason}]`, optional `bootstrap {scheme, first_replica, replicas, mc_replicas, chain}`.
- `cutflow/1`: `--cutflow --sample DATA --mc-sample MC --nominal STEP --varied S1,S2 [--cut-value STEP=V]`; x_k =
  W_k / E_k, sigma = sqrt(sumw2_k) / E_k, mc_sigma = x_k sd(E_k) / E_k (SEL-2's delta method); relations from the
  tree (descendant: subset), overlaps from C_ab (rho = C_ab / sqrt(S_a S_b), the UNC-2 limit for sums) and the
  cumulative-efficiency covariance.

Declared rules:
- Difference tests: nested sigma_diff^2 = (sigma_sub^2 - sigma_full^2) + (mc_sub^2 - mc_full^2 when the correction
  changes with the cut); disjoint sigma_1^2 + sigma_2^2; overlap sigma_1^2 + sigma_2^2 - 2 rho sigma_1 sigma_2; z,
  two-sided normal p. A non-positive part leaves the test null with its reason (never an absolute value).
- Trend (three or more results with distinct cut values and all pairwise covariances): GLS x = a + b (c - c_nom), V
  from the subset structure (nested: the looser selection's variance; disjoint 0; overlap rho sigma sigma), data plus
  simulation part; z = b / sigma_b; chi2 and ndf reported. Not positive definite: unavailable with the reason.
- Decision: decisive test = trend (scan), difference test (one variation), Bonferroni over the differences otherwise
  (`trend-available` warns: conservative). Listed as systematic: decisive test below the level, or a
  `physics_reason`; reasons in `decision` and in the `systematic-listing` ledger evidence.
- Bootstrap: Var(x_v - x_nom) and V from paired replicas (data replicas plus simulation replicas when the correction
  changes with the cut); replicas with an undefined result are dropped from every result (warned). Cutflow event
  tables: UNC-2 single-analysis scheme with `--seed`, namespaces `cutflow-variation-data` and
  `cutflow-variation-simulation` (independent weights for the two samples).

Applicability conditions (contract `cutflow_stats.json`):

| Operation | Method | Conditions (on_fail; threshold) |
|---|---|---|
| variation | barlow-subset-variation | `estimator-efficient` (route), `complement-independent` (route), `subset-error-larger` (route; > 0, not a proposal, not overridable), `overlap-correlation-given` (route), `large-sample` (warn; >= 10 [Proposal], overridable; min over subset and complement event counts, not checked when not given), `simulation-correction-treated` (warn when `fixed`), `trend-available` (warn), `shift-consistent-with-statistics` (warn; decisive p >= 0.05 [Proposal], overridable: the significance level), `systematic-listing` (warn, record of the listing reasons) |
| variation-bootstrap | poisson-bootstrap-variation | `bootstrap-replicates` (warn; >= 1000 [Proposal]), `replicas-defined` (warn; undefined fraction <= 0), `large-sample`, `trend-available`, `shift-consistent-with-statistics`, `systematic-listing` |

Shared conditions: davies, ensemble-consistency, flip-flopping not applicable (reasons in the contract). Every new
numeric threshold is a contract threshold marked proposal (orchestrator note); `MAX_POINTS` = 200 is an input-size cap
(like SEL-2's `MAX_TOYS`), not a statistical threshold.

Test plan (§7.1): oracles (subset formula, superset orientation, exact variance of a Gaussian mean, disjoint and
overlap forms, the simulation part, GLS against a direct matrix computation, cutflow efficiency-corrected yields and
the multinomial efficiency variance, bootstrap against the subset formula within 12%, overlap rho from the event
table); coverage (the study below); negatives (each precondition routes; the subset rule cannot be overridden; 11
rejected documents; weighted cutflow routes; overlap without event tables incomplete; replica-input checks); ledger
(result artifact, `validate_artifact`, `publication_gate` see the warned significance and the method switch);
metamorphic (scale and translation of values and cuts, reordering of variations, swapping nominal and variation).

Study (A9.6 tier decision at step 5: study, one chunk; a toy study is job class): `variation_null.prereg.json`
(committed 1b6e98a0f before any run on its stream; code path frozen at 9bfeabec4): U1 Barlow half-subset, U2 scan
trend, U3 efficiency-corrected counting with the simulation part; uniformity at q = 0.01, 0.05, 0.10, 0.50 by the R1
approximation rule (tau 0.10 relative [Proposal], m = 12, alpha 0.05, beta 0.2; 140000 toys from N >= 136036);
negative control sqrt(sigma_1^2 + sigma_2^2) (predicted P(p <= 0.05) = 0.00069, requirement met with margin 0.049 vs
0.0085); injected biases P1 (trend) and P2 (Barlow), detection rate >= 0.80 [Proposal] (predicted 0.980 and 0.95 under the
normal approximation; the prereg's "about 0.99" for P1 is corrected here, review r1 N1; the criterion is unaffected). Seed
202655001, one stream, scanned disjoint from every prereg on all 60 hepstats/* branches
(`$HUB/.hepstats/SEL-5/seedcheck.py`). Timing micro-benchmark seed 999 only (disclosed). The third acceptance clause
(sigma_sub < sigma_full switched with `action: method-switched`) is the committed test
`Preconditions.test_subset_error_smaller_switches_to_the_poisson_bootstrap`.

Study code path (must not change after 1b6e98a0f): `variation_set_from_document`, `_point`, `_number`,
`_relation_pairs`, `VariationSet` (covariance, part_cov, nested_excess, pair), `_test_pairs`, `difference_tests`,
`_trend`, `trend_fit`.

## Verification
- Baseline: login node at FORK (lrun): test_cutflow_stats, test_metamorphic, test_reconstruction_old_recipes,
  test_applicability_contracts, test_poisson_bootstrap: 149 OK (`$HUB/.hepstats/SEL-5/baseline/units-local.txt`).
  Static and targeted-modules campaigns at FORK prepared with the HEAD side (Batch runs); results pending.
- Tests (login node, lrun, Python 3.13, OMP_NUM_THREADS=1) at 1b6e98a0f: `tests.skills.hep_statistics.test_cutflow_variation`
  25 OK, 7.0 s test time (21 s wall with imports and lrun). First run: all passed, no test or threshold edited.
- Related modules at 9bfeabec4's tree: test_cutflow_stats, test_applicability_contracts (after adding the
  capability-matrix applicability rows: the first run before them failed T14 `test_the_first_ten_declarations_are_listed`
  as expected), test_reconstruction_old_recipes, test_metamorphic, test_core_stats_guide, test_properties: OK.
- Existing subcommands unchanged: the FORK `cutflow_stats.py` (temporary copy beside the script, deleted) and HEAD give
  byte-identical stdout and exit codes for `efficiency` (wilson, jeffreys), `efficiency-bootstrap --n-boot 300` on
  `skills/hep-measurement/assets/cutflow.synthetic.json` and for a missing file; `--help` differs only in the program
  name.
- Step-7 tool checks at 9bfeabec4/00ff6af5b: `contracts/tool_contract.py` on cutflow_stats.json pass;
  build_applicability_table, skill_scripts, capability_map, reference_inventory `--check` pass;
  insert_interpreter_guard `--check`, check_layering, check_instruction_text, measure_entrypoints `--no-cli`,
  check_routing_static, check_wiring `--since FORK` pass; `check_naming --base FORK` pass (no new finding; test file
  and CLI flags included). CHANGELOG +19/-0 (append-only); sci-fixes untouched.
- Targeted modules (brief rule): `$HUB/.hepstats/T2/modlist2.py` (copied to `$HUB/.hepstats/SEL-5/`), FORK..1b6e98a0f,
  fixed list `$HUB/.hepstats/T2/fixed.list`: 737 modules (`modlist2.tsv`; class 2 includes the closures of
  `contracts/design.py` (Registry loads every tool contract) and of `core/stats/applicability.py` (table regenerated),
  `tests.core.test_intervals_studies` and the poisson_bootstrap modules), plus the all-edge closure
  (`$HUB/.hepstats/SEL-6/closure_all.py`, targets: the changed .py and the 50 reader .py of `modlist2.readers.tsv`)
  which adds 98 (35 tests, e.g. test_stats_covariance, test_build_covariance, test_status; 63 registered-profile
  tests). Union 835; `tests.adapters.test_batch_privacy` runs alone (privacy campaigns): units list 834
  (`units.mods`). Excluded 78 (`excl.final`): registered-profile tests (static campaigns' profile-tests check, ruling
  2026-12-07) and "no edge"; every excluded module grepped for the changed names and stems (no hit) and for
  sys.path.insert / import_module / run_path / spec_from_file_location / run_module (37 hits, all plain
  `sys.path.insert` of the plugin root or a script folder, no literal dynamic import; traced in `excl_dyn_trace.txt`;
  the three hep-statistics script-folder users, test_eft_scan, test_periodicity_scan, test_sweighted_fit, import no
  changed module).
- Full checks (step 7), FORK aa2455991 against HEAD 0d9f31a19:
  - Static: the same outcome for all 32 checks.
  - Privacy: the same single failure at both.
  - Units: 834 modules, 833 with the same outcome. The one difference is the new `test_cutflow_variation`: import
    error at FORK, 34 OK at HEAD.
  - Not OK at both, with the same failing test: test_python_api, test_check_packaging_size (README size drift, 70.5
    against 70.6 MB), test_run_all_checks (modules without a timing, 101 against 102: the new module), test_published_sets
    and event-display test_page (no tests ran).
  - Comparison file `$HUB/.hepstats/SEL-5/units-compare.json`.
  - Scans: NUL-free, no font error, no timeout. The only "truncation" flag is event-display test_page, which prints no
    unittest summary at both commits.
  - Nodes: hpa-wn14 and hpa-wn15 only, neither drained since 2026-12-12T00:00. The pilots' 2-h windows closed with no
    drain. The fulls' window closes 13:24:52Z (last chunk end 11:24:52Z): to be rechecked before final.
- Study verdict pass (see Batch runs; VALIDATION HEPSTATS-SEL5-CUT-VARIATIONS).

## Independent review
- r1 (orchestrator step 8, `$HUB/.hepstats/tmp/review-SEL-5-r1/review-r1.md`): ACCEPT-CONDITIONAL, no B findings.
  Fixed in the r1 fix commit (each with a regression test in class `ReviewR1` of `test_cutflow_variation.py`):
  - C1: undefined simulation replicas are now counted (`bootstrap.dropped_undefined`, `used_simulation`) and enter
    `replicas-defined` (the larger of the data and simulation undefined fractions; warned).
  - C2: `mc_replicas` (and `replicas`) are documented as RESULT values recomputed per replica (reference, contract
    input constraint, error text); new condition `replicas-are-results` (reject when a replica mean lies more than
    5 [Proposal] replica standard deviations from its result: replicas of a correction factor are caught when their scale differs
    that much from the result; ratio-to-nominal replicas of an O(1) result, or efficiency replicas of a result near
    that efficiency, pass, review r2 N10).
  - C3: an override of the level of `shift-consistent-with-statistics` outside (0, 1) is rejected (exit 2).
  - C4: done (see Open issues: orchestrator decision, A4 #2 option a).
  - N1: corrected in Design (P1 predicted 0.980). N3: declared disjoint children now get relation `disjoint`.
  - N6 not changed: its reason text is inside `difference_tests`, which is on the frozen study code path; routing
    disjoint and overlap comparisons on the efficiency/complement preconditions is conservative (kept). N2, N4, N5,
    N7, N8: notes, no change.
  - Study path identity: `$HUB/.hepstats/SEL-5/study_closure_diff.py` (AST dump of every module-level definition
    reachable by name from the study's entry points, 21 names) gives no change between 1b6e98a0f and the fix commit;
    the study script, prereg and `core/stats/toy_ensemble.py` are unchanged. SEL-5-variation-null-14 stays frozen at
    1b6e98a0f.

- r2 (focused, `$HUB/.hepstats/tmp/review-SEL-5-r2/review-r2.md`): ACCEPT-CONDITIONAL, no B findings. Fixed (tests
  in `ReviewR1`/`ReviewR2`): C5 CHANGELOG bullet extended (systematics.md rewrite, replicas-are-results, level guard);
  C6 new condition `replicas-centring-checkable` (>= 10 replicas [Proposal], warn): below it `replicas-are-results`
  is not-checked (false rejections at B = 2, 3 measured by the reviewer), and its message no longer asserts the input
  is wrong; N12 level guard before any route; N11 `replicas-defined` evidence is the number (counts in the bootstrap
  block); N9 and N13 systematics.md wording ("of the same quantity", raw yields) and wrapping; N14 exit-2 meanings and
  the `bootstrap` output declared; N10 record wording. Study path AST identity re-verified at the fix commit.

- r3 (focused, `$HUB/.hepstats/tmp/review-SEL-5-r3/review-r3.md`): ACCEPT-CONDITIONAL, no B findings. Fixed (tests in
  `ReviewR3`): C7 (regression of the C6 fix) the 10-replica rule applies per part, so a short simulation set no
  longer skips the data check (probe: 1000 efficiency replicas as data with 5 or 9 simulation replicas exits 2 again);
  only the short part is not checked (`bootstrap.centring_not_checked`) and the warning names it; N16
  `bootstrap-replicates` warns on the smaller of the data and simulation counts; N17 a negative override of
  `replicas-centring-checkable` is rejected; N18 systematics.md reflow and "end of this paragraph"; N15 the skipped
  part is named in the centring warning and in the bootstrap block. Study path AST identity re-verified.

## Step 0 default tools
Not applicable (R4 only).

## Test timings and optional modules
- New module `tests.skills.hep_statistics.test_cutflow_variation`: 7 s test time, 21 s wall (fast tier). SciPy and
  NumPy needed (skips without); no pyhf or ROOT.
- Chunking: per-module MAX table `$HUB/.hepstats/SEL-5/tmax.json` (`tmax_build.py`: approver-SEL-3c, -SEL-2b,
  -SEL-3d, -UNC-2-final tmax.json, approver-multi-0611/tmax_corrected.json, approver-SEL-4-e/tmax.json, every
  tmax*.json of the approver-MOD-* folders except tmax.withkilled.json, every .summ under `$HUB/.hepstats` outside tmp,
  module_timings.json; NUL-checked; the three killed:600 s placeholders test_calibration_solver,
  test_acts_track_outputs, test_simcal_phase5_gates take tmax_corrected.json's 86, 234, 24 s): 868 modules, 39
  sources. 47 listed modules unmeasured (mostly profile tests): 60 s each. `order_max.py` (MOD-1's, default 60 s):
  834 modules, 33 chunks of 26, at most one of the 31 modules over 300 s per chunk, largest chunk 1525 s (2723 s if
  its slow module ran to the 1800 s module timeout).

## Deferred metamorphic tests
None: `test_cutflow_variation.py` has its own metamorphic tests.

## Batch runs
All prepared with block 5 and `add_exclude_wn10.sh` (8-node exclude list wn06-09, wn21, wn23, wn24, wn10;
check-config and re-freeze); the plain block-5 requests SEL-5-static-fork-1, -static-head-3, -privacy-fork-5,
-privacy-head-7, -units-fork-9, -units-head-11, -variation-null-13 are superseded. The orchestrator submits. FORK and
HEAD sides frozen together (code head 1b6e98a0f). Total at most 239 core-hours (S7 share 2000). Argparse dry-run
proofs (`$HUB/.hepstats/SEL-5/units-{fork,head}.argproof.json`): 33 chunks, 834 modules covered exactly once, module
timeout 1800 s, the same list token at FORK and HEAD (at FORK `test_cutflow_variation` is absent: an import error in
its chunk is expected).

| Request | Kind | Commit | Campaign | Submission | Slurm job ids | States | Core-hours | Merged | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| SEL-5-static-fork-2 | full (check) | aa2455991 (FORK) | static-fork (static, 1 shard, 2 jobs; 8 CPU, 16000 MB, 2 h; config cce849fcad50, bundle 92ec48acc49b) | requested | | | max 48 | | |
| SEL-5-static-head-4 | full (check) | 1b6e98a0f | static-head (same; config 2d01268f8932, bundle 4533534fad4b) | requested | | | max 48 | | |
| SEL-5-privacy-fork-6 | pilot (single chunk, own pilot) | aa2455991 | privacy-fork (tests.adapters.test_batch_privacy alone; 1 CPU, 2000 MB, 1 h, throttle 1; config 5b339d930b87, bundle f0abcde5c2d6) | requested | | | max 3 | | |
| SEL-5-privacy-head-8 | pilot (single chunk, own pilot) | 1b6e98a0f | privacy-head (same; config cbf613023e68, bundle 7f3a6ac28c56) | requested | | | max 3 | | |
| SEL-5-units-fork-10 | pilot (c0000 of 33) | aa2455991 | units-fork (834 modules, 33 chunks of 26, throttle 12; 1 CPU, 2000 MB, 1 h; config 8ee22c9a75df, bundle 0fa80b93bd68) | requested | | | max 67 | | |
| SEL-5-units-head-12 | pilot (c0000 of 33) | 1b6e98a0f | units-head (same list; config 68a3c5ed0307, bundle 646fdf393a2d) | requested | | | max 67 | | |
| SEL-5-variation-null-14 | pilot (single chunk, own pilot) | 1b6e98a0f | variation-null (study, 140000 toys in one chunk, seed 202655001; 1 CPU, 2000 MB, 1 h; config 922a50825477, bundle e04b7be6c0aa) | requested | | | max 3 | | |

The full requests for units c0001-c0032 (FORK and HEAD) follow the pilots, with their own approval.

After review r1 (fix head a2256a77d): the FORK side (static-fork-2, privacy-fork-6, units-fork-10) and the study
(variation-null-14, frozen at 1b6e98a0f; study path AST identity, `$HUB/.hepstats/SEL-5/study_closure_diff.txt`)
are kept. The HEAD side is withdrawn (SEL-5-static-head-4, -privacy-head-8, -units-head-12, never submitted as
far as this package knows) and re-frozen at a2256a77d. Module list recomputed FORK..a2256a77d (modlist2 with the
old list, all-edge closure; readers of systematics.md and the other changed files included): identical, 834
modules, the same list token as units-fork (`$HUB/.hepstats/SEL-5/r2/`). Timing table rebuilt
(`r2/tmax.json`, same sources, killed:600 placeholders dropped): 33 chunks of 26, at most one module over 300 s per
chunk, largest chunk 1525 s, 3015 s if its slow module ran to the 1800 s timeout. Argparse proof
`units-head2.argproof.json`: exact cover, timeout 1800 s. Plain block-5 requests -15, -17, -19 superseded.

| Request | Kind | Commit | Campaign | Submission | Slurm job ids | States | Core-hours | Merged | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| SEL-5-static-head2-16 | full (check) | a2256a77d | static-head2 (config afb8b298f469, bundle 738ca836e2fc) | requested | | | max 48 | | |
| SEL-5-privacy-head2-18 | pilot (single chunk, own pilot) | a2256a77d | privacy-head2 (config a3021d05082b, bundle 134911c1f6c1) | requested | | | max 3 | | |
| SEL-5-units-head2-20 | pilot (c0000 of 33) | a2256a77d | units-head2 (834 modules, throttle 12; config bd729da55678, bundle 269995ebfe75) | requested | | | max 67 | | |

After review r2 (fix head 9eb81fe05): FORK side and study (variation-null-14 at 1b6e98a0f; AST identity
re-verified, `$HUB/.hepstats/SEL-5/study_closure_diff.r3.txt`) kept. HEAD side r1 requests SEL-5-static-head2-16,
-privacy-head2-18, -units-head2-20 withdrawn and re-frozen at 9eb81fe05 (plain block-5 requests -21, -23, -25
superseded). Module list recomputed FORK..9eb81fe05: identical (834, same token as units-fork; `r3/`); timing
`r3/tmax.json` (same sources, placeholders dropped): 33 chunks of 26, at most one slow module per chunk, largest
1525 s. Argparse proof `units-head3.argproof.json`: exact cover, timeout 1800 s.

| Request | Kind | Commit | Campaign | Submission | Slurm job ids | States | Core-hours | Merged | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| SEL-5-static-head3-22 | full (check) | 9eb81fe05 | static-head3 (config 775d12fce07e, bundle 6008a246c2d2) | requested | | | max 48 | | |
| SEL-5-privacy-head3-24 | pilot (single chunk, own pilot) | 9eb81fe05 | privacy-head3 (config 3b25ae1d96ff, bundle 889413023194) | requested | | | max 3 | | |
| SEL-5-units-head3-26 | pilot (c0000 of 33) | 9eb81fe05 | units-head3 (834 modules, throttle 12; config 475e1c8f5750, bundle 7319fb2e6179) | requested | | | max 67 | | |


After review r3 (fix head 0d9f31a19): FORK side and study (variation-null-14 at 1b6e98a0f; AST identity
re-verified, `$HUB/.hepstats/SEL-5/study_closure_diff.r4.txt`) kept. HEAD-side r2 requests SEL-5-static-head3-22,
-privacy-head3-24, -units-head3-26 withdrawn and re-frozen at 0d9f31a19 (plain block-5 requests -27, -29, -31
superseded). Module list FORK..0d9f31a19 identical (834, same token as units-fork; `r4/`); timing `r4/tmax.json`
(same sources, placeholders dropped): 33 chunks of 26, at most one slow module per chunk, largest 1525 s. Argparse
proof `units-head4.argproof.json`: exact cover, timeout 1800 s.

| Request | Kind | Commit | Campaign | Submission | Slurm job ids | States | Core-hours | Merged | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| SEL-5-static-head4-28 | full (check) | 0d9f31a19 | static-head4 (config a68cc17f7fb5, bundle 98d093767e5b) | requested | | | max 48 | | |
| SEL-5-privacy-head4-30 | pilot (single chunk, own pilot) | 0d9f31a19 | privacy-head4 (config e4b301492dc2, bundle 622968aa5dab) | requested | | | max 3 | | |
| SEL-5-units-head4-32 | pilot (c0000 of 33) | 0d9f31a19 | units-head4 (834 modules, throttle 12; config 4ee5fd1242a4, bundle a00615ed6b1e) | requested | | | max 67 | | |

Collected 2026-12-12 ~10:40Z (all 7 approved requests ran; every chunk COMPLETED, exit 0):

| Campaign | Job | Node | Start-end (UTC) | Elapsed | Max RSS | Result |
|---|---|---|---|---|---|---|
| static-fork | 8364999_0 | hpa-wn14 | 09:05:52-09:15:13 | 9:21 | | 32 checks: 29 pass, 2 skip, 1 fail (packaging_scan) |
| static-head4 | 8365011_0 | hpa-wn14 | 09:28:58-09:38:09 | 9:11 | | identical per check to static-fork |
| privacy-fork | 8365004_0 | hpa-wn15 | 09:09:20-09:13:04 | 3:44 | | 4 tests, 1 failure (README size drift) |
| privacy-head4 | 8365012_0 | hpa-wn15 | 09:33:20-09:37:35 | 4:15 | | the same failure |
| units-fork c0000 | 8365007_0 | hpa-wn14 | 09:16:20-09:23:15 | 6:55 | 147 MB | 26 OK |
| units-head4 c0000 | 8365014_0 | hpa-wn15 | 09:37:01-09:45:18 | 8:17 | 219 MB | 26 OK, the same test counts per module |
| variation-null c0000 | 8365008_0 | hpa-wn14 | 09:22:20-09:25:57 | 3:37 | 80 MB | 140000 toys merged, verdict pass |

- Scan: 170 files, no NUL byte; no "Failed to find font", TimeoutExpired or timeout; every units log ends OK; no
  module timed out. wn14 and wn15 have no drain event since 2026-12-12T00:00 (`sacctmgr show event`) and are not in
  `sinfo -R`. The 2-h window runs to 11:45:18Z for the latest chunk: to be rechecked before the evidence is final.
- Static: the 32 checks have the same outcome at FORK and HEAD. packaging_scan fails at both with the known README
  size drift (62.3 MB stated; zip 70.5 MB at FORK, 70.6 MB at HEAD; 6145 against 6149 files scanned; the
  orchestrator's line, A3.1).
- Privacy: test_batch_privacy fails identically at both commits, in test_planted_account_fails_the_packaging_check
  on the same README drift; nothing else differs.
- Study verdict: run with the frozen run worktree at 1b6e98a0f (`variation_null.py verdict` on
  `variation-null.merged.json`; `$HUB/.hepstats/SEL-5/variation_null.verdict.json`): PASS.
  - All 12 uniformity comparisons pass. Largest |fraction - q| / band: U3 at q = 0.01, 0.010957 against a band of
    0.00176 (0.54 of the band).
  - Fractions at q = 0.01, 0.05, 0.10, 0.50:
    - U1: 0.010186, 0.049464, 0.099479, 0.500800.
    - U2: 0.010514, 0.051364, 0.101421, 0.502086.
    - U3: 0.010957, 0.050750, 0.100007, 0.499186.
  - The power condition holds at every quantile.
  - The negative control is rejected (P(p <= 0.05) = 0.000757 against the band 0.0067) and its error meets the R1
    requirement.
  - Detection: P1 0.97986 (predicted 0.980) and P2 0.95264 (predicted 0.95), both >= 0.80.
  - 0 routed or undefined toys in every setting.
- Units full requests, each the latest request of its campaign, with the pilot's list, chunking, config hash and
  bundle and the 8-node exclude list:
  - SEL-5-units-fork-34 (aa2455991, c0001-c0032, config 8ee22c9a75df, bundle 0fa80b93bd68).
  - SEL-5-units-head4-36 (0d9f31a19, c0001-c0032, config 4ee5fd1242a4, bundle a00615ed6b1e).
  - Resources from the pilots: 1 CPU, 2000 MB (pilot peak 219 MB), 01:00:00 (pilot chunks 415 and 497 s against
    their estimates; largest estimated chunk 1525 s). Throttle 12; max 67 core-hours each.
  - The plain block-5 requests -33 and -35 are superseded.

Units fulls collected 2026-12-12 12:15Z: units-fork-34 (33 chunks on hpa-wn14, 828 OK, 6 not OK) and units-head4-36
(11 chunks on hpa-wn14, 22 on hpa-wn15; 829 OK, 5 not OK); both merges complete, 33 of 33 chunks, no retries, no
timeouts. Campaigns closed by block 7.

Step 10 (docs commit 485f4dcf6: VALIDATION, capability-matrix grade, record; no code change since 7469816f9):
- Readers list: changed files since the last full-check commit 0d9f31a19 are VALIDATION.md,
  docs/capability-matrix.md and this record.
  - `step10/modlist2.tsv` (the T2 rule, no old list): 729 modules (class 1: 28, class 2: 645, class 3 fixed and
    glob: 47, help runners: 9; whole-tree and glob readers of references, **/*.md and **/*.json included).
  - Added: UNC-4's `valreaders.list`, the eight `test_extract_names` modules (extract_n16 walks the plugin),
    test_theory_routing, test_skill_scripts, test_cosmic_ray_flux and test_coupled_backgrounds_m4.
  - Union 729; without test_batch_privacy (its own campaign) 728 (`step10/readers.mods`).
- Timing: per-module MAX over every approver tmax*.json under `.hepstats/tmp` (all approver folders, not only the
  named ones; tmax.withkilled.json excluded) and every .summ outside tmp, the three killed:600 s placeholders
  dropped in every copy (only tmax_corrected.json's 86, 234, 24 s kept): 870 modules, 70 sources
  (`step10/tmax.json`, `tmax_all.py`).
  - order_max: 31 chunks of 24, at most one module over 300 s per chunk, largest 1496 s, 2980 s if its slow module
    ran to the 1800 s timeout.
  - Argparse proof `readers-final.argproof.json`: exact cover, timeout 1800 s.

| Request | Kind | Commit | Campaign | Submission | Slurm job ids | States | Core-hours | Merged | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| SEL-5-static-final-38 | full (check) | 485f4dcf6 | static-final (config 11353f6242ed, bundle fbad000f2db9) | requested | | | max 48 | | |
| SEL-5-privacy-final-40 | pilot (single chunk, own pilot) | 485f4dcf6 | privacy-final (config 5055bcf76190, bundle 6d432095747c) | requested | | | max 3 | | |
| SEL-5-readers-final-42 | pilot (c0000 of 31) | 485f4dcf6 | readers-final (728 modules, throttle 12; config 8be42da26724, bundle 9f762a7888e9) | requested | | | max 63 | | |

Plain block-5 requests -37, -39, -41 superseded. The readers full request (c0001-c0030) follows the pilot.
Node recheck 12:36Z: hpa-wn14 and hpa-wn15 have no drain event since 00:00Z; the fulls' window closes 13:24:52Z.

Review r5 (`$HUB/.hepstats/tmp/review-SEL-5-r5/review-r5.md`, ACCEPT-CONDITIONAL, no B findings), fixed in a new
docs commit:
- C1: test_cutflow_variation has 34 tests at HEAD: 11.56 s in the units-head4 Slurm log; 13.6 s on the login node
  under lrun, 5.96 s with OMP_NUM_THREADS=1. This replaces the earlier "25 OK, 7.0 s" figure for the first version.
- C2: all job ids and nodes are now in VALIDATION.
- N2: tau and the 0.80 detection criterion are marked `[Proposal]` in the matrix row and in VALIDATION.
- N3: the raw merged counts are in VALIDATION.
- N1: the prereg's `detection_rule` and P1 model state the predicted P1 rate as "about 0.99"; 0.980 is the corrected
  normal-approximation value (review r1 N1). The prereg is not changed and the verdict does not depend on it.
- The step-10 requests -38, -40 and -42 were never submitted; they are superseded by the re-freeze at the new docs
  commit (below).

Re-freeze after review r5 at the docs commit eaa4fda35: the same 728-module readers list and chunking (same token),
8-node exclude list, argparse proof `readers-final2.argproof.json` (exact cover, timeout 1800 s). -38, -40, -42 were
never submitted and are superseded, as are the plain block-5 requests -43, -45, -47. N4 (r5): the campaigns run the
docs commit; the record commits after it change only this file.

| Request | Kind | Commit | Campaign | Submission | Slurm job ids | States | Core-hours | Merged | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| SEL-5-static-final2-44 | full (check) | eaa4fda35 | static-final2 (config a4f82019d7e3, bundle 41898f33a22c) | requested | | | max 48 | | |
| SEL-5-privacy-final2-46 | pilot (single chunk, own pilot) | eaa4fda35 | privacy-final2 (config 978933ec57dd, bundle 90795a5a6fc9) | requested | | | max 3 | | |
| SEL-5-readers-final2-48 | pilot (c0000 of 31) | eaa4fda35 | readers-final2 (728 modules, throttle 12; config 2132ca369d6f, bundle fa7f412eafa9) | requested | | | max 63 | | |

Step-10 collection 2026-12-12 14:14Z (campaign commit eaa4fda35; N4: the later commits f40b52fbf and after change only
this record):
| Campaign | Job | Node | Start-end (UTC) | Elapsed | Result |
|---|---|---|---|---|---|
| static-final2 | 8365464_0 | hpa-wn15 | 13:15:17-13:22:46 | 7:29 | 32 checks, the same outcome as static-fork and static-head4 (29 pass, 2 skip, packaging_scan README drift, 70.6 MB) |
| privacy-final2 | 8365468_0 | hpa-wn15 | 13:19:48-13:23:14 | 3:26 | the same single failure (README drift, 70.6 MB) as at FORK (70.5 MB) and step-7 HEAD |
| readers-final2 c0000 | 8365469_0 | hpa-wn15 | 13:23:27-13:30:08 | 6:41 | 24 OK, 254 MB |

- Scans: no NUL byte, no truncation, no timeout, no retries.
- hpa-wn15 has no drain event since 00:00Z at 14:14Z; the 2-h windows close at 15:30:08Z (latest).
- The units fulls' window closed clean at 13:25Z (orchestrator).
- Readers full request SEL-5-readers-final2-50 (latest of its campaign): c0001-c0030, the pilot's list, chunking,
  config 2132ca369d6f and bundle fa7f412eafa9. Resources from the pilot: 1 CPU, 2000 MB (peak 254 MB), 1 h (pilot
  401 s; largest estimated chunk 1496 s). Throttle 12, 8-node exclude list, max 63 core-hours. The plain block-5
  request -49 is superseded.

Step-10 readers full collected 2026-12-12 15:16Z: SEL-5-readers-final2-50 (array 8366388, c0001-c0030; 25 chunks on
hpa-wn11, 5 on hpa-wn15) plus the pilot 8365469 (wn15). The merge is complete, 31 of 31 chunks; no retries, no
timeouts, no NUL byte.
- The only "truncation" flag is event-display test_page, which ran no tests here as at step 7.
- 728 modules: 724 OK, 4 not OK. Module by module the outcome equals units-head4 (step 7, 0d9f31a19) for all 728;
  there is no new failure.
  - The not-OK modules are test_python_api, test_run_all_checks, test_check_packaging_size and event-display
    test_page, the same as at FORK and step 7.
- Nodes: hpa-wn11, wn14 and wn15 have no drain event since 00:00Z and are not in `sinfo -R` at 15:16Z.
  - The 2-h windows close 15:30:08Z (wn15 pilots) and 16:57:37Z (latest readers chunk, end 14:57:37Z).
  - The orchestrator checks them at integration.
- At eaa4fda35 (run worktree run-SEL-5-static-final2): `tools/skill_scripts.py --check` and
  `tools/reference_inventory.py --check` pass.
- Expected block-3 conflicts against 43a575292 and against MOD-7 and MOD-1. These are append-only blocks of shared
  files or generated files:
  - CHANGELOG.md (Unreleased head), VALIDATION.md (end) and capability-matrix.md (row after SEL-6; applicability
    rows at the end);
  - core-stats-commands.md: Contents item 37 is taken by MOD-3, so SEL-5's item becomes 40 after MOD-7 (38) and
    MOD-1 (39); section at the end;
  - capability-map.json (SEL-5 after SEL-3 in measurement-design; the others do not touch that list) and
    capability-map.md;
  - regenerated: applicability_table.json, reference-inventory.*, tools/skill_scripts.json.
  - README counts: no change by SEL-5 (no new script or reference).

## Open issues
- A4 #2 (hep-measurement-owned line, not pre-approved: Q4 covers appends only). The spec's handoff asks hep-measurement
  to change `systematics.md` line 40-41 from `sigma_diff^2 ~ |sigma_var^2 - sigma_nom^2|` to the version with
  preconditions and without the absolute value. Draft replacement of the sentence: "For the data, Barlow's subset form
  `sigma_diff^2 = sigma_sub^2 - sigma_full^2` (sub: the tighter, subset selection) holds for efficient estimators,
  large samples and a complement independent of the subset; when sigma_sub is not larger than sigma_full the estimator
  is not efficient or the errors fluctuate, and the paired (Poisson) bootstrap is used instead, never an absolute
  value." Options: (a) approve this one-line edit in SEL-5 (recommended: it is the consistency the spec asks for, and
  the appended paragraph already points to the tool); (b) leave it to a hep-measurement follow-up; (c) keep the line.
  Not done; the rest of the package does not depend on it.
  - Decision 2026-12-12 (orchestrator, under the user's standing instruction "auto continue with your
    recommendation"; A4 #2, option a): make the edit. Done in the r1 fix commit with the draft above.
