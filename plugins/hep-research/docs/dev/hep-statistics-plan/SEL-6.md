# SEL-6 Cutflow comparison and synchronization

- Spec: Part B §6.6 SEL-6 (`cutflow_stats.py compare`); A5.2 row 3.2, P1, goals C; dependencies R10b, TST-2 (merged)
- Branch / FORK: hepstats/sel-6 / 36fc8afc66af203268240c57014c9d06af26c0ae (hepstats/integration after R3a)
- Status: in progress (steps 2-7)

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
| stepwise | conditional-efficiency-comparison | per step eps_A vs eps_B; Fisher exact (unit/constant both sides) or normal with delta-method variances; Holm/Bonferroni | `samples-unpaired` shared-key fraction <= 0 (route -> paired), `samples-independent` (declared, warn; only when pairing cannot be checked), `effective-sample-size` >= 10 [Proposal] (warn) |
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
- Statuses: masked steps are listed and skipped (not incomplete); undefined conditional efficiencies (zero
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

## Verification
- Baseline: (pending: static and targeted-modules campaigns at FORK)
- Tests: (pending)
- Full checks: (pending)

## Independent review

## Step 0 default tools
Not applicable (R4 only).

## Test timings and optional modules
(pending)

## Deferred metamorphic tests
None: `test_cutflow_compare.py` has its own metamorphic tests (side swap, event-row permutation).

## Batch runs

## Open issues
