# T3 behavioural spike (exposed, baseline only, exploratory; supports no claim)

Synthetic cases in E0's case-folder format (`cases/<id>/case.json` plus inputs). ax-01, ax-03, ax-06, ax-08 are the
exploration cases of `../../exploration/cases.json` converted to that format (prompts point to `/case/…` and name an
`/out/…` deliverable); the `sp-*` cases are new. `sp-mr1` and `sp-mr2` are manuscript-review instances run through the
baseline's existing review path (`coordinator-spike-baseline.md` only passes the case prompt and the store location).
Their planted-defect lists are kept outside the case folders. These cases are exposed for good and never enter a
held-out set (§6.2). Plans: `plan-spike-answers.json` (two rounds), `plan-spike-trials.json`.
Outputs stay outside the repository (`$WR/T3/spike-outputs/`); only digests and the behavioural reading are committed.
