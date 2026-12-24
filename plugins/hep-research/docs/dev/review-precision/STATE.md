# review-precision: run state

```yaml
task_file_version: "2.0"
task_file_sha256: 9c96a2103bbd7895c57367dc6f3ed187aa15f1d4f2e383880535e5944686d017
base: {ref: origin/main, commit: 0a581a062880cf647f5795aa83f2f225f4d4d3d1, plugin_version: 0.87.0,
       cited_paths_unchanged_since_0a581a0: "yes (BASE is 0a581a0)"}
branch: task/review-precision
worktree: .claude/worktrees/review-precision
work_root: ~/.local/state/hep-research/review-precision
main_checkout_t0: {path: "~/hep-research", head: c243b1b870562126e4b6ce28ed6a2303ec62ac92,
                   status_sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855,
                   claude_dir_digest: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855,
                   review_default_store_snapshot: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855}
open_questions: {OQ-1: default, OQ-2: default, OQ-3: default, OQ-4: default, OQ-5: default, OQ-6: default, OQ-7: default, OQ-8: default,
                 OQ-9: default, OQ-10: default, OQ-11: default, OQ-12: default, OQ-13: default, OQ-14: default}
h1: {a0: TBD, a1: TBD, a_cap_usd: 400, b_prime: TBD, b: {phase_2a: TBD, phase_2b_R: TBD, phase_2b_S: TBD}, c: TBD, d: TBD, e: TBD, f: TBD}
login: subscription
usage_usd: {phase_1: TBD, phase_2a: TBD, phase_2b_R: TBD, phase_2b_S: TBD}
to_verify: {V-01: TBD, V-02: TBD, V-03: TBD, V-04: TBD, V-05: TBD, V-06: TBD, V-07: TBD, V-08: TBD, V-09: TBD,
            V-10: TBD, V-11: TBD, V-12: TBD, V-13: TBD, V-14: TBD, V-15: TBD}
interpreter: TBD
slurm: {partition: edr2-al9_short_serial, account: ams, standing_approval: "user 2026-12-24", jobs: {T1_baseline: 8946307, T1_probe: 8946308}}
agents_max: 2
steps:
  T0: {status: done, credential: "token not yet created by the user"}
  T1: {status: running, failing_ids: TBD}
  T2: {status: pending, gaps: {G1: TBD, G2: TBD, G3: TBD, G4: TBD, G5: TBD, G6: TBD, G7: TBD, G8: TBD, G9: TBD,
                                G10: TBD, G11: TBD, G12: TBD}}
  T3: {status: pending, corpus_rows: TBD, reproduced: TBD, causes_ranked: [], controls_with_missed_defects: TBD,
       codebook_hash: TBD}
  T4: {status: pending, ev_tests: TBD, dry_run: TBD, ev8_dry_run: TBD, ev4_test_build: TBD, ev9_test_build: TBD,
       real_paper_dry_run: {usage_per_trial: TBD, duration: TBD, cap: TBD}, mc_hash: TBD, network_isolation: TBD}
  T5:
    status: pending
    s0_migration: TBD
    items: {P1: pending, P2: pending, P3: pending, P4: pending, P5: pending, P6: pending, P7: pending, P8: pending,
            S0: pending}
    dev_loop: {iterations: [], stop_reason: TBD}
    go_signal_2b_R: TBD
    dev_loop_confirmed_on_full_set: TBD
    markers: TBD
  T6: {status: pending, budget_b: TBD, cuts: [], pre_freeze_review: TBD, pool_start_date: TBD,
       pool_counts: {SP1: TBD, SP2: TBD}, drawn_mix: TBD, user_audit_before_sealing: TBD,
       control_audit: {E-R2: TBD, E-S2: TBD}, h1_b_prime: TBD, mc_j_audited: TBD, sp2_gold_confirmed_by_user: TBD,
       simulation: {false_pass: TBD, power: TBD, d_width: TBD}, sealed_by_user: TBD, protocol_commit: TBD}
  T7: {status: pending, content_head: TBD}
  T8: {status: pending, final_head: TBD, findings: {}, fixed: [], not_fixed: [], re_review: TBD}
  T9:
    status: pending
    freeze_check: TBD
    digests_committed_before_reveal: TBD
    held_out_isolation: TBD
    arms:
      A: {false_alarm: TBD, rejected_majors_per_trial: TBD, D: TBD, strict_precision: TBD, findings_per_trial: TBD,
          figure_open_rate: TBD, success: TBD}
      B: {false_alarm: TBD, false_alarm_secondary: TBD, lost_by_refutation: TBD, rejected_majors_per_trial: TBD, D: TBD, strict_precision: TBD, findings_per_trial: TBD,
          figure_open_rate: TBD, verified_majors: TBD, refuted_majors: TBD, success: TBD}
    decision: {rule1_p: TBD, rule2_lower: TBD, rule3_p: TBD, gate: TBD, evidence_level: TBD}
    user_rating: TBD
    user_audit_after_reveal: {agreement: TBD}
    user_audit_minutes: {before_sealing: TBD, after_reveal: TBD}
    interruptions: {A: TBD, B: TBD, E-S2: TBD}
    network_breaches: {A: TBD, B: TBD, E-S2: TBD}
    E-S1: {trials: TBD, detection: TBD, content_misses: TBD, control_false_alarm: TBD, gate: TBD, claim_state: TBD}
    E-S2: {held_out_isolation: TBD, detection: TBD, detection_interval: TBD, false_alarm: TBD, gate: TBD,
           graders_calibrated: TBD, claim_state: TBD}
  T10: {status: pending, host_requirements: {}, applicability: {}, claims_changed: []}
  T11: {status: pending, freeze_check: TBD, record_only_diff_ok: TBD, exports: []}
fix_rounds_used: {T8: 0}
stops: []
next_action: "T1 baseline"
```

## Log

```text
2026-12-24 | T0 | H0 answered by the user: defaults for OQ-1..14, phase-1 cap USD 400, the user creates a setup-token, standing Slurm approval for this task, at most 2 sub-agents | none
2026-12-24 | T0 | main checkout ~/hep-research clean; worktree, work root, env.sh and guard created; guard prints isolation ok; WORKTREES0 is the digest of the guard's own (unsorted) pipeline, since that is what the guard compares | 0cafba40f
2026-12-24 | T0 | 0cafba40f held the unfilled template (the fill script stopped: no yaml in the task interpreter); filled here; the YAML check uses /usr/bin/python3 (3.9, yaml 5.4.1) | this commit
```
