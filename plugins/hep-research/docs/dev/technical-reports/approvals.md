# Approvals

## G0, 2026-12-31

Scope: start of stages 1 and 2 under the charter below; up to 40 agents in Phase A, 8 at a time; Slurm jobs within the charter; local commits only; a new Python environment in the work folder. No push, pull request or paid run.

Answer, quoted: "approve G0 with this charter, start stages 1 and 2"

```json
{
  "mode": "stepwise",
  "auto_gates": [],
  "evaluation_level": "full",
  "base_commit": "a0ab6105dd8064fcc5ac97e2eb5384863d712418",
  "models": {"writer": null, "reader": null, "grader": null, "judge": null, "confirmer": null, "routing": null},
  "credential_mode": "token-file",
  "pilot_cap_usd": 20,
  "total_cap_usd": null,
  "agents_phase_a": 40,
  "parallel_agents": 8,
  "parallel_sessions": 8,
  "slurm": {"partition": "<batch partition>", "account": "<group account>", "max_jobs": 16, "max_core_hours": 400, "max_hours_per_job": 4, "jobs_may_submit": false},
  "push_task_branch": false,
  "open_draft_pull_request": false,
  "pass_conditions": "as written in evaluation.md, section 5",
  "routing": {"cases": "all hep-authoring cases; all nine skills if the package reminder is built", "repeats": 3, "reference": "main as merged at merge-main-1, run in the same launch", "margin": null},
  "end_date": null
}
```

## Traditional Chinese font, 2026-12-31

Answer, quoted: "continue, use bsmi00lp.ttf for Traditional Chinese"

## Stage 2 question, 2026-12-31

Asked: stage 2 did not clearly show the problem (18 main results of three reports with the base plugin: method can be followed 11 yes, 7 partly, 0 no; reasoning given 7, 11, 0; number can be recomputed 5, 13, 0). Options: 1 a real report of the maintainer, 2 finish without the paid evaluation, 3 the full evaluation.

Answer, quoted: "finish without the paid evaluation, integrate the texts"

Effect: evaluation level `none`; stages 3 to 5 are left out; the text may be called "guidance, not evaluated". The next gate is G3, answered by the maintainer. This answer allows no push, pull request, merge or paid run.

## G3, 2026-12-31

Answer, quoted: "accept the texts" (before it: "auto continue")

State when given: the evidence of stage 2 and the first look had been sent; the integrated text (50708ea3b) had passed the tool checks; its full test suite and its review were still running. Findings of these are fixed and reported before G4. No package was named: Phase B is the fix of the thousands separator alone; all packages are "not measured".

This answer allows no push, pull request, merge or paid run.

## G4, 2026-12-31

Asked before the answer: 45 hep-authoring cases, three repeats, old and new version, about 270 sessions with Claude Sonnet 5.5, expected total about USD 23; approve with a cap, or waive.

Answer, quoted: "approve the paid routing run"

Fixed by the lead before any result, because the answer names neither: cap USD 23 (the amount quoted; reached means stop and ask), model `claude-sonnet-5-5`, margin 5 percentage points (largest accepted drop of the share of strictly correct cases, new against base `a0ab6105d`, three passes each). Every pass is reported; none is repeated for a poor result. The run starts only after all checks of cacf1a96c have passed. The decision about merging stays with the maintainer (G5).

Sign-in and cap, quoted: "yes, use my normal Claude login, up to USD 23". This replaces the credential mode `token-file` of the charter for this run; the sessions run on the login node.

This answer allows no push, pull request or merge.

While the run was going on, quoted: "make high parallel in this task" and "allow more Cost usage". Effect: the remaining passes run side by side; the ceiling for the six planned passes is USD 30 (figure set by the lead, none was named). No run was added.

## G5, 2026-12-31

Asked: if the last checks pass, push the branch to GitHub, open a pull request, merge it into main once GitHub's tests pass, and publish it as a new release. Told before: routing 121 of 135 against 127 of 135, margin kept narrowly; benefit for reports not evaluated.

Answer, quoted: "yes, push, open PR, merge and release"

Asked after that: the ledger entry and advisory for `train_bdt.py` (0.99.1 only), announced by 0.99.2 for the next minor release, are unsigned and not on this branch, and `docs/maintenance.md` wants such entries signed before a minor release; merge and publish 0.100.0 without them?

Answer, quoted: "yes, merge and publish 0.100.0 without the train_bdt.py record"
