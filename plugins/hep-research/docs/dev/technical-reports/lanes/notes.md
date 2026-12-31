# Hand-over of lane `notes`

Branch `technical-reports/notes`; the commit is the one that adds this file.

## Files

- `skills/hep-computing/references/work-notes.md` (new, 4,412 bytes)

## Requirements of `report-requirements.md`, section 8

| Requirement | Place in `work-notes.md` |
|---|---|
| Purpose: memory of long work | first paragraph |
| When; not for short tasks | "When to keep them", item 1 |
| What triggers an entry; not every command | "When to keep them", item 2 |
| Append-only JSON Lines, `work-notes.jsonl`, work folder outside `artifacts_dir` | "Format", first sentence |
| Required fields, the seven kinds, the two origins | table, rows "always" |
| `reason` for four kinds, "not recorded" valid | table, row `reason` |
| `outcome` for a check, three values | table, row `outcome` |
| Optional fields (`happened`, `alternatives`, `evidence`, `decided_by`, `replaces`, `closes`) | table, rows "optional" |
| No duplication: run, decision and derivation records, task-log sequence numbers, commits | "Rules", item 1 |
| Several writers: file names, id prefix, merge order, no foreign writes | "Rules", item 2 |
| Corrections with `replaces`, lines never edited | "Rules", item 3 |
| No notes exist: reconstruct, mark, "no record" | "Rules", item 4 |
| Never record | "Rules", item 5 |
| A reason is what the action was based on | table, row `reason` |
| Limit to state in the report | "Rules", item 6 |

## Checks

| Check | Result |
|---|---|
| Example, one-off script: 6 lines parse, required and conditional fields present, only known fields and values, ids unique, `replaces` and `closes` name earlier entries | pass |
| Relative links (2) exist | pass |
| No mention of Slurm, Linux, `tests/`, `docs/dev/`, `evals/` | pass |
| `check_instruction_text.py` | exit 0 |
| `check_host_neutral.py` | first attempt stopped at 110 s without a result; second exit 0 |
| `check_packaging.py` | **no result**: stopped at 110 s twice; run it at the integration |
| `check_wiring.py` | not run (fails on a lane alone) |

## Lines for shared files

- `skills/hep-computing/references/analysis-workflows.md` (already a registered hub), section "Tying results to their runs", new item:
  `- For long work, or when a full report is wanted, keep [work notes](work-notes.md): requests, decisions, failures and corrections that no run record holds.`
- `skills/hep-computing/README.md`, row `references/`: "forty-one" becomes "forty-two"; after "completion report)," add "work notes for long work,".
- `CHANGELOG.md`, under `## Unreleased`:
  `- hep-computing: new page `work-notes.md`, an append-only JSON Lines format for notes on long work (requests, methods, results, decisions, failures, changes, checks), from which a report can be written later.`
- `docs/reference-inventory.md` and its JSON: regenerate with `python3 tools/reference_inventory.py`.

## Open points

- Section 8 leaves three details open. The page shows them only through its example: `evidence`, `replaces` and `closes` are lists; times are ISO 8601 in UTC. Decide whether they should be stated.
- The "Done when" line asks that a request without a closing entry is reported as open; this is the check of `closes`, not a new field or rule.
- Section 8 gives no default folder for the notes, so the page gives none.
