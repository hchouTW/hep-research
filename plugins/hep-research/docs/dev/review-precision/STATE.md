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
h1: {a0: TBD, a1: TBD, a_cap_usd: 650, b_prime: TBD, b: {phase_2a: "approved, USD 200", phase_2b_R: "preparation only (drafts, protocol review, simulation), USD 50; the full run is decided at (b-prime)", phase_2b_S: "approved, USD 80"}, c: TBD, d: TBD, e: TBD, f: TBD}
login: subscription
usage_usd: {phase_1: 603, phase_2a: TBD, phase_2b_R: TBD, phase_2b_S: TBD}
to_verify: {V-01: "ok: setup-token works on hpa-wn27; claude-opus-5-5 and claude-sonnet-5-5 resolve to themselves; inside the E0 sandbox at the first trial", V-02: ok, V-03: "yes, no contract change", V-04: "outputs, grades and adjudications deleted 2026-12-09; only instance and gold archives exist (H2)", V-05: "arXiv API, OAI-PMH, e-print, INSPIRE, SciPost answer 200 from hpa-wn31", V-06: "yes, Read shows PNGs in the sandbox; packets name figures as material ids, never as a path that opens", V-07: "node-local /tmp and /var/tmp xfs 1.7 TB free; /var/tmp aged after 30 d; pin a node at T6", V-08: "5-hour limit (429 in the stream) after about USD 105 in 70 min at 3 parallel trials", V-09: "nothing found against it; S0 rewrites the tests",
            V-10: "G2 regenerated, 17 files identical; g2h seed and g2x archive open (H1(a1))", V-11: "listed in gap-audit.md; no contract field", V-12: "the four reads confirmed; kernel reads none", V-13: "feasible for hep-ex set; other sets and length filter at T4", V-14: "Jun 2026 for claude-opus-5-5 and claude-sonnet-5-5; pool start 2026-07-01", V-15: "bwrap 0.6.3 ok, unshare-net blocks, unix socket bridges; API forwarder with the CLI at T4"}
interpreter: "$PY (conda-forge 3.13.18, matches requirements-ci.lock for the packages checked)"
slurm: {partition: edr2-al9_short_serial, account: ams, standing_approval: "user 2026-12-24", jobs: {T1_baseline: 8946307, T1_probe: 8946308, T3_base: "8948238-8948255"}}
agents_max: 8
steps:
  T0: {status: done, credential: "setup-token saved by the user 2026-12-24"}
  T1: {status: done, failing_ids: 0, login_checks: "all pass", open: none}
  T2: {status: done, gaps: {G1: confirmed, G2: confirmed, G3: confirmed, G4: confirmed, G5: confirmed, G6: confirmed, G7: confirmed, G8: confirmed, G9: confirmed,
                                G10: confirmed, G11: confirmed, G12: confirmed}}
  T3: {status: done, corpus_rows: 822, reproduced: "not possible, old outputs deleted (V-04)", causes_ranked: [style, not-owed, already-present, misreads, doubted-rejection, citation-read-level, question],
       controls_with_missed_defects: "8 of 8", codebook_hash: 555970fa2ea914c435326806a0acf25ddfcdef84b9627a13398f17fc843db938}
  T4: {status: done, ev_tests: "167 pass", dry_run: ok, ev8_dry_run: ok, ev4_test_build: ok, ev9_test_build: ok,
       real_paper_dry_run: {usage_per_trial: "USD 5.4-6.3", duration: "9-12 min", cap: "USD 15"}, mc_hash: "mutation-catalogue.sha256", network_isolation: ok}
  T5:
    status: done
    s0_migration: done
    items: {P1: done, P2: done, P3: done, P4: done, P5: done, P6: done, P7: done, P8: "at T10",
            S0: done}
    dev_loop: {iterations: [{n: 1, plugin: 70392467a, burden_ratio: 0.18, material_ratio: 0.41, defects: "6 of 6", rejected_majors: 0}, {n: 2, plugin: 030df0145, burden_ratio: 0.33, material_ratio: 1.02, defects: "6 of 6", rejected_majors: 0}], stop_reason: "(a), confirmation on 030df0145: burden_ratio 0.45, material_ratio 0.86, defects 11 of 11, rejected_majors 0.125"}
    go_signal_2b_R: go
    dev_loop_confirmed_on_full_set: yes
    markers: "69 of 69, WR/checks/content_check.py"
  T6: {status: running, budget_b: {2a: 200, 2b_S: 80, 2b_R_preparation: 50}, cuts: [], pre_freeze_review: TBD, pool_start_date: TBD,
       pool_counts: {SP1: TBD, SP2: TBD}, drawn_mix: TBD, user_audit_before_sealing: TBD,
       control_audit: {E-R2: TBD, E-S2: TBD}, h1_b_prime: TBD, mc_j_audited: TBD, sp2_gold_confirmed_by_user: TBD,
       simulation: {false_pass: "0.03-0.04 (0.06 with strong spread)", power: "0.84 (0.71)", d_width: "rule 3 passes 0.88 at D 0.95"}, sealed_by_user: TBD, protocol_commit: TBD}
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
stops: ["H2 2026-12-24: V-04, the paper-quality E-R outputs and adjudications no longer exist, so D1 as written is impossible (resolved: rerun)", "H2 2026-12-24: the user no longer has the passphrase of the public review archive"]
next_action: "T6: draft the protocols, briefs, prompts and adapters of E-R2, E-S1 and E-S2; pre-freeze protocol review; simulation; then ask the user at H1(b-prime). No E-R2 case build, no pool titles or ids read"
```

## Log

```text
2026-12-24 | T0 | H0 answered by the user: defaults for OQ-1..14, phase-1 cap USD 400, the user creates a setup-token, standing Slurm approval for this task, at most 2 sub-agents | none
2026-12-24 | T0 | main checkout ~/hep-research clean; worktree, work root, env.sh and guard created; guard prints isolation ok; WORKTREES0 is the digest of the guard's own (unsorted) pipeline, since that is what the guard compares | 0cafba40f
2026-12-24 | T0 | 0cafba40f held the unfilled template (the fill script stopped: no yaml in the task interpreter); filled here; the YAML check uses /usr/bin/python3 (3.9, yaml 5.4.1) | this commit
2026-12-24 | T1 | baseline on clones of BASE, Slurm array 8946307 (units 1/6-6/6, ams-optional 1/2-2/2, static; together --part all): all pass, 0 failing ids; login-node checks, eval and infra tests pass; hep-review SKILL.md 12,286 B, manuscript card 13,685 B, citations card 4,929 B | none
2026-12-24 | T1 | V-13 probe with a counts-only script (no titles or ids kept): hep-ex OAI set, 2026-11-01 to 12-23, CC BY or CC0 by primary category: hep-ex 123, hep-ph 178, astro-ph.HE 8, physics.ins-det 39; with a replacement 34, of which 5 with a correction word in the comment | none
2026-12-24 | T1 | V-04 answered early: WR_PQ/TODO-next.md records that outputs, grades and adjudications were deleted on 2026-12-09 at the user's request; the archives date from 2026-12-08 02:45, before the T10 trials; no filesystem snapshot found. H2 | this commit
2026-12-24 | T2 | V-04 decided by the user: rerun 18 instances (8 controls, 2 missing input, 8 defect), 1 trial each of the base review path, inside the USD 400 cap; replaces D1 | none
2026-12-24 | T2 | gap audit: G1-G12 confirmed, none covered; V-03, V-09 to V-12 answered | this commit
2026-12-24 | T3 | rerun requested by the user, not started: secrets/claude-token and the decrypted review instances are not on this host; the two user scripts (WR/checks/save-token.sh, decrypt-pq-review.sh) now state failure or success | none
2026-12-24 | T4 EV1 | E0 credential source token-file (WR/secrets/claude-token as CLAUDE_CODE_OAUTH_TOKEN), needed by the T3 rerun and so done early; infra tests 85 pass | this commit
2026-12-24 | T1 | V-01: token test on a compute node, job 8947359, both models answer, USD 0.08 | none
2026-12-24 | T3 | decryption failed on the login node because it has no pinentry (gpg "No pinentry"); script now uses loopback entry and a temporary GNUPGHOME, tested on a dummy archive | none
2026-12-24 | T3 | 8 defect instances drawn with seed 20261224 from the 16 ids of er-result.json, before any rerun (WR/dev/defect-draw.json) | this commit
2026-12-24 | T3 | H2: public review archive cannot be opened (passphrase lost). Way back: the private archive holds both author sessions' stream.jsonl; rebuild the public files from their tool calls and accept only files whose sha256 equals manifest.json. Needs the private passphrase (WR/checks/decrypt-private-only.sh) | this commit
2026-12-24 | T3 | V-04 second decision by the user: the lost instances are not rebuilt; a new development set of 18 real papers (8 unmodified, 8 with injected MC-C defects, 2 with a missing input) replaces them for D1-D4 and the development loop, inside the USD 400 cap. D1 cannot reproduce the old numbers; the reduced set and the stop rules of 5.5 are read on this set | none
2026-12-24 | T4 EV4 | built early because T3 now needs it: paper_pool.py, mutate.py, 15 tests. Candidate list read by hand on 24 papers before any build: names, dates, powers and confidence levels are no number candidates, a conflict must share content words, a systematics table must add up. TeX comments are dropped from every instance (one source carried author comments on its own faults) | this commit
2026-12-24 | T3 | development set built (WR/dev/set1, tree digest 1a6a7dbadc1b): 18 real papers posted 2026-03-01 to 04-15, CC BY or CC0, 2,000-6,000 words; 64 fetched of 407 eligible. Defect papers chosen by hand from the vetted candidates (11 defects: number 4, overstated 3, CL 1, uncertainty type 1, qualifier 1, systematic row 1; local-as-global and sidedness found no usable paper); controls drawn by seed 20261224 without conference write-ups. An independent check found and led to fixes of one wrong gold line and one paper with undelivered figures | this commit
2026-12-24 | T3 | calibration: 8 items on a further real paper (3 matched, 1 valid-unplanted, 4 rejected); a constant answer scores at most 0.50, pass mark 0.85; seal.py check-calibration finds no disclosure | none
2026-12-24 | T3 | 18 base trials submitted, tools frozen in WR/snap/T3, plugin BASE, claude-opus-5-5, USD 15 per trial, cap USD 130 for the set; all later jobs need the first to succeed | none
2026-12-24 | T3 | first base trial ok (R2, record valid, 10 min, USD 4.76); D2 codebook version 1 committed before the findings are read, sha256 4635742ca2091220 | this commit
2026-12-24 | T3 | grading pilot with adjudicate.py grade on 3 trials DISCARDED (kept in WR/dev/set1/grades-pilot-invalid): sessions of 23-40 s for 46-65 findings never opened the manuscript, called nearly all unplanted findings valid, one listed 2 of 65; one of 6 graders failed calibration and 5 passed, so announced calibration items did not protect. USD 1.35. The paper-quality E-R verdicts came from the same whole-report procedure: their share of rejected findings deserves the same doubt (its records no longer exist) | none
2026-12-24 | T3/T4 EV3 | replaced by grade_items.py: batches of about 12 findings, random order, calibration items hidden among them, a quote per verdict checked by script, per 6.4. Calibration items after the pilot: F1 (12 T against 12.1 T) dropped as debatable, 3 added, 10 in all; this change was made after seeing pilot answers. Second pilot (1 trial): both graders 10/10, agreement 45 of 46 | b4c85a370..HEAD
2026-12-24 | T3 | 18 base trials ended, USD 99.28: 16 ok, 2 cut within 10 s of each other at 17:45Z without a report (r1bdeb91f, the only 3-defect instance, and r9f65793f, a control), taken as the account usage limit (the session was told of it at the same time; the stream error text was not examined). Item grading: 38 batches ok (4 trials), 5 failed, 6 partial; own jobs 8950048-8950053 cancelled. V-08: the limit was reached after about USD 105 in 70 min at 3 parallel trials | this commit
2026-12-24 | T3 | resumed after the usage limit: the stream shows a 429 five-hour limit for both cut trials; both rerun (8976632, 8976633), first attempts kept as infra-1. 18 of 18 base trials ok, USD 108.72 with the cut ones | none
2026-12-24 | T3 | item grading finished: 822 findings, two sonnet graders agree on 731, opus decided 91; all graders 0.9 or 1.0 on hidden calibration. Quote check loosened for copying slips and raw tabs, tested; nine batches with unsupported verdicts graded again. Grading and classification USD 60.26, without the cost of batches cut by the limit (not recorded) | 8f706c784
2026-12-24 | T3 | D2 and D3 readers: sonnet on all 783 unplanted findings, opus on the 328 of controls, codebook version 1. A start script waited on itself and was restarted; nothing lost | this commit
2026-12-24 | T3 | diagnosis.md committed; adjudication-codebook.md frozen, sha256 555970fa2ea914c4. Open for the user before T6: no control was clean, and the primary false alarm saturates with report length | this commit
2026-12-24 | T6 design | decision by the user ("keep those papers as you recommend"): unmodified real papers stay in the control arm even when a natural defect is confirmed (EV5 records it, does not drop the paper); rejected and immaterial findings per review become the main measure, the share of controls with a rejected finding is reported beside it. Changes 5.2 EV5-EV7, 6.5 and 6.7 rule 1; the simulation is built for the new rule | this commit
2026-12-24 | T4 EV1 | usage limits classified from the stream (typed error of the CLI, main agent decides), interrupted trials rerun once, two attempts in all; launches stop while a usage window is 80 % full or has refused (WR/usage-window.json); images counted by what was shown; API-only network (bwrap --unshare-net, Unix-socket gate, api.anthropic.com:443). Real probe on hpa-wn30 (job 8989289, USD 0.004): API and subagent work, arxiv.org refused by the gate and unresolvable without it. On the 20 real streams both cut trials are recognised and no complete one. V-15 answered | this commit
2026-12-24 | T4 EV2 | BCa over instances registered for D: in 16 simulated settings near the ceiling (D 0.8-0.97, N 11 and 20) it covers 0.89-0.97, the studentized interval 0.68-0.97. All values equal: flagged degenerate, Clopper-Pearson on the majority count instead. The old scorer clips and flags too | this commit
2026-12-24 | T4 EV6 | score.py: burden (rejected plus immaterial findings a control report presents) is the main measure, any-rejected share beside it, material findings on controls reported so that a shorter report that loses real problems shows. Check against known numbers: the paper-quality outputs are gone (D1), so the scorer was run on the 18 graded trials; it reproduces every count of diagnosis.md (burden 17.5 per control: 3.5 rejected, 14.0 immaterial; 11 of 11 defects) | this commit
2026-12-24 | T4 EV7 | simulate_er2.py, draft configuration from the 8 development controls: type-I error of rule 1 at most 0.053; a burden 0.8 times the base's is found with 0.59-0.96 power, 0.6 times with 1.0, where the earlier any-rejected rule reaches 0.21. Rules 1-4 at the target (0.6, D 0.95): 0.885; with strong variation between papers (spread 4) rule 3 reaches only 0.75 with 11 MC instances: more defect instances or an estimation study, H1(b'). Trial-to-trial variation is a guess until the development loop | this commit
2026-12-24 | T4 EV8 | stats_review.py: one headless coordinator per trial dispatches one reviewer; the host runs the G-series drivers' own prepare, assign (Agent-tool id from the stream), ingest and score unchanged, contexts s1-/s2-. Two sonnet graders in swapped order and a third for the splits replace the two Claude and one Codex grader. Checked: a dummy instance goes from prepare to a scored R2 digest-bound result; the committed G2 results give the committed G2 score with accept-all grades | this commit
2026-12-24 | T4 EV4 | mutate.py (rules tightened), mc_judged.py (6 MC-J types, 8 pair types, echo pairs), mutate_zh.py, er2_build.py (propose, vet, draw, sp2, sheets, collect, apply-audit, bases). A vetting session that can only remove proposals was added: rules alone propose changes that are no mistakes (28 of 42 kept). It favours defects a model can recognise; limitation in mutation-catalogue.md. Figures are converted before a job, compute nodes have no pdftoppm | ac434e8a6, f2cb9ceb6
2026-12-24 | T4 EV4 | mutation-catalogue.md with digests of the applying code. On 176 development papers: confidence level, uncertainty type and systematics row in 1-3 %, local/global and one/two-sided in none: the E-R2 build needs about 400 fetched papers, and the last two types can come only from Chinese bases | this commit
2026-12-24 | T4 EV9 | gen_stats.py, stats_families.py: 9 families, 37 mistakes, correct answers computed twice by different routes; 24 test-seed suites build and verify; seal_stats.py is the changed copy of g2x/seal.py. An independent checker (opus, base statistics card) found nothing wrong in the 5 correct instances of a test suite | f2cb9ceb6, b2764b09e
2026-12-24 | T4 EV3, EV6 | corpus.py, grade_items.py, classify.py and score.py take queries, observations, verification states, triage and several trials of two arms under one random numbering; the arm is joined at scoring. The new path reproduces the committed counts of the 18 graded trials exactly. Found on the way: the two T3 readers disagree on materiality for 46 of 328 control findings (burden 17.5 by one, 16.75 by the other), so materiality now needs two readers and a third on splits, as the frozen codebook asks | this commit
2026-12-24 | T4 EV3 | calibration of 21 items (near misses, a correct but unusual passage, false-premise and valid queries, observations): best constant answer 0.48, both sonnet graders 20 of 21; the one item both miss was checked against the paper and kept | none
2026-12-24 | T4 EV5 | control_audit.py with the BASE cards; three development controls: majors in one paper (six candidates), only minors in two; USD 0.7-1.1 per paper | this commit
2026-12-24 | T4 EV8 | real dry run on hpa nodes: 4 generated instances and one G2 instance, all completed R2 digest-bound, USD 0.27-0.38 and 46-85 s each; 4 of 4 mistakes found and matched by two calibrated graders, unusual but correct case accepted, withheld input undetermined | none
2026-12-24 | T4 EV4 | SP2 path tested on the pre-cutoff pool: 2 of 407 eligible papers have a comment naming a correction, 1 usable (26 changed passages). Risk for the 3-4 SP2 instances of 6.1: the pool must be large, and the user may still reject drafts | none
2026-12-24 | T4 | paper dry run at b2764b09e with api-only network, second trial of two development controls: both ok, USD 5.39 and 5.70, 581 and 689 s, no limit error; 42 and 30 findings against 44 and 29 in the first trial. Per-trial cap stays USD 15 | none
2026-12-24 | T4 | 1.6 re-estimated: E-R2 138 trials at about USD 5.6 plus grading at about USD 3.3 per trial (T3) = about USD 1,230, plus audit and building, so the USD 1,300 estimate stands; E-S2 60 trials at about USD 0.35 plus grading = about USD 40, far below the USD 270 estimate | none
2026-12-24 | T4 | infra tests: 16 modules, 167 tests pass | none
2026-12-25 | T4 | the two dry-run trials graded: 72 findings, all graders 21 of 21 on calibration, USD 3.63; rejected 1 and 3 against 5 and 6 in the first trials. The cause readers did not start: the five-hour window stood at 80 % and the EV1 guard held all 12 batches; to be resumed after the reset (02:20 UTC). classify.py combine counted unjudged items as agreement; fixed and tested | this commit
2026-12-25 | T5 | decided by the user ("approve the stopping rule, raise the cap to USD 550"): stop rule (a) of 5.5 replaced by the four conditions in dev-loop.md, fixed before any iteration; phase-1 cap USD 550 | this commit
2026-12-25 | T5 P1-P7 | first version: classes, severity and verification in evidence-and-adjudication.md; triage and the report's layers in workflow-and-tiers.md; "violated when" and "not a finding" per card row with an unusual-but-correct case; packet text; pointers in hep-authoring and hep-citations | this commit
2026-12-25 | T5 P4 | gap found: kernel and schema know verification records, but no script could commit one (the store refused every type but submission), so verification_required alone would have left each finding a candidate. Ruling: submissions.py and store.py derive verification records from the raw drop file, review.py assign has --role verifier; no schema change. The policy also binds positive answers, so the verifier assesses them too | this commit
2026-12-25 | T5 P5 | report_layers.py; report --triage FILE; layer 1 unchanged (tested) | this commit
2026-12-25 | T5 S0 | claims are scoped by required capabilities: REQUIRED_CAPABILITIES per tier with a test that scans the code's reads, host_requirements_digest in the fingerprint (with the verifier packet), evidence steps with their own results and hosts, applicability per host in every report, migration of both shipped claims (still needs-reassessment; other fields unchanged). Ruling: evidence can only add scope_limits, so a step cannot widen a scope without anyone judging prose. The design-spec section 15.6 is not in the repository (only cited) | this commit
2026-12-25 | T5 P5 | bug of cefdc62c2: report crashed on a review without a plan; found by test_host_profile_selection, fixed with its own test. The suite on cefdc62c2 (slurm/T5-suite) is expected to fail there | this commit
2026-12-25 | T5 | coordinator-prompt-precision.md and the draw of the 10 iteration papers | 817390241
2026-12-25 | T5 | suite: the array on 2528776ae was cancelled at once (stale reference inventory, regenerated in 70392467a); full suite on 70392467a is Slurm 8990093, slurm/T5-suite3 | none
2026-12-25 | T5 loop | iteration 1 scheduled for 02:35 UTC, after the usage window: 10 drawn papers, one trial, plugin 70392467a, prompt from snap/T5a (sha256 f91719b2b26fb492...), Slurm 8990113-8990122, cap USD 100; the first trial alone, then two chains (changed the same day, see below) | none
2026-12-25 | T5 | full suites: cefdc62c2 7 of 9 parts, 70392467a 7 of 9 parts. Failures: report without a plan (fixed in 2528776ae), two new test files not importable from the plugin root (fixed in 8a66a1a15, tests only), and once the CPU budget of test_tool_contract (132 of 120 s, module 474 s against 177 s at the baseline; passes on 70392467a in 237 s, contracts/ unchanged). One more full suite is owed on the final T5 head | none
2026-12-25 | T5 loop | user: "grade the trial round when it finishes, then start round two". Grading is chained to the reviews (checks/loop_grade.sh dev/loop/it1 T5a) and starts only if all ten succeed | none
2026-12-25 | T5 loop | user: "run the full confirmation on 18 papers after round two": one pass over all 18 development papers on the plugin of iteration 2, unchanged, judged by rule (a) of dev-loop.md; the phase-1 cap of USD 550 still holds | none
2026-12-25 | T5 | user: "make this task with max angent = 8": at most 8 agents at the same time (was 2). Applied also to the model jobs: iteration 1 runs its first review alone, then at most 8 at once (was 2); grading at most 8 jobs (was 4) | none
2026-12-25 | T5 loop | checks/loop_compare.py computes the four conditions; on the base trials it gives burden 17.5, 23.5 material findings, 0.375 rejected majors per control and 11 defects, as committed. The base still lacked the third materiality reader that dev-loop.md asks for: 46 control items (42 valid, 4 rejected) are queued for it after the usage window (checks/base_third.sh); the same step is added to loop_grade.sh | none
2026-12-25 | T4 | second trials of the two dry-run controls against their first trials, same plugin version, two readers: burden per control 15.0 -> 11.0 (ratio 0.73), rejected 5.5 -> 2.0, rejected majors 1.0 -> 0, material 17.5 -> 18.0; items on which the readers split 4.0 -> 7.0 per control, no third reader. Written before any result of iteration 1: a ratio near 0.7 on few papers can be chance, so rule (a) is judged only on the full pass. T4 done | none
2026-12-25 | T5 loop | third reader done on 46 control items: base burden 16.38 (was 17.5), material 24.62 (was 23.5), rejected majors 0.375 per control, 11 defects; limits of rule (a): 9.83, 18.47, 0.375, 10. On the 10 iteration papers: 15.8, 26.8, 0.6, 6 defects. Written in dev-loop.md before the first review of iteration 1 started | this commit
2026-12-25 | T5 loop | iteration 1 graded: burden ratio 0.18, material ratio 0.41 (limit 0.75), 6 of 6 defects, no rejected major; causes and changes in dev-loop.md. Usage of phase 1 about USD 301 (recorded sessions 299, sub-agents estimated) | this commit
2026-12-25 | T5 | full suite on 030df0145 (Slurm 9007503): 9 of 9 parts exit 0; it is the final T5 suite if the plugin does not change again | none
2026-12-25 | T5 loop | iteration 2 graded: burden ratio 0.33, material ratio 1.02, 6 of 6 defects, no rejected major on the controls; distinct material problems 65 -> 71. Reviews USD 78.94, grading USD 33.06, phase 1 about USD 413. The full pass needs about USD 200 and would pass the cap: asked the user, not started | this commit
2026-12-25 | T5 loop | user: "raise the cap to USD 650 and start the full confirmation": phase-1 cap USD 650 (was 550). All 18 papers get a fresh review on 030df0145, prompt sha256 1d4ac90199f0f60e...; shuffled, 12 from 10:53 UTC and 6 from 16:00 UTC, since one usage window does not hold 18; at most 8 at once; review cap USD 165; grading starts only if all 18 succeed and the cap leaves room | this commit
2026-12-25 | T5 loop | all 18 confirmation reviews ok (USD 136.21). Item grading ended; the usage guard held 17 of 19 sonnet materiality batches at 80 % of the window, so checks/conf18_resume.sh runs the rest of the same chain from 20:53 UTC (same plans, seeds, models) | none
2026-12-25 | T5 | content check 5.6 (WR/checks/content_check.py): 69 marker phrases of P1-P7 and S0 found; the capability-claims section lacked its Done when line, added here after the last confirmation review had ended. No instruction a manuscript review uses is changed; the measured plugin stays 030df0145. Two empty files with colour codes as names, committed by accident in a035aa050, removed | this commit
2026-12-25 | T5 | full suite on f2530b39c (Slurm 9031385): 7 of 9 parts at once; parts 5 and 8 failed on hep_computing test_executor_b2 (limits of 1 and 2 s, code unchanged by this branch) and passed on a second run of the same commit (9031522) | none
2026-12-25 | T5 loop | confirmation graded: rule (a) met on all four conditions; grading USD 54.02, phase 1 about USD 603 of 650 | this commit
2026-12-25 | T5 | phase-1-report.md, asked for by the user: go signal for 2b-R, phase-2 estimates from measured usage plus 30 %. T1 closed (V-01 and V-08 were answered at T3); T5 done | this commit
2026-12-25 | H1(b) | user: "approve 2a, 2b-S and the preparation of 2b-R": 2a about USD 200, 2b-S about USD 80, 2b-R only its preparation, about USD 50; the full E-R2 run is not approved. Push, pull request, merge and release are not approved | this commit
2026-12-25 | T6 | simulation: burden ratios differ between papers (sd of the log 0.56 in the confirmation, about 0.35 without counting noise). With that, rule 1 of 6.7 (relabelling within papers) passes in 13-21 % of evaluations without a mean difference. Rule 1 now also needs exact sign flips over the paper means at 0.025 (score.py, simulate_er2.py, intervals.sign_flip, tests): 3-4 %, 6 % with strong spread. Level 0.05 for the flips was tried first and gave 7-10 %. The planned size (14 controls, 11 MC instances, 138 trials) meets the limits at spread 0.35 | this commit
2026-12-25 | T6 | drafts of the three protocols: manuscript-review-2/protocol.md, hep-review/g4/protocol-e-s1.md and protocol-e-s2.md; next the pre-freeze review by a fresh methodologist | this commit
```
