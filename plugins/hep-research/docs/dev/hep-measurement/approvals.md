# Approvals of the hep-measurement strengthening task

Only the author's own words count. Messages of agents and job notifications are not approvals.

| Item | Date | Author's words | Meaning recorded |
| --- | --- | --- | --- |
| D1, D2, D3 | 2026-12-07 | adopted, as the task file records | Part B, "Decisions" |
| Split of the data/MC correction factors with hep-detector | 2026-12-22 | "amend the practice task to v21, agree with the split" | D2, "Correction factors" |
| Start of this task | 2026-12-24 | "auto continue, start hep-measurement after the release" | T0 starts on `main` with release 0.86.0 |
| P5: Slurm settings, budget, work root, standing approvals | 2026-12-24 | "agree"; "approve those settings for hep-measurement" | The list below |
| Agents | 2026-12-24 | "make this task with max angent = 4" | At most 4 agents at the same time |

**P5 settings approved.**
- Account `ams`, no QoS, partitions `edr1-al9_short_serial` and `edr1-al9_moderate_serial`, nodes hpa-wn06, 07, 08, 09 and 23 excluded; longest job 2 hours.
- 1,000 core-hours for the whole task.
- Work root `/ceph/sharedfs/work/AMS/hsinyichou/hep-measurement`.
- This task's own jobs are submitted and cancelled within the budget without asking.
- The task's own run worktrees are removed after their records are written.
- Push, pull request and merge into `main` once the checks are green (this answers Section A3, rule 5, Section A9, item 6, and the request of T10).

**Not approved, ask first:** the release that contains this task; paid model runs (OQ-9 and the live routing rerun of T10); a larger budget or longer jobs; any change to Part B.

Open questions OQ-1 to OQ-10: no answer from the author, so the defaults apply.

## 2026-12-24, WP-I1

- The author: "approve the second fix round for WP-I1, auto continue". This covers the second fix round, one short check by the reviewer with new sentences, and the merge into the integration branch once the full test run passes.
- Not answered in the same message: the replacement of WP-F's two criteria. WP-F stays blocked.

## 2026-12-24, WP-F

- The author: "approve replacing WP-F's two criteria and the merge, auto continue". The question named the replacements: the tool must agree with an independent fit; a refit with one order more must not shift the dipole at the right order. The merge into the integration branch follows once the full test run passes.
- The original criteria stay on record as not met. Both replacements were chosen after the results were seen.

## 2026-12-24, Hartlap rule (change of Part B)

- The author: "approve correcting the Hartlap rule and the behaviour test, auto continue". The question named: the rule in the task specification and on hep-measurement's systematics page, and the behaviour case of WP-I2, with hep-statistics' page and tool as a follow-up.
- Changed in the task file: the WP-I2 gate row, row C and the gap C paragraph, the revision date, one line in the review history. New SHA-256 in `STATE.md`.

## 2026-12-24, hep-detector page (exception to D2 and gate C11)

- The author: "approve correcting the two hep-detector sentences, auto continue". The question named the two sentences on hep-detector's deep-inelastic-scattering page (`dis-kinematic-reconstruction.md`): that HERA used no correction factors, and which skill computes the correction. Nothing else in hep-detector.

## 2026-12-24, WP-I2

- The author: "approve the second fix round for WP-I2". The question named: the larger-error answers in the scale-factor case, more ways to refuse, a clearer prompt of the Hartlap case, a typing error in one pattern; one short check by the reviewer; the merge into the integration branch once the full test run passes.
- The author, after the reviewer's short check: "approve the known limit and merge WP-I2, auto continue" (2026-12-24). The question named: in the scale-factor case (`l2-meas-wrong-sf-beyond-range`) 7 of 14 fresh wrong answers, which refuse the factor and then use it with a larger error, still pass; this is recorded as a known limit in the log and the case's note, and a pass in a paid run counts only with the judge's score or after the answer was read; then the merge.

## 2026-12-24, gate C2, one timing test

- The author: "approve the timing test exception and merge WP-I2, auto continue". The question named: `test_recommends_g4sim_digi_and_apply_writes_a_plan_digi_jobs_passes` counts as a known failure of the original code; if its timing check fails again, that does not block a merge in this task; any other failure still does, also a different one in the same test; the test itself is not changed; WP-I2 is merged.

## 2026-12-24, paid routing check (T10)

- The author: "approve the paid routing check, auto continue". The question named: 72 requests on `claude-sonnet-5-5`, a limit of USD 10 in total including repeats. Spent: USD 6.90.

## 2026-12-24, merge and release

- The author: "auto continue with the merge and the release". This approves the merge of PR #508 and the release that ships it (0.89.0; 0.88.0 is a release of the hep-statistics task).
