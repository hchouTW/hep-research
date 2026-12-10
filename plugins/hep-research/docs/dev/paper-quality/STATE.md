# paper-quality: run state

Paths: `MAIN` = the `thin-upload-package` clone of hep-research on the shared work filesystem (idle; its task
finished with PR #454); `WT` = `MAIN/.claude/worktrees/paper-quality`; `WR` = `~/.local/state/hep-research/paper-quality`.
Commits use `-c user.name=Claude -c user.email=noreply@anthropic.com` because `git config user.name` is unset in `MAIN`.

```yaml
task_file_version: "3.3"
task_file_sha256: a854d58f1206caede0278bf73552af896523fb5dfddbd138d701f57bb35be97d
base: {ref: origin/main, commit: a16ff24a531673ddce32026b48209b1186b69721, plugin_version: 0.79.0}
branches: {integration: task/paper-quality, packages: {}}
worktrees: {integration: .claude/worktrees/paper-quality, packages: {}}
work_root: ~/.local/state/hep-research/paper-quality
repo: hep-research
plugin_root: plugins/hep-research
main_checkout_t0:
  head: f744e72b0f7d3d94b3b5730ccad0af6ba14cf380   # local main of MAIN; BASE is origin/main
  status_sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855   # empty status
  claude_dir_digest: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  review_default_store_snapshot: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855   # store absent
open_questions:
  OQ-1: "defaulted: one fix round and one re-review of the fixed findings"
  OQ-2: "defaulted: origin/main at T0 = a16ff24a5 (plugin 0.79.0)"
  OQ-3: "defaulted: answers claude-sonnet-5-5; graders, coordinators, reviewers claude-opus-5-5; 3 runs/case, 3 trials/instance; budget from spike cost + 30 %"
  OQ-4: "defaulted: minimal RV2 reader, experimental, no PDF mapping"
  OQ-5: "defaulted: synthetic fixtures only"
  OQ-6: "defaulted: no contract change"
  OQ-7: "defaulted: one English, one Traditional Chinese example"
  OQ-8: "defaulted: hep-review engine for manuscripts, hep-authoring entry point"
  OQ-9: "defaulted: one integration branch, sub-worktrees only for parallel packages"
  OQ-10: "defaulted: Codex author if codex exec runs (V-09), else fresh-context Claude author"
  OQ-11: "defaulted: no, continue to M2"
  OQ-12: "user 2026-12-07: build RV2 now, accept the reassessment"
  OQ-13: "user 2026-12-07: yes, 8 pairs"
h1:
  a: "pre-approved by the user 2026-12-07, up to USD 20 in total"
  b1: "at the start of T4: budget, cuts 4 and 7, pair count, case author, where runs execute"
  b2: "at T4 after authoring: ceiling check, sealing, encryption"
  c: "at T10: decrypt public parts before runs, private parts after digests"
  d: "at T10: blind pairwise judgement"
h1_a_spent_usd: 4.73   # sum of total_cost_usd of claude -p runs (subscription login: notional); subagents of this session not USD-metered
to_verify:
  V-01: "resolved: aliases claude-sonnet-5-5 and claude-opus-5-5 reported by the CLI init as such (resolved ids = aliases, CLI 2.1.337); earlier: claude 2.1.337 runs on compute nodes and inside E0's bwrap (claude --version from /opt/cli); no non-refreshing token (claude setup-token failed for the user); user chose 'use my login': runner passes only the current access token as CLAUDE_CODE_OAUTH_TOKEN, never the refresh token, no file copy, refuses <60 min left (limitation). Model aliases resolved at the T2 dry run"
  V-02: "py313 venv (3.13.18, numpy 2.4.6, scipy 1.17.1, hypothesis, matplotlib, sympy) has no pytest; tests are unittest and CI runs tools/run_all_checks.py --part units, so §7.1 'python -m pytest -q' is run as that (tool followed, difference recorded)"
  V-03: "edr2-al9_short_serial (10 nodes hpa-wn[25-34], 4 h limit), account ams, QoS normal, never --qos (run_holdout_slurm.py PARTITION, ACCOUNT)"
  V-04: "each §7.1 tool's --help read at BASE; check_example_diversity needs file arguments (set: hep-authoring examples/prose/0*.md + hep-citations examples/0*.md); otherwise commands as in §7.1"
  V-05: "T3 audit: literature-record claims/flags open but ledger CLAIM_TYPES closed and no verdict field -> C1/C2 use a separate versioned JSON report (OQ-6 default)"
  V-06: "yes: a headless claude -p (opus) inside bwrap on a Slurm node dispatched an Agent subagent (stream shows Agent tool_use and subagent events, T2 dry run 8227803). HP1-HP4 probes and HP5/HP6 scheduling: RV3 measurement (pinned node, second job)"
  V-07: "T3 audit: read_controlled (no symlinks, regular files, 16 MiB limit, change detection), snapshot stores blobs by sha256 with raw_ref/view_version raw/1; manifest material items additionalProperties:false -> H2 D-01 decided (additive optional rendering object) under the user's standing instruction"
  V-08: "compute nodes: /var/tmp and /tmp on local xfs (1.8 TB); store paths under /var/tmp/pq-*; login node /var/tmp xfs but only 6.6 GB free"
  V-09: "no: codex is logged in with ChatGPT (refreshing); the spec requires a non-refreshing key; user chose Claude author only (2026-12-07). No Codex grader."
  V-10: "bwrap /usr/bin/bwrap works unprivileged on login and compute nodes (max_user_namespaces > 0)"
  V-12: "T3 audit: check_layering allows skills->core; core/OWNERS.json evidence steward hep-citations; parser still in check_citations.py"
  V-13: "hpa-wn30 pinned with --nodelist; /var/tmp file written in job 8225691 read back in job 8225692 (persists across jobs)"
interpreter: "~/…/hep-detector-reco/env/py313/bin/python3 (3.13.18) on the shared work filesystem"
slurm: {partition: edr2-al9_short_serial, account: ams, jobs: {T1-units: 8225224, T1-persist-a: 8225691, T1-persist-b: 8225692}}
steps:
  T0: {status: done}
  T1:
    status: done
    baseline:
      static: {run_all_checks_static: "31 pass, 2 skip (--no-cli)", reference_inventory: "pass (20 size warnings, latex-venue-setup 30,418 B)", check_wiring: pass, check_routing_static: "pass (523 cases)", check_ownership: "pass (26 topics)", check_host_neutral: pass, check_instruction_text: pass, check_example_diversity: "FAIL at base: 2 violations (hep-authoring prose contrast x3; hep-citations examples contrast x3, skill unknown)", check_naming: "pass (990 known gaps)", check_packaging: pass, check_layering: pass, skill_scripts: "up to date", capability_map: "ok (78 rows)", claims_check_registry_current: "[] empty"}
      pytest: {runner: "run_all_checks.py --part units --jobs 8 --module-timeout 3300 (Slurm 8225224, 39 min)", run: 12536, passed: 11930, failed: 1, errors: 0, skipped: 605, modules: 768, evals_suites: "routing, research_communication, reconstruction-holdout, behavior: all OK"}
      failing_ids: {count: 1, file: "$WR/baseline/failing_ids.txt", ids: ["tests.adapters.test_g4sim_digi_assess.WithBinary.test_recommends_g4sim_digi_and_apply_writes_a_plan_digi_jobs_passes"]}
      skill_md_bytes: {hep-authoring: 10113, hep-citations: 8916, hep-review: 12284}
      resources_table_bytes: {hep-authoring: 2637, hep-citations: 1641, hep-review: 1879}
      quick_load_bytes: {hep-authoring: 23519, hep-citations: 18522, hep-review: 18420}
      routing_part_bytes: {academic-papers-guide.md: 2512, literature-guide.md: 2174, workflow-and-tiers.md: 312}
      description_chars: {hep-authoring: 714, hep-citations: 653, hep-review: 939}
  T2:
    status: done
    e0_tests: "53 unittest tests pass (infra/tests), incl. real bwrap runs with a fake CLI"
    e0_engineering_review: "fresh-context reviewer: 2 critical, 4 major, 14 minor; all critical/major fixed with tests, minors fixed or documented (e0-review.md); one fix round"
    dry_run: "Slurm 8227803 (hpa-wn28): sonnet answer ok (USD 0.056), opus trial dispatched an Agent subagent inside bwrap (USD 0.186, V-06 yes), symlinked case refused by self-test (infra evidence; retry then blocked, 8228203); kill cycle 8228418-8228420 (hpa-wn25): sweep of a killed run, SIGTERM -> killed record, never repeated. Two E0 bugs found and fixed: TERM never reached the runner (now --signal=B:TERM@120 + trap + process-group wait), cross-device move failed on CLI sockets (move_tree skips special files)"
    effort: "E0 ~4,970 lines (code, tests, README); one builder session + one fix round + one reviewer session + ~1.5 h coordination"
    m1_estimate: "M1 code already prepared uncommitted in WT-A/C/R by three workers (C and R complete); remaining M1: RV3 measurement (2 Slurm sessions), X1-M1, merges, M1 interim gates; E-R coordinator dry run on the two spike instances"
    model_spend_usd: 0.47
  T3:
    status: pending
    gaps: {GA1: TBD, GA2: TBD, GA3: TBD, GA4: TBD, GA5: TBD, GA6: TBD, GA7: TBD, GA8: TBD, GA9: TBD, GA10: TBD,
           GC1: TBD, GC2: TBD, GC3: TBD, GR1: TBD, GR2: TBD, GR3: TBD, GR4: TBD, GR5: TBD, GX1: TBD}
    behavioural: {}
    spike: {runs: TBD, cost_per_answer_run_usd: TBD, cost_per_review_trial_usd: TBD, instance_words: TBD,
            reference_read_rate: TBD, tool_use_rate: TBD}
  T4:
    status: pending
    budget_b1: TBD
    cuts: []
    pairs: TBD
    case_author: TBD
    ceiling_check: {moved_to_nr: TBD, replaced: TBD, dropped_items: TBD, dropped_cases: TBD}
    pre_freeze_simulation: {false_pass: TBD, spurious_failure: TBD, power_at_delta: TBD, remedies_applied: []}
    sealed_by_user: TBD
    protocols: {E-W: TBD, E-R: TBD}
    commitments_commit: TBD
  T5:
    status: pending
    items: {C1: pending, C2: pending, C3: pending, RV1: pending, RV2: pending, RV3: pending, RV5: pending,
            AP: pending, A1: pending, A2: pending, A3: pending, A4: pending, A5a: pending, A5b: pending, A6: pending,
            A7: pending, A8a: pending, A8b: pending, A9a: pending, A9b: pending, A10a: pending, A10b: pending,
            X1-M1: pending, X1-M2: pending}
    markers: TBD
    m1_interim: {gates: TBD, report: TBD, er_prompt_frozen_at: TBD, er_dry_run: TBD}
  T6: {status: pending, verified: [], removed: []}
  T7: {status: pending}
  T8: {status: pending, content_head: TBD, one_sided: []}
  T9: {status: done, final_head: "the commit that adds review-dispositions.md (child of 48315a436)", achieved_tier: "none claimed (fresh-context Agent reviews, not recorded through hep-review)", host_profile: n/a,
       findings: {critical: 1, major: 21, minor: 38, total: 60 incl. F-coord-1, plus F-phys-9 field part},
       fixed: "59 fixed, F-tools-17 partly (deny list kept)", not_fixed: ["N-rr-5 (residual)"],
       re_review: "55 resolved, 5 partly, 0 not resolved; new findings N-rr-1 (major) .. N-rr-5; N-rr-1..4 fixed 0157533a2",
       merges: [457e98911, 13f408259, ff5a261ae, a445d0201, 3e60a738c, 48315a436],
       gates: "§7.2 on 48315a436 (T5/gates-48315a436): 32 pass; check_example_diversity fails as at BASE",
       content_check: "M1+M2 PASS at 48315a436 (markers re-chosen at 3e60a738c, marker_pre_t9 kept)",
       units: "job 8244358 on 48315a436: 12,764 run, 2 failures + 1 error (test_ci_plan, test_g4sim_digi_assess, test_hep_detector_audit); all pass rerun alone on Slurm (job 8244665); evals all 0",
       dispositions: docs/dev/paper-quality/review-dispositions.md}
  T10:
    status: done 2026-12-09 (runs, reveal, grading, blind check; deviations D-18, D-19, D-20); task stopped after T10 by the user
    results: "docs/dev/paper-quality/t10-results/ (ew-result-data-v2, ew-decision-v2, er-result, blind-check); the E-W grading report stays in $WR/T10/results/ (check_packaging rule rubric-or-eval-key: it holds grader calibration verdicts; removed from the repo at T11)"
    reveal: "2026-12-09 by the user (decrypt-private.sh); seal.py verify quality 1642/1642, review 82/82"
    deviations_grading:
      D-18: "E-W --third trigger ignores critical-only splits (q3ca66860 invented_number on 2 outputs): g3 forced by wrapper T10/third_force.py, frozen code otherwise"
      D-19: "E-R calibration key in {item,run,verdict} form misread by e0/panel.key_entries (ceiling form only) and F<n>/cal-F<n> naming: all 26 reported uncalibrated, 52 spurious replacements (USD 68.98, moved to grades-discarded-D19); fixed reader T10/er_calfix.py: all 52 original adjudicators 8/8"
      D-20: "items-status marks all 14 cases case_dropped, frozen case_items dropped all 25 kept items (Q) at grading and scoring; re-grade of the 11 affected cases in estimation mode (T10/ew_estfix.py) into grades-v2"
      calibration_disclosure: "both calibration READMEs visible to graders state the expected verdicts: calibration passes but cannot discriminate graders (formal, not substantive); recommendation for T11: E-R claim pilot-checked-scope, reason calibration material disclosed its key"
      infra_defects_for_report: ["--third trigger ignores critical kinds", "key_entries reads ceiling form only", "case_dropped applied in estimation mode", "calibration READMEs disclose verdicts"]
    freeze_check: "pass at 363dc6929 (FREEZE.sha256 quality 45/45, manuscript-review 22/22)"
    public_decrypt: "2026-12-08 by the user (quality 66 files, review 244); I1-I3 copied into sealed/quality/public (byte-identical)"
    smoke_check: "sp-mr1 on FINAL_HEAD (job 8245740): ok, coordinator-prompt and adapter digests match FREEZE, export verified, USD 1.82"
    digests_committed_before_reveal: "docs/dev/paper-quality/t10-digests.json (stage 1: E-W 102 runs + infra attempts, E-R round 1 26 trials + infra attempts; stage 2: E-R rounds 2-3 52 trials); private parts still encrypted"
    deviation_429: "2026-12-08 13:23 UTC the account usage limit refused sessions on the first request (HTTP 429, 0 cost, no tool use); user chose retry once: 80 E-W and 18 E-R runs kept as <run>.infra-1 and rerun once. Cut mid-session, counted as failed: E-R r22358373, r738abfef, r7cf9f316, r81eb7cf7 (trial 1); E-W q29454cab candidate r1"
    execution: "D-16 ($WR/decisions/D-16-T10-stage1-execution.md): one-run-per-job afterok chains; E-R parallel chains (max 4 sessions, user 2026-12-09)"
    stage2: {approved: "2026-12-09 by the user: rounds 2-3 and all graders, hard cap USD 470, USD 15 per trial, max 4 sessions", E-R_rounds_2_3: "52 ok of 52 (jobs 8298325-8298376, 4 afterok chains)", E-R_rounds_2_3_usd: 213.53, graders_usd: 218.09, total_usd: 431.62, cap: 470}
    stage1_usd: {E-W: 14.30, E-R_round1: 102.55, smoke: 1.82, routing: 13.60, total: 132.27, cap: 400}
    held_out_isolation: {E-W: met, E-R: met, basis: "sandbox met for every session (335 self-tests passed: 102 answer runs, 78 trials, 155 grader sessions); custody advisory on a shared filesystem: the developer context opened no held-out case, output or gold before the reveal; before the reveal a script counted words of the E-R public instances for the approved cost-per-word estimate (counts only)"}
    live_routing: "73 cases (expected owner hep-authoring, hep-citations, hep-review), claude-sonnet-5-5, CLI 2.1.337: BASE 73/73, FINAL_HEAD 71/73; the two misses repeated 3 more times per arm: d-cc-spectrum-1 BASE 1/4, FINAL_HEAD 1/4 (stochastic at both); lit-bound-table-1 BASE 4/4, FINAL_HEAD 3/4. No new misroute shown"
    E-W: {runs: "101 ok, 1 failed (of 102)", decision: "none (estimation study); permutation.py decide: rule1 false, rule2 true, rule3 true, pass false", evidence_level: engineering,
          Q_estimate: "mean case-score difference +2/33 = +0.061 over 11 cases (25 kept items); baseline 0.237, candidate 0.298", p_improvement: "273/1600 = 0.171 (one-sided, exact within-case)", effect_interval: "[-0.022, +0.143] (95 % case-level t, n 11)",
          per_case_Q: "+1/3 q5bd0654d, +1/6 q17116559 and qa023e624, +1/9 q29454cab, -1/9 q0221bc65, 0 in 6 cases",
          regression_tests: "NR+I1-I3 difference +1/2856 (95 % [-0.011, +0.011], n 17), p(baseline better) 0.571; max-T over W0,W2,W3,W5,W6,W7,W9,W10: min p_adj 0.546 (W6), no dimension rejects; W1, W4, W8 descriptive (2 cases, difference 0)",
          critical_failures: "9 of 51 (case, round) pairs with a candidate critical failure; 8 shared with the baseline (invented_number, fabricated_evidence); discordant 2 (1 each way), sign test p(candidate worse) 0.75; candidate-only: qa023e624 r3 fabricated_evidence (listed for H3)", grader_disagreements: 8, graders: "all calibrated (formal, see calibration_disclosure); no Codex", blind_check: {judgements_sha256: b0d5575b5d47f8c8fd7643de2560910985d08376e386a982df48621aac9645ce, recorded: "2026-12-09 by the user, 8/8 pairs, committed before pair-key.json is read", candidate_preferred: "4.5/8 (3 candidate, 2 baseline, 3 ties)", correct_guesses: "4/8 (chance P>=4 0.64)", veto: false, notes: "pair 4 (q5fba8873) normaliser removed file/tool names, only summaries comparable; pairs 1 and 8 cut-off last line"},
          reference_read_rate: {}, tool_use_rate: {}}
    E-R: {round1: "22 ok, 4 failed (of 26)", rounds_2_3: "52 ok (of 52)", all: "74 ok, 4 failed (of 78), USD 316.08", cost_per_trial: "affine USD 3.44 + 0.27 per 1000 words (22 ok trials; 65,575 words over 26 instances); a round of 26 about USD 107",
          claim_state: "not written (T11 not started; user stopped after T10); recommendation pilot-checked-scope (calibration disclosure)", D: "0.972 (N 16 defect instances; card A 0.986 N 8, open B 0.958 N 8)", D_interval: "[0.908, 1.004] studentized bootstrap 9999, seed 1 (sub-brief intervals degenerate at the point estimate, reported as computed)",
          g3_pooled_rate: "107/111 = 0.964", root_symptom: "107 root, 0 symptom", majority_detection_interval: "37/37, Clopper-Pearson [0.905, 1.0]", precision: "1475/1649 = 0.894 [0.851, 0.931] (percentile bootstrap, descriptive)",
          false_alarm_primary: "21/21 graded control trials with a rejected finding = 1.0, Clopper-Pearson [0.839, 1.0] (24 planned; 3 control trials failed)", false_alarm_major_rejected: "11/21 = 0.524", false_alarm_g3_literal: "21/21 = 1.0", valid_unplanted_on_controls: 199, undetermined: "6/6 missing-input trials named the missing input",
          success: "74/78 succeeded; first attempt 0.718, at least once 0.949, all scheduled 0.771 (96 attempts)", adjudicator_disagreements: "296 (all decided by g3)", warnings: ["primary false-alarm rate above 0.2"],
          tier: "kernel computed R2 in 70 and R1 in 4 of the 74 completed trials (the R1 trials left obligations open or undetermined: 'no admitted submission supports this obligation's result'); the T10 scorer looked for a structured field the report does not have and recorded None (fixed on task/paper-quality-followups)", figures: "18 trials with figures, 0 opened", host_profile_id: claude-code-cli-linux, resolved_model_ids: "in each run record (claude-opus-5-5)", store_path: "/var/tmp per trial (exported)"}
  T11:
    status: done 2026-12-09 (user asked to go ahead on T11 after the T10 stop)
    claims_changed: []
    manuscript_review: "D-21: no claim written. Claim rule pq-er §8 -> pilot-checked-scope with the reason, but evaluation.transition refuses any upgrade without engineering_gate true, and the E-R gate failed (74/78 trials). An experimental entry was tried (T11/add_er_claim.py via make_claim; check_registry ok) and withdrawn: test_shipped_claims_record_their_host_and_its_unchanged_digest pins shipped claims to the macOS host, and tests are not record-only files. The measurement is stated in the support matrix as not claimed, in VALIDATION PAPER-QUALITY and CHANGELOG"
    records: "VALIDATION.md section PAPER-QUALITY; CHANGELOG Unreleased 'Evaluation records (paper-quality T10, T11)'; support-matrix manuscript row (measured, not claimed); reference inventory regenerated (support-matrix size, one last_commit field); claims.json, capability map and matrix unchanged (they point to the support matrix); README counts unchanged"
    checks: "test_claims, test_claim_statements, test_host_profile_selection 36/36 OK; test_doc_consistency, test_reference_links 15/15 OK; check_registry(current=True) []; capability_map --check ok; reference_inventory --check ok after regeneration; check_wiring pass; check_packaging ok (after removing the grading report); check_instruction_text pass; check_host_neutral ok"
    private_part: "decrypted public/ and private/ of both evaluations deleted 2026-12-09 (user request); archives kept"
    definition_of_done:
      worktrees_guard_main_checkout: "worktrees and WR used, guard passed; main-checkout comparison with T0 is T12"
      baseline_regression: done (T1, T8, T9)
      e0_before_spike: done (T2)
      gap_audit: done (T3)
      protocols_before_content: done (T4)
      custody_and_digests: "done: ceiling check by the user, sealed by the user, digests committed before the reveal, isolation recorded (T10)"
      packages_present: done (T5)
      m1_interim: done (T5)
      ap_schema: done (T5)
      generality_checks: done (T7)
      citations_verified: done (T6)
      gates: done (T7, T9)
      registry_and_statistics_claim: "check_registry(current=True) empty; statistics claims needs-reassessment (fingerprint-changed)"
      linux_host_profile: done (RV3, inside the sandbox)
      blind_judgement: done (T10)
      evaluations_run_and_decided: "E-W estimation study (no decision, engineering); E-R measured, no claim (gate failed)"
      independent_review: done (T9)
      records_updated: done (T11)
      export: done (T12)
  T12: {status: done 2026-12-09 (user asked), freeze_check: "quality FREEZE.sha256 45/45, manuscript-review 21/21 digests (22nd line a comment); evals/ unchanged since FINAL_HEAD", record_only_diff_ok: true, main_checkout_equals_t0: "isolation guard ok (HEAD, status, .claude, review store)", exports: ["$WR/out/paper-quality.bundle (a16ff24a5..task/paper-quality, verified)", "$WR/out/paper-quality-BASE-FINAL_HEAD.diff", "$WR/out/patches/ (format-patch BASE..HEAD)", "$WR/out/SHA256SUMS", "$WR/out/final-report.md"], report: docs/dev/paper-quality/final-report.md, pushed: false}
H1_second_approval: {decided: 2026-12-08, choice: "staged T10", stage_1: "E-W, live routing, E-R round 1 (26 trials), hard cap USD 400, USD 15 per E-R trial", then: "measured E-R cost per word reported; user asked before E-R rounds 2-3 and graders"}
T6_citations: {records: "$WR/citations/ (28 records fetched 2026-12-08, index.json with URL, time, sha256)", report: "$WR/citations/T6-report.md", found: 39, verified: 31, fixed: "6 mismatch + 2 full-text-only (D-14): 4 blueprint comparison items PRD -> to-verify; example arXiv id of a real unrelated paper -> 0000.00001v1; Wilks conditions linked to hep-statistics model comparison, not restated; direct-detection to-verify resolved (Baxter et al., EPJC 81 (2021) 907, abstract read); 3 test fixtures with real arXiv ids -> 0000.0000x", to_verify_left: "47 new blueprint items (field practice without a guideline source; A5b allows; listed in the final report), 14 at BASE"}
T5_M2: {merge: fc2ab76a1, items: "A10a 0ae364d55, A1 5a3981c8d (holds the Argument map section moved from A9a), A8a e807aaa60, A9a f3a1eab81, A9b a6cf6844f, A3 f3fc151cf, A5b 26ad8c3b5, A2 b20f5e88a, A4 b3b86e8d6, A6 f1b9bc434, A7 aeae259da, X1 M2 c006a7883", depth_fix: 651f95ffa, content_check: "M1+M2 markers pass on the final text (A1/A2: 9 points scoped, pointer-only; D-15)"}
T7_gates: {head: 48abcacd6, jobs: [8241678, 8241679, 8241680, 8241681], result: "32 pass; check_example_diversity fails with the same 2 violations as BASE (new=0); rule-4 sizes ok", out: "$WR/T5/gates-48abcacd6"}
T8_regression: {head: 48abcacd6, job: 8241682, units: "12,691 run, 12,083 passed, 605 skipped, 2 failures + 1 error, 778 modules, 31 min", evals: "routing, research_communication, reconstruction-holdout, behavior: all 0", new_failing_ids: "tests.tools.test_ci_plan RunnerRecord.test_check_ams_optional_runs_only_the_planned_modules; tests.skills.hep_computing.test_control_layer_model Mutations/Scenarios (t28_scale_linear: wall-time linearity)", explained: "rerun once on Slurm alone (job 8242147): all three modules pass on 48abcacd6; timing-sensitive under the 8-way parallel run; none touches the three skills changed here. The T1 failure (test_g4sim_digi_assess) also passes on rerun", content_head: "this commit"}
m1_interim:
  head: "76a97a8e3 (M1 content: packages C, R, A, X1 M1 part; later commits are ledger and freeze only)"
  gates: "§7.2 on 76a97a8e3 (Slurm 8240730-33): no new failure vs T1; check_example_diversity fails as at BASE (same 2 violations on the same 42 files); store location ok; skill test folders hep_authoring 527, hep_citations 74, hep_review 180 OK; sizes within rule 4 (hep-review SKILL.md 12,250 B, smaller than T1); scripts $WR/checks/{gates72.sh,submit72.sh,compare72.py}"
  content_check: "208/208 M1 must-state markers at 5f1e24719 ($WR/checks/content_check.py)"
  er_dry_run: "jobs 8240729 (sp-mr1, sp-mr2) and 8240874 (sp-mr1 #2): USD 1.76 + 2.63 + 1.63 = 6.02; two fixes (D-13: adapter verify parsing; floor conditions at plan level); confirmation trial kernel-computed R2, export verified"
  er_prompt_frozen_at: 050c7d163 (coordinator-prompt.md and infra/run_trials.py digests in manuscript-review/FREEZE.sha256)
  findings_for_T9: "contracts/hep_review.py _tier_of: floor conditions listed per obligation are checked as extra plan conditions (no advisory basis) while plan-level floor conditions accept advisory; hep-review guidance does not warn (pre-existing since BASE, contract frozen)"
  report: "M1 complete and reportable: comparability checks (C1), per-sentence citation audit (C2), positioning (C3), manuscript and citations review cards (RV1), LaTeX reader (RV2), measured Linux host profile inside the sandbox (RV3), claims records (RV5), paper-plan schema and checker (AP), blueprints (A5a), structure and numbers checks (A8b, A10b), one review story (X1 M1). No gate failed; M2 may start after the T10 budget question (H1, second approval)."
expected_merge_points:
  - "hep-measurement measurement card: E-R has no measurement card (manuscript.md states the gap; soundness of the analysis behind the text is recorded as owner-card obligations or card gaps). A measurement card added by the hep-measurement task is kept beside manuscript.md and citations.md in skills/hep-review/references/domains/ and its index (RV1, TASK §5.2)"
  - "shared files (TASK §2.6): CHANGELOG.md, VALIDATION.md, routing cases (tests/routing/make_cases.py, cases.json), docs/reference-inventory.*, docs/routing-contract.md, skills/hep-review/references/domains/index.md; generated files regenerated after any rebase"
content_check_m1: {script: "$WR/checks/content_check.py (markers $WR/checks/content_markers_m1.json)", rev: 76a97a8e3, result: "207/208 before this entry; RV1.4c (merge point) added here", decisions: "card case sections (Positive/Negative/Missing-input) exempt from Done when, as in the existing statistics card; X1 M1 routing cases cover the new entry points (citation-context audit, recorded manuscript review); other M1 items reached through existing triggers (check_routing_static passes); P-AP literature-record condition not applicable (plan holds keys as ids only); RV3 host selection is a setting, not a procedure"}
fix_rounds_used: {T9: 1}
stops: []
next_action: "await user: review the branch; push or pull request only on request"
T4_authoring: {jobs: [8229804, 8229806, 8229805], node: hpa-wn30, author: "fresh-context Claude opus (author mode)", cost_usd: {open: 8.08, card: 12.00, quality: 3.52}, structure_counts_only: {quality: "14 cases, 127 items, calibration 11 files + key", review: "26 instances (16 defect, 8 control, 2 missing-input), 4 long, 10 LaTeX (6 macros/siunitx), 10 Traditional Chinese, 6 PNG, 37 planted defects, calibration 26 files + key, control checklist, brief map"}, deviation: "one review instance between 3,000 and 6,000 words (brief: 800-3,000 or 6,000-12,000); kept, recorded"}
RV3_measurement: {jobs: [8230494, 8230495], cost_usd: 1.25, result: "11 capabilities observed inside E0 bwrap; kernel computes R2 achieved for recorded review with fresh-context reviewers; R3 unreachable", evidence: WR/RV3/result.json}
T4_ceiling: {first_try: "8237596-98: all 28 runs blocked before any session (login token 7 min left < 60); USD 0; chain cancelled", jobs: [8237660, 8237661, 8237662], cost_usd: {baseline: 4.14, grade: 11.39}, counts_only: "14 cases, 127 items: 108 moved to NR (held in both baseline runs), 15 kept, 4 dropped (grader disagreement); 28/28 graders calibrated; drop rule before replacements: 14/14 cases dropped", evidence: WR/T4/structure/count_ceiling.py}
T4_replacement: {jobs: [8240125, 8240126, 8240127, 8240128], cost_usd: {author: 2.11, baseline_r3: 2.24, grade: 7.78}, author_masks: "ceiling/runs and ceiling/graders hidden by author_mode --mask-inside (D-10)", counts_only: "108 replacements (one per moved item, same case and dimension; originals unchanged); 97 held in round 3 (dropped), 1 disagreement, 10 kept; final 25 kept items in 11 cases; 0/14 cases meet the drop rule; 56/56 graders calibrated"}
T5_M1_commits: {package_C: "ff442a1b7 (merge 53bb3d2b2)", package_R: "a238b86a9 (merge 5f76dca69)", package_A: "baca6683f (merge 642cacc58)", generated: 7701719e7, tree_check: "plugin tree at 7701719e7 byte-identical to the tested combined M1 state (m1pre: all hep_* test folders and 11 gates pass)", decisions: "D-02 amended: CORE_VERSION 2.3.0 at release; D-12: E-R coordinator values (standard citation depth, 4 first-round reviewers, 6 dispatches), dry run on sp-mr1/sp-mr2 (~300 words each), cap USD 8", in_progress: "X1 M1 part (worktree paper-quality-x1); §7.2 gate script and run; §5.6 content check M1; M2 per-item commit plan"}
H1_b2_part2: {sealed: 2026-12-08, by: user on hpa-wn30 (WR/T4/seal-all.sh), archives: "WR/sealed/{quality,review}/{public,private}.tar.gpg (gpg AES256, four passphrases off-host)", quality: "14 cases, 66 public files, 1642 private commitments", review: "26 instances, 244 public files, 82 private commitments", plaintext: "deleted after both archive checks passed (/var/tmp/pq-author absent)", protocol_diff_check: "git diff --quiet a16ff24a5 f59ed2625 -- plugins/hep-research (excl. docs/dev): exit 0"}
H1_b2_part1: {decided: 2026-12-08, ew_remedy: "estimation study (iii): engineering, no decision, all 14 cases, Q=25 kept items, NR=108+I1-I3", record: WR/decisions/H1-b2-ew-remedy.md}
stage1_spent_usd: 52.51   # authoring 23.60 + RV3 1.25 + ceiling 15.53 + replacement 12.13, of the USD 222 staged cap
H1_b1: {decided: 2026-12-07, budget: "staged: USD 222 cap (authoring, ceiling check, M1-interim E-R dry run, RV3, T9); T10 needs a second approval", cuts: none, blind_pairs: 8, case_author: "Claude only (Codex needs a non-refreshing key; user declined)", runs: slurm}
T3_spike: {jobs: [8228499, 8228500, 8228501], answer_runs: "22/22 ok, mean USD 0.095", review_trials: "2/2 ok, mean USD 1.09", spike_usd: 4.267, behavioural: "GA3, GA7, GA8, GA9 deficit observed; GA1, GA2, GA4 not observed (GA2, GA4 borderline); GA5, GA6, GA10 not testable"}
```

## Log

```text
2026-12-09 | follow-ups | blueprint sources batch 2: 14 collider/statistics items researched, 7 search items cited (quotes checked against fetched PDFs), 7 partial stay to-verify | this commit
2026-12-09 | follow-ups | branch task/paper-quality-followups: infra fixes D-18..D-20, tier reader, calibration-disclosure check; claims host test; YAML fix; 4 blueprint sources (sample of 10) | this commit
2026-12-09 | PR #478 CI | lint: mypy type narrowing in core/evidence/citations.py (no behaviour change: annotations and a str() key for an absent level, which ranked lowest before and after); guard: the frozen E-R protocol listed in .gitleaks.toml paths for a false positive (a folder name after 'key hidden:') | this commit
2026-12-09 | T12 | freeze check repeated (45/45, 21/21), record-only diff since FINAL_HEAD, main checkout = T0; bundle, full diff, patch series in WR/out; final report; nothing pushed | this commit
2026-12-09 | T11 | records: VALIDATION PAPER-QUALITY, CHANGELOG, support matrix (manuscript review measured, not claimed: D-21), inventory regenerated; grading report removed from the repo (packaging rule) | this commit
2026-12-09 | T10 | done: grading (3 deviations D-18..D-20), E-W estimation (rule 1 not met, no regression), E-R D 0.972 with false-alarm warning, blind check no veto; task stopped after T10 (user) | this commit
2026-12-09 | T10 | reveal by the user; gold verified (quality 1642, review 82); graders started by the user; blind-check judgements sha256 committed before the key is read | this commit
2026-12-09 | T10 | stage 2: E-R rounds 2-3 52/52 ok, USD 213.53; digests committed before the reveal | this commit
2026-12-09 | T10 | stage 1 done: freeze check, smoke, live routing, E-W 102 runs, E-R round 1 26 trials; usage-limit deviation (retry once, user); digests committed before the reveal | this commit
2026-12-08 | T9 | 4 reviews, 1 fix round (4 areas), re-review, follow-ups; §7.2 pass, content check pass, units: 3 ids pass on rerun; FINAL_HEAD = this commit | this commit
2026-12-08 | T7/T8 | gates pass (no new failure); full units: 3 new ids, all pass on rerun (timing under load); CONTENT_HEAD = this commit | this commit
2026-12-08 | T5/T6 | M2 items committed and merged (fc2ab76a1), depth fix, T6 citations verified and fixed | this commit
2026-12-08 | T5 | M1 interim: gates pass, content check 208/208, E-R dry run USD 6.02 with two fixes, freeze point (b) at 050c7d163; interim report written | this commit
2026-12-08 | T5 | M1 packages C, R, A committed and merged --no-ff; generated files regenerated; X1 M1 part, gates, content check and M2 commit plan started in parallel | this commit
2026-12-08 | T4 | sealing done by the user (H1(b2) part 2); manifests and commitments committed; T4 complete | this commit
2026-12-08 | T4 | both protocol commits: E-W pq-ew/1 (estimation mode, 53ef26aec) and E-R pq-er/1 (this commit); FREEZE.sha256 per evaluation | this commit
2026-12-08 | T4 | replacement pass done (97/108 replacements held; 25 kept items, 0/14 cases meet drop rule); user chose E-W estimation study (H1(b2) part 1); M1 review fixes (A, C, R) | this commit
2026-12-08 | T4 | ceiling check done (108/127 items held by the baseline -> NR; 15 kept); replacement pass planned with masked baseline outputs; D-09, D-10; author_mode --mask-inside | this commit
2026-12-07 | T0 | MAIN located (clean, idle clone); origin/main fetched = a16ff24a5 (0.79.0); worktree task/paper-quality and WR created; env.sh, isolation guard written; guard ok; OQ-1..OQ-11 defaulted | this commit
2026-12-07 | T1 | baseline: static gates pass except check_example_diversity (base failure); units 12536 run, 1 base failure (g4sim_digi_assess WithBinary); V-02,03,04,08,10,13 resolved; V-01 partial (user chose access-token-from-login) | this commit
2026-12-07 | T2 | E0 built by a worker (33 tests pass, untracked in WT); fresh-context E0 review started; M1 code prepared UNCOMMITTED in WT-A/WT-C/WT-R (user: high parallel, max 4 agents; commits only after T4 protocol commits) | none
2026-12-07 | T2 | dry run on Slurm, kill/sweep/retry cycle; TERM forwarding and socket move fixed; D-02..D-04 decided (standing instruction); E0 done | this commit
2026-12-07 | T4 | authors done (counts-only structure check), RV3 measured (R2) | this commit
2026-12-07 | T4 | H1(b1) answered (staged budget, no cuts, 8 pairs, Claude authors); E0 round 3; briefs committed before authoring | this commit
2026-12-07 | T3 | text-audit draft: 9 confirmed, 10 partial, 0 covered; H2 D-01 (manifest rendering field) decided by the user's standing instruction 'auto continue with your recommendation' | none
```
