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
h1_a_spent_usd: 0
to_verify: {V-01: TBD, V-02: TBD, V-03: TBD, V-04: TBD, V-05: TBD, V-06: TBD, V-07: TBD, V-08: TBD, V-09: TBD,
            V-10: TBD, V-12: TBD, V-13: TBD}
interpreter: TBD
slurm: {partition: TBD, account: TBD, jobs: {}}
steps:
  T0: {status: done}
  T1: {status: pending, baseline: {static: {}, pytest: {}, failing_ids: {}, skill_md_bytes: {}, routing_part_bytes: {}}}
  T2: {status: pending, e0_tests: TBD, dry_run: TBD, e0_engineering_review: TBD, effort: TBD, m1_estimate: TBD}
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
  T9: {status: pending, final_head: TBD, achieved_tier: TBD, host_profile: TBD, findings: {}, fixed: [], not_fixed: [],
       re_review: TBD}
  T10:
    status: pending
    freeze_check: TBD
    digests_committed_before_reveal: TBD
    held_out_isolation: {E-W: TBD, E-R: TBD}
    live_routing: TBD
    E-W: {decision: TBD, evidence_level: TBD, p_improvement: TBD, effect_interval: TBD, regression_tests: TBD,
          critical_failures: TBD, blind_check: {candidate_preferred: TBD, correct_guesses: TBD, veto: TBD},
          reference_read_rate: {}, tool_use_rate: {}}
    E-R: {claim_state: TBD, D: TBD, D_interval: TBD, majority_detection_interval: TBD, precision: TBD,
          false_alarm_primary: TBD, false_alarm_g3_literal: TBD, undetermined: TBD, warnings: [],
          resolved_model_ids: TBD, host_profile_id: TBD, store_path: TBD}
  T11: {status: pending, claims_changed: []}
  T12: {status: pending, freeze_check: TBD, record_only_diff_ok: TBD, exports: []}
fix_rounds_used: {T9: 0}
stops: []
next_action: "T1 baseline"
```

## Log

```text
2026-12-07 | T0 | MAIN located (clean, idle clone); origin/main fetched = a16ff24a5 (0.79.0); worktree task/paper-quality and WR created; env.sh, isolation guard written; guard ok; OQ-1..OQ-11 defaulted | this commit
```
