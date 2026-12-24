# review-precision: run state

```yaml
task_file_version: "2.0"
task_file_sha256: TBD
base: {ref: origin/main, commit: TBD, plugin_version: TBD, cited_paths_unchanged_since_0a581a0: TBD}
branch: task/review-precision
worktree: .claude/worktrees/review-precision
work_root: ~/.local/state/hep-research/review-precision
main_checkout_t0: {head: TBD, status_sha256: TBD, claude_dir_digest: TBD, review_default_store_snapshot: TBD}
open_questions: {OQ-1: TBD, OQ-2: TBD, OQ-3: TBD, OQ-4: TBD, OQ-5: TBD, OQ-6: TBD, OQ-7: TBD, OQ-8: TBD,
                 OQ-9: TBD, OQ-10: TBD, OQ-11: TBD, OQ-12: TBD, OQ-13: TBD, OQ-14: TBD}
h1: {a0: TBD, a1: TBD, a_cap_usd: TBD, b_prime: TBD, b: {phase_2a: TBD, phase_2b_R: TBD, phase_2b_S: TBD}, c: TBD, d: TBD, e: TBD, f: TBD}
login: subscription
usage_usd: {phase_1: TBD, phase_2a: TBD, phase_2b_R: TBD, phase_2b_S: TBD}
to_verify: {V-01: TBD, V-02: TBD, V-03: TBD, V-04: TBD, V-05: TBD, V-06: TBD, V-07: TBD, V-08: TBD, V-09: TBD,
            V-10: TBD, V-11: TBD, V-12: TBD, V-13: TBD, V-14: TBD, V-15: TBD}
interpreter: TBD
slurm: {partition: TBD, account: TBD, jobs: {}}
steps:
  T0: {status: pending}
  T1: {status: pending, failing_ids: TBD}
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
next_action: TBD
```

## Log

```text
YYYY-MM-DD | Tn | what happened | commit or none
```
