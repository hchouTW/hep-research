# Work notes

Notes are the memory of long work: a session may be summarized or end before the report is written. They say what was
asked, done, decided, dropped and corrected, and why, so that a report can be written from them later.

## When to keep them

- Keep notes when the user wants a full report, or when the work clearly spans several stages. Not for short tasks.
- Write an entry for a request, a result, a decision, a failure or a change of direction. Not for every command.

## Format

An append-only JSON Lines file, `work-notes.jsonl`, in a work folder outside `artifacts_dir`: one JSON object per line.

| Field | Needed | Content |
|---|---|---|
| `id` | always | unique name of the entry |
| `written` | always | time at which the entry was written, ISO 8601 in UTC (`2026-03-02T09:10:00Z`) |
| `stage` | always | stage of the work |
| `kind` | always | `request`, `method`, `result`, `decision`, `failure`, `change` or `check` |
| `text` | always | what was asked, done, found or decided |
| `origin` | always | `recorded` or `reconstructed` |
| `reason` | method, decision, failure, change | what the action was based on; "not recorded" is a valid value |
| `outcome` | check | `pass`, `fail` or `not-run` |
| `happened` | optional | time of the event in the same format, or a range `start/end`; left out if unknown |
| `alternatives` | optional | other options considered |
| `evidence` | optional | project-relative paths, run records, commits |
| `decided_by` | optional | `user` or `agent` |
| `replaces` | optional | ids of the entries that this one corrects |
| `closes` | optional | ids of the requests or planned checks that this entry settles |

`alternatives`, `evidence`, `replaces` and `closes` are lists, also with one element.

Example (synthetic numbers): a result is found wrong and replaced; the check of the new one closes the request.

```jsonl
{"id": "n1", "written": "2026-03-02T09:10:00Z", "stage": "efficiency", "kind": "request", "text": "Selection efficiency on the simulated sample, with a full report.", "origin": "recorded"}
{"id": "n2", "written": "2026-03-02T10:05:00Z", "stage": "efficiency", "kind": "result", "text": "Efficiency 8420/10000 = 0.842.", "origin": "recorded", "evidence": ["runs/count.computational-run.json"]}
{"id": "n3", "written": "2026-03-02T11:20:00Z", "stage": "efficiency", "kind": "failure", "text": "n2 counted only one of the two input files.", "origin": "recorded", "reason": "The run record lists one input; the sample has two."}
{"id": "n4", "written": "2026-03-02T11:45:00Z", "stage": "efficiency", "kind": "result", "text": "Both files counted: efficiency 16980/20000 = 0.849.", "origin": "recorded", "evidence": ["runs/count-2.computational-run.json"], "replaces": ["n2"]}
{"id": "n5", "written": "2026-03-02T12:00:00Z", "stage": "efficiency", "kind": "check", "text": "Separate counts per file add up to 16980 and 20000, as in n4.", "origin": "recorded", "outcome": "pass", "evidence": ["checks/per-file.csv"], "closes": ["n1"]}
```

## Rules

- **Do not duplicate.** Cite by id what is already recorded: run records (`computational-run`, see
  [analysis workflows](analysis-workflows.md)), decision records
  (`<plugin root>/contracts/schemas/decision_record.json`), derivation records (of a hep-theory `theory-spec`),
  sequence numbers of the task log ([research workflow control](research-workflow-control.md)) and commits.
- **Several writers** (parallel agents, sessions or hosts): one file per writer, `work-notes-<writer>.jsonl`, with the
  writer's name as prefix of its ids. Nobody writes into another's file. An existing `work-notes.jsonl` stays as it
  is. `replaces` and `closes` may name ids from another file. The report merges the files by `happened`, or by
  `written` where that is missing.
- **Corrections** are new entries with `replaces`. Earlier lines are never edited.
- **No notes exist:** reconstruct them from files, version history and the conversation, and mark every entry
  `reconstructed`. Where there is no basis, write "no record".
- **Never record** passwords, keys, protected or blinded values, or speculation about unstated reasoning.
- **State the limit in the report:** an attempt that left neither a note nor a file can still be missing.

**Done when:** every line parses and has its required fields, every request and every `not-run` check is named in a
`closes` or reported as open, every replaced result is named in a `replaces`, and every reconstructed entry is marked.
