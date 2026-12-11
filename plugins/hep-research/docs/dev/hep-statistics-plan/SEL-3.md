# SEL-3 Correlations between cuts and factorization

- Spec: Part B §6.6 SEL-3 (A5.2 row 3.2, P1, goals C; dependencies R10b, TST-2, both merged)
- Branch / FORK: hepstats/sel-3 / 36fc8afc66af203268240c57014c9d06af26c0ae (hepstats/integration after R3a)
- Status: in progress (steps 2-7)

## Current state check
- Search commands (worktree at FORK): `rg -n -i 'n-1 eff|n−1|n-minus-1|nminus1|n_minus_1|minus-one' --type py --type md`;
  `rg -n -i 'factoriz'`; `rg -n -i 'odds.ratio|fisher_exact|fisher exact' --type py`; `rg -n -i thinning
  skills/hep-statistics/scripts/global_significance.py`; `rg -n -i overlap skills/hep-statistics/references/statistical-tools.md`;
  `rg -n correction_category_repeated --type py`; `rg -ln 'cutflow/1' --type py`.
- Existing implementations found:
  - N−1 efficiencies: none anywhere (the N−1 hits are interpolation orders and toy indices). As the spec says.
  - Factorization: hep-measurement `references/correction-chain.md:22` "Factorized efficiency" with the "Factorization
    bias" paragraph at :38 (chained denominators; test by measuring the total directly and comparing with the product,
    binned; correct or carry a systematic). `measurement.correction_category_repeated`
    (`skills/hep-measurement/scripts/review_measurement_spec.py:59`) refuses the same efficiency named twice; not a
    factorization check. No 2×2 odds ratio or Fisher test in any tool (the only "odds ratio" hits are hep-ml prior-ratio
    arguments). As the spec says.
  - Overlapping regions: `skills/hep-statistics/scripts/global_significance.py:8` (binomial thinning keeps nested
    selections correlated in toys); `statistical-tools.md:89` asks producers to say whether signal regions overlap. No
    yield covariance from event flags. As the spec says.
  - Inputs that now exist (phase 3): `cutflow/1` (R10b) — `contracts/cutflow.py` `read_cutflow`, schema
    `contracts/schemas/cutflow.json` with an optional event table (CSV, sha256-bound, `flag_semantics` predicate or
    cumulative, `weight_column`, `step_weight_columns`, `key_columns`); example
    `skills/hep-measurement/assets/cutflow.synthetic.json` with `cutflow.synthetic.events.csv` (predicate flags).
    `core/stats/multiplicity.py` (TST-2: `adjust`, `reject`, Holm/Bonferroni/Sidak/BH/BY). `efficiency.py` (SEL-1:
    Wilson/Jeffreys with the Brown-Cai-DasGupta modification, Clopper-Pearson, Wald on request, `weighted`,
    `weighted_bootstrap`).
- Differences from the spec's "Current state": none. Note for the scope: the spec places SEL-3 as subcommand
  `factorization` of `cutflow_stats.py`, a file SEL-2 creates in parallel from the same FORK (untracked in the SEL-2
  worktree at the time of reading, with its tool contract and, per the spec, `references/cutflow-statistics.md`).

## Scope
As specified, with one placement deviation (coordination, not a change of content):
- **Own script instead of a subcommand of `cutflow_stats.py`.** SEL-2 creates `cutflow_stats.py`, its tool contract
  and the shared reference in parallel; a second creation of the same files on this branch is an add/add conflict that
  the block-3 resolver refuses (A4 #9). The orchestrator asked to keep to SEL-3's own files. SEL-3 therefore ships
  `skills/hep-statistics/scripts/cutflow_factorization.py` (tool contract `cutflow_factorization.json`) with the
  operations `n-minus-one`, `factorization`, `bootstrap` and `overlap`; the command reference is a new section of
  `core-stats-commands.md`. Follow-up after both are integrated (orchestrator or SEL-4..6): a `factorization`
  dispatch in `cutflow_stats.py` and a link from `cutflow-statistics.md`, if wanted. Recorded as a deviation from the
  spec's file layout (A6.1 #1).
- Topic text: hep-measurement owns `correction-chain.md`; SEL-3 appends one paragraph with a link to the command
  reference (pre-approved Q4).

## Design
Files (own): `skills/hep-statistics/scripts/cutflow_factorization.py`; `contracts/tool_contracts/cutflow_factorization.json`
(tool contract 1.2.0, four operations with applicability blocks; no schema, vocabulary or CONTRACTS_VERSION change);
`tests/skills/hep_statistics/test_cutflow_factorization.py`; `tests/core/metamorphic_cases_sel3.py`;
`docs/dev/hep-statistics-plan/studies/SEL-3/factorization-acceptance.prereg.json`.
Shared files appended to (one block or line each; SEL-2 and other phase-3 packages append to the same files):
`core/stats/applicability_table.json` (regenerated: one new entry block), `docs/capability-matrix.md` (one Capabilities
row after the last row, four rows at the end of "Applicability declarations"), `CHANGELOG.md` (entry under
Unreleased), `VALIDATION.md` (section HEPSTATS-SEL3-FACTORIZATION at the end), `tests/core/metamorphic.py` (one
CASE_MODULES line), `tests/contracts/test_reconstruction_old_recipes.py` (one LATER_CONTRACTS line),
`tests/skills/test_cli_robustness.py` (one MISSING_FILE_ARGS line), `skills/hep-statistics/references/skill-scripts.md`
(one line before the last bullet), `core-stats-commands.md` (Contents item 25 and a section at the end; SEL-2 may also
take number 25: renumber at block 3), `applicability.md` (one sentence after the UNC-3 one), hep-statistics README
(one script line and the script count fifty-two -> fifty-three: the count line is an edit of an existing line that
SEL-2 also edits; the orchestrator sets the final count at block 3, as after TST-2 + SEL-1), hep-measurement
`correction-chain.md` (one appended paragraph; pre-approved Q4); generated `tools/skill_scripts.json`,
`docs/reference-inventory.*`. Not edited: SKILL.md and `core-stats-guide.md` (no Step 0 route; the script is reached
through `skill-scripts.md` and the command reference), `docs/capability-map.json` (SEL-1 precedent: the
capability-matrix row carries the capability), `tools/module_timings.json` (listed below).

Interfaces (all read a cutflow/1 file through `contracts/cutflow.py read_cutflow`; a rejected document exits 2; the
sample needs an event table that the validator read):

| Operation | Method id | Conditions (on_fail) | Shared |
|---|---|---|---|
| n-minus-one | n-minus-one-efficiency | wald-requested (warn), weights-at-base (warn), event-weights-positive (route -> bootstrap), effective-sample-size >= 10 [Proposal] (route -> bootstrap), denominators-nonempty (warn) | none apply (reasons in the contract) |
| factorization | cut-factorization-2x2 | weights-at-base (warn), event-weights-positive (route), effective-sample-size (smallest Kish cell n_eff) >= 10 [Proposal] (route), delta-interval-counts (smallest cell count) >= 5 [Proposal] (warn, unweighted), correction-factor-defined (fail) | none |
| bootstrap | cut-factorization-bootstrap | bootstrap-replicates >= 1000 [Proposal] (warn), bootstrap-defined-fraction <= 0.01 [Proposal] (warn), estimates-inside-intervals (warn; review r1 C1), correction-factor-defined (fail, when pairs are present; review r1 B1) | none |
| overlap | region-overlap-covariance | count-model-declared (warn), variances-positive (warn) | none |

Declared rules (decisions of this package):
- Cut set: every step between the base and a cut must be a cut (else reject); an event "passes cut k" when its
  predicate flag is 1; the base population is the events surviving the base step. With cumulative flags, or an empty
  predicate inside the base population, the predicate is unknown: incomplete (exit 3, reasons `cumulative-flags`,
  `predicates-not-evaluated`), never imputed. No event table: incomplete (`no-event-table`), pointing to UNC-2.
- Weights: the event weight at the base step (`weight_column`, or the base's step weight); a weight change declared at
  a cut is not applied (warn). Unit and constant weights are counted (binomial intervals, Fisher test, exact odds-ratio
  interval); non-negative and signed weights use weight sums (effective-sample-size intervals, delta method, Wald test).
- Correction factor: C = W11 W / (WA WB); Var(log C) = sum_c g_c^2 S_c, g_11 = 1/W11 + 1/W - 1/WA - 1/WB, g_10 =
  1/W - 1/WA, g_01 = 1/W - 1/WB, g_00 = 1/W (independent Poisson cells; for unit weights equal to the multinomial
  value 1/n11 - 1/nA - 1/nB + 2 n11/(nA nB) - 1/N, since C is scale invariant); interval C exp(+-z sigma). Always
  reported for every pair; `extra_systematic_indicated` is the (corrected) test decision; the interpretation text says
  that a non-rejection does not show independence.
- Fisher test: two-sided, tables with pmf <= pmf(observed) (1 + 1e-7) (scipy's tolerance), computed from the
  hypergeometric pmf (vectorized, so that exact enumeration is fast); odds ratio: scipy.stats.contingency.odds_ratio
  (conditional MLE, exact interval) and the sample odds ratio; weighted: sample odds ratio with a log-scale delta
  interval.
- Multiple testing: core/stats/multiplicity.py adjust/reject, Holm by default (FWER under any dependence; the pairs
  share events); one pair is tested at the level; the choices exclude "none".
- Bootstrap: Poisson(1) event multiplicities in blocks of 100 replicates; replicates where C is undefined are left
  out and counted; test p = min(1, 2 (k + 1)/(B + 1)).
- Overlap: Cov(W_r, W_s) = C_rs (Poisson; data always) or C_rs - W_r W_s / N (simulation with `initial_count: fixed`,
  N the number of events in the table); each region uses its own step weight.

Test plan (four-part set, section 7.1): (1) oracles: Fisher p vs scipy.stats.fisher_exact and a math.comb sum; Var(log C)
vs the multinomial closed form; conditional odds-ratio interval vs an independent bisection on the noncentral
hypergeometric tails; N-1 interval vs efficiency.wilson; (2) coverage/acceptance: exact super-uniformity (pre-registered
grid), Holm family, exact recovery, weighted coverage of C (CMB-2 pattern, fast tier); (3) negative benchmarks:
incomplete and rejected inputs, the undefined correction factor (fail), the naive-quadrature counterexample; (4) ledger
and label propagation: every condition through main(), routes with method-switched, result_artifact.py and the
publication-gate summary. Metamorphic: weight scaling, swapping the two cuts, bootstrap seed reproducibility, and the
registered case `sel3-adjacent-cut-swap-statistical` (the statistical part of the section 7.3 adjacent-cut swap that
R10b left pending: eps_b(after c) / eps_b(before c) = C exactly; independent cuts: Fisher p > 0.05 and C's interval
covers 1; correlated cuts: both fail; seeds 202646010-11).

Tiers (A9.6, from the login-node run of the committed tests): every judged item is fast tier (exact summation; 2 x 2200
weighted toys of about 2000 events take about 2 s); the whole module runs in about 9 s of test time. No Slurm study.

## Verification
- Preregistration `studies/SEL-3/factorization-acceptance.prereg.json` committed in 1f63a0802 before any computation;
  never edited. All judged items are fast tier (committed tests in `test_cutflow_factorization`), so no study campaign.
  Why no study (review r1 N1): parts A and B are exact enumerations and closed-form recoveries, with no toys, so
  there is no toy count to place. Part C (the section 7.1 coverage, 2 x 2200 weighted toys) takes about 2 s, far
  below A9.3's 2 CPU-minutes for a job and A9.6's 60 s fast tier. SEL-3 is not on A9.6's list of likely studies.
  The A9.6 rule that fast-tier tests never claim the criterion is about criteria whose toy count does not fit the
  fast tier; here the pre-registered count fits.
  `SEL3_PRINT_RECORDED=1 python3 -m unittest tests.skills.hep_statistics.test_cutflow_factorization` prints every
  quoted number (review r1 N2). The uncorrected family rate and the exact delta coverage are now computed in
  committed tests; the delta coverage is also compared with the quoted values to within 0.0015.
- Acceptance (login node, lrun, Python 3.13, NumPy 2.4.6, SciPy 1.17.1, 2026-12-10), all met:
  - Fisher super-uniformity (exact enumeration, 5 N x 25 margins x 4 levels): largest P(p <= alpha)/alpha 0.20, 0.33,
    0.82, 0.78, 0.81 at N = 4, 8, 15, 30, 50 (criterion <= 1 + 1e-12 relative to alpha).
  - Holm family over three pairs (exact): largest FWER 0.45 alpha; the uncorrected family (recorded, not judged)
    reaches 1.51 alpha (N = 12, all p = 0.5, alpha 0.3173 -> 0.478).
  - Exact recovery (C, sample odds ratio, N-1 efficiencies, overlap covariance, Poisson and fixed): all within 1e-12.
  - Weighted coverage of C (2200 toys each, seeds 202646001/202646002): 0.682 and 0.684 (threshold 0.6527, binomial
    error 0.0099); pull means 0.007 and -0.039, widths 1.006 and 1.007.
  - Recorded only: exact coverage of the unweighted delta interval, independent/correlated, 0.698/0.656 (N = 20),
    0.686/0.681 (50), 0.684/0.681 (100), 0.683/0.682 (200).
- Tests (login node, lrun): test_cutflow_factorization 30 OK; test_metamorphic 26 OK (case
  `sel3-adjacent-cut-swap-statistical` ran); 23 reader modules (test_cutflow_factorization,
  test_reconstruction_old_recipes, test_applicability_contracts, test_applicability_tools, test_tool_contract,
  test_core_stats_guide, test_skill_scripts, test_python_compat, test_reference_inventory, test_reference_links,
  test_doc_consistency, test_shipped_links, test_capability_map, test_documented_output_claims, test_routing_tables,
  test_check_layering, test_reference_soft_budget, skills.test_cli_contract, test_intervals_studies, test_metamorphic,
  test_skill_resources, test_check_instruction_text, test_cli_robustness): 292 OK, 1 skipped, 774 s.
- Step-7 tool checks at HEAD c0745bc91, all pass: `build_applicability_table.py --check`, `skill_scripts.py --check`,
  `reference_inventory.py --check`, `capability_map.py --check`, `insert_interpreter_guard.py --check`,
  `check_layering.py`, `check_instruction_text.py`, `check_wiring.py --since FORK`, `measure_entrypoints.py --no-cli`,
  `check_routing_static.py`, `contracts/tool_contract.py` on the new contract (with the help check),
  `check_naming.py --base BASE_COMMIT` (after renaming `_root` to `_plugin_root`); CHANGELOG and VALIDATION diffs are
  append-only; `sci-fixes.json` untouched.
- Module selection for the units campaigns: `modlist2.py` (FORK..HEAD) gave 701 modules including test_batch_privacy
  (class 1/2/3, readers, help runners; 117 are selected first through `core/stats/applicability.py`); added by hand
  `tests.core.test_intervals_studies` (importlib gap, loads INF-1 study scripts). Excluded modules were grepped for
  `sys.path.insert`/`import_module`/`run_path`/`spec_from_file_location`; the only hits naming a changed area are
  `tests.adapters.test_calo_scenarios` (word "multiplicity" in a calorimeter scenario, not `core/stats/multiplicity.py`:
  no edge) and `test_intervals_studies` (added). Registered profile tests are covered by the static check (ruling
  2026-12-07). `test_batch_privacy` runs as its own single-chunk campaigns. Files in `$HUB/.hepstats/SEL-3/`.
- After review r1 (login node, lrun, HEAD c3a0dede7): test_cutflow_factorization 35 OK (9.9 s); 10 reader modules
  (test_applicability_contracts, test_applicability_tools, test_reconstruction_old_recipes, test_capability_map,
  test_metamorphic, test_doc_consistency, test_reference_inventory, test_documented_output_claims, test_reference_links,
  test_tool_contract) 162 OK; tool_contract.py, build_applicability_table --check, skill_scripts --check,
  reference_inventory --check, capability_map --check, insert_interpreter_guard --check, check_wiring --since FORK,
  check_naming --base BASE_COMMIT, check_routing_static, check_instruction_text: all rc 0.
- After review r2 (HEAD 6924c83af): test_cutflow_factorization and test_metamorphic 62 OK; test_reference_inventory,
  test_doc_consistency, test_documented_output_claims 17 OK; the step-7 tool checks above all rc 0 again.
- Full checks (step 7), FORK 36fc8afc6 against HEAD 6924c83af (the code and shipped docs at the branch head; later
  commits change only this record), completed 2026-12-11:
  - static-fork (hpa-wn14) and static-head3 (hpa-wn11): 30 pass, 2 skip, 0 fail each; no check differs.
  - privacy-fork and privacy-head4 (both hpa-wn14): test_batch_privacy OK at both.
  - Units, 701 modules, from the chunks that are valid under the incident rule (Batch runs). FORK: units-fork2 c0000,
    c0012, c0013, c0018 and c0023, plus units-fork3. HEAD: units-head3 c0000, plus units-head4 and units-head5. Every
    module has a result on both sides: 698 OK at FORK and 699 at HEAD. The comparison is in
    `$HUB/.hepstats/SEL-3/units-final-compare.txt`; four modules differ:
    - test_cutflow_factorization: import error at FORK (the module is new), 36 OK at HEAD.
    - test_metamorphic: 25 tests at FORK, 26 at HEAD (the sel3 case), OK at both.
    - test_multiple_testing: FAILED at FORK (units-fork3 c0019, and units-fork2 c0024 before it), OK at HEAD. A
      Hypothesis property (`test_adjusted_bounds_and_nesting`) found the falsifying example ('bonferroni', 'sidak',
      [0.25], 0.25). SEL-3 changes neither the test nor `core/stats/multiplicity.py`, so this is a pre-existing
      property failure that the random search does not hit on every run. Reported to the orchestrator; not a SEL-3
      regression.
    - test_executor_b2: FAILED at HEAD (units-head5 c0012, hpa-wn14). `test_a_child_that_stops_short_of_its_
      acknowledgements_is_bounded` got "acknowledged 0 of 2 within 2 s" (a 2-s timing bound); OK at FORK. SEL-3 changes
      no hep-computing file, and the module has no edge to the SEL-3 diff. Rerun three times at HEAD on the login
      node (lrun): 31 tests, OK (2 skipped), each time. Timing flake, not a regression.
  - Scans: no NUL bytes, truncated logs, bad JSON, "Failed to find font" or TimeoutExpired in any chunk counted.
    The chunks counted valid were rescanned for NUL bytes at 11:28Z. The redo chunks ran 11:04-12:29Z on hpa-wn11,
    wn14 and wn18, none of them drained (drains unchanged since 07:37Z, plus wn23 at 13:12Z, which is excluded). The
    latest 2-h window closes at 14:29:05Z (units-head4 c0001 ended at 12:29:05Z).
  - No shipped document changed after 6924c83af, so no readers rerun is needed.

## Independent review
Round r1 (fresh context, 2026-12-11, `$HUB/.hepstats/tmp/review-SEL-3/review-r1.md`): ACCEPT-CONDITIONAL; every
judged number was reproduced independently. Findings and how they were handled:
- B1 (weighted routes lost `correction-factor-defined`): fixed. `run_bootstrap` now checks the condition whenever
  pairs are present, and it is declared in the bootstrap operation of the contract (table regenerated). A pair whose
  observed C is undefined gets `p_value` null with a reason, so the family reports no decision and
  `extra_systematic_indicated` is null. New negative test `test_undefined_correction_factor_fails_on_both_weighted_routes`
  covers non-negative weights with W11 = 0 (Kish route) and signed weights with W11 < 0 (positivity route): both
  exit 1, failed.
- C1 (signed-weight N-1 estimates outside their intervals): new warn condition `estimates-inside-intervals` in
  the bootstrap operation (an estimate outside [0, 1] or outside its percentile interval), tested in the same test;
  `test_positive_weight_bootstrap_estimates_pass_the_interval_check` covers the passing case.
- C2: SEL-3 added to the `measurement-design` items of `docs/capability-map.json`; `capability_map.py --write` run.
- C3: step 7 campaigns re-prepared at the new HEAD (Batch runs).
- N1, N2: see Verification. N3: VALIDATION now says tables without an estimate are negligible (P(n11 = 0) = 1.9e-5 at
  N = 20). N4: core-stats-commands.md documents that the weighted Wald test is anti-conservative just above the
  n_eff route threshold (0.129 and 0.169 at nominal 0.05, values from the review's probe6, not re-run here) and
  recommends `bootstrap` there. N5: steps without a flag column are refused as cuts (exit 2;
  `test_not_applicable_step_is_refused_as_a_cut`). N6: `--n-boot` below 100 is rejected on every operation
  (`test_n_boot_below_100_is_rejected_without_a_route`). N7: `validated_by` names only the test module. N8: later
  commits use the A3.2 subject format. N9: for the orchestrator's A7.3 report (Open issues 1). N10: the
  MISSING_FILE_ARGS line moved to the end of the dict.

Round r2 (focused, 2026-12-11, `$HUB/.hepstats/tmp/review-SEL-3/review-r2.md`): ACCEPT-CONDITIONAL; B1, C1, C2
fixed without regressions; C3 (step 7) open. Handled:
- C4 (unweighted route with undefined C still reported a Fisher decision): fixed in `factorization_pairs`. A pair
  without C gets `p_value` null with a reason on every route, so there is no decision, the interpretation is "no
  test: the correction factor is not defined", and Holm runs over the defined pairs only. Tests: the unweighted twin
  (cells 0/40/40/40) in `test_undefined_correction_factor_fails`, and `test_holm_runs_over_the_defined_pairs_only`.
- N11 (`overlap` accepted a step without a flag column): refused (exit 2), tested in
  `test_not_applicable_step_is_refused_as_a_cut`.
- Merge anchor (SEL-2 review note): the CASE_MODULES line of `tests/core/metamorphic.py` moved to the start of the
  tuple. hepstats/sel-2 inserts its line after the t1 line, so one unchanged line separates the two hunks (the r3
  trial merge was clean; wording corrected after review r3 N12).

Round r3 (focused, `$HUB/.hepstats/tmp/review-SEL-3-r3/review-r3.md`): ACCEPT, no B or C findings. N12 (anchor
wording) is corrected above. N13 (long lines in core-stats-commands.md and CHANGELOG) and N14 (a redundant `elif`, and
the Holm test checks that adjusted p-values exist but not their values) are left as they are: the code and the
shipped docs stay at 6924c83af, which the step-7 campaigns run.

## Step 0 default tools

## Test timings and optional modules
- New module `tests.skills.hep_statistics.test_cutflow_factorization`: about 9 s test time, about 36 s wall (login
  node, lrun). `tests.core.metamorphic_cases_sel3` is a case module run by test_metamorphic (about 1 s). No module needs
  pyhf or ROOT.

## Deferred metamorphic tests
None. The statistical part of the adjacent-cut swap that R10b deferred to SEL-2/SEL-3 is now
`sel3-adjacent-cut-swap-statistical` (registered in `tests/core/metamorphic.py`); the owners of the R10b/T1 Pending
entry may narrow it.

## Batch runs
Prepared with block 5 and `add_exclude_wn10.sh` (8-node exclude list; THROTTLE=12 for the units campaigns); the
orchestrator submits. Every plain block-5 request (-1, -3, -5, -7, -9, -11, -13, -15, -17, -19, -21, -23, -25, -27, -29, -31, -34, -36, -38, -40, -42, -44) is withdrawn. Resume
file `$HUB/.hepstats/jobs/SEL-3/resume.json`.

First round (2026-12-11, HEAD c0745bc91): the approver rejected units-fork-6 and units-head-8 on item 5, because
`timing.summ` was not a slowest-run figure and several chunks held two modules over 300 s. static-head-4 and
privacy-head-12 were approved but superseded by the review r1 fixes and are withdrawn.

Second round: module list `$HUB/.hepstats/SEL-3/units2.list` (one `+`-joined token, 701 modules; rebuilt with
modlist2 at c3a0dede7, same set as before). Ordered by `order2.py` on `pess.summ`: each module's MAX over
`tools/module_timings.json`, `timing.summ`, the `slow_modules` and timeouts of 145 gate and campaign check-run records,
and the modules-mode logs. The order puts at most one module over 300 s in a chunk (29 such modules, 30 chunks of 24),
with a pessimistic largest chunk of 1402 s (1549 s with the approver's `tmax.json`, still one heavy module per chunk). Dry-run argparse proof `units2.dryrun.txt` (30 ranges, 0 failed).

Ceph incident 2026-12-11: ceph stalled about 07:20-07:50Z, and wn01, wn12, wn13, wn21, wn23, wn24 and wn30 were
drained for ceph_write_problem at 07:30-07:37Z. Some files were NUL-padded. Refined suspect rule (orchestrator): a
chunk is suspect if (a) its node was drained within 2 h after the chunk ended, (b) it overlapped 07:20-07:50Z, or
(c) its scan shows NUL bytes, truncation, a subprocess TimeoutExpired or an abnormal wall time. Chunks that ended
before 07:20Z on undrained nodes with clean scans stay valid. Suspect chunks are rerun as new campaigns with exactly
their modules in the same per-chunk layout (map in resume.json `chunk_map`). The timing check uses the per-module MAX
sources, with test_cutflow_factorization counted at its HEAD runtime (about 36 s): at most one module over 300 s per
chunk. Re-scan at 11:28Z of the chunks counted valid (static-fork, static-head3, privacy-fork, privacy-head4,
units-fork2 c0000, c0012, c0013, c0018, c0023, units-head3 c0000): no NUL bytes, every JSON parses.

| Request | Campaign | Mode | Commit | Chunks | Resources | Status |
|---|---|---|---|---|---|---|
| SEL-3-static-fork-2 | static-fork | check (static, 1 shard, 2 jobs) | 36fc8afc6 (FORK) | 1 | 8 CPU, 16 GB, 2 h | done, hpa-wn14 (not drained) |
| SEL-3-privacy-fork-10 | privacy-fork | modules (test_batch_privacy) | 36fc8afc6 (FORK) | 1 | 1 CPU, 2 GB, 1 h | done, hpa-wn14 (not drained) |
| SEL-3-units-fork-6 | units-fork | modules, pilot | 36fc8afc6 | 24 x 30 | 1 CPU, 2 GB, 1 h | rejected (timing), withdrawn |
| SEL-3-static-head-4 | static-head | check | c0745bc91 | 1 | 8 CPU, 16 GB, 2 h | approved, superseded, withdrawn |
| SEL-3-units-head-8 | units-head | modules, pilot | c0745bc91 | 24 x 30 | 1 CPU, 2 GB, 1 h | rejected (timing), withdrawn |
| SEL-3-privacy-head-12 | privacy-head | modules | c0745bc91 | 1 | 1 CPU, 2 GB, 1 h | approved, superseded, withdrawn |
| SEL-3-units-fork2-14 | units-fork2 | modules, pilot (c0000) | 36fc8afc6 (FORK) | 30 x 24 (last 5), throttle 12 | 1 CPU, 2 GB, 1 h | c0000 done, hpa-wn17, ended 02:37:42Z (wn17 drained 04:38:50Z, 2 h 01 min later: outside the window) |
| SEL-3-static-head2-16 | static-head2 | check | c3a0dede7 | 1 | 8 CPU, 16 GB, 2 h | approved, superseded by the r2 fixes, withdrawn |
| SEL-3-units-head2-18 | units-head2 | modules, pilot (c0000) | c3a0dede7 | 30, same list | 1 CPU, 2 GB, 1 h | approved, superseded by the r2 fixes, withdrawn |
| SEL-3-privacy-head2-20 | privacy-head2 | modules (test_batch_privacy) | c3a0dede7 | 1 | 1 CPU, 2 GB, 1 h | approved, superseded by the r2 fixes, withdrawn |
| SEL-3-static-head3-22 | static-head3 | check | 6924c83af | 1 | 8 CPU, 16 GB, 2 h | done, hpa-wn11 (not drained) |
| SEL-3-units-head3-24 | units-head3 | modules, pilot (c0000) | 6924c83af | 30, same list | 1 CPU, 2 GB, 1 h | c0000 done, hpa-wn14 (not drained) |
| SEL-3-privacy-head3-26 | privacy-head3 | modules (test_batch_privacy) | 6924c83af | 1 | 1 CPU, 2 GB, 1 h | done but SUSPECT: hpa-wn16 ended 04:02:21Z, drained 05:03:10Z; redone as privacy-head4 |
| SEL-3-units-fork2-30 | units-fork2 | modules, full c0001-c0029 | 36fc8afc6 (FORK) | 29 | 1 CPU, 2 GB, 1 h | done; 25 chunks SUSPECT (wn12/wn13 drained 07:30-07:37Z within 2 h; NUL logs in c0001, c0024), redone as units-fork3 |
| SEL-3-units-head3-32 | units-head3 | modules, full c0001-c0029 | 6924c83af | 29 | 1 CPU, 2 GB, 1 h | done; all of c0001-c0029 SUSPECT: c0001-c0012 under (b) and (c) (subprocess timeouts in 6 modules, NUL logs), redone as units-head4; c0013-c0029 under (b) (ran 07:40:29-07:50:20Z), redone as units-head5 |
| SEL-3-privacy-head4-33 | privacy-head4 | modules (test_batch_privacy), pilot = the single chunk | 6924c83af | 1 | 1 CPU, 2 GB, 1 h | done, hpa-wn14, OK (-28, a full-kind request for it, withdrawn) |
| SEL-3-units-fork3-35 | units-fork3 | modules, pilot c0000 | 36fc8afc6 (FORK) | 25 x 24 (last 5): the suspect units-fork2 chunks | 1 CPU, 2 GB, 1 h | c0000 done, hpa-wn11 11:04-11:11Z, scan clean |
| SEL-3-units-head4-37 | units-head4 | modules, pilot c0000 | 6924c83af | 12 x 24: units-head3 c0001-c0012 | 1 CPU, 2 GB, 1 h | c0000 done, hpa-wn11 11:20-11:30Z, scan clean (window closed 13:30Z) |
| SEL-3-units-head4-45 | units-head4 | modules, full c0001-c0011 | 6924c83af | 11 | 1 CPU, 2 GB, 1 h | done 12:20-12:29Z, hpa-wn14/wn18, scan clean |
| SEL-3-units-head5-39 | units-head5 | modules, pilot c0000 | 6924c83af | 17 x 24 (last 5): units-head3 c0013-c0029 | 1 CPU, 2 GB, 1 h | c0000 done, hpa-wn11 11:04-11:09Z, scan clean |
| SEL-3-units-fork3-41 | units-fork3 | modules, full c0001-c0024 | 36fc8afc6 (FORK) | 24 | 1 CPU, 2 GB, 1 h | done 12:16-12:27Z, hpa-wn11/wn14, scan clean |
| SEL-3-units-head5-43 | units-head5 | modules, full c0001-c0016 | 6924c83af | 16 | 1 CPU, 2 GB, 1 h | done 12:10-12:19Z, hpa-wn11/wn14, scan clean |

## Open issues
1. Layout deviation (A6.1 #1): the operations live in a new script `cutflow_factorization.py`, not as subcommands of
   `cutflow_stats.py`, because SEL-2 creates that file in parallel from the same FORK. Merging them later is a
   follow-up for whoever owns both.
2. Shared lines with SEL-2: the script count line of `skills/hep-statistics/README.md` ("fifty-three") and Contents
   item 25 of `references/core-stats-commands.md`; the orchestrator resolves them at block 3. Shared files appended to:
   CHANGELOG.md, VALIDATION.md, docs/capability-matrix.md, tests/core/metamorphic.py (CASE_MODULES),
   tests/skills/test_cli_robustness.py (MISSING_FILE_ARGS), tests/contracts/test_reconstruction_old_recipes.py
   (LATER_CONTRACTS), references/skill-scripts.md, references/applicability.md, hep-measurement
   references/correction-chain.md; regenerated applicability_table.json, skill_scripts.json, reference-inventory.*.
3. The odds-ratio exact recovery is judged on the sample odds ratio (the population value of a constructed
   population); the conditional MLE that is also reported differs from it by design and is checked against an
   independent noncentral-hypergeometric oracle instead.
