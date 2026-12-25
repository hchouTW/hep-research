# E-S1: single-page statistics review, repeated on the Linux host

**DRAFT, not frozen.** Protocol id `rp-es1/1`. A pilot on published suites; it can only bring the claim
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
`claude-code-cli-linux`, E0 sandbox, contexts `s1-<instance>-t1`, cap USD 5 per trial. The host prepares, assigns and
ingests with the suite's own driver; the session dispatches one fresh reviewer. A failure before the first model turn or an
interruption by a usage limit is rerun once; any other failure counts.

## 3. Grading and measures

Obligations, criterion and scoring of each suite's own protocol, unchanged. Graders: two sonnet sessions (forward and
reversed order) and opus on splits, in place of two Claude graders and Codex. **Two agreeing graders decide; the pilots needed three.** Each grader must reproduce every
calibration label of the suite.

Reported with Clopper-Pearson intervals: defects detected, content misses, false alarms on controls, gaps kept, plan
gaps flagged; and the engineering gate (every trial completed at R2, digest-bound, export recomputes).

A defect class that a pilot always detected and this run misses is reported to the user before any claim step (H3).

## 4. Claim

Back to `pilot-checked-scope`, measured on `claude-code-cli-linux`, if the engineering gate passes and every grader is
calibrated. The evidence step carries these results and the limits "suite published before the run" and "one trial per instance".
Otherwise the claim stays `needs-reassessment`.
