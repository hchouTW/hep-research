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
| `written` | always | time at which the entry was written |
| `stage` | always | stage of the work |
| `kind` | always | `request`, `method`, `result`, `decision`, `failure`, `change` or `check` |
| `text` | always | what was asked, done, found or decided |
| `origin` | always | `recorded` or `reconstructed` |
| `reason` | method, decision, failure, change | what the action was based on; "not recorded" is a valid value |
| `outcome` | check | `pass`, `fail` or `not-run` |
| `happened` | optional | time or range of the event; left out if unknown |
| `alternatives` | optional | other options considered |
| `evidence` | optional | project-relative paths, run records, commits |
| `decided_by` | optional | `user` or `agent` |
| `replaces` | optional | ids of the entries that this one corrects |
| `closes` | optional | ids of the requests or planned checks that this entry settles |

Example (synthetic numbers): a result is found wrong, corrected and checked, and the request is closed.

```jsonl
{"id": "n1", "written": "2026-03-02T09:10:00Z", "stage": "efficiency", "kind": "request", "text": "Selection efficiency on the simulated sample, with a full report.", "origin": "recorded"}
{"id": "n2", "written": "2026-03-02T10:05:00Z", "stage": "efficiency", "kind": "result", "text": "Efficiency 8420/10000 = 0.842.", "origin": "recorded", "evidence": ["runs/count.computational-run.json"]}
{"id": "n3", "written": "2026-03-02T11:20:00Z", "stage": "efficiency", "kind": "failure", "text": "n2 counted only one of the two input files.", "origin": "recorded", "reason": "The run record lists one input; the sample has two."}
{"id": "n4", "written": "2026-03-02T11:45:00Z", "stage": "efficiency", "kind": "change", "text": "Both files counted: 16980/20000 = 0.849.", "origin": "recorded", "reason": "Input list was incomplete (n3).", "evidence": ["runs/count-2.computational-run.json"], "decided_by": "agent", "replaces": ["n2"]}
{"id": "n5", "written": "2026-03-02T12:00:00Z", "stage": "efficiency", "kind": "check", "text": "Separate counts per file add up to 16980 and 20000.", "origin": "recorded", "outcome": "pass", "evidence": ["checks/per-file.csv"]}
{"id": "n6", "written": "2026-03-02T12:10:00Z", "stage": "efficiency", "kind": "result", "text": "Efficiency to quote: 0.849 (n4, checked in n5).", "origin": "recorded", "closes": ["n1"]}
```

## Rules

- **Do not duplicate.** Cite by id what is already recorded: run records (`computational-run`, see
  [analysis workflows](analysis-workflows.md)), decision records
  (`<plugin root>/contracts/schemas/decision_record.json`), derivation records (of a hep-theory `theory-spec`),
  sequence numbers of the task log ([research workflow control](research-workflow-control.md)) and commits.
- **Several writers** (parallel agents, sessions or hosts): one file per writer, `work-notes-<writer>.jsonl`, with the
  writer's name as prefix of its ids. Nobody writes into another's file. The report merges the files by `happened`,
  or by `written` where that is missing.
- **Corrections** are new entries with `replaces`. Earlier lines are never edited.
- **No notes exist:** reconstruct them from files, version history and the conversation, and mark every entry
  `reconstructed`. Where there is no basis, write "no record".
- **Never record** passwords, keys, protected or blinded values, or speculation about unstated reasoning.
- **State the limit in the report:** an attempt that left neither a note nor a file can still be missing.

**Done when:** every line parses and has its required fields, every request is named in a `closes` or reported as
open, every replaced result is named in a `replaces`, and every reconstructed entry is marked.
