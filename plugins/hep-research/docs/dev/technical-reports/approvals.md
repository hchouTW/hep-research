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
