# E-S1: single-page statistics review, repeated on the Linux host

Frozen by the commit that adds `FREEZE.sha256`. Protocol id `rp-es1/1`. A pilot on published suites; it can only bring the claim
`hep-review/statistics-single-page` back to `pilot-checked-scope`, its earlier state.

## 1. Material

| Suite | Instances | State |
|---|---|---|
| G2 | 16, rebuilt by `../pilot/make_pilot_instances.py --seed 14b0e3a9d3ff573d`; 17 files equal to the committed gold | available |
| g2h | 15 | only if the user has the generation seed |
| g2x | 16 | only if the user has the public archive |

The run covers what is available when it starts; the claim names the suites. The suites have been public in the
repository, so nothing is held out.

## 2. Runs

One trial per instance (the pilots had three): the spread between trials is not measured. `infra/stats_review.py run`
with the snapshot of `FINAL_HEAD`, `claude-opus-5-5`, prompt `infra/prompts/stats-coordinator.md`, host profile
`claude-code-cli-linux`, E0 sandbox with `--network api-only`, contexts `s1-<instance>-t1`, `--budget-usd 5` per trial. The host prepares, assigns and
ingests with the suite's own driver; the session dispatches one fresh reviewer. A failure before the first model turn, an
interruption by a usage limit, a session killed from outside and a job lost with its node are rerun once. So is a session that ends because the API gave no
response, by the error type `no_response` of the main session alone, whatever was already written (user's decision of 2026-12-26, before the freeze). Any other failure counts, and so does a second interruption.

## 3. Grading and measures

Obligations, criterion and scoring of each suite's own protocol, unchanged. Graders: two sonnet sessions (forward and
reversed order, `claude-sonnet-5-5`) and `claude-opus-5-5` on splits. Each grader must reproduce every calibration label of the
suite; one that does not is replaced once by a fresh session, and if that fails too the graders count as not calibrated. A third grader that leaves a
split open is replaced once as well; what is open then stays unadjudicated and counts as not accepted.

| Suite | Graders then | A split then | A split now | Instructions |
|---|---|---|---|---|
| G2, g2h | one Claude grader, twice, in both orders | not detected | the third grader decides | the suite's own `grader-instructions.md` |
| g2x | two Claude and Codex, unanimous | not detected | the third grader decides | `../pilot/g2x/grader-instructions.md` |

So a rate can come out higher than then for the same reviews. The rate when both sonnet graders accept is reported beside it
(`stats_review.py extra`).

**Other differences from the pilots:** the plugin version; the reviewer's packet now has queries and observations, so an objection
that counted as a false alarm then can now be a query (queries on correct instances are reported); a headless coordinator in a
sandbox instead of the developer's session; no verifier takes part, as then, so nothing here tests the new verification step.

Reported with Clopper-Pearson intervals: defects detected, content misses, false alarms on controls, gaps kept, plan
gaps flagged; and the engineering gate (every trial completed at R2, digest-bound, export recomputes).

A defect class that a pilot always detected and this run misses is reported to the user before any claim step (H3).

## 4. Claim

G2 also had a scientific gate over 48 trials (10 of 12 defects, at most 2 of 12 false alarms, 10 of 12 gaps, 12 of 12 plan gaps).
One trial per instance is too few for those shares, so any miss counts here:

- Back to `pilot-checked-scope`, measured on `claude-code-cli-linux`, if the engineering gate passes, every grader is
  calibrated, and no defect, gap or plan gap is missed and no correct instance has a false alarm.
- With a miss or a false alarm the claim does not move until the user has seen it and decided (H3).
 The evidence step carries these results and the limits "suite published before the run" and "one trial per instance".
Otherwise the claim stays `needs-reassessment`.

## 5. Freeze list

This file; `run-stats.sh` (every command with every option); `infra/launch_trials.py`, `launch_step.py`, `steps.sh`, `check_run.py`, `stats_review.py`, `intervals.py`, `e0/`, `run_trials.py`, `prompts/stats-coordinator.md` and `prompts/stats-grader.md`;
the drivers, instructions, gold and calibration of the suites used, as committed. Digests in `FREEZE.sha256` beside this file.
