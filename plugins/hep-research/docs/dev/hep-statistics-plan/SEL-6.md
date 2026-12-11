# SEL-6 Cutflow comparison and synchronization

- Spec: Part B §6.6 SEL-6 (`cutflow_stats.py compare`); A5.2 row 3.2, P1, goals C; dependencies R10b, TST-2 (merged)
- Branch / FORK: hepstats/sel-6 / 36fc8afc66af203268240c57014c9d06af26c0ae (hepstats/integration after R3a)
- Status: review r2 rework done (code head ae2258b4d, prereg 4feab33a1); WAITING_JOBS for the re-frozen campaigns

## Current state check
- Search commands (worktree at FORK): `git grep -il 'mcnemar\|discordant\|sync exercise\|synchroni'`;
  `git grep -il 'cutflow\|cut-flow\|cut flow'` (minus release manifests); `ls examples/recasting`;
  `grep -n -i 'sel-6\|sync\|published' docs/dev/hep-statistics-plan/R10a-design.md`; `grep -n cutflow
  skills/hep-theory/references/recasting-toolchain.md adapters/recasting/adapter.json`; read-only `git show` of the
  parallel branches `hepstats/sel-2` and `hepstats/sel-3` (records and file lists) for coordination.
- Existing implementations found:
  - McNemar, discordant-event counts, framework sync: none in any tool. The hits of "synchroni"/"discordant" are
    detector timing references, hep-ml benchmarking and sci-fix records, unrelated. As the spec says.
  - Comparison with published cutflows: only described, in hep-theory `references/recasting-toolchain.md:33`
    ("Reproduce the published cutflow ... within the tolerance ... (often 10-20% per step for a fast simulation);
    record the comparison") and `adapters/recasting/adapter.json:46` (status rule). `examples/recasting/` holds
    `run.py` and `output/` only: no cutflow. As the spec says.
  - Stepwise data/MC comparison of conditional efficiencies: none. `contracts/cutflow.py` (R10b) validates and reads
    `cutflow/1` (CF-01 to CF-15; `read_cutflow(document, base_dir) -> (report, view)`; `kind: published` with
    `sumw` and an optional stated `uncertainty`; event tables with `key_columns` "for synchronization (SEL-6)",
    R10a-design §4.5 and §7 row "SEL-6 data/MC, sync, published").
  - Reused: `core/stats/multiplicity.py` (TST-2: `adjust`, `reject`, Holm, Bonferroni); `core/stats/applicability.py`
    (R6b); `result_artifact.py` and `contracts/validate.publication_gate` for the ledger.
- Differences from the spec's "Current state": none. Placement note: the spec puts SEL-6 as the subcommand `compare`
  of `cutflow_stats.py`, which SEL-2 creates in parallel from the same FORK (with its tool contract and
  `references/cutflow-statistics.md`); SEL-3 met the same constraint and ships its own script.

## Scope
As specified, with one placement deviation (coordination, not content; recorded under A6.1 #1):
- **Own script instead of a subcommand of `cutflow_stats.py`.** Creating `cutflow_stats.py`, its contract or
  `cutflow-statistics.md` here would be an add/add conflict with SEL-2 that the block-3 resolver refuses (A4 #9), and
  the orchestrator asked to keep to SEL-6's own files. SEL-6 ships `skills/hep-statistics/scripts/cutflow_compare.py`
  (tool contract `cutflow_compare.json`) with six operations; its command reference is a new section of
  `core-stats-commands.md`. Follow-up after SEL-2, SEL-3 and SEL-6 are integrated (orchestrator): a `compare`
  dispatch in `cutflow_stats.py` and a link from `cutflow-statistics.md`, if wanted. The event-table reader is a
  small own copy (SEL-2's `read_events` is not on this branch); merging the two readers is part of that follow-up.
- Published cutflow example: the acceptance asks to "add a published cutflow to `examples/recasting/`". The existing
  example J7 is SYNTHETIC and ILLUSTRATIVE (an invented record); the added `examples/recasting/published_cutflow.json`
  is a synthetic published-style cutflow for J7's benchmark point plus the recast sample, labelled `synthetic`. A
  real publication's cutflow would need a download (A4 #10) or a citation from memory (not allowed). Recorded as a
  deviation; see Open issues for the option of a real record later.
- Topic text: hep-theory owns `recasting-toolchain.md`; SEL-6 appends three lines with a link (pre-approved Q4).
- Not in scope: tracing the causes of discrepancies (handoff: hep-computing, hep-measurement); binned per-bin
  comparisons (binned cutflows are compared on their totals); distribution-level data/MC comparison (hep-detector,
  §1.4).

## Design
Files (all new unless marked): `skills/hep-statistics/scripts/cutflow_compare.py`;
`contracts/tool_contracts/cutflow_compare.json` (tool contract 1.2.0; no schema, vocabulary or version change);
`core/stats/applicability_table.json` (regenerated); `examples/recasting/published_cutflow.json`;
`tests/skills/hep_statistics/test_cutflow_compare.py`; `docs/dev/hep-statistics-plan/studies/SEL-6/coverage.prereg.json`.
Shared files appended to (own lines only, placed away from SEL-2's insertion points where the file allows):
`CHANGELOG.md`, `VALIDATION.md` (new section), `docs/capability-matrix.md` (one capability row at the end of the
hep-statistics table, six applicability rows at the end of the file), `docs/capability-map.json` (`SEL-6` appended to
the items of `covariance-and-combinations`, "comparisons with published records"; SEL-2 edits `fits-and-limits`),
`skills/hep-statistics/README.md` (count fifty-two -> fifty-three: the same line SEL-2 changes, so block 3 must set
the final count; list line before `efficiency.py`), `references/core-stats-commands.md` (Contents item 25, as
SEL-2's: renumber at integration; section at the end), `references/skill-scripts.md` and `references/applicability.md`
(one entry each at the append point), `tests/skills/test_cli_robustness.py` (`MISSING_FILE_ARGS`, after
`multiple_testing.py`), `tests/contracts/test_reconstruction_old_recipes.py` (`LATER_CONTRACTS`, own line after
UNC-3's), hep-theory `references/recasting-toolchain.md` (Q4). Generated: `docs/reference-inventory.*`,
`tools/skill_scripts.json`, `docs/capability-map.md`.

Operations (route targets are operations of the same contract):

| Operation | Method id | Test or metric | Conditions (on_fail) |
|---|---|---|---|
| stepwise | conditional-efficiency-comparison | per step eps_A vs eps_B; Fisher exact (unit/constant both sides) or normal with delta-method variances; Holm/Bonferroni | `samples-unpaired` paired overlap (the smaller of the two shared fractions, same-kind samples only) < 0.5 [Proposal], overridable with a justification (route -> paired); `samples-independent` (declared, warn; only when pairing cannot be checked); `event-keys-not-paired` shared fraction <= 0 (warn); `effective-sample-size` >= 10 [Proposal] (warn) |
| cumulative | cumulative-yield-comparison | none: routes | `cumulative-steps-correlated` (route -> stepwise; fires always, not overridable) |
| paired | paired-conditional-mcnemar | per step, among events passing the reference in both: exact McNemar b vs c; Holm/Bonferroni | `events-matched` unmatched fraction <= 0 (warn), `event-counts-unweighted` (warn) |
| sync | framework-sync-discordance | b + c and (b + c)/(a + b + c) per step against the tolerance; discordant keys listed; McNemar secondary | `event-keys-available` (route -> sync-counts), `same-input-events` unmatched fraction <= 0 (warn) |
| sync-counts | framework-sync-counts | abs(n_A - n_B) and its fraction of max against the tolerance; no errors | `event-level-agreement-unverified` (warn, always) |
| published | published-cutflow-comparison | abs(eps_rec - eps_pub) <= tau eps_pub + z_{1-alpha/(2m)} sigma | `published-uncertainty-given` (warn), `published-uncertainty-statistical` (declared, warn), `effective-sample-size` >= 10 [Proposal] (warn) |

Shared conditions (davies, ensemble-consistency, flip-flopping): not applicable in every operation, with reasons in
the contract.

Declared rules:
- Conditional efficiency of step k relative to r, the nearest ancestor with counts on both sides (normally the
  parent). Unit or constant weights: eps = n_k/n_r, Var = eps(1 - eps)/n_r. Otherwise Var = [C_kk - 2 eps C_rk +
  eps^2 C_rr]/W_r^2 (spec SEL-2 formula applied to the ratio W_k/W_r); C_rk = sumw2_k without a weight change on
  (r, k], else the declared weight product, else the event table, else null with a reason and status incomplete.
- Fisher two-sided: sum of hypergeometric probabilities <= that of the observed table (relative tie 1e-7, R's
  convention); tails summed from the observed point outwards until terms fall below 1e-18 of the sum (unimodality).
- McNemar two-sided exact: min(1, 2 P(X <= min(b, c))), X ~ Bin(b + c, 1/2); 1 when b + c = 0.
- Sync: an event absent from one table fails every step there (root discordance = unmatched events); the tolerance
  (`--tolerance-count` and/or `--tolerance-fraction`) is required; a step is within tolerance when every given
  bound holds; `sync_passed` when every step is.
- Published variance: stated uncertainties read as nested statistical errors, Cov(Y_r, Y_k) = s_k^2, so
  Var = [s_k^2 (1 - 2 eps) + eps^2 s_r^2]/Y_r^2; a negative value (s_k much larger than s_r) leaves the step null and
  the run incomplete; a step absent from the published cutflow is listed, not incomplete. Allowance Bonferroni over
  the m compared steps.
- Pairing (review r1 B1): the stepwise run routes to `paired` only for samples of the same kind whose shared keys are
  at least half of BOTH tables (0.5 `[Proposal]`); data and simulation are never paired automatically; keys shared
  without a route (different kinds, or an overlap below the threshold) are warned. Keys cannot show whether equal
  keys are the same events: two independent same-kind samples keyed by row index are paired without a warning
  (review r2 C-r2-1), and the user keeps the unpaired test with the override. The harm of a false route is
  misrouting and lost power for the intended comparison, not a size violation (review r2). The route is overridable both
  ways (`holds` true keeps the unpaired test, false forces the paired one) with a justification, and an override
  that decided a route is not passed to the route's target.
- Statuses: a `published` run with no comparable step is incomplete with `agrees: null` (review r1 C3); a `paired`
  step with no event at risk has a null p-value with a reason and is not counted in m, and a `paired` run with no
  matched event is incomplete (review r2 C-r2-2); a threshold override of `samples-unpaired` outside [0, 1] is
  rejected (review r2 N-r2-1); masked
  steps are listed and skipped (not incomplete); undefined conditional efficiencies (zero
  reference) are null with `undefined: n_parent=0` (not incomplete); missing numbers make the run incomplete (exit 3).

Test plan (§7.1): oracles (Fisher vs SciPy on 3000 random tables and a 10^6-count table; McNemar vs the binomial
closed form; delta-method variance vs the per-event sum; unit-weight reduction; published nested formula); coverage
(pre-registered, below); negatives (every reject path, incomplete paths, routes, non-overridable route, missing
declaration); ledger (result_artifact.build, validate_artifact, publication_gate summary; incomplete run blocks the
gate); metamorphic (side swap: b and c swap, b + c and p unchanged, difference flips sign; event-row permutation
leaves the sync unchanged).

Coverage (A9.6 tier decision at step 5): `coverage.prereg.json` (committed before any run on the study seeds):
E1 exact Fisher size (70 points), E2 exact McNemar size (18 points), C3 toy size of the weighted stepwise test (3
settings x 3 steps, m = 9, N = 2000, seeds 202648001-202648003; power recorded with seed 202648004), C4 published
false-alarm at tau = 0 (2 settings, m = 2, N = 2000, seeds 202648011-202648012). Fast tier (committed test class
`PreregisteredCoverage`); timing smoke on development seeds 11-15 (time only, disclosed in the prereg).

Tier reading (A9.6, as TST-2; review r1 C1): the prereg fixes `tier: fast`, and the judged §7.1 part 2 numbers come
from the committed fast-tier class `PreregisteredCoverage` at the full pre-registered N (2000 toys per setting; N
required 1362 for m = 9 and 812 for m = 2; exact sums for E1, E2). Nothing is reduced for speed, the module runs in
about 25 s, and the results are seeded and deterministic, so the fast-tier run is the acceptance run itself, not a
smoke version of it. The run of record is the module's run in the units-head Slurm campaign (job id cited in VALIDATION
once it has run); the login-node runs are the development and reproduction runs. The tier is not changed (A9.6).

## Verification
- Baseline: static and targeted-modules campaigns at FORK prepared (Batch runs); results pending.
- Tests (login node, lrun, Python 3.13.18, OMP_NUM_THREADS=1): `tests.skills.hep_statistics.test_cutflow_compare`
  41 OK, 25.2 s, peak RSS 105 MiB. First run (prereg committed): 2 failures, both test expectations, fixed without
  touching the tool or any threshold: (1) the published example at tau = 0 disagrees at `met_gt_200` too (pull -2.91
  against z = 2.576; the expectation listed only `trigger_and_cleaning`, pull -2.93); (2) the Fisher tie value of
  [[0,1],[5,4]] is 0.9999999999999999 (SciPy 1.0): compared to 12 places.
- Pre-registered coverage (fast tier), all criteria met: E1 Fisher size/alpha at most 0.805 (70 points); E2 McNemar
  at most 0.803 (18 points); C3 non-rejection per step W1 0.947/0.9415/0.947, W2 0.948/0.953/0.944, W3
  0.944/0.9555/0.951 (>= 0.935), Holm FWER 0.0465/0.0435/0.044 (recorded), power 0.9975 (recorded); C4 agreement P1
  0.952, P2 0.955 (>= 0.935). VALIDATION HEPSTATS-SEL6-CUTFLOW-COMPARE.
- Reader modules on the login node at e05be3861, 17 OK, 0 failed: test_cutflow_compare, test_cli_robustness (10, 167 s),
  test_reconstruction_old_recipes, test_applicability_contracts, test_reference_links, tools.test_shipped_links,
  test_doc_consistency, test_capability_map, test_skill_scripts, test_python_compat, test_documented_output_claims,
  test_reference_soft_budget (134 s), test_reference_inventory (144 s), test_tool_contract (183 s),
  test_recasting_templates, test_detector_resolution_and_recasting, hep_statistics.test_core_stats_guide (78 s).
- Step-7 tool checks at e05be3861, all pass: build_applicability_table --check, skill_scripts --check,
  reference_inventory --check, capability_map --check, insert_interpreter_guard --check, measure_entrypoints --no-cli
  (ok), check_layering, check_instruction_text, check_wiring --since FORK (no new gap), check_routing_static,
  contracts/tool_contract.py on cutflow_compare.json, check_naming --base FORK (pass, no new finding, after renaming
  `_root` -> `_add_plugin_root`, `sps` -> `scipy_stats`, `tmp`/`_tmp`). CHANGELOG +19/-0 and VALIDATION +31/-0
  (append-only); deletions only in generated files and the README count line; sci-fixes untouched.
- Module selection: `modlist2.py` (copy of SEL-2's, FOLDER on cutflow_compare.json) gave 701 modules (unchanged between
  b04cd99f6 and e05be3861); per the orchestrator (2026-12-11) a second closure over ALL import edges
  (approver-SEL-2 `closure.py`, string-literal edges included) from the 53 changed .py files and readers added 100
  (37 tests, e.g. test_stats_covariance, test_build_covariance, test_calo_scenarios; 63 profile tests); plus
  test_intervals_studies (already in). 800 modules; test_batch_privacy in its own campaigns. Files in
  `$HUB/.hepstats/SEL-6/`.
- Full checks (step 7), closed 2026-12-11: units FORK/HEAD 803 modules each, 802 identical, the one difference
  being test_cutflow_compare (new: import error at FORK, 46 OK at HEAD); test_published_sets and the event-display
  test_page are not OK at both, identically; static checks 32/32 identical (30 pass, 2 skip); test_batch_privacy
  1 OK at both. Run of record: job 8360709_0 (units-head4 c0001). Comparison files: `$HUB/.hepstats/SEL-6/units-compare.txt`,
  `final.scan.txt`. Latest chunk end 12:43:23Z (2-h window to 14:43:23Z). VALIDATION HEPSTATS-SEL6-CUTFLOW-COMPARE-CAMPAIGNS.

## Independent review
- r1 (orchestrator step 8, `$HUB/.hepstats/tmp/review-SEL-6/review-r1.md`): ACCEPT-CONDITIONAL. B1 (automatic pairing
  of independent samples), C1 (tier reading), C2 (gate-3 decisions), C3 (published with nothing compared); fixed in
  caea571b4.
- r2 (`review-SEL-6-r2/review-r2.md`): ACCEPT-CONDITIONAL. C-r2-1 (docs on what is warned), C-r2-2 (paired with
  nothing at risk), notes N-r2-1/2; fixed in ae2258b4d.
- r3 (`review-SEL-6-r3/review-r3.md`): ACCEPT, no B or C findings. Four N items are recorded under Open issues and are
  not changed now: the head3 campaigns at ae2258b4d are with an approver.

## Step 0 default tools
Not applicable (R4 only).

## Test timings and optional modules
- New module `tests.skills.hep_statistics.test_cutflow_compare`: 25-38 s test time, 105 MiB (fast tier, under 60 s).
  The SciPy comparisons skip without SciPy; no module needs pyhf or ROOT.
- Chunking (order2.py): per-module MAX over approver-SEL-2 `max.json` and every package `timing*.summ`; 65 modules
  without a measurement counted at 120 s; 29 modules over 300 s (largest test_propagation_fit_m1 847 s,
  test_cli_input_fuzz 716 s, test_momentum_scale_fit 609 s, several at 601 s that are probably earlier 600 s
  timeouts) dealt one per chunk; 30 chunks of 27, pessimistic largest chunk 1595 s (below 2800 s even if every 601 s
  entry ran to the 1800 s module timeout).

## Deferred metamorphic tests
None: `test_cutflow_compare.py` has its own metamorphic tests (side swap, event-row permutation).

## Batch runs
All requests are prepared with block 5 and `add_exclude_wn10.sh` (8-node exclude list including hpa-wn10;
THROTTLE=12 for the units campaigns). The orchestrator submits; the plain block-5 requests are withdrawn.

First freeze (code head e05be3861):
- Approved: static-fork-2 and privacy-fork-10 (submitted by the orchestrator).
- Superseded by the r1 fix commit: static-head-4 and privacy-head-12.
- Rejected on approval item 5 (frozen full, with no pilot): units-fork-6 and units-head-8.
- units-fork-14 (a FORK pilot of the 800-module list) is superseded, because the r1 head adds three modules.

Module list after r1 (caea571b4), 803 modules. modlist2 plus the all-edge closure add three readers of
`skills/hep-statistics/SKILL.md`: `test_handoff_text`, `test_dis_kinematics` and `test_measure_entrypoints_budget`.
- Chunking (order2.py): 30 chunks of 27 (the last has 20).
- 29 modules are over 300 s; each chunk holds at most one of them.
- The pessimistic largest chunk is 1598 s.

Proofs, all in `$HUB/.hepstats/SEL-6/`:
- `units-fork2.argproof.json` and `units-head2.argproof.json`: exact cover of 803, module_timeout 1800.
- `*.dryrun.txt`: at FORK, only `test_cutflow_compare` is absent (a new module).

Full requests for c0001-c0029 follow the pilots.

After review r2 (code head ae2258b4d): the module list is recomputed and is identical (803 modules, same token as
units-fork2), so the submitted FORK pilot units-fork2-18 stays valid. The HEAD side was approved at caea571b4 but
is superseded by the r2 fixes: static-head2-16, units-head2-20 and privacy-head2-22 are withdrawn and re-frozen
at ae2258b4d.

| Request | Campaign | Mode | Commit | Chunks | Resources | Status |
|---|---|---|---|---|---|---|
| SEL-6-static-fork-2 | static-fork | check (static, 1 shard, 2 jobs) | 36fc8afc6 (FORK) | 1 | 8 CPU, 16 GB, 2 h | approved, submitted |
| SEL-6-privacy-fork-10 | privacy-fork | modules (test_batch_privacy) | 36fc8afc6 (FORK) | 1 | 1 CPU, 2 GB, 1 h | ran (job 8351584, hpa-wn17, ended 02:42:48Z); suspect: wn17 drained 04:38:50Z, within 2 h; redone |
| SEL-6-privacy-fork2-32 | privacy-fork2 | modules (test_batch_privacy), redo | 36fc8afc6 (FORK) | 1 (its own pilot) | 1 CPU, 2 GB, 1 h | prepared |
| SEL-6-units-fork2-18 | units-fork2 | modules, pilot c0000 | 36fc8afc6 (FORK) | 30 x 27 (last 20), throttle 12 | 1 CPU, 2 GB, 1 h | done: job 8354756_0, hpa-wn14 (no drain today), 361 s, 134 MB; 27 OK, 0 failed, 0 timed out; records scan clean (no NUL, no font error) |
| SEL-6-units-fork2-30 | units-fork2 | modules, full c0001-c0029 | 36fc8afc6 (FORK) | 29, same plan, config and bundle as the pilot | 1 CPU, 2 GB, 1 h | prepared |
| SEL-6-static-head3-24 | static-head3 | check | ae2258b4d | 1 | 8 CPU, 16 GB, 2 h | prepared |
| SEL-6-units-head3-26 | units-head3 | modules, pilot c0000 | ae2258b4d | 30, same list | 1 CPU, 2 GB, 1 h | prepared |
| SEL-6-privacy-head3-28 | privacy-head3 | modules (test_batch_privacy) | ae2258b4d | 1 | 1 CPU, 2 GB, 1 h | prepared |

Timing check before the units-fork2 full request (per the orchestrator): per-module MAX over approver-SEL-3c,
approver-SEL-2b and approver-SEL-3d `tmax.json` and the 20 `.summ` files outside `tmp`: 29 modules over 300 s,
no chunk holds more than one, largest chunk 1842 s with the 43 unmeasured modules at 120 s
(`$HUB/.hepstats/SEL-6/timing.r3.json`). The pilot's chunking stands.

Ceph incident 07:20-07:50Z (orchestrator rule: a chunk is suspect if (a) its node drained within 2 h after it ended,
(b) it overlapped 07:20-07:50Z, or (c) its scan shows NUL bytes, truncation, TimeoutExpired or abnormal wall time).
Start and end times come from the elapsed time in the campaign state and the output mtimes (`$HUB/.hepstats/SEL-6/windows.txt`).
- Valid (scan clean, normal wall time, node not drained):
  - static-fork-2 (wn14, 02:25-02:33Z): 30 checks pass, 2 skip;
  - units-fork2 c0000 (wn14, 04:40-04:46Z) and units-head3 c0000 (wn11, 07:57-08:03Z): 27 OK each;
  - privacy-head3-28 (wn11, 06:16-06:20Z): 1 OK.
- Suspect:
  - privacy-fork2-32 (wn12, ended 06:47:54Z) and static-head3-24 (wn12, ended 07:09:34Z): rule (a), wn12 was
    drained in the incident. Both scans are clean, but the chunks are suspect by rule;
  - units-fork2-30, all of c0001-c0029 (submitted 07:18:50Z, ran 07:19-07:54Z; c0007, c0010, c0012 FAILED on
    wn13): rule (b).
- Timing check over the MAX of every approver `tmax*.json` and `max.json` (25 files) and the 20 `.summ` files outside
  `tmp`. 32 modules are over 300 s, and the 30 x 27 chunking put two of them in each of chunks 4, 21 and 28.
  Examples: test_unbinned_fit 601 s with test_simcal_phase5_gates 600 s; test_tool_contract 365 s with
  test_acts_track_outputs 600 s.
- New chunking (order2.py, chunk size reduced until every slow module has its own chunk): the same 803 modules in
  33 chunks of 25 (the last has 3), at most one slow module per chunk, pessimistic largest chunk 1553 s
  (`timing.r4.json`, `units.list`; the old list is `units.r2.list`). FORK and HEAD keep identical chunking, so both
  sides get new pilot campaigns, and units-head3 is not continued. Its valid pilot is kept on record only.

| Request | Campaign | Mode | Commit | Chunks | Resources | Status |
|---|---|---|---|---|---|---|
| SEL-6-units-fork3-34 | units-fork3 | modules, pilot c0000 | 36fc8afc6 (FORK) | 33 x 25 (last 3), throttle 12 | 1 CPU, 2 GB, 1 h | prepared |
| SEL-6-units-head4-36 | units-head4 | modules, pilot c0000 | ae2258b4d | 33, same list | 1 CPU, 2 GB, 1 h | prepared |
| SEL-6-privacy-fork3-38 | privacy-fork3 | modules (test_batch_privacy), redo | 36fc8afc6 (FORK) | 1 (its own pilot) | 1 CPU, 2 GB, 1 h | prepared |
| SEL-6-static-head4-40 | static-head4 | check, redo | ae2258b4d | 1 (its own pilot) | 8 CPU, 16 GB, 2 h | prepared |

Pilots and redos after the incident (collected and scanned 11:46Z; no NUL bytes, timeouts or bad JSON):
- units-fork3 c0000: job 8360147_0, wn11, 11:20-11:30Z, 577 s, 132 MB, 25 OK.
- units-head4 c0000: job 8360156_0, wn11, 11:20-11:30Z, 594 s, 133 MB, 25 OK.
- privacy-fork3: job 8360075_0, wn11, 11:04-11:08Z, 1 OK.
- static-head4: still queued (job 8360143).
- Re-scan of static-fork-2 and privacy-head3-28: still no NUL bytes.
- wn11 and wn14 are not drained (sinfo -R, 11:46Z). The 2-h window of the pilots is open until 13:30Z.

Full requests, each keeping its pilot's list, chunking, config and bundle (1 CPU, 2 GB, 1 h; exclude list,
throttle 12):
- SEL-6-units-fork3-42: c0001-c0032 at FORK.
- SEL-6-units-head4-44: c0001-c0032 at ae2258b4d.
- Withdrawn: the plain -41 and -43.

Proofs: units-fork3 and units-head4 `argproof.json` (exact cover of 803, 33 chunks, module_timeout 1800); dry runs
(FORK: only test_cutflow_compare absent, as expected). Withdrawn: the plain -33, -35, -37, -39.

Withdrawn requests:
- the plain block-5 requests -1, -3, -5, -7, -9, -11, -13, -15, -17, -19, -21, -23, -25, -27, -29, -31;
- superseded by later fix commits: static-head-4, privacy-head-12, units-fork-14, static-head2-16,
  units-head2-20, privacy-head2-22;
- rejected (item 5, no pilot): units-fork-6, units-head-8.

Step-10 readers at the final commit 4ea70007f. The only shipped change after ae2258b4d is the VALIDATION append; the
record also changed.
- Set: UNC-4's `valreaders.list`, plus the 17 path and name readers of VALIDATION.md, plus the brief's whole-tree
  scanners and doc readers. That is 53 modules plus test_batch_privacy (`$HUB/.hepstats/SEL-6/valreaders.all`).
- Excluded: the 616 class-2 modules of modlist2 for this diff. They only import a script that names VALIDATION.md as
  a string (mostly `examples/bc-usine-reproduction/run.py`), so the appended text cannot reach them, and all of
  them ran in this morning's units campaigns.
- Login-node runs before the freeze (lrun), all OK:
  - test_validation_volumes 12;
  - test_scifix_ledger 23;
  - test_doc_consistency 10;
  - test_reference_links 6;
  - test_documented_output_claims 5.
- Chunking, by the MAX timing sources: 3 single-chunk campaigns of 18, 18 and 17 modules, at most one module over
  300 s each, largest chunk 1354 s.

| Request | Campaign | Mode | Commit | Chunks | Status |
|---|---|---|---|---|---|
| SEL-6-readers-final-a-46 | readers-final-a | modules (18) | 4ea70007f | 1, its own pilot | prepared |
| SEL-6-readers-final-b-48 | readers-final-b | modules (18) | 4ea70007f | 1, its own pilot | prepared |
| SEL-6-readers-final-c-50 | readers-final-c | modules (17) | 4ea70007f | 1, its own pilot | prepared |
| SEL-6-privacy-final-52 | privacy-final | modules (test_batch_privacy) | 4ea70007f | 1 | prepared |
| SEL-6-static-final-54 | static-final | check (static) | 4ea70007f | 1 | prepared |

Withdrawn: the plain -45, -47, -49, -51, -53.

Step-10 results (collected and scanned 16:14Z; incident rule applied):
- All five runs were on hpa-wn11 (not drained, per `sinfo -R` at 16:14Z), outside 07:20-07:50Z. No NUL bytes,
  timeouts or bad JSON (`$HUB/.hepstats/SEL-6/step10.scan.txt`).

  | Request | Job | Ran (Z) | Result |
  |---|---|---|---|
  | readers-final-a-46 | 8361185_0 | 15:03-15:08 | 18 modules OK |
  | readers-final-b-48 | 8361168_0 | 14:58-15:03 | 18 modules OK |
  | readers-final-c-50 | 8361166_0 | 14:55-15:00 | 17 modules OK |
  | privacy-final-52 | 8361191_0 | 15:08-15:12 | test_batch_privacy, 1 module (4 tests) OK |
  | static-final-54 | 8361184_0 | 15:00-15:08 | 32 checks identical to static-fork (30 pass, 2 skip) |

- static-final also covers `check_host_neutral.py`, which reads VALIDATION.md and has no unit test (r4 N5).
- Latest end 15:11:58Z: the 2-h window ends at 17:11:58Z.
- Ledger campaigns compared and ready to close:
  - static-fork with static-final;
  - units-fork3 with units-head4;
  - privacy-fork3 with privacy-head3 and privacy-final;
  - readers-final-a/b/c (all OK).
- Superseded or voided campaigns, not in the comparison: units-fork, units-head, units-fork2, units-head2,
  units-head3, static-head, static-head2, static-head3, static-head4, privacy-fork, privacy-fork2, privacy-head,
  privacy-head2.

## Open issues
Decisions for the user at gate 3 (A6.1 #1; review r1 C2, raised by the orchestrator), not agreed yet:
- D1, adjusted acceptance: the "published cutflow" added to `examples/recasting/` is synthetic (invented numbers,
  labelled `synthetic` and "invented record of the J7 recasting example"), because J7 itself is invented and a real
  publication's cutflow would need a download (A4 #10). Alternative: a later package adds a real record.
- D2, layout: the package ships its own `cutflow_compare.py` (tool contract `cutflow_compare.json`) instead of the
  spec's `cutflow_stats.py compare`, to avoid an add/add conflict with SEL-2. Planned follow-up after integration: a
  `compare` dispatch in `cutflow_stats.py`, a link from `cutflow-statistics.md` and one shared event-table reader.

1. Layout deviation (A6.1 #1): own script `cutflow_compare.py`, not `cutflow_stats.py compare`, because SEL-2 creates
   that file in parallel. Follow-up after integration: a `compare` dispatch in `cutflow_stats.py`, a link from
   `cutflow-statistics.md`, and one shared event-table reader.
2. Shared lines with SEL-2 (and SEL-3) for block 3: the README script count ("fifty-three" here; the final count
   after SEL-2, SEL-3 and SEL-6 must be set by hand) and Contents item 25 of `core-stats-commands.md` (renumber).
   Shared files appended to: CHANGELOG.md, VALIDATION.md, docs/capability-matrix.md, docs/capability-map.json,
   tests/skills/test_cli_robustness.py (MISSING_FILE_ARGS), tests/contracts/test_reconstruction_old_recipes.py
   (LATER_CONTRACTS), references/skill-scripts.md, references/applicability.md, hep-theory recasting-toolchain.md;
   regenerated applicability_table.json, skill_scripts.json, reference-inventory.*, capability-map.md.
3. The published cutflow in `examples/recasting/` is synthetic, like the J7 example it belongs to; a real
   publication's cutflow needs a download (A4 #10). Option for a later package.
4. Review r3 notes, not blocking, deferred so that the ae2258b4d campaigns stay valid (a later package or follow-up):
   - N-r3-1: the module docstring (`cutflow_compare.py:16`) still says samples sharing events route to `paired`; the
     route needs the same kind and an overlap of at least 0.5 of both tables.
   - N-r3-2: a `paired` or `stepwise` run whose matched events give no defined step reports `ok` with m = 0 (each row
     carries its reason); a family-level note or warning at m = 0 would stop "n_rejected 0" being read as agreement.
   - N-r3-3: the `paired` entry of `core-stats-commands.md` and the CHANGELOG `paired` clause do not yet say that a
     step with nothing at risk has a null p (out of m) and that no matched event gives `incomplete`.
   - N-r3-4 (cosmetic): the [0, 1] range check of a `samples-unpaired` threshold override runs before the core's
     condition-name check, so `paired` with that override reports the range error (exit 2 either way).
5. Review r4 (ACCEPT, no B or C). Its notes:
   - N1: "test_batch_privacy 1 OK" counts the module; it has 4 tests, all OK at both commits.
   - N2: the 23 class-2 modules reached through `check_instruction_text.py` and the 4 through
     `reference_inventory.py` do read VALIDATION.md through those scripts. They never run the scan, and the scanners'
     own tests (test_check_instruction_text, test_reference_inventory) are in the readers set. The 57 class-3 and
     help-runner modules are whole-tree loaders or `--help` runners of skill scripts. Neither depends on VALIDATION
     text, and all of them ran in this morning's units campaigns.
   - N3: hpa-wn23 drained again at 14:32:42Z and 14:44:14Z. wn16, wn17 and wn32 drained at 03:59-05:03Z. SEL-6 used
     none of them after the incident, and the step-10 runs got the NUL, window and drain scan.
   - N4: the capability-matrix row still says "login node, 2026-12-11". The run of record is Slurm (job 8360709_0,
     hpa-wn11). This is a docs change for integration or the gate.
   - N5: `check_host_neutral.py` reads VALIDATION.md and has no unit test. static-final covers it, and it passes.
