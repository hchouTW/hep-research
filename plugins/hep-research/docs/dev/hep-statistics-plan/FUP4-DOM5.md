# FUP4-DOM5 DOM-5 capability grade, sigma_comb wording, study-script naming

- Spec: Part B §6.8 DOM-5 (acceptance), §8 (capability status definitions), §7.1 (four-part test set), §4 R2
  acceptance (R1 agreement rule, power tolerance 0.02 relative `[Proposal]`, spec line 1573), line 1521 (`[Proposal]`
  = overridable default). Source of the items: gate-4 open items (`$HUB/.hepstats/tmp/gate4-eval/gate4-eval-9a53e877a.md`
  lines 115 and 120; `gate4-conditions-0f4aa6111.md` line 45), USER 2026-12-19 "fix Open items recorded at gate 4".
- Branch / FORK: hepstats/fup4-dom5 / cb5eef14fbe6e877205a038f02656956565a0c34 (main 0.82.0).
- Status: WAITING_APPROVAL for the new static-head request (section "User decisions 2026-12-20"); Open issues 1 and 2
  resolved by the user on 2026-12-20. Docs only: no code, test, study, asset or
  contract changed; no number changed.

## Current state check
- Read at FORK: the gate-4 evaluation (items above), `DOM-5.md` (656 lines; open issues 5, 7, 8 and the step-9 and
  second-review sections), the capability-matrix row (`docs/capability-matrix.md` line 164, grade "pending"), the
  capability map (item DOM-5 of `fits-and-limits`; its State says what exists, not a grade, §8), both preregistrations
  and `yellin_coverage2.py` (verdict, lines 208-273), VALIDATION HEPSTATS-DOM5 / -FOLLOWUP, the verdict files
  `$HUB/.hepstats/DOM-5/yellin-coverage{,2}.verdict.json`.
- `git log 9a53e877a..cb5eef14f` over `docs/dev/hep-statistics-plan/studies/DOM-5`, `rare_event_limits.py`,
  `DOM-5.md`, `tools/naming_known_gaps.json`, the capability map and matrix: no commit. Nothing changed after gate 4.
- **Item 3 (6 check_naming findings) is already resolved at FORK, before gate 4.** Evidence:
  - The six findings (`pl_cache`, `pl_point`, `pl_limit`, `test`, `one` twice in `yellin_coverage.py`) came from
    DOM-5-static-head-4 at cc351b0bb. They were fixed by the behaviour-neutral rename commit 13ee62a35 (DOM-5 step 9;
    byte-identical chunk outputs and verdict, `$HUB/.hepstats/tmp/DOM-5/b3/sha256.txt`). The two later findings
    (`te`, `new`) were handled in 069688794: `new` renamed, `te` waived in `tools/naming_known_gaps.json` (entry
    `N1:docs/dev/hep-statistics-plan/studies/DOM-5/yellin_coverage2.py#<module>/te`, "pending maintainer approval").
  - `git merge-base --is-ancestor`: 13ee62a35 and 069688794 are both ancestors of 9a53e877a (the gate-4 commit) and of
    FORK. `grep` finds no `pl_cache|pl_point|pl_limit|def one` in `yellin_coverage.py` at FORK.
  - DOM-5-static-head3-38 (069688794): `naming` passes, all 33 checks equal to static-fork.
  - FUP4-LAYER-static-fork-2 (at FORK cb5eef14f, job 8600439_0): 31 pass, 0 fail, 2 skip; `naming` passes.
  - This package, login node with lrun, at FORK: `python3 tools/check_naming.py --base f687d6425` (BASE_COMMIT):
    rc 0, status pass, new_findings 0, baseline_grown 0, known_gaps_applied 985, stale 5 (none in DOM-5 files)
    (`$HUB/.hepstats/FUP4-DOM5/check_naming_fork.json`).
  - The gate-4 text (line 120) was copied from the progress GATE-4 items written at DOM-5's first static-head
    (2026-12-17), before the fix. Item 3 is dropped from scope.
  - What remains of it is not this item: the `te` waiver against spec line 461 ("only shrinks ... never adds one") is
    DOM-5 open issue 8 (user and maintainer), unchanged here. `yellin_coverage2.py` is pinned by sha256 in its approved
    preregistration and its study has run, so it is frozen and stays unedited; the waiver is the mechanism
    `check_naming.py` documents (the "waivers" list of `tools/naming_known_gaps.json`).
- Items 1 and 2 are open at FORK as stated.

## Scope
- (1) Grade the DOM-5 row from recorded evidence (done; below). (2) Proposed spec wording for sigma_comb (below, for
  the user); the plugin's own text checked. (3) Dropped: already done at FORK (above).
- No new acceptance study is run. The rules would require one only if the user keeps the spec's default power
  tolerance; that is the user question (Open issues 1), with a cost estimate.

## Design

### 1. Capability grade
Evidence per part of the four-part test set (§7.1), all recorded before this package:

| part | evidence | status |
|---|---|---|
| 1 oracle | `test_rare_event_limits.py` (45 OK): C0 vs Monte Carlo and a 150-digit sum, zero-event limit, registered C_max-bar table reproduced, Yellin paper Eq. 2, the 2.3026 floor, Eq. B1, Table I n = 1-37 within 1.5 %; Rolke endpoints vs closed forms; discovery vs UNC-4 and a direct Poisson sum | pass |
| 2 coverage | `yellin_coverage` (prereg a4fc0414): coverage 8/8, medians at b = 10 2/2 pass, agreement at b = 0.01 2/2 FAIL (preregistration defect: the reference's shared calibration error missing from sigma_comb). `yellin_coverage2` (prereg 9266a0e9): 12/12 PASS, with the agreement power condition at 10 % of median_PL | coverage and medians pass in both; agreement: see below |
| 3 negative benchmarks | negatives and `ConditionsThatFire` in `test_rare_event_limits.py` (every non-pass condition fired once) | pass |
| 4 label and ledger | ledger to `result_artifact.build`, declarations equal the contract, rolke toys carry the engine's neyman conditions | pass |
| R6 | applicability declared for all six operations (matrix lines 614-619, `test_applicability_contracts` 21 OK) | present |

- The agreement test is an R1 agreement-rule use outside coverage and CLs. The spec acceptance states no tolerance of
  its own, so the R2 default applies: power tolerance 0.02 relative `[Proposal]` (spec line 1573). `[Proposal]`
  values are overridable defaults (line 1521); overrides are recorded, and the user makes them (lines 1423, 1446).
  The 10 % in both preregistrations ("the precision at which a quoted rare-event sensitivity is used") was approved by
  the orchestrator as part of the prereg, not recorded as a user override. The user's A4 #5 decision of 2026-12-17
  kept "the other tolerances unchanged", which carried the 10 % over.
- At 0.02 the F tests are underpowered: (2.865 + 1.2816) x 0.021 = 0.088 > 0.02 x 2.29 = 0.046 (DOM-5 open issue 7).
  Under the spec default, `yellin_coverage2` is therefore INCONCLUSIVE on the agreement, by its own reading rule (5),
  and `yellin_coverage` FAILED. Part 2 is not established.
- Grade by §8: tested-in-declared-environment needs all four parts, so the row is below it:
  **demonstrated-on-synthetic-data** (the tool ran and its checks passed on synthetic inputs; DOM-8's
  "allowed couplings" row is the precedent for a row whose statistical acceptance is not yet established).
  "pending" is not a status of §8.
- If the user records the 10 % override, the row becomes **tested-in-declared-environment**, scoped to the six
  synthetic configurations (A-F) at CL 0.9 and naming both studies (the step-8 reviewer's recommendation, DOM-5 open
  issue 7), with no new study. Robust is not claimed either way. It needs tested-in-declared-environment first. The
  tool's property, metamorphic and fault-injection tests were also never mapped to the §7.4 classes.
- Change: `docs/capability-matrix.md` DOM-5 row, the grade text at its start, and "a change of grade is for the
  orchestrator and the user" reworded to match. All FAIL/PASS text is kept. CHANGELOG Unreleased: one bullet.
  VALIDATION: no entry (no new evidence; the grade comes from HEPSTATS-DOM5 and -FOLLOWUP as they stand).
- This does not go against `yellin_coverage2`'s reading rule (3), "any change of grade is a decision for the
  orchestrator and the user": the grade is set for the orchestrator's step-8 review, and the higher grade waits for
  the user.

### 2. sigma_comb: the plugin's own text
- Checked: the capability row, CHANGELOG (lines 313ff.), VALIDATION HEPSTATS-DOM5 / -FOLLOWUP (lines 5580-5710),
  `core-stats-commands.md`, `rare_event_limits.py` and its contract (`git grep` for sigma_comb, sigma_cal,
  median_PL, "calibration error" outside docs/dev). The plugin nowhere states the spec's incomplete sigma_comb as a
  rule. The row and VALIDATION already say the first prereg left the reference's calibration error out, and that the
  follow-up included it. No plugin text is wrong, so none was changed (CHANGELOG and VALIDATION are append-only in any
  case).

## Proposed spec wording (for the user)
The spec is the user's (A4); this package does not edit it. Line numbers are those of
`hep-statistics-task-en.md` v10.16.

**Edit A (required), Part B §6.8 DOM-5, Acceptance, first bullet (line 2083).**
- Old text: "and its median satisfies median_Yellin ≥ median_PL − z_{1−α/m}·σ_comb, with σ_comb from distribution-free
  order-statistic (binomial) intervals or a bootstrap of each sample median (the upper-limit distribution has atoms at
  low counts, for example the n = 0 limit, so the asymptotic standard error of a median is undefined), where median_PL
  is"
- New text: "and its median satisfies median_Yellin ≥ median_PL − z_{1−α/m}·σ_comb, with σ_comb = √(σ²_Yellin +
  σ²_PL + σ²_cal,PL): σ_Yellin and σ_PL from distribution-free order-statistic (binomial) intervals or a bootstrap of
  each sample median (the upper-limit distribution has atoms at low counts, for example the n = 0 limit, so the
  asymptotic standard error of a median is undefined), and σ_cal,PL the error of the toy calibration that every
  median_PL of the ensemble shares (k toys per grid value of the Neyman construction: √(α(1−α)/k) / |dp/dμ| at the
  limit, with dp/dμ a secant over a declared neighbourhood). σ_cal,PL is counted once, because it does not shrink
  with the number of data sets. Here median_PL is"

**Edit B (required), the second bullet (line 2084).**
- Old text: "The two medians agree, by the R1 agreement rule, when the background is negligible (background-only
  ensemble)."
- New text: "The two medians agree, by the R1 agreement rule with the σ_comb above (σ_cal,PL included), when the
  background is negligible (background-only ensemble)."

**Edit C (optional, general), Part B §4 R2 acceptance (line 1554).**
- Old text: "This **R1 agreement rule** (|Δ| ≤ z_{1−α/(2m)}·σ_comb) is for two implementations of the same quantity."
- New text: "This **R1 agreement rule** (|Δ| ≤ z_{1−α/(2m)}·σ_comb) is for two implementations of the same quantity.
  σ_comb includes, in quadrature and once, every error that all toys or data sets of one side share (a calibration
  table or toy construction common to the ensemble); such an error does not shrink with the number of toys."

**Edit D (only if the user chooses option (a) of Open issues 1), after Edit B.**
- Add: "The power tolerance of this agreement is 10 % of median_PL (overriding the 0.02 relative default of R2)."

Rationale. Every data set of the background-only ensemble is compared with the same toy-calibrated reference. The
reference's finite-toy error is then a common shift. It does not average down with N, and an order-statistic interval
or bootstrap of the sample medians cannot see it. At b = 0.01 almost every data set is empty, the medians are atoms,
and the order-statistic terms are zero. sigma_comb as written then measured only the binning (0.0082), and the
correct Yellin limit 2.3026 failed against a reference biased low by its 2000-toy calibration (mean 2.2753, sd 0.0484
over 200,000 simulated constructions; DOM-5 step 9). That was the cause of the `yellin_coverage` FAIL.

Tool behaviour it matches: `docs/dev/hep-statistics-plan/studies/DOM-5/yellin_coverage2.py` (`verdict`, lines
244-263; prereg `reference_calibration_error_rule`): sigma_comb = sqrt(sigma_Y^2 + sigma_ref^2 + sigma_cal_ref^2),
sigma_cal_ref = sqrt(alpha (1 - alpha) / k) / s, with s the lower median secant slope of each item's toy p over the
grid values at 0.9 L and 1.1 L, added once. Unit-tested in `test_rare_event_limits_study.py` (the atom case:
sigma_comb equals sigma_cal_ref). The coverage half of the bullet already has its σ_cal (C_max-bar table), and the
tool prints it (`rare_event_limits.py optimum-interval`, sqrt(CL (1 - CL) / 20000) = 0.0021 at CL 0.9); it is
unchanged.

Not proposed: a shared C_max-bar table term in the median comparison. The study did not use one: there the
optimum-interval agreement allows one grid step (tau). Requiring it would make the wording stricter than the evidence.

## Verification
- Baseline (static, FORK): FUP4-LAYER-static-fork-2 reused (brief): 31 pass, 0 fail, 2 skip, at cb5eef14f.
- check_naming `--base "$(cat $HUB/BASE_COMMIT)"` at FORK: pass, 0 new (above). At HEAD, only `.md` files changed,
  and check_naming reads Python code, CLI flags and contract vocabulary (N1/N5/N16), so its result cannot change. The
  static-head campaign rechecks it.
- Tests: no code or test file changed, so there are no new tests and no units campaign (brief: step-7 units only when
  code or test files change). The readers of the changed files were run on the login node with lrun (unittest), at
  HEAD (results under "Readers" below).
- Full checks: static-head at HEAD (block 5 + add_exclude_wn11, check mode). It is enough alone because the diff is
  two Markdown files (capability-matrix.md, CHANGELOG.md) and this record. The static layout runs every
  doc/link/inventory/packaging check that reads Markdown, and the direct readers ran above. No import closure reaches
  a .md file, so the class-2 rule adds nothing. Whole-tree scanners of JSON (test_coupled_backgrounds_m4) are not
  affected (no JSON changed).

### Readers (login node, lrun, unittest, 2026-12-20, working tree = the commit of this record)
Readers of `docs/capability-matrix.md` and `CHANGELOG.md` by `git grep` over tests, plus the brief's step-10 doc
scanners: all 24 modules OK (`$HUB/.hepstats/FUP4-DOM5/readers/summary.txt`).
test_acts_tracking 142 (35 skipped), test_adapter_declarations 3, test_calo_records 17, test_calo_stated_text 11,
test_photon_likelihood_records 21, test_photon_likelihood_stated_text 7, test_applicability_contracts 21,
test_four_part_step0 6, test_step0_robust 5, test_claim_statements 5, test_doc_consistency 10,
test_documented_output_claims 5, test_reference_links 6, test_check_instruction_text 3, test_check_ownership 10,
test_check_retired_names 3, test_check_wiring 14, test_ci_plan 26 (297 s), test_pyproject 13, test_scifix_ledger 23,
test_capability_map 18, test_validation_volumes 12, test_shipped_links 5, test_reference_inventory 2.

## Batch runs
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FUP4-DOM5-static-head-2 | full (check) | 8a9291bbc | static-head (check, static layout; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config 31c115dee062, bundle bf07f21027f9; cap 48 core-hours | requested 2026-12-20 04:11Z, awaiting approval | | | | | |

- FORK side: FUP4-LAYER-static-fork-2 (cb5eef14f, job 8600439_0, hpa-wn12, 31 pass, 2 skip), reused.
- The plain block-5 request FUP4-DOM5-static-head-1 is superseded (same bundle). Resume file:
  `$HUB/.hepstats/jobs/FUP4-DOM5/resume.json`. This table row is a docs-only append after 8a9291bbc; the request
  stays at 8a9291bbc.
- Nodes: `sinfo -R` at 04:10Z lists hpa-wn01 and wn13-wn20 drained (ceph_write_problem, 2026-12-19 ~04:10Z) and
  hp-rtx6kp01; with the exclusion list only hpa-wn05 and hpa-wn12 are schedulable. A fast failure there is a site
  fault.

## Open issues
1. **User (spec `[Proposal]` override; else A4 #5 for a new study):** the power tolerance of the DOM-5 agreement at
   negligible background, which decides the grade.
   - (a) Accept the preregistered 10 % of median_PL as a recorded override of the 0.02 default. Then the row becomes
     tested-in-declared-environment (scoped to A-F at CL 0.9, both studies named), with no new study, and Edit D
     goes in the spec. Cost: a row edit.
   - (b) Keep 0.02. The row stays demonstrated-on-synthetic-data until a new preregistered agreement study passes.
     Power needs (2.865 + 1.2816) x sigma <= 0.02 x 2.29 = 0.0458 at m = 12, so sigma_cal_ref <= 0.0111 and
     k >= about 7.4e4 reference toys per grid value at F (sigma_cal_ref ~ 3 / sqrt(k)); with only the 2 F tests
     (m = 2, z 2.241), k >= about 5.3e4. Estimated cost: the F reference build scales with k (F, 200 items: 12.2 s at
     k 2e4, so about 45-60 s at 7.5e4). That is about 0.1 core-hour for the F chunks, or about 0.5-1 core-hour for
     all 12 tests (50 chunks). The step-7/10 campaigns for a new study script add about 6-8 core-hours (DOM-5's units
     2.5 per side, static about 1 each). That is far under the 2000 share. It needs new seeds, a new prereg
     (orchestrator approval under the standing auto-continue), and a statement of how three results are read.
   - Recommendation: (a). The 10 % is a stated precision on a quoted sensitivity. Coverage, which is the property
     users rely on, passed 8/8 twice, and 0.02 on a median of about 2.3 asks for 0.046 in mu, below one
     optimum-interval grid step (0.05).
2. Spec wording (Edits A-C, D conditional) for the user; Edit A/B is independent of issue 1.
3. Unchanged, for reference: DOM-5 open issue 8 (`te` waiver vs spec line 461; user and maintainer).

## User decisions 2026-12-20 (relayed by the orchestrator) and the changes after them
- **Open issue 1, resolved, USER 2026-12-20: option (a).** The preregistered 10 % power tolerance of the DOM-5 median
  agreement at negligible background is accepted as a recorded user override of the 0.02 `[Proposal]` default.
- **Open issue 2, resolved, USER 2026-12-20.** Spec Edits A, B, C and D were applied by the orchestrator to the task
  spec, now v10.17, with a history line (`hep-statistics-task-en.md` line 2921).
- Changes after 1ce0e98c5:
  - Capability row: graded **tested-in-declared-environment**, scoped to configurations A-F at CL 0.9. It names both
    studies (yellin_coverage FAIL, yellin_coverage2 PASS under 10 %) and the dated user override. The sentence
    "the grade above is set for the orchestrator's review ..." now states the override as accepted. Robust is still
    not claimed: the §7.4 classes are not mapped.
  - CHANGELOG: a second Unreleased bullet that supersedes the first one's grade. The first bullet is not edited,
    because CHANGELOG is append-only against FORK (A3.1 numstat check: no deleted lines).
  - VALIDATION: new section HEPSTATS-DOM5-GRADE, without a new run. A3.1 asks for an evidence section, and spec line
    1446 says overrides of `[Proposal]` defaults are written down. It records the override, the evidence used and
    the scope.
  - Requirement for a tested row (R6a §7, `test_applicability_contracts`): the row names
    `contracts/tool_contracts/rare_event_limits.json`, and all six of its operations declare applicability. Rerun
    below.
- FUP4-DOM5-static-head-2 (8a9291bbc) is superseded and was not submitted. A new static-head request goes at the
  commit of this section (see Batch runs addendum).

### Readers at d7760845f (login node, lrun, unittest, 2026-12-20)
The 24 modules above plus `docs.dev.cr-propagation.test_workflow_check` (a VALIDATION path reader, brief), all OK
(`$HUB/.hepstats/FUP4-DOM5/readers2/summary.txt`). That includes test_applicability_contracts 21 (the requirement for
a tested row), test_validation_volumes 12, test_doc_consistency 10, test_scifix_ledger 23, test_reference_inventory
2, test_shipped_links 5, test_ci_plan 26 and test_workflow_check 3. The append-only numstat against FORK shows
CHANGELOG 13/0 and VALIDATION 18/0.

### Batch runs (addendum)
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FUP4-DOM5-static-head-2 | full (check) | 8a9291bbc | static-head | superseded 2026-12-20 (user decisions; new HEAD), not submitted | | | | | |
| FUP4-DOM5-static-head2-4 | full (check) | d7760845f | static-head2 (check, static layout; 8 CPU, 16000 MB, 2 h); 8-node exclusion (add_exclude_wn11); config 71fad10e9d29, bundle 586c9c87e484; cap 48 core-hours | requested 2026-12-20 06:06Z, awaiting approval | | | | | |

- The plain block-5 request FUP4-DOM5-static-head2-3 is superseded (same bundle). This addendum is a docs-only
  append after d7760845f; the request stays at d7760845f.
- `sinfo -R` at 06:07Z: hp-rtx6kp01, and hpa-wn01, wn13-wn22 drained. Only hpa-wn05 and hpa-wn12 are schedulable.

### Batch runs (collected 2026-12-20)
| request | kind | commit | campaign | submission | Slurm job ids | states | core-hours | merged | verdict |
|---|---|---|---|---|---|---|---|---|---|
| FUP4-DOM5-static-head2-4 | full (check) | d7760845f | static-head2 (config 71fad10e9d29, bundle 586c9c87e484, manifest f80901c602fd) | s001 2026-12-20 07:17:23Z | 8625288_0 (hpa-wn12, 07:17:34Z-07:28:19Z, 649 s, MaxRSS 2683 MB) | c0000 done, COMPLETED, exit 0; 1/1 chunk | 1.44 | complete (orchestrator block 7, 07:30Z): 1/1 merged, no problems, no provenance warnings | 31 pass, 0 fail, 2 skip; equal to static-fork |

- Block 7's "pilot ended: resume the package to size the campaign" is the generic text of its `pilot_only` branch
  (`blocks/b7.sh` line 64, printed while the chunk had not yet been merged). It has no meaning here: the campaign is
  one chunk by construction (static layout), its run report says `campaign_status: complete`, and the merged file
  says 1 of 1 chunk. There is nothing to size and no further campaign.
- Content scan (both sides, every file under records/, outputs/, chunks/, submissions/): 0 NUL bytes; no
  "Failed to find font"; the check-run JSON, chunk and output JSON parse; stderr logs empty (0 B); stdout.log is
  the complete check-run JSON (ends with the closing brace; 6221 B head, 6220 B fork).
- Node rule (A4 #14, 2-h window): `sacctmgr show event` for hpa-wn12 from 2026-12-19T20:00Z lists one event, DRAIN
  ceph_write_problem at 2026-12-20T09:49:32Z (`sinfo -R` reason time 09:45:28Z). The head chunk ended 07:28:19Z, so
  the drain came 2 h 17 min later, outside the window; the fork chunk (ended 2026-12-19 22:18Z) is also clear. Not
  suspect. (hpa-wn05 drained 07:32:55Z, but no chunk of either side ran there.)

### static-head2 vs static-fork, item by item
Fork side: FUP4-LAYER-static-fork-2, cb5eef14f, job 8600439_0 (`.hepstats/jobs/FUP4-LAYER/static-fork`). Head side:
FUP4-DOM5-static-head2-4, d7760845f. Same Python 3.13.18, platform, executable, plugin 0.82.0, part static.

- Totals: 31 pass, 0 fail, 2 skip on both sides. Same 33 checks, same order.
- All 33 checks: equal status, exit code, command and counts. The detail is equal for 32 of them (fields other than
  `seconds` compared):
  - 15 profile-tests (experiment: ams-02, eic, synthetic-collider; theory: qed-benchmark, qcd-r-ratio,
    higgs-bb-width, cr-secondary-ratio, cr-secondary-antiprotons, heliospheric-modulation,
    cr-positron-phenomenology, dis-parton-model, drell-yan-lo, tmd-gaussian-lo; reference: detector-atlas,
    geometry-cases): pass/pass, detail equal.
  - check_layering, stanza_consistency, registry, routing_static, ownership, retired_names, reference_inventory,
    wiring, host_neutral, instruction_text, host_manifests, measure_entrypoints, rule_registry, naming_registry:
    pass/pass, detail equal.
  - naming: pass/pass, detail identical (N1 289085, N5 4894, N16 582; 985 known gaps applied, 5 stale, none in DOM-5
    files; 0 new findings, baseline not grown).
  - claude-plugin-validate, codex-plugin-load: skip/skip (no host CLI on the node), equal.
  - packaging_scan: pass/pass, 0 findings on both sides; files_scanned 6433 (fork) vs 6434 (head). The +1 is this
    record, `docs/dev/hep-statistics-plan/FUP4-DOM5.md`, the only file the diff adds (`git diff --name-status
    cb5eef14f d7760845f`: M CHANGELOG.md, M VALIDATION.md, M docs/capability-matrix.md, A this record). Expected.
- Only `seconds` differ otherwise (load on the node). No regression; static acceptance holds at d7760845f.

## Review at 919712243 and user decision 2026-12-20 (relayed by the orchestrator)
- Fresh review (`$HUB/.hepstats/tmp/review-fup4-dom5/findings.md`): ACCEPT-COND.
- **Finding 1 (MEDIUM), resolved, USER 2026-12-20:** the allowance tau = one MU_GRID step (0.05) in the bound of the
  F optimum-interval agreement (`yellin_coverage2.py` `agreement_bound`, prereg criteria.agreement, DOM-5.md note 5)
  is accepted. The tool reports limits rounded up to its 0.05 mu grid, and tau is that quantization. Numbers from
  `$HUB/.hepstats/DOM-5/yellin-coverage2.verdict.json`, F agreement:oi: Yellin 2.35, reference 2.2880,
  |delta| 0.0620; z sigma_comb = 2.865 x 0.02136 = 0.0612 (fails without tau, passes with it, bound 0.1112). The F
  maximum-gap agreement has allowance 0 and |delta| 0.0145 (no tau needed). Changes: a dated addendum appended at
  the end of VALIDATION HEPSTATS-DOM5-GRADE; the capability row names the allowance, the numbers and the decision.
- **Finding 2 (LOW), fixed:** the reason given above for keeping the superseded first CHANGELOG bullet was wrong.
  The append-only check is numstat against FORK, and that bullet was added after FORK, so removing it deletes no
  FORK line. The two Unreleased bullets are merged into one that states the final grade and both user-accepted
  allowances.
- **Finding 3 (LOW), fixed:** in HEPSTATS-DOM5-GRADE (this package's section, added after FORK), "FAIL 10 of 12" now
  reads "FAIL: 10 of 12 tests passed". The older section HEPSTATS-DOM5 is not edited.
- Findings 4 (progress row, orchestrator's) and 5 (pre-existing; `te` waiver = DOM-5 open issue 8) need no change here.
- Verification (login node, lrun, unittest): test_doc_consistency, test_validation_volumes, test_capability_map,
  test_documented_output_claims, test_applicability_contracts: 66 OK (`$HUB/.hepstats/FUP4-DOM5/review-fix/units.txt`).
  check_naming `--base BASE_COMMIT`: pass, 0 new, baseline not grown, 985 known gaps, 5 stale (`review-fix/naming.json`).
  Numstat against FORK: CHANGELOG 9/0, VALIDATION 24/0. Docs only, so no new campaign: static-head2 at d7760845f
  stands (the static layout's Markdown checks are covered by the readers above).
