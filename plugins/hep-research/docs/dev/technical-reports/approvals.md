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
  "slurm": {"partition": "edr1-al9_short_serial", "account": "ams", "max_jobs": 16, "max_core_hours": 400, "max_hours_per_job": 4, "jobs_may_submit": false},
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
